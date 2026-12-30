import paper
import approvals
import inbox
import status_export
import sqlite3
import runtime
import model_router
import os
from health_monitor import HealthMonitor
import argparse
import json, math, time, threading, secrets, webbrowser
from datetime import datetime, timezone
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
HOST='127.0.0.1'; PORT=8768; INTERVAL=60
SYMBOLS=['US.INTC','US.NVDA','US.AMD','US.TSLA','US.PLTR']
TOKEN=secrets.token_urlsafe(32)
STATE={'source':'OFFLINE','status':'offline','updated':None,'quotes':[],'accounts':{},'paper':None,'analysis':{},'options':{},'error':None}
LOCK=threading.Lock()
HEALTH=HealthMonitor()
QUOTE_MAX_AGE=90
ACCOUNT_MAX_AGE=90
WATCHDOG_EXIT=75
def clean(v):
    if hasattr(v,'item'): v=v.item()
    if isinstance(v,float) and not math.isfinite(v): return None
    if v in ('N/A','NA',''): return None
    return v if isinstance(v,(str,int,float,bool,type(None))) else str(v)
def rows(result,fields):
    r,d=result
    if r!=0: raise RuntimeError('query failed')
    return [{k:clean(row[k]) for k in fields if k in row} for row in d.to_dict('records')]
def publish(**data):
    with LOCK: STATE.update(data)
def valid_age(timestamp, now, limit):
    return (type(timestamp) in (int,float) and math.isfinite(timestamp)
            and 0 <= now-timestamp <= limit)

def snapshot():
    with LOCK: s=dict(STATE)
    now=time.time()
    service=HEALTH.status()
    s['service_health']=service
    quote_stalled=service.get('quotes',{}).get('state')=='STALLED'
    quote_fresh=s.get('status')=='connected' and valid_age(s.get('updated'),now,QUOTE_MAX_AGE)
    if quote_stalled or not quote_fresh:
        if quote_stalled: s['status']='worker_stalled'
        elif s.get('status')=='connected': s['status']='stale'
        s['quotes']=[]
        s['accounts']={}
        s['accounts_updated']=None
    elif not valid_age(s.get('accounts_updated'),now,ACCOUNT_MAX_AGE):
        s['accounts']={}
        s['accounts_updated']=None
    return s
LOCAL=Path.home()/'.autovest-v7'
FIELDS=['code','update_time','last_price','volume','bid_price','ask_price','bid_vol','ask_vol',
        'suspension','stock_owner','option_valid','option_contract_size','option_contract_multiplier','strike_time']

def read_local(name):
    path=LOCAL/name
    if not path.exists(): return {}
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict): raise ValueError('Invalid local file')
    return data

def poll(q,t,envs):
    HEALTH.mark('quotes','READING_QUOTES')
    specs=read_local('contracts.json')
    quotes=rows(q.get_market_snapshot(SYMBOLS),FIELDS)
    extra=[k for k,v in specs.items() if k.startswith('US.') and k not in SYMBOLS and v.get('authorized') is True]
    if len(extra)>10: raise ValueError('Too many extra symbols')
    if extra:
        try: quotes+=rows(q.get_market_snapshot(extra),FIELDS)
        except Exception: pass
    publish(source='MOOMOO_READ_ONLY',status='connected',updated=time.time(),quotes=quotes,accounts={},accounts_updated=None,error=None)
    if t is None: return
    HEALTH.mark('quotes','READING_ACCOUNTS')
    try:
        accounts=balances(t,envs)
        publish(accounts=accounts,accounts_updated=time.time())
    except Exception:
        publish(accounts={},accounts_updated=None,error='Account query failed')

