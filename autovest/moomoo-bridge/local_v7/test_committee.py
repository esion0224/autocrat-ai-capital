import unittest, tempfile
from pathlib import Path
from test_local import A,B,T,spec,snap,vote
import paper,committee

def config(t=T):
    day=paper.datetime.fromtimestamp(t,paper.NY).date().isoformat()
    return dict(local_paper_auto=True,synthetic_demo=True,verified_sessions={day:960},
                evidence={k:{r:dict(source='Synthetic test fixture',as_of=t,reviewed=True)
                             for r in ('news','earnings','technical','macro','intelligence','quant')} for k in spec})
class CommitteeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'isolated.db'
    def run_at(self,t=T,cfg=None,raw=None,manual=None):
        data=raw if raw is not None else dict(snap(t),synthetic_demo=True)
        return paper.run(self.db,data,spec,manual,t,config(t) if cfg is None else cfg)
    def test_all_fourteen(self):
        s=self.run_at()
        self.assertEqual(len(s['committee']['roles']),14)
        self.assertEqual(set(r['role'] for r in s['committee']['roles']),set(paper.ROLES))
        self.assertIn(A,s['positions'])
        self.assertEqual(s['committee']['mode'],'PAPER_ONLY')
    def test_no_external_approval(self):
        s=self.run_at(cfg={},manual=vote(A,T))
        self.assertFalse(s['positions'])
        self.assertEqual(s['committee']['mode'],'REVIEW_ONLY')
    def test_no_calendar(self):
        c=config(); c['verified_sessions']={}
        self.assertFalse(self.run_at(cfg=c)['positions'])
    def test_early_close(self):
        c=config(); c['verified_sessions']={next(iter(c['verified_sessions'])):600}
        self.assertFalse(self.run_at(cfg=c)['positions'])
    def test_missing_evidence(self):
        c=config(); del c['evidence'][A]['news']
        self.assertFalse(self.run_at(cfg=c)['positions'])
    def test_stale(self):
        self.assertFalse(self.run_at(raw=dict(snap(T-91),synthetic_demo=True))['positions'])
    def test_duplicate(self):
        d=dict(snap(T,b=None),synthetic_demo=True); d['quotes']*=2
        self.assertFalse(self.run_at(raw=d)['positions'])
    def test_no_same_underlying(self):
        self.run_at()
        s=self.run_at(T+900)
        self.assertEqual(set(s['positions']),{A})
    def test_exit_independent(self):
        self.run_at()
        s=self.run_at(T+60,cfg={},raw=dict(snap(T+60,a=8),synthetic_demo=True))
        self.assertFalse(s['positions'])
        self.assertTrue(any('STOP' in e['message'] for e in s['events']))
    def test_audit_persisted(self):
        first=self.run_at()['committee']['meeting_id']
        s=self.run_at(T+60,cfg={})
        self.assertEqual(s['committee_history'][0]['meeting_id'],first)
        self.assertEqual(len(s['committee_history']),2)
    def test_synthetic_data_requires_demo(self):
        c=config();c['synthetic_demo']=False
        self.assertFalse(self.run_at(cfg=c)['positions'])
