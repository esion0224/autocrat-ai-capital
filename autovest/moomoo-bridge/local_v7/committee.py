"""Deterministic local review, NOT 14 external LLM calls.
No network, credentials, external approvals or brokerage order functions.
"""
import hashlib, json, math
from datetime import datetime
from decimal import Decimal as D
import paper
import workforce
import sessions

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def review(state,snap,contracts,config,now):
    # Each role supplies a separate check; absent genuine evidence = HOLD.
    calendar=sessions.check(config,now)
    close=calendar['effective_close']
    session_ok=calendar['status']=='OPEN'
    fresh=(snap.get('status')=='connected' and type(snap.get('updated')) in (int,float)
           and 0<=now-snap['updated']<=90)
    raw_list=snap.get('quotes',[])
    counts={}
    for raw in raw_list:
        if isinstance(raw,dict) and isinstance(raw.get('code'),str):
            counts[raw['code']]=counts.get(raw['code'],0)+1
    candidates=[]
    for raw in raw_list:
        try:
            code=raw['code']
            if not fresh or counts[code]!=1: continue
            q=paper.quote(raw,now,contracts)
            if q and 0<q['bid_size'] and 0<q['ask_size']:
                candidates.append((code,q,raw))
        except (KeyError,TypeError,ValueError,ArithmeticError): continue
    if not candidates:
        checks=workforce.route({r:dict(role=r,vote='HOLD',reason='No eligible quote') for r in paper.ROLES})
        return None,dict(mode='BLOCKED',reason='NO_FRESH_AUTHORIZED_QUOTES',roles=[
            checks[r] for r in paper.ROLES],issued=now)
    # Stable selection: avoid holding the same underlying. No predictive claim.
    def underlying(k): return contracts.get(k,{}).get('owner',k)
    held={underlying(k) for k in state['positions']}
    available=[c for c in candidates if underlying(c[0]) not in held]
    code,q,raw=(available or candidates)[0]
    evidence=config.get('evidence',{}).get(code,{})
    demo=config.get('synthetic_demo') is True and snap.get('synthetic_demo') is True
    def proof(k):
        obj=evidence.get(k,{})
        return (isinstance(obj,dict) and isinstance(obj.get('source'),str) and bool(obj['source'].strip())
                and type(obj.get('as_of')) in (int,float) and 0<=now-obj['as_of']<=86400
                and obj.get('reviewed') is True)
    roles={}
    def check(role,ok,reason):
        roles[role]={'role':role,'vote':'APPROVE' if ok else 'HOLD','reason':reason}
    for role in ('news','earnings','technical','macro','intelligence','quant'):
        check(role,proof(role), 'Synthetic fixture' if demo and proof(role) else
              ('Operator-reviewed evidence, not model analysis' if proof(role) else 'Missing reviewed evidence'))
    check('options',q['mult']==1 or (q['mult']==100 and q['expiry']-now>86400),'Standard contract / expiry check')
    check('cio',underlying(code) not in held,'Underlying concentration check')
    eq=state.get('equity')
    check('cro',not state['halt'] and state['cents']>paper.FLOOR and (eq is None and not state['positions'] or isinstance(eq,(int,float)) and eq>240),
          'Cash floor and prior equity check')
    check('cfo',state['cents']-paper.FLOOR>=2*paper.FEE,'Fee reserve check')
    check('cto',fresh and counts[code]==1,'Fresh quote and unique symbol')
    check('compliance',session_ok and config.get('pause_new_entries',False) is False and contracts[code].get('authorized') is True and
          (demo or config.get('local_paper_auto') is True) and (demo or not snap.get('synthetic_demo')),
          'Operator paused new entries' if config.get('pause_new_entries',False) is not False else 'Verified session and explicit paper-only enablement')
    check('trader',q['ask']<=q['bid']*D('1.15') and q['bid_size']>0 and q['ask_size']>0,'Spread and depth check')
    check('ceo',all(v['vote']=='APPROVE' for v in roles.values()),'Unanimous gate; cannot override risk')
    roles=workforce.route(roles)
    binding=digest({'quote':raw,'contract':contracts[code],'evidence':evidence,'issued':now,'session_close':close,'synthetic':demo})
    audit=dict(meeting_id='local_'+binding[:40],issued=now,code=code,roles=[roles[r] for r in paper.ROLES],
               evidence_hash=binding,source='SYNTHETIC_DEMO' if demo else 'LOCAL_RULES',mode='REVIEW_ONLY')
    if any(v['vote']!='APPROVE' for v in roles.values()):
        return None,audit
    audit['mode']='PAPER_ONLY'
    return dict(meeting_id=audit['meeting_id'],issued=now,code=code,mode='PAPER_ONLY',
                action='BUY',votes={r:roles[r]['vote'] for r in paper.ROLES}),audit