def balances(t,envs):
    accounts=rows(t.get_acc_list(),['trd_env','acc_status','acc_id'])
    out={}
    for label,env in envs:
        matches=[a for a in accounts if a['trd_env']==env and a.get('acc_status')=='ACTIVE']
        if len(matches)!=1: out[label]={'error':'No unique active account'}; continue
        aid=int(matches[0]['acc_id'])
        funds=rows(t.accinfo_query(trd_env=env,acc_id=aid),['currency','total_assets','cash','power','market_val','sgd_cash','usd_cash','us_cash','sg_cash','hk_cash','hkd_cash'])
        pos=rows(t.position_list_query(trd_env=env,acc_id=aid),['code','qty','currency','cost_price','nominal_price','market_val','pl_val','pl_ratio'])
        out[label]={'funds':funds,'positions':pos}
    return out
def worker(read_accounts=False):
    try:
        from moomoo import OpenQuoteContext
        if read_accounts:
            from moomoo import OpenSecTradeContext,TrdMarket,SecurityFirm,TrdEnv
    except Exception as exc:
        publish(status='disconnected',quotes=[],accounts={},accounts_updated=None,updated=None,error=type(exc).__name__)
        HEALTH.mark('quotes','IMPORT_FAILED')
        return
    while True:
        q=t=None
        try:
            HEALTH.mark('quotes','CONNECTING')
            q=OpenQuoteContext(host=HOST,port=11111)
            envs=[]
            if read_accounts:
                t=OpenSecTradeContext(filter_trdmarket=TrdMarket.US,host=HOST,port=11111,security_firm=SecurityFirm.FUTUSG)
                envs=[('REAL',TrdEnv.REAL),('SIMULATE',TrdEnv.SIMULATE)]
            while True:
                poll(q,t,envs)
                HEALTH.mark('quotes','WAITING')
                time.sleep(INTERVAL)
        except Exception as exc:
            publish(status='disconnected',updated=None,quotes=[],accounts={},accounts_updated=None,error=type(exc).__name__)
            HEALTH.mark('quotes','RECONNECTING')
            print('Read failure:',type(exc).__name__,flush=True)
        finally:
            for c in (q,t):
                if c is not None:
                    try: c.close()
                    except Exception: pass
        time.sleep(INTERVAL)
