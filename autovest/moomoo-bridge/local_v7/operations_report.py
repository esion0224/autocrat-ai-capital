"""Read-only operational summaries from local, durable simulation records.

Calendar days use Singapore time (UTC+08:00); no market data or model requests.
A count is an observed local rule check, not an independently executed AI task.
"""
import json
from datetime import datetime, timedelta, timezone
from collections import Counter
import workforce

SGT = timezone(timedelta(hours=8), 'SGT')


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def report_day(db, day, now):
    start = datetime.combine(day, datetime.min.time(), SGT).timestamp()
    end = start + 86400
    cutoff = min(now, end)
    first_slot, end_slot = int(start//60), int(end//60)
    slots = db.execute(
        'SELECT count(*),min(started),max(started),coalesce(sum(missed_slots),0) FROM runtime_slots '
        'WHERE slot>=? AND slot<? AND started<=?', (first_slot,end_slot,cutoff)).fetchone()
    gates = dict(db.execute('SELECT outcome,count(*) FROM runtime_slots '
                            'WHERE slot>=? AND slot<? AND started<=? GROUP BY outcome',
                            (first_slot,end_slot,cutoff)))
    meetings = db.execute('SELECT count(*) FROM office_meetings m JOIN runtime_slots s ON s.slot=m.slot '
                          'WHERE m.slot>=? AND m.slot<? AND s.started<=?',
                          (first_slot,end_slot,cutoff)).fetchone()[0]
    votes = {role: {'reviews':0,'holds':0} for role in workforce.DEPS}
    for role,vote,n in db.execute('SELECT t.role,t.vote,count(*) FROM office_tasks t '
        'JOIN runtime_slots s ON s.slot=t.slot WHERE t.slot>=? AND t.slot<? AND s.started<=? '
        'GROUP BY t.role,t.vote',(first_slot,end_slot,cutoff)):
        if role not in votes or vote not in ('APPROVE','HOLD'):
            raise ValueError('Unknown office task')
        votes[role]['reviews']+=n
        votes[role]['holds']+=n if vote=='HOLD' else 0
    if sum(v['reviews'] for v in votes.values())!=meetings*len(votes):
        raise ValueError('Incomplete office tasks')
    roster=[{'role':r,'department':workforce.DEPTS[r],**votes[r]} for r in workforce.DEPS]
    # Track approvals as decision records, not orders. Decisions may be on a different day.
    stats=Counter()
    for payload,decision,decided in db.execute('SELECT payload,decision,decided FROM chairman_drafts '
                                              'WHERE slot>=? AND slot<?',(first_slot,end_slot)):
        draft=json.loads(payload)
        if draft['created']>cutoff:continue
        stats['created']+=1
        if decision is not None and decided<=cutoff:continue
        if draft['expires']<=cutoff:stats['expired']+=1
        else:stats['pending_at_cutoff']+=1
    for decision,n in db.execute('SELECT decision,count(*) FROM chairman_drafts '
        'WHERE decided>=? AND decided<? AND decided<=? GROUP BY decision',(start,end,cutoff)):
        if decision not in ('APPROVE','REJECT'):raise ValueError('Unknown decision')
        stats['approved' if decision=='APPROVE' else 'rejected']+=n
    failures=db.execute('SELECT coalesce(sum(attempts),0) FROM runtime_failures WHERE minute>=? AND minute<?',
                        (first_slot,min(end_slot,int(cutoff//60)+1))).fetchone()[0]
    return {'day':day.isoformat(),'starts_utc':utc(start),'ends_utc':utc(end),'as_of_utc':utc(cutoff),
            'observed':bool(slots[0]),'first_cycle_utc':utc(slots[1]) if slots[1] is not None else None,
            'last_cycle_utc':utc(slots[2]) if slots[2] is not None else None,
            'cycles':slots[0],'missed_slots_reported':slots[3],'meetings':meetings,
            'rule_checks':sum(v['reviews'] for v in votes.values()),
            'holds':sum(v['holds'] for v in votes.values()),'roster':roster,'gates':gates,
            'fault_attempts':failures,
            'approvals':{k:stats[k] for k in ('created','approved','rejected','expired','pending_at_cutoff')}}


def project(db, now):
    day=datetime.fromtimestamp(now,SGT).date()
    return {'timezone':'Asia/Singapore','generated_utc':utc(now),
            'scope':'LOCAL_RULE_RECORDS_ONLY','days':[report_day(db,day,now),
                                                     report_day(db,day-timedelta(days=1),now)]}


def pending(db,now):
    # All still-pending drafts must be in the last 75 seconds (V7.12 invariant).
    total=0
    for (raw,) in db.execute('SELECT payload FROM chairman_drafts WHERE decision IS NULL AND slot>=? '
                             'AND slot<=?',(int((now-75)//60),int(now//60))):
        d=json.loads(raw)
        if d['created']<=now<d['expires']:total+=1
    return total
