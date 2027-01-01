import copy,json,tempfile,threading,unittest
from pathlib import Path
from http.client import HTTPConnection
from unittest.mock import patch
import runtime,status_export,workforce
import bridge_v7 as bridge
from test_local import T,snap,spec
from test_committee import config

class StatusExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.db=self.root/'paper.sqlite'
        cfg=config(T);cfg.pop('synthetic_demo',None);cfg['chairman_review_only']=True
        data=dict(snap(T,b=None),source='MOOMOO_READ_ONLY')
        self.state=runtime.run_tick(self.db,data,spec,cfg,now=T)
        self.state.update(source='MOOMOO_READ_ONLY',service_health={'paper':{'state':'WAITING','age_seconds':1}},
            advisory={'status':'LOCAL_ADVISORY_ONLY','notes':[{'role':'news','activity':'RUNNING','note':'PRIVATE TEST NOTE','model':'PRIVATE MODEL'}]})
        self.state['accounts']={'REAL':{'SECRET':'PRIVATE ACCOUNT DATA'}}
        self.state['quotes']=[{'code':'PRIVATE MARKET DATA'}]

    def test_allowlist_does_not_leak(self):
        out=status_export.project(self.state,T+1)
        self.assertEqual(set(out),{'schema','created_ms','engine','meeting_ms','pending_reviews','roles'})
        self.assertEqual(out['pending_reviews'],1)
        self.assertEqual(out['engine'],'OBSERVED')
        self.assertEqual(len(out['roles']),14)
        self.assertEqual({x['id'] for x in out['roles']},set(workforce.DEPS))
        self.assertTrue(all(set(x)=={'id','rule','activity'} for x in out['roles']))
        self.assertEqual(next(x for x in out['roles'] if x['id']=='news')['activity'],'RUNNING')
        self.assertNotIn('PRIVATE',json.dumps(out))

    def test_stale_offline_and_clock(self):
        for s,t in [(self.state,T+100),(self.state,T-1),({**self.state,'service_health':{'paper':{'state':'STALLED','age_seconds':301}}},T+1)]:
            out=status_export.project(s,t)
            self.assertEqual(out['engine'],'UNAVAILABLE')
            self.assertIsNone(out['meeting_ms']);self.assertIsNone(out['pending_reviews'])
            self.assertTrue(all(x['activity']=='UNAVAILABLE' and x['rule']=='NO_RECORD' for x in out['roles']))

    def test_source_and_model_identity(self):
        with self.assertRaisesRegex(ValueError,'LOCAL_MODE_REQUIRED'):
            status_export.project({**self.state,'source':'SYNTHETIC_DEMO'},T)
        s={**self.state,'advisory':{'status':'SOURCE_MISMATCH','notes':self.state['advisory']['notes']}}
        self.assertTrue(all(r['activity']=='UNAVAILABLE' for r in status_export.project(s,T)['roles']))

    def test_missing_tasks_fail_closed(self):
        s=copy.deepcopy(self.state);s['office']['latest']['tasks'].pop()
        out=status_export.project(s,T+1)
        self.assertIsNone(out['meeting_ms'])
        self.assertTrue(all(r['rule']=='NO_RECORD' and r['activity']=='UNAVAILABLE' for r in out['roles']))

    def test_http_download_guard(self):
        with bridge.ThreadingHTTPServer((bridge.HOST,0),bridge.Handler) as server,patch.object(bridge,'PORT',server.server_port),patch.object(bridge,'dashboard_snapshot',return_value=self.state),patch.object(bridge.time,'time',return_value=T+1):
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def get(path,site='same-origin',host=None):
                c=HTTPConnection(bridge.HOST,bridge.PORT,timeout=3)
                try:
                    headers={'Sec-Fetch-Site':site}
                    if host:headers['Host']=host
                    c.request('GET',path,headers=headers)
                    r=c.getresponse();return r.status,r.getheader('Content-Disposition'),r.read()
                finally:c.close()
            try:
                p=f'/{bridge.TOKEN}/status-export'
                self.assertEqual(get('/wrong/status-export')[0],404)
                self.assertEqual(get(p,'cross-site')[0],403)
                self.assertEqual(get(p,host='example.com')[0],403)
                status,header,body=get(p)
                self.assertEqual(status,200)
                self.assertIn('attachment',header)
                self.assertNotIn(b'PRIVATE',body)
                self.assertEqual(json.loads(body)['schema'],status_export.SCHEMA)
                self.assertTrue(runtime.inspect(self.db)['verified'])
            finally:server.shutdown();thread.join(timeout=2)
