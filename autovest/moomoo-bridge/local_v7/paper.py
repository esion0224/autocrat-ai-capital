"""Local long-only paper accounting. No broker imports or network."""
import json
import re
import sessions
import sqlite3
import time
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_UP, ROUND_DOWN
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
FEE = 50  # cents
FLOOR = 24000
ROLES = 'news earnings technical options macro intelligence quant cio cro cfo cto compliance ceo trader'.split()


def initial():
    return dict(cents=30000, positions={}, halt=False, events=[], used=[],
                last_cycle=None, last_entry_review=None)


def quote(raw, now, contracts):
    """Only accept explicitly configured USD common shares or standard options."""
    code = raw['code']
    spec = contracts[code]
    stamp = datetime.strptime(raw['update_time'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=NY)
    current = datetime.fromtimestamp(now, NY)
    if not (0 <= now-stamp.timestamp() <= 90 and current.weekday() < 5 and current.hour*60+current.minute < (sessions.limit(current.date()) or 0)
            and 570 <= stamp.hour*60+stamp.minute <= current.hour*60+current.minute < 960
            and current.date() == stamp.date() and raw['suspension'] is False
            and spec['currency'] == 'USD' and spec['authorized'] is True):
        return
    bid, ask = (D(str(raw[k])) for k in ('bid_price','ask_price'))
    if not (bid.is_finite() and ask.is_finite() and 0 < bid <= ask < 10000000):
        return
    mult, expiry = 1, None
    if spec['kind'] == 'option':
        owner = raw['stock_owner']
        date = datetime.strptime(raw['strike_time'], '%Y-%m-%d').replace(hour=16,tzinfo=NY)
        expiry = date.timestamp()
        prefix = owner + date.strftime('%y%m%d')
        if not (spec['adjusted'] is False and spec['owner'] == owner
                and re.fullmatch(r'US\.[A-Z]{1,6}', owner)
                and raw['option_valid'] is True and raw['option_contract_size'] == 100
                and raw['option_contract_multiplier'] == 100 and now < expiry
                and re.fullmatch(re.escape(prefix)+r'[CP][0-9]+',code)):
            return
        mult = 100
    elif not (spec['kind']=='stock' and re.fullmatch(r'US\.[A-Z]{1,6}',code)
              and raw['option_valid'] is False):
        return
    return dict(bid=bid, ask=ask, mult=mult, expiry=expiry, stamp=stamp.timestamp(),
                bid_size=int(raw['bid_vol']), ask_size=int(raw['ask_vol']))


def approved(m, code, q, now, used):
    if not isinstance(m,dict) or not isinstance(m.get('votes'),dict):
        return False
    key = m.get('meeting_id')
    when = m.get('issued')
    return (isinstance(key,str) and re.fullmatch('[A-Za-z0-9_-]{8,80}',key)
            and key not in used and m.get('mode')=='PAPER_ONLY' and m.get('code')==code
            and m.get('action')=='BUY' and type(when) in (int,float)
            and 0 <= now-when <= 900 and when <= q['stamp']+90
            and set(m['votes'])==set(ROLES)
            and all(v=='APPROVE' for v in m['votes'].values()))


def proceeds(q, qty):
    return int((q['bid']*D('0.998')*100*q['mult']*qty).to_integral_value(rounding=ROUND_DOWN))-FEE


def cycle(s, snap, contracts, meeting, now, event_sink=None):
    utc = datetime.fromtimestamp(now,timezone.utc).isoformat()
    def log(msg, **details):
        event=dict(utc=utc,message=msg,**details)
        if event_sink is not None:
            event_sink(event)
        s['events'].append(event)
        s['events']=s['events'][-2000:]
    if s['last_cycle'] is not None and now <= s['last_cycle']:
        raise ValueError('Non-increasing clock')
    s['last_cycle']=now
    valid={}
    seen=set()
    if snap.get('status')=='connected' and type(snap.get('updated')) in (int,float) and 0<=now-snap['updated']<=90:
        for raw in snap['quotes']:
            try:
                k=raw['code']
                if k in seen:
                    valid.pop(k,None)
                    continue
                seen.add(k)
                q=quote(raw,now,contracts)
                if q and q['bid_size']>0:
                    valid[k]=q
            except (KeyError,ValueError,ArithmeticError,TypeError):
                continue
    pos=s['positions']
    for k,p in pos.items():
        if k in valid and (valid[k]['mult']!=p['mult'] or valid[k]['expiry']!=p['expiry']):
            valid.pop(k)
    def equity():
        if pos.keys() <= valid.keys():
            return s['cents']+sum(proceeds(valid[k],p['qty']) for k,p in pos.items())
    eq=equity()
    if eq is not None and eq<=FLOOR:
        s['halt']=True
    closed=False
    for k,p in list(pos.items()):
        q=valid.get(k)
        p['mark']=None
        if not q:
            continue
        value=proceeds(q,p['qty'])
        p['mark']=value/100
        reason=('HALT' if s['halt'] else 'EXPIRY' if p['expiry'] and p['expiry']-now<=86400
                else 'STOP' if q['bid']<=D(str(p['entry']))*D('0.95') else 'TARGET' if q['bid']>=D(str(p['entry']))*D('1.10') and value>p['cost'] else None)
        if reason:
            if q['bid_size']<p['qty'] or value<0:
                log('BLOCK exit depth '+k)
                continue
            s['cents']+=value
            del pos[k]
            closed=True
            log(f"PAPER SELL {k} x{p['qty']} {reason} net USD {value/100:.2f} fee 0.50",
                kind='SELL', code=k, qty=p['qty'], reason=reason, proceeds_cents=value,
                cost_cents=p['cost'], realized_cents=value-p['cost'], fee_cents=FEE)
    due=s['last_entry_review'] is None or now-s['last_entry_review']>=900
    if not valid or eq is None:
        log('BLOCK missing or stale quotes')
    elif due and not closed and not s['halt']:
        s['last_entry_review']=now
        k=meeting.get('code') if isinstance(meeting,dict) else None
        q=valid.get(k) if isinstance(k,str) else None
        if not q or k in pos or not approved(meeting,k,q,now,s['used']):
            log('BLOCK no eligible local approval')
        else:
            s['used'].append(meeting['meeting_id'])
            budget=min(2100,eq*7//100,s['cents']-FLOOR-len(pos)*FEE)
            unit=int((q['ask']*D('1.002')*100*q['mult']).to_integral_value(rounding=ROUND_UP))
            qty=min((budget-2*FEE)//unit,q['ask_size'],q['bid_size'])
            cost=qty*unit+FEE
            if (qty<1 or q['ask']>q['bid']*D('1.15')
                    or (q['expiry'] and q['expiry']-now<=86400)
                    or q['bid']*100*q['mult']<=unit*D('0.95')):
                log('BLOCK budget, spread, expiry or immediate stop '+k)
            else:
                s['cents']-=cost
                pos[k]=dict(qty=qty,entry=unit/(100*q['mult']),cost=cost,mult=q['mult'],
                            expiry=q['expiry'],mark=proceeds(q,qty)/100,meeting=meeting['meeting_id'])
                log(f'PAPER BUY {k} x{qty} debit USD {cost/100:.2f} fee 0.50',
                    kind='BUY', code=k, qty=qty, cost_cents=cost, fee_cents=FEE)
    s.update(cash=s['cents']/100,equity=None if equity() is None else equity()/100,
             eligible=sorted(valid),missing=sorted(pos.keys()-valid.keys()))
    return s


def run(path,snap,contracts,meeting=None,now=None,committee_config=None):
    db=sqlite3.connect(path,timeout=5)
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, state TEXT NOT NULL)')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runtime_meta'").fetchone():
                if db.execute("SELECT 1 FROM runtime_meta WHERE key='mode'").fetchone():
                    raise RuntimeError('Scheduler-owned ledger; use runtime.run_tick')
            row=db.execute('SELECT state FROM ledger WHERE id=1').fetchone()
            s=json.loads(row[0]) if row else initial()
            now=time.time() if now is None else now
            if committee_config is not None:
                from committee import review
                # Never accept caller-supplied votes in the automated runtime.
                meeting,audit=review(s,snap,contracts,committee_config,now)
                s['committee']=audit
                s.setdefault('committee_history',[]).append(audit)
                s['committee_history']=s['committee_history'][-300:]
            cycle(s,snap,contracts,meeting,now)
            db.execute('INSERT OR REPLACE INTO ledger VALUES(1,?)',(json.dumps(s,allow_nan=False),))
        return s
    finally:
        db.close()
