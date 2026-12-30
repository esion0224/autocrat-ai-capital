"""Persistent paper-only minute scheduler and local audit journal.

No brokerage/API imports, credentials, or network. The slot, accounting
mutation, event journal and committee result commit in one SQLite transaction.
No historical catch-up trading; a fresh, authorized quote is required.
"""
import hashlib
import json
import math
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import paper
import committee
import workforce
import approvals
import operations_report
import inbox
import execution_view

GENESIS='0'*64
MODES={'LOCAL_PAPER','SYNTHETIC_DEMO'}

class AuditError(RuntimeError):
    pass

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

def utc(now):
    return datetime.fromtimestamp(now,timezone.utc).isoformat()

def connect(path):
    db=sqlite3.connect(path,timeout=5)
    try:
        db.execute('PRAGMA busy_timeout=5000')
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA synchronous=FULL')
        return db
    except BaseException:
        db.close()
        raise

def schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, state TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS runtime_meta (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_slots(
        slot INTEGER PRIMARY KEY, started REAL NOT NULL, outcome TEXT NOT NULL,
        missed_slots INTEGER NOT NULL, summary TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS audit_journal(
        id INTEGER PRIMARY KEY, utc_day TEXT NOT NULL, kind TEXT NOT NULL,
        slot INTEGER, payload TEXT NOT NULL, prev_hash TEXT NOT NULL,
        row_hash TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS audit_day ON audit_journal(utc_day,kind)')
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_failures(
        minute INTEGER NOT NULL, error_class TEXT NOT NULL, first_utc TEXT NOT NULL,
        last_utc TEXT NOT NULL, attempts INTEGER NOT NULL, PRIMARY KEY(minute,error_class))''')
    workforce.schema(db)
    approvals.schema(db)
    inbox.schema(db)

def get_meta(db,key):
    row=db.execute('SELECT value FROM runtime_meta WHERE key=?',(key,)).fetchone()
    return row[0] if row else None

def put_meta(db,key,value):
    db.execute('INSERT OR REPLACE INTO runtime_meta VALUES(?,?)',(key,str(value)))

def current_state(db):
    row=db.execute('SELECT state FROM ledger WHERE id=1').fetchone()
    return json.loads(row[0]) if row else paper.initial()

def categorize(event):
    msg=str(event.get('message',''))
    for prefix,kind in [('PAPER BUY ','BUY'),('PAPER SELL ','SELL'),('BLOCK ','BLOCK')]:
        if msg.startswith(prefix):
            return kind
    return 'EVENT'

def entry_hash(index,day,kind,slot,payload,prev):
    return hashlib.sha256(canonical([index,day,kind,slot,payload,prev]).encode('utf-8')).hexdigest()

def journal(db,day,kind,slot,obj):
    last=db.execute('SELECT id,row_hash FROM audit_journal ORDER BY id DESC LIMIT 1').fetchone()
    index,prev=(last[0]+1,last[1]) if last else (1,GENESIS)
    # A mismatched persisted head indicates corruption or incomplete migration.
    head=get_meta(db,'audit_head')
    if head is not None and head!=prev:
        raise AuditError('Audit head mismatch')
    payload=canonical(obj)
    h=entry_hash(index,day,kind,slot,payload,prev)
    db.execute('INSERT INTO audit_journal VALUES(?,?,?,?,?,?,?)',(index,day,kind,slot,payload,prev,h))
    put_meta(db,'audit_head',h)

def initialize(db,mode,now):
    schema(db)
    old_mode=get_meta(db,'mode')
    if old_mode and old_mode!=mode:
        raise AuditError('Paper/demo database mode mismatch')
    if not old_mode:
        s=current_state(db)
        # Existing V7.x ledger may only be adopted by the local mode.
        if mode=='SYNTHETIC_DEMO' and (s.get('last_cycle') is not None or s.get('events')):
            raise AuditError('Demo requires an empty or dedicated demo database')
        put_meta(db,'mode',mode)
        put_meta(db,'coverage_start',utc(now))
        put_meta(db,'legacy_retained_count',len(s.get('events',[])))
        for e in s.get('events',[]):
            day=e.get('utc','')[:10] or utc(now)[:10]
            journal(db,day,categorize(e),None,{'event':e,'origin':'LEGACY_RETAINED'})
        journal(db,utc(now)[:10],'INIT',None,{'mode':mode,'coverage_start':utc(now),
                'legacy_retained_count':len(s.get('events',[]))})
        put_meta(db,'state_digest',hashlib.sha256(canonical(s).encode()).hexdigest())
    return current_state(db)

def verify(db):
    """Full integrity verification; not protection against someone rewriting the whole DB."""
    prev=GENESIS
    count=0
    for index,day,kind,slot,payload,stored_prev,stored_hash in db.execute(
            'SELECT id,utc_day,kind,slot,payload,prev_hash,row_hash FROM audit_journal ORDER BY id'):
        count+=1
        if index!=count or stored_prev!=prev or stored_hash!=entry_hash(index,day,kind,slot,payload,prev):
            raise AuditError('Audit journal integrity failure at row '+str(index))
        prev=stored_hash
    if get_meta(db,'audit_head')!=(prev if count else None):
        raise AuditError('Audit journal head mismatch')
    check_state(db,current_state(db))
    if db.execute("SELECT count(*) FROM audit_journal WHERE kind='CYCLE'").fetchone()[0]!=db.execute('SELECT count(*) FROM runtime_slots').fetchone()[0]:
        raise AuditError('Cycle journal mismatch')
    try:
        workforce.verify(db)
        approvals.verify(db)
    except (ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        raise AuditError('Office/approval workflow integrity failure') from exc
    return {'entries':count,'head':prev,'verified':True}

def check_state(db,state):
    expected=get_meta(db,'state_digest')
    if expected and hashlib.sha256(canonical(state).encode()).hexdigest()!=expected:
        raise AuditError('Paper ledger checksum mismatch')
    last=db.execute('SELECT row_hash FROM audit_journal ORDER BY id DESC LIMIT 1').fetchone()
    if (last[0] if last else None)!=get_meta(db,'audit_head'):
        raise AuditError('Audit head mismatch')

def startup(path,mode,now=None):
    if mode not in MODES:
        raise ValueError('Invalid runtime mode')
    now=time.time() if now is None else now
    with closing(connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            initialize(db,mode,now)
            checked=verify(db)
            checked['mode']=mode
            return checked

import sessions


def session_status(config,now):
    return sessions.check(config,now)['status']


def safe_inputs(snap,contracts,config,mode,now):
    # Never promote synthetic/demo material into a local paper account.
    cfg=dict(config) if isinstance(config,dict) else {}
    paused=cfg.get('pause_new_entries',False) is not False
    if paused:cfg['local_paper_auto']=False
    market=dict(snap) if isinstance(snap,dict) else {}
    specs=contracts if isinstance(contracts,dict) else {}
    invalid_specs=any(not isinstance(k,str) or not isinstance(v,dict) for k,v in specs.items())
    if invalid_specs:
        specs={}
    if not isinstance(cfg.get('evidence',{}),dict):
        cfg['evidence']={}
        cfg['local_paper_auto']=False
        cfg['chairman_review_only']=False
    else:
        cfg['evidence']={k:v for k,v in cfg.get('evidence',{}).items() if isinstance(k,str) and isinstance(v,dict)}
    if mode=='LOCAL_PAPER':
        cfg.pop('synthetic_demo',None)
        source_ok=market.get('source')=='MOOMOO_READ_ONLY' and not market.get('synthetic_demo')
    else:
        source_ok=market.get('synthetic_demo') is True
        cfg['synthetic_demo']=True
    calendar=sessions.check(cfg,now)
    session=calendar['status']
    if session=='OPEN':
        cfg['verified_sessions']={calendar['day']:calendar['effective_close']}
    if session=='CALENDAR_INVALID':
        cfg['verified_sessions']={}
    malformed=False
    try:
        canonical([market,specs,cfg])
    except (TypeError,ValueError,OverflowError):
        malformed=True
        market={}
        specs={}
        cfg={}
    ts=market.get('updated')
    quotes=market.get('quotes')
    fresh=(market.get('status')=='connected' and type(ts) in (int,float) and
           math.isfinite(ts) and 0<=now-ts<=90 and isinstance(quotes,list))
    if malformed:
        reason='NON_JSON_INPUT'
    elif invalid_specs:
        reason='CONTRACT_CONFIG_INVALID'
    elif not source_ok:
        reason='SOURCE_UNVERIFIED'
    elif session!='OPEN':
        reason=session
    elif not fresh:
        reason='STALE_OR_DISCONNECTED'
    else:
        reason='READY'
    if reason!='READY':
        # Applies to both entry and exit; cannot invent fills outside a verified session.
        market={'status':'blocked','updated':None,'quotes':[]}
        cfg['local_paper_auto']=False
        cfg['chairman_review_only']=False
    return market,specs,cfg,reason

def report_from_db(db,state,now):
    day=utc(now)[:10]
    counts=dict(db.execute('SELECT kind,count(*) FROM audit_journal WHERE utc_day=? GROUP BY kind',(day,)))
    realized=0
    unknown_realized=0
    for (payload,) in db.execute('SELECT payload FROM audit_journal WHERE utc_day=? AND kind=?',(day,'SELL')):
        e=json.loads(payload).get('event',{})
        if type(e.get('realized_cents')) is int:
            realized+=e['realized_cents']
        else:
            unknown_realized+=1
    return dict(utc_day=day,equity_usd=state.get('equity'),cash_usd=state.get('cash'),
                buys=counts.get('BUY',0),sells=counts.get('SELL',0),blocks=counts.get('BLOCK',0),
                realized_pnl_usd=realized/100 if not unknown_realized else None,
                known_realized_pnl_usd=realized/100,unknown_realized_sells=unknown_realized,
                halt=bool(state.get('halt')),coverage_start=get_meta(db,'coverage_start'),
                legacy_retained_count=int(get_meta(db,'legacy_retained_count') or 0),
                scope='Durable local paper journal after coverage_start; legacy imports may be incomplete.')

def result(db,state,now,status,extra=None):
    last=db.execute('SELECT slot,started,outcome,missed_slots FROM runtime_slots ORDER BY slot DESC LIMIT 1').fetchone()
    count=db.execute('SELECT count(*) FROM audit_journal').fetchone()[0]
    health=dict(session=state.get('committee',{}).get('session'),status=status,mode=get_meta(db,'mode'),last_slot=last[0] if last else None,
                last_run=utc(last[1]) if last else None,last_outcome=last[2] if last else None,
                missed_slots=last[3] if last else 0,next_slot_utc=utc((int(now//60)+1)*60),
                journal_entries=count,coverage_start=get_meta(db,'coverage_start'),
                valuation_as_of=utc(state['last_cycle']) if state.get('last_cycle') is not None else None)
    if extra:
        health.update(extra)
    return {'paper':state,'scheduler':health,'report':report_from_db(db,state,now),'office':workforce.summary(db),
            'approvals':{**approvals.projection(db,now,get_meta(db,'chairman_review_only')=='1'),
                         'pending_total':operations_report.pending(db,now)},
            'daily_operations':operations_report.project(db,now),
            'inbox':inbox.project(db,now),
            'execution':execution_view.project(db,state)}

def run_tick(path,snap,contracts,config,*,mode='LOCAL_PAPER',now=None,fault_hook=None):
    """One atomic timestamp slot, deterministic idempotency across restarts.

    fault_hook is test-only, executed before commit to prove rollback.
    """
    if mode not in MODES:
        raise ValueError('Invalid mode')
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:
        raise ValueError('Invalid runtime clock')
    slot=int(now//60)
    day=utc(now)[:10]
    db=connect(path)
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            state=initialize(db,mode,now)
            check_state(db,state)
            last_slot=db.execute('SELECT max(slot) FROM runtime_slots').fetchone()[0]
            last_cycle=state.get('last_cycle')
            if last_cycle is not None and now<last_cycle:
                return result(db,state,now,'CLOCK_ROLLBACK')
            if last_slot is not None and slot<last_slot:
                return result(db,state,now,'CLOCK_ROLLBACK')
            # Avoid reprocessing the V7.1 ledger in the same minute during upgrade.
            if (last_slot is not None and slot==last_slot) or (last_cycle is not None and slot<=int(last_cycle//60)):
                return result(db,state,now,'DUPLICATE_SLOT')
            previous_slot=last_slot if last_slot is not None else (int(last_cycle//60) if last_cycle is not None else slot-1)
            missed=max(0,slot-previous_slot-1)
            market,specs,cfg,gate=safe_inputs(snap,contracts,config,mode,now)
            review_only=isinstance(config,dict) and config.get('chairman_review_only') is True
            put_meta(db,'chairman_review_only','1' if review_only else '0')
            # Shadow review can evaluate candidate entries without granting engine authority.
            review_cfg={**cfg,'local_paper_auto':True} if review_only and gate=='READY' and cfg.get('chairman_review_only') is True and cfg.get('pause_new_entries',False) is False else cfg
            meeting,audit=committee.review(state,market,specs,review_cfg,now)
            if review_only:
                if meeting and gate=='READY' and cfg.get('chairman_review_only') is True and cfg.get('pause_new_entries',False) is False:
                    approvals.record(db,slot,mode,state,market,specs,cfg,meeting,now,journal)
                audit['chairman_review_only']=True
                if audit.get('mode')=='PAPER_ONLY':audit['mode']='CHAIRMAN_REVIEW'
                meeting=None  # No simulator entry from an approval draft, even after decision.
            if isinstance(config,dict) and config.get('pause_new_entries',False) is not False:
                meeting=None
            audit['execution_config']={
                'pause_new_entries':isinstance(config,dict) and config.get('pause_new_entries',False) is not False,
                'auto_enabled':isinstance(config,dict) and config.get('local_paper_auto') is True,
                'chairman_only':review_only,
                'authorized_contracts':sum(1 for v in specs.values() if isinstance(v,dict)
                                             and v.get('authorized') is True)}
            audit['runtime_gate']=gate
            audit['session']=sessions.check(config if isinstance(config,dict) else {},now)
            state['committee']=audit
            state.setdefault('committee_history',[]).append(audit)
            state['committee_history']=state['committee_history'][-300:]
            journal(db,day,'COMMITTEE',slot,audit)
            if missed:
                journal(db,day,'RECOVERY',slot,{'missed_slots':missed,'policy':'NO_BACKFILL_TRADES'})
            cycle_events=[]
            def event_sink(event):
                cycle_events.append(event)
                journal(db,day,categorize(event),slot,{'event':event,'origin':'SCHEDULED'})
            paper.cycle(state,market,specs,meeting,now,event_sink=event_sink)
            office=workforce.record(db,slot,now,audit,gate,cycle_events)
            if office:
                journal(db,day,'OFFICE',slot,office)
            summary=dict(gate=gate,cash=state.get('cash'),equity=state.get('equity'),
                         positions=len(state.get('positions',{})),halt=state.get('halt'),
                         missing=state.get('missing',[]))
            db.execute('INSERT INTO runtime_slots VALUES(?,?,?,?,?)',(slot,now,gate,missed,canonical(summary)))
            journal(db,day,'CYCLE',slot,summary)
            serialized=canonical(state)
            db.execute('INSERT OR REPLACE INTO ledger VALUES(1,?)',(serialized,))
            put_meta(db,'state_digest',hashlib.sha256(serialized.encode()).hexdigest())
            if fault_hook:
                fault_hook()
            return result(db,state,now,gate)
    finally:
        db.close()

def open_readonly(path):
    uri=Path(path).resolve().as_uri()+'?mode=ro'
    db=sqlite3.connect(uri,uri=True,timeout=5)
    try:
        db.execute('PRAGMA query_only=ON')
        return db
    except BaseException:
        db.close()
        raise

def inspect(path):
    with closing(open_readonly(path)) as db:
        with db:
            db.execute('BEGIN')
            checked=verify(db)
            checked['mode']=get_meta(db,'mode')
            checked['slots']=db.execute('SELECT count(*) FROM runtime_slots').fetchone()[0]
            return checked

def record_fault(path,error_class,now=None):
    # Best effort only: database outages cannot be logged to that same database.
    now=time.time() if now is None else now
    name=str(error_class)[:80]
    if not name.isidentifier():
        name='RuntimeError'
    try:
        with closing(connect(path)) as db:
            with db:
                schema(db)
                db.execute("""INSERT INTO runtime_failures VALUES(?,?,?,?,1)
                    ON CONFLICT(minute,error_class) DO UPDATE SET
                    last_utc=excluded.last_utc,attempts=attempts+1""",
                    (int(now//60),name,utc(now),utc(now)))
        return True
    except sqlite3.Error:
        return False

def approval_snapshot(path,now=None):
    now=time.time() if now is None else now
    if not Path(path).is_file():
        return {'enabled':False,'drafts':[]}
    with closing(open_readonly(path)) as db:
        with db:
            db.execute('BEGIN')
            out=approvals.projection(db,now,get_meta(db,'chairman_review_only')=='1')
            out['pending_total']=operations_report.pending(db,now)
            return out


def decide_draft(path,ident,draft_digest,decision,snap,contracts,config,*,mode='LOCAL_PAPER',now=None):
    if mode not in MODES:raise ValueError('Invalid runtime mode')
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:
        raise approvals.ApprovalError('INVALID_CLOCK')
    if not Path(path).is_file():raise approvals.ApprovalError('DRAFT_NOT_FOUND')
    with closing(connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if get_meta(db,'mode')!=mode:raise approvals.ApprovalError('MODE_MISMATCH')
            if get_meta(db,'chairman_review_only')!='1':raise approvals.ApprovalError('REVIEW_MODE_DISABLED')
            if decision=='APPROVE' and isinstance(snap,dict):
                health=snap.get('service_health') or {}
                if (snap.get('scheduler') or {}).get('status') in ('AUDIT_HALT','RECOVERING','CLOCK_ROLLBACK') or (health.get('paper') or {}).get('state') in ('STALLED','AUDIT_HALT'):
                    raise approvals.ApprovalError('ENGINE_UNAVAILABLE')
            verify(db)
            state=current_state(db)
            market,specs,cfg,gate=safe_inputs(snap,contracts,config,mode,now)
            # Rejection remains possible with an unavailable feed; approval must be fresh.
            if isinstance(config,dict) and config.get('chairman_review_only') is True:
                cfg['chairman_review_only']=True
            if isinstance(config,dict) and config.get('pause_new_entries',False) is not False:cfg['pause_new_entries']=True
            return approvals.decide(db,ident,draft_digest,decision,mode,state,market,specs,cfg,gate,now,journal)

def inbox_snapshot(path,now=None):
    now=time.time() if now is None else now
    if not Path(path).is_file():return None
    with closing(open_readonly(path)) as db:
        with db:
            db.execute('BEGIN')
            if get_meta(db,'mode')!='LOCAL_PAPER':return None
            check_state(db,current_state(db))
            return inbox.project(db,now)


def read_inbox_item(path,ident,now=None):
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:
        raise inbox.InboxError('INVALID_CLOCK')
    if not Path(path).is_file():raise inbox.InboxError('EVENT_NOT_AVAILABLE')
    with closing(connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if get_meta(db,'mode')!='LOCAL_PAPER':raise inbox.InboxError('LOCAL_MODE_REQUIRED')
            verify(db)
            return inbox.mark_read(db,ident,now,'LOCAL_PAPER')
