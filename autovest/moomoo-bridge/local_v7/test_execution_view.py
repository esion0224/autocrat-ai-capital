import tempfile, unittest
from pathlib import Path
from test_local import T,A,spec,snap
from test_committee import config
import runtime

class ExecutionViewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'test.sqlite'
    def tick(self,t=T,cfg=None,raw=None,mode='SYNTHETIC_DEMO'):
        data=dict(snap(t,b=None) if raw is None else raw)
        data.update(synthetic_demo=mode=='SYNTHETIC_DEMO',source='MOOMOO_READ_ONLY')
        return runtime.run_tick(self.db,data,spec,config(t) if cfg is None else cfg,mode=mode,now=t)
    def test_actual_buy_sell_and_restart(self):
        x=self.tick()['execution']
        self.assertEqual((x['buys'],x['sells']),(1,0))
        self.assertEqual(x['fills'][0]['code'],A)
        self.assertEqual(x['fills'][0]['fee_usd'],.50)
        x=self.tick(T+60,raw=snap(T+60,a=8,b=None))['execution']
        self.assertEqual((x['buys'],x['sells']),(1,1))
        self.assertEqual(x['fills'][0]['realized_usd'],-3.08)
        runtime.startup(self.db,'SYNTHETIC_DEMO',T+61)
        self.assertEqual(self.tick(T+62)['execution']['fills'],x['fills'])
    def test_no_calendar_no_fills(self):
        x=self.tick(cfg={},mode='LOCAL_PAPER')['execution']
        self.assertEqual(x['gate'],'CALENDAR_UNVERIFIED')
        self.assertEqual(len(x['holds']),14)
        self.assertEqual(x['fills'],[])
        self.assertFalse(x['auto_enabled'])
    def test_chairman_draft_not_fill(self):
        cfg={**config(),'chairman_review_only':True}
        x=self.tick(cfg=cfg)['execution']
        self.assertTrue(x['chairman_only'])
        self.assertEqual(x['fills'],[])
    def test_missing_evidence_not_fill(self):
        cfg=config();cfg['evidence']={}
        x=self.tick(cfg=cfg)['execution']
        self.assertEqual(x['gate'],'READY')
        self.assertGreater(len(x['holds']),0)
        self.assertEqual(x['fills'],[])
