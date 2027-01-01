from contextlib import closing
import json, tempfile, threading, unittest, sqlite3, time
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import Mock,patch
import bridge_v7 as bridge, model_router as ai, runtime
from test_local import T,spec,snap
from test_committee import config

class Activity(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=self.root/'paper.sqlite'
        self.notes=self.root/'advisory.sqlite'
        self.data=self.tick(T)
        self.meeting=self.data['office']['latest']
        self.cfg=dict(enabled=True,provider='ollama-local',offline_server_confirmed=True,
                      role_models={'news':'test:latest'})
    def tick(self,t):
        return runtime.run_tick(self.db,dict(snap(t),synthetic_demo=True),spec,config(t),
                                mode='SYNTHETIC_DEMO',now=t)
    def state(self,t):
        return ai.view(self.notes,self.meeting,self.db,now=t)
    def reserve(self):
        ident,m=ai.source(self.db)
        return ai.reserve(self.notes,ident,m,'news','test:latest',1,T)
    def test_interrupt(self):
        self.reserve()
        for dt in [-1,9,100]:
            self.assertEqual(self.state(T+dt)['notes'][0]['activity'],'INTERRUPTED')
        ai.pulse(self.notes,self.meeting['slot'],'news',T+10)
        self.assertEqual(self.state(T+11)['notes'][0]['activity'],'RUNNING')
        self.assertEqual(ai.run_once(self.db,self.notes,self.cfg,Mock(),T+11)['calls'],0)
    def test_legacy(self):
        self.reserve()
        with closing(sqlite3.connect(self.notes)) as db, db:db.execute('DROP TABLE activity')
        self.assertEqual(self.state(T)['notes'][0]['activity'],'INTERRUPTED')
    def test_fail(self):
        p=Mock();p.generate.side_effect=TimeoutError
        ai.run_once(self.db,self.notes,self.cfg,p,T)
        row=self.state(T)['notes'][0]
        self.assertEqual(row['activity'],'FAILED')
        self.assertEqual(row['finished'],T)
        self.assertEqual(row['error'],'TimeoutError')
    def test_audit_block(self):
        self.reserve()
        with patch.object(bridge,'snapshot',return_value=dict(self.data,scheduler={'status':'AUDIT_HALT'})),patch.object(bridge,'LOCAL',self.root):
            self.assertFalse(bridge.dashboard_snapshot()['advisory']['notes'])
    def test_switch(self):
        p=Mock()
        def generate(*args):
            self.tick(T+900)
            return dict(note='old')
        p.generate.side_effect=generate
        self.cfg['role_models']['ceo']='test:latest'
        result=ai.run_once(self.db,self.notes,self.cfg,p,T)
        self.assertEqual(result['status'],'SUPERSEDED')
        self.assertEqual(result['calls'],1)
        self.assertEqual(self.state(T)['status'],'SUPERSEDED')
        self.assertFalse(ai.view(self.notes,ai.source(self.db)[1],self.db)['notes'])
    def test_real_loopback_mock_server(self):
        entered=threading.Event();release=threading.Event()
        class Stub(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send(self,obj):
                self.send_response(200);self.end_headers()
                self.wfile.write(json.dumps(obj).encode())
            def do_GET(self):
                if self.path=='/api/tags':
                    self.send(dict(models=[dict(name='test:latest',size=123,digest='a')]))
            def do_POST(self):
                if self.path=='/api/chat':
                    entered.set();release.wait(5)
                    self.send(dict(done=True,message=dict(content='Fixture only'),eval_count=2))
        before=self.db.read_bytes()
        with ThreadingHTTPServer(('127.0.0.1',0),Stub) as server,ThreadPoolExecutor(2) as pool,patch.object(bridge,'LOCAL',self.root),patch.object(bridge,'snapshot',return_value=self.data.copy()):
            self.cfg['port']=server.server_port
            pool.submit(server.serve_forever)
            try:
                future=pool.submit(ai.run_once,self.db,self.notes,self.cfg)
                self.assertTrue(entered.wait(3))
                def status():
                    return bridge.dashboard_snapshot()['advisory']['notes'][0]['activity']
                self.assertEqual(status(),'RUNNING')
                until=time.monotonic()+3
                while time.monotonic()<until:
                    with closing(sqlite3.connect(self.notes)) as db, db:
                        beat,started=db.execute('SELECT beat,started FROM activity JOIN notes USING(slot,role)').fetchone()
                    if beat>started:break
                    time.sleep(.1)
                self.assertGreater(beat,started)
                release.set()
                self.assertEqual(future.result(timeout=4)['completed'],1)
                self.assertEqual(status(),'COMPLETED')
                self.assertEqual(self.db.read_bytes(),before)
            finally:
                release.set();server.shutdown()

@patch("builtins.print",new=lambda *args,**kwargs:None)
class Supervisor(unittest.TestCase):
    def test_clean_stop(self):
        import start_local
        call=Mock(return_value=0)
        self.assertEqual(start_local.supervise(call,lambda:True,Mock()),0)
        self.assertEqual(call.call_count,1)
        self.assertNotIn('--connect-opend',call.call_args.args[0])
    def test_retry_bounds(self):
        import start_local
        call=Mock(return_value=1)
        wait=Mock()
        self.assertEqual(start_local.supervise(call,lambda:True,wait),1)
        self.assertEqual(call.call_count,4)
        self.assertEqual([c.args[0] for c in wait.call_args_list],[5,15,45])
    def test_duplicate(self):
        import start_local
        call=Mock()
        self.assertEqual(start_local.supervise(call,lambda:False,Mock()),2)
        call.assert_not_called()
    def test_success_after_crash(self):
        import start_local
        call=Mock(side_effect=[1,0])
        self.assertEqual(start_local.supervise(call,lambda:True,Mock()),0)
        self.assertEqual(call.call_count,2)
