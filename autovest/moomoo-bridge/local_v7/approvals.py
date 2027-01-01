"""Local chairman review records. No execution endpoints or brokerage imports.

A draft is a counterfactual paper fill from the existing rule engine; approving
records a non-binding decision only. It never invokes real or simulated orders.
"""
import copy
import hashlib
import json
from datetime import datetime, timezone

import paper
import committee

DECISIONS = frozenset(('APPROVE', 'REJECT'))


class ApprovalError(ValueError):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode('utf-8')).hexdigest()


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS chairman_drafts(
      id TEXT PRIMARY KEY, slot INTEGER NOT NULL UNIQUE,
      payload TEXT NOT NULL, digest TEXT NOT NULL,
      decision TEXT, decided REAL)""")


def binding(market, specs, cfg, code):
    rows=[q for q in market.get('quotes',[]) if isinstance(q,dict) and q.get('code')==code]
    if len(rows)!=1 or code not in specs:
        return None
    return digest({'quote':rows[0], 'contract':specs[code],
                   'evidence':cfg.get('evidence',{}).get(code,{})})


def candidate(state,market,specs,cfg,meeting,now,*,recheck=False):
    if not meeting or meeting.get('mode')!='PAPER_ONLY':
        return None
    code=meeting['code']
    fingerprint=binding(market,specs,cfg,code)
    if not fingerprint:
        return None
    raw=next(q for q in market['quotes'] if isinstance(q,dict) and q.get('code')==code)
    try:
        q=paper.quote(raw,now,specs)
        if not q:
            return None
        shadow=copy.deepcopy(state)
        if recheck:
            # Only in a disposable copy, never change the real scheduler.
            shadow['last_cycle']=None
            shadow['last_entry_review']=None
        events=[]
        paper.cycle(shadow,market,specs,meeting,now,event_sink=events.append)
        fill=next((e for e in events if e.get('kind')=='BUY' and e.get('code')==code),None)
        if not fill:
            return None
        expires=min(now+75,market['updated']+90,q['stamp']+90)
        if expires<=now:
            return None
        return dict(code=code,action='BUY',qty=fill['qty'],mult=q['mult'],
                    bid=str(q['bid']),ask=str(q['ask']),cost_cents=fill['cost_cents'],
                    fee_cents=fill['fee_cents'],currency='USD',quote_utc=utc(q['stamp']),
                    expires=expires,binding=fingerprint)
    except (KeyError,TypeError,ValueError,ArithmeticError):
        return None


def record(db,slot,mode,state,market,specs,cfg,meeting,now,journal):
    draft=candidate(state,market,specs,cfg,meeting,now)
    if not draft:
        return None
    draft.update(slot=slot,created=now,mode=mode,meeting_id=meeting['meeting_id'],
                 scope='PAPER_REVIEW_ONLY',max_nominal_budget_cents=2100)
    ident='draft_'+digest(draft)[:40]
    draft['id']=ident
    h=digest(draft)
    db.execute('INSERT INTO chairman_drafts VALUES(?,?,?,?,NULL,NULL)',
               (ident,slot,canonical(draft),h))
    journal(db,utc(now)[:10],'CHAIRMAN_DRAFT',slot,{'id':ident,'digest':h})
    return draft


def status_of(draft,decision,now):
    if decision:
        return decision
    return 'PENDING' if draft['created']<=now<draft['expires'] else 'EXPIRED'


def rehearsal(draft,decided):
    """Exact historical shadow-check receipt; no broker or ledger execution."""
    return dict(version=1,status='SHADOW_CHECK_PASSED',checked_at=utc(decided),
                code=draft['code'],action=draft['action'],qty=draft['qty'],
                estimated_cost_cents=draft['cost_cents'],fee_cents=draft['fee_cents'],
                checks=['FRESH_SESSION_AND_FEED','EXACT_QUOTE_CONTRACT_EVIDENCE',
                        'ALL_ROLE_RULES','PAPER_RISK_AND_QUANTITY','ONE_DECISION'],
                broker_orders_sent=0,paper_fills_committed=0)


def projection(db,now,enabled):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chairman_drafts'").fetchone():
        return {'enabled':False,'drafts':[]}
    rows=[]
    for encoded,h,decision,decided in db.execute(
            'SELECT payload,digest,decision,decided FROM chairman_drafts ORDER BY slot DESC LIMIT 20'):
        draft=json.loads(encoded)
        if digest(draft)!=h:
            raise ApprovalError('DRAFT_INTEGRITY_FAILED')
        item={**draft,'digest':h,'status':status_of(draft,decision,now),'decided':decided}
        if decision=='APPROVE':
            archived=db.execute("SELECT payload FROM audit_journal WHERE kind='CHAIRMAN_DECISION' AND slot=?",(draft['slot'],)).fetchall()
            if len(archived)!=1:raise ApprovalError('DECISION_INTEGRITY_FAILED')
            record=json.loads(archived[0][0])
            if 'rehearsal' in record:
                if record['rehearsal']!=rehearsal(draft,decided):raise ApprovalError('REHEARSAL_INTEGRITY_FAILED')
                item['rehearsal']=record['rehearsal']
        rows.append(item)
    return {'enabled':bool(enabled),'drafts':rows,'policy':'DECISION_RECORD_ONLY_NO_EXECUTION'}


def verify(db):
    draft_links={}
    decision_links={}
    for kind,slot,encoded in db.execute(
        "SELECT kind,slot,payload FROM audit_journal WHERE kind IN ('CHAIRMAN_DRAFT','CHAIRMAN_DECISION')"):
        payload=json.loads(encoded)
        links=draft_links if kind=='CHAIRMAN_DRAFT' else decision_links
        key=payload['id']
        if key in links:
            raise ApprovalError('DUPLICATE_DRAFT_AUDIT')
        links[key]=(slot,payload)
    exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chairman_drafts'").fetchone()
    if not exists:
        if draft_links or decision_links:
            raise ApprovalError('MISSING_DRAFT_TABLE')
        return
    seen=set()
    seen_decision=set()
    for ident,slot,encoded,h,decision,decided in db.execute('SELECT * FROM chairman_drafts'):
        draft=json.loads(encoded)
        if (draft['id']!=ident or draft['slot']!=slot or digest(draft)!=h or
                draft_links.get(ident)!=(slot,{'id':ident,'digest':h})):
            raise ApprovalError('DRAFT_INTEGRITY_FAILED')
        seen.add(ident)
        if decision is not None:
            if decision not in DECISIONS or type(decided) not in (int,float) or not draft['created']<=decided<draft['expires']:
                raise ApprovalError('INVALID_DECISION')
            expected={'id':ident,'digest':h,'decision':decision,'decided':decided}
            recorded=decision_links.get(ident)
            if recorded and 'rehearsal' in recorded[1]:
                if decision!='APPROVE':raise ApprovalError('INVALID_REHEARSAL')
                expected['rehearsal']=rehearsal(draft,decided)
            if recorded!=(slot,expected):
                raise ApprovalError('DECISION_INTEGRITY_FAILED')
            seen_decision.add(ident)
        elif decided is not None:
            raise ApprovalError('INVALID_DECISION_TIMESTAMP')
    if seen!=set(draft_links) or seen_decision!=set(decision_links):
        raise ApprovalError('MISSING_DRAFT_OR_DECISION')


def decide(db,ident,expected_digest,decision,mode,state,market,specs,cfg,gate,now,journal):
    if decision not in DECISIONS or not isinstance(ident,str) or not isinstance(expected_digest,str):
        raise ApprovalError('INVALID_DECISION')
    if cfg.get('chairman_review_only') is not True:
        raise ApprovalError('REVIEW_MODE_DISABLED')
    row=db.execute('SELECT slot,payload,digest,decision FROM chairman_drafts WHERE id=?',(ident,)).fetchone()
    if not row:
        raise ApprovalError('DRAFT_NOT_FOUND')
    slot,encoded,h,previous=row
    draft=json.loads(encoded)
    if digest(draft)!=h or h!=expected_digest or draft['mode']!=mode:
        raise ApprovalError('DRAFT_MISMATCH')
    if previous is not None:
        raise ApprovalError('ALREADY_DECIDED')
    if status_of(draft,None,now)!='PENDING':
        raise ApprovalError('DRAFT_EXPIRED')
    if decision=='APPROVE':
        if cfg.get('pause_new_entries',False) is not False:
            raise ApprovalError('NEW_ENTRIES_PAUSED')
        if gate!='READY':
            raise ApprovalError('MARKET_NO_LONGER_VERIFIED')
        # Must still be the same exact authorized quote, contract, evidence, risk and quantity.
        meeting,_=committee.review(state,market,specs,{**cfg,'local_paper_auto':True},now)
        proposal=candidate(state,market,specs,cfg,meeting,now,recheck=True)
        if not proposal or any(proposal[k]!=draft[k] for k in ('code','qty','cost_cents','binding','mult')):
            raise ApprovalError('DRAFT_CHANGED')
    result=db.execute('UPDATE chairman_drafts SET decision=?,decided=? WHERE id=? AND decision IS NULL',
                      (decision,now,ident))
    if result.rowcount!=1:
        raise ApprovalError('ALREADY_DECIDED')
    payload={'id':ident,'digest':h,'decision':decision,'decided':now}
    if decision=='APPROVE':payload['rehearsal']=rehearsal(draft,now)
    journal(db,utc(now)[:10],'CHAIRMAN_DECISION',slot,payload)
    result={'id':ident,'status':decision,'decision_time':utc(now),'scope':'DECISION_RECORD_ONLY_NO_EXECUTION'}
    if 'rehearsal' in payload:result['rehearsal']=payload['rehearsal']
    return result
