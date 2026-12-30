"""Real local bridge + managed child + a mock loopback model server.
Uses a temporary home, no live SDK, no cloud requests or brokerage account.
"""
from contextlib import closing
import json,os,queue,sqlite3,subprocess,sys,tempfile,threading,time,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def until(fn,seconds=15):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            out=fn()
            if out:return out
        except (OSError,ValueError,sqlite3.Error):pass
        time.sleep(.15)
    raise AssertionError('Timed out waiting for isolated managed service')

def main():
    requests=[];entered=threading.Event();release=threading.Event()
    class Stub(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,obj):
            try:
                self.send_response(200);self.end_headers();self.wfile.write(json.dumps(obj).encode())
            except OSError:pass
        def do_GET(self):
            assert self.path=='/api/tags'
            self.send({'models':[{'name':'fixture:local','size':123,'digest':'fixture'}]})
        def do_POST(self):
            assert self.path=='/api/chat'
            payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            context=json.loads(payload['messages'][1]['content'])
            requests.append(context)
            assert set(context)=={'role','department','rule_vote','rule_reason','task_status','upstream_holds','scope'}
            if context['role']=='ceo':entered.set();release.wait(15)
            self.send({'done':True,'message':{'content':'Synthetic isolated model result'},'eval_count':3})
    with tempfile.TemporaryDirectory() as tmp,ThreadingHTTPServer(('127.0.0.1',0),Stub) as server:
        home=Path(tmp)/'.autovest-v7';home.mkdir()
        (home/'local_ai.json').write_text(json.dumps({'enabled':True,'provider':'ollama-local',
            'offline_server_confirmed':True,'port':server.server_port,'role_models':{'news':'fixture:local','ceo':'fixture:local'},
            'timeout_seconds':10,'max_calls_per_utc_day':2}))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        env=dict(os.environ,HOME=tmp,USERPROFILE=tmp)
        child=subprocess.Popen([sys.executable,str(ROOT/'bridge_v7.py'),'--local-advisory','--no-browser'],
                              cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=env)
        lines=queue.Queue()
        def collect():
            for line in child.stdout:lines.put(line)
        threading.Thread(target=collect,daemon=True).start()
        try:
            def url_line():
                while not lines.empty():
                    line=lines.get_nowait().strip()
                    if line.startswith('http://127.0.0.1:8768/'):return line
            url=until(url_line)
            def data():
                with urllib.request.urlopen(url+'/data',timeout=3) as response:return json.load(response)
            def first_done():
                x=data()
                return x if any(n['role']=='news' and n['activity']=='COMPLETED' for n in x.get('advisory',{}).get('notes',[])) else None
            x=until(first_done)
            assert x['launch']=={'opend_requested':False,'accounts_requested':False,'advisory_requested':True}
            assert x['source']=='OFFLINE' and not x['accounts'] and not x['quotes']
            assert entered.wait(12),'Second managed child was never started'
            def second_running():
                x=data()
                return x if any(n['role']=='ceo' and n['activity']=='RUNNING' for n in x.get('advisory',{}).get('notes',[])) else None
            x=until(second_running)
            assert len(requests)==2
            assert x['service_health']['advisory']['state']=='ADVISORY_CHILD_RUNNING'
            # Simulate abrupt parent death, then let the model response finish.
            child.terminate();child.wait(timeout=5)
            time.sleep(.5)
            release.set();time.sleep(3)
            with closing(sqlite3.connect(home/'advisory.sqlite')) as db, db:
                statuses=dict(db.execute('SELECT role,status FROM notes'))
                assert statuses=={'news':'COMPLETED','ceo':'RESERVED'},statuses
                beat=db.execute("SELECT beat FROM activity WHERE role='ceo'").fetchone()[0]
            time.sleep(2.2)
            with closing(sqlite3.connect(home/'advisory.sqlite')) as db, db:
                assert db.execute("SELECT beat FROM activity WHERE role='ceo'").fetchone()[0]==beat
            print('PASS: actual bridge launches two local children, one request each, restricted data, observable status, parent death cancels child')
        finally:
            release.set()
            if child.poll() is None:child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait()
            child.stdout.close();server.shutdown()
if __name__=='__main__':main()