def dashboard_snapshot():
    # Refresh only the advisory projection. No tick or model call on a web request.
    state=snapshot()
    meeting=(state.get('office') or {}).get('latest')
    if (state.get('scheduler') or {}).get('status') in ('AUDIT_HALT','RECOVERING','CLOCK_ROLLBACK') or state.get('service_health',{}).get('paper',{}).get('state') in ('STALLED','AUDIT_HALT','RECOVERING'):
        state['daily_operations']=None
        state['inbox']=None
        state['advisory']={'status':'ADVISORY_UNAVAILABLE','notes':[],'reserved_today':0}
    elif meeting:
        try: raw=read_local('local_ai.json')
        except (OSError,ValueError,TypeError): raw={'enabled':True}
        state['advisory']=model_router.queue_view(LOCAL/'advisory.sqlite',meeting,LOCAL/'paper.sqlite',raw)
    try:
        state['approvals']=runtime.approval_snapshot(LOCAL/'paper.sqlite')
    except (OSError,sqlite3.Error,ValueError,KeyError):
        state['approvals']={'enabled':False,'drafts':[],'error':'APPROVAL_UNAVAILABLE'}
    if (state.get('scheduler') or {}).get('status') not in ('AUDIT_HALT','RECOVERING','CLOCK_ROLLBACK') and state.get('service_health',{}).get('paper',{}).get('state') not in ('STALLED','AUDIT_HALT','RECOVERING'):
        try:state['inbox']=runtime.inbox_snapshot(LOCAL/'paper.sqlite')
        except (runtime.AuditError,OSError,sqlite3.Error,ValueError,KeyError):state['inbox']=None
    return state

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.headers.get('Host')!=f'{HOST}:{PORT}' or self.headers.get('Sec-Fetch-Site') not in (None,'none','same-origin'):
            self.send_error(403); return
        if self.path==f'/{TOKEN}':
            body=Path(__file__).with_name('dashboard_v7.html').read_bytes(); mime='text/html; charset=utf-8'
        elif self.path==f'/{TOKEN}/data':
            body=json.dumps(dashboard_snapshot(),allow_nan=False).encode(); mime='application/json'
        elif self.path==f'/{TOKEN}/status-export':
            try:body=json.dumps(status_export.project(dashboard_snapshot(),time.time()),allow_nan=False).encode('utf-8')
            except (ValueError,TypeError,KeyError,RuntimeError):self.send_json(503,{'error':'STATUS_UNAVAILABLE'});return
            mime='application/json; charset=utf-8'
        else: self.send_error(404); return
        self.send_response(200)
        if self.path==f'/{TOKEN}/status-export':
            self.send_header('Content-Disposition','attachment; filename="autovest-operations-status.json"')
        self.send_header('Content-Type',mime); self.send_header('Cache-Control','no-store'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"); self.end_headers(); self.wfile.write(body)
    def send_json(self,status,data):
        body=json.dumps(data,allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        if (self.headers.get('Host')!=f'{HOST}:{PORT}' or
                self.headers.get('Origin')!=f'http://{HOST}:{PORT}' or
                self.headers.get('Sec-Fetch-Site') not in (None,'same-origin')):
            self.send_json(403,{'error':'LOCAL_ORIGIN_REQUIRED'});return
        if self.path not in (f'/{TOKEN}/decision',f'/{TOKEN}/inbox-read'):
            self.send_json(404,{'error':'NOT_FOUND'});return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=2048 or self.headers.get('Content-Type','').split(';')[0]!='application/json':
                raise ValueError()
            self.connection.settimeout(5)
            data=json.loads(self.rfile.read(n))
            if self.path==f'/{TOKEN}/inbox-read':
                if not isinstance(data,dict) or set(data)!={'id'} or not isinstance(data['id'],str) or not inbox.ID_RE.fullmatch(data['id']):
                    raise ValueError()
                try:out=runtime.read_inbox_item(LOCAL/'paper.sqlite',data['id'])
                except inbox.InboxError as exc:self.send_json(409,{'error':str(exc)});return
                except (runtime.AuditError,sqlite3.Error,OSError,ValueError,KeyError,TypeError):self.send_json(503,{'error':'INBOX_UNAVAILABLE'});return
                self.send_json(200,out);return
            if not isinstance(data,dict) or set(data)!= {'id','digest','decision'}:
                raise ValueError()
            if (not isinstance(data['id'],str) or len(data['id'])!=46 or not data['id'].startswith('draft_')
                or not isinstance(data['digest'],str) or len(data['digest'])!=64 or
                data['decision'] not in ('APPROVE','REJECT')):
                raise ValueError()
        except (ValueError,TypeError,UnicodeError,TimeoutError):
            self.send_json(400,{'error':'INVALID_DECISION'});return
        try:
            config=read_local('committee.json')
            specs=read_local('contracts.json')
            out=runtime.decide_draft(LOCAL/'paper.sqlite',data['id'],data['digest'],data['decision'],
                                     snapshot(),specs,config)
        except approvals.ApprovalError as exc:
            self.send_json(409,{'error':str(exc)});return
        except (runtime.AuditError,sqlite3.Error,OSError,ValueError,KeyError,TypeError):
            self.send_json(503,{'error':'APPROVAL_UNAVAILABLE'});return
        self.send_json(200,out)
def supervisor_step(path,started):
    errors=[]
    try: config=read_local('committee.json')
    except (OSError,ValueError,TypeError):
        config={}; errors.append('COMMITTEE_CONFIG_INVALID')
    try: specs=read_local('contracts.json')
    except (OSError,ValueError,TypeError):
        specs={}; errors.append('CONTRACT_CONFIG_INVALID')
    config.pop('synthetic_demo',None)
    if errors:
        config['local_paper_auto']=False
    out=runtime.run_tick(path,snapshot(),specs,config)
    state=out['paper']

    analysis=dict(provider='LOCAL RULES / NO CLOUD',eligible=state.get('eligible',[]),
                  utc=datetime.now(timezone.utc).isoformat(),cloud_calls=0,
                  risk='HALT' if state['halt'] else ('BLOCK' if not state.get('eligible') or state.get('missing') else 'REVIEW'),
                  options='Manual contract verification required',news='Offline',financials='Offline')
    out['scheduler']['startup_audit_verified']=started['verified']
    out['scheduler']['config_errors']=errors
    publish(**out,analysis=analysis)

def paper_worker():
    path=LOCAL/'paper.sqlite'
    checked=None
    delay=5
    while True:
        try:
            HEALTH.mark('paper','CHECKING')
            if checked is None:
                checked=runtime.startup(path,'LOCAL_PAPER')
            supervisor_step(path,checked)
            HEALTH.mark('paper','WAITING')
            delay=5
            time.sleep(15)
        except runtime.AuditError:
            HEALTH.mark('paper','AUDIT_HALT')
            publish(paper={'error':'Audit integrity failed; simulation halted'},
                    scheduler={'status':'AUDIT_HALT','mode':'LOCAL_PAPER','retry':False})
            return
        except Exception as exc:
            HEALTH.mark('paper','RECOVERING')
            logged=runtime.record_fault(path,type(exc).__name__)
            publish(paper={'error':'Simulation paused; recovering'},
                    scheduler={'status':'RECOVERING','mode':'LOCAL_PAPER',
                               'error_class':type(exc).__name__,'fault_logged':logged,'retry_seconds':delay})
            time.sleep(delay)
            delay=min(delay*2,60)

def watchdog_check(terminate=os._exit):
    # Deliberate audit halt is never cleared by an automatic restart.
    if HEALTH.status().get('paper',{}).get('state')=='AUDIT_HALT':
        return False
    stalled=HEALTH.stalled()
    if not stalled:
        return False
    # Never reuse stale snapshots after loss of a worker. SQLite transactions
    # roll back on process exit; supervisor restarts only a bounded number of times.
    publish(status='worker_stalled',updated=None,quotes=[],accounts={},accounts_updated=None,
            scheduler={'status':'RECOVERING','mode':'LOCAL_PAPER','retry':True})
    print('Watchdog: worker stalled:',','.join(stalled),flush=True)
    terminate(WATCHDOG_EXIT)
    return True

def watchdog_loop():
    while not watchdog_check():
        time.sleep(5)

def main():
    parser=argparse.ArgumentParser(description='AUTOVEST V7.15 paper-only local service')
    parser.add_argument('--connect-opend',action='store_true',help='Explicitly connect to local OpenD, read-only quotes')
    parser.add_argument('--read-accounts',action='store_true',help='Optional local read-only account display; requires --connect-opend')
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    if args.read_accounts and not args.connect_opend:
        parser.error('--read-accounts requires --connect-opend')
    if args.connect_opend and version('moomoo-api')!='10.13.7308':
        raise RuntimeError('SDK version must be 10.13.7308')
    LOCAL.mkdir(mode=0o700,exist_ok=True)
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    if args.connect_opend:
        HEALTH.enable('quotes',180)
        publish(status='connecting',source='MOOMOO_READ_ONLY')
        threading.Thread(target=worker,args=(args.read_accounts,),daemon=True).start()
    HEALTH.enable('paper',300)
    threading.Thread(target=paper_worker,daemon=True).start()
    threading.Thread(target=watchdog_loop,daemon=True).start()
    print('AUTOVEST V7.15 paper only; Ctrl+C to stop',flush=True)
    print(f'http://{HOST}:{PORT}/{TOKEN}',flush=True)
    if not args.no_browser:
        webbrowser.open(f'http://{HOST}:{PORT}/{TOKEN}')
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=='__main__': main()
