import paper
import json, math, time, threading, secrets, webbrowser
from datetime import datetime, timezone
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
HOST='127.0.0.1'; PORT=8768; INTERVAL=60
SYMBOLS=['US.INTC','US.NVDA','US.AMD','US.TSLA','US.PLTR']
TOKEN=secrets.token_urlsafe(32)
STATE={'status':'connecting','updated':None,'quotes':[],'accounts':{},'paper':None,'analysis':{},'options':{},'error':None}
LOCK=threading.Lock()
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
def snapshot():
    with LOCK: s=dict(STATE)
    if s['updated'] is None or time.time()-s['updated']>150: s['status']='stale' if s['updated'] else s['status']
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
    specs=read_local('contracts.json')
    quotes=rows(q.get_market_snapshot(SYMBOLS),FIELDS)
    extra=[k for k,v in specs.items() if k.startswith('US.') and k not in SYMBOLS and v.get('authorized') is True]
    if len(extra)>10: raise ValueError('Too many extra symbols')
    if extra:
        try: quotes+=rows(q.get_market_snapshot(extra),FIELDS)
        except Exception: pass
    publish(status='connected',updated=time.time(),quotes=quotes,accounts={},error=None)
    try:
        accounts=balances(t,envs)
        publish(accounts=accounts)
    except Exception:
        publish(error='Account query failed')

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
def worker():
    from moomoo import OpenQuoteContext,OpenSecTradeContext,TrdMarket,SecurityFirm,TrdEnv
    while True:
        q=t=None
        try:
            q=OpenQuoteContext(host=HOST,port=11111)
            t=OpenSecTradeContext(filter_trdmarket=TrdMarket.US,host=HOST,port=11111,security_firm=SecurityFirm.FUTUSG)
            while True:
                poll(q,t,[('REAL',TrdEnv.REAL),('SIMULATE',TrdEnv.SIMULATE)])
                time.sleep(INTERVAL)
        except Exception as exc:
            publish(status='disconnected',error=type(exc).__name__)
            print('Read failure:',type(exc).__name__,flush=True)
        finally:
            for c in (q,t):
                if c is not None:
                    try: c.close()
                    except Exception: pass
        time.sleep(INTERVAL)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.headers.get('Host')!=f'{HOST}:{PORT}' or self.headers.get('Sec-Fetch-Site') not in (None,'none','same-origin'):
            self.send_error(403); return
        if self.path==f'/{TOKEN}':
            body=Path(__file__).with_name('dashboard_v7.html').read_bytes(); mime='text/html; charset=utf-8'
        elif self.path==f'/{TOKEN}/data':
            body=json.dumps(snapshot(),allow_nan=False).encode(); mime='application/json'
        else: self.send_error(404); return
        self.send_response(200); self.send_header('Content-Type',mime); self.send_header('Cache-Control','no-store'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"); self.end_headers(); self.wfile.write(body)
def paper_worker():
    while True:
        try:
            snap=snapshot()
            try: meeting=read_local('meeting.json')
            except Exception: meeting={}
            result=paper.run(LOCAL/'paper.sqlite',snap,read_local('contracts.json'),meeting)
            from reports import report
            analysis=dict(provider='LOCAL PAPER / NO CLOUD',eligible=result['eligible'],
                          utc=datetime.now(timezone.utc).isoformat(),cloud_calls=0,
                          risk='HALT' if result['halt'] else ('BLOCK' if result['missing'] or not result['eligible'] else 'REVIEW'),
                          options='Manual contract verification required',news='Offline',financials='Offline')
            publish(paper=result,analysis=analysis,report=report(result,time.time()))
        except Exception:
            publish(paper={'error':'Ledger unavailable; simulation stopped'})
            return
        time.sleep(60)
def main():
    if version('moomoo-api')!='10.13.7308': raise RuntimeError('SDK version must be 10.13.7308')
    LOCAL.mkdir(mode=0o700,exist_ok=True)
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    threading.Thread(target=worker,daemon=True).start()
    threading.Thread(target=paper_worker,daemon=True).start()
    print('AUTOVEST V7 local only; Ctrl+C to stop')
    webbrowser.open(f'http://{HOST}:{PORT}/{TOKEN}')
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=='__main__': main()
