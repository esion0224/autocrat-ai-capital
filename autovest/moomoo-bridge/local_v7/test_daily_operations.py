import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
import runtime
from test_local import A,T,snap,spec
from test_committee import config

class DailyOperationsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'test.sqlite'

    def tick(self,t=T,review=False,missing=False):
        cfg={**config(t),'chairman_review_only':review}
        if missing:del cfg['evidence'][A]['news']
        return runtime.run_tick(self.db,dict(snap(t,b=None),synthetic_demo=True),
                                spec,cfg,mode='SYNTHETIC_DEMO',now=t)

    def test_singapore_midnight_and_previous_day(self):
        out=self.tick();d=out['daily_operations']['days']
        self.assertEqual(d[0]['day'],'2026-12-29')
        self.assertEqual(d[0]['starts_utc'],'2026-12-28T16:00:00+00:00')
        self.assertEqual(d[0]['rule_checks'],14)
        self.assertEqual(d[1]['cycles'],0)
        self.assertFalse(d[1]['observed'])
        later=self.tick(T+3600,missing=True)['daily_operations']['days']
        self.assertEqual(later[0]['day'],'2026-12-30')
        self.assertEqual(later[0]['cycles'],1)
        self.assertEqual(later[1]['cycles'],1)
        self.assertEqual(later[1]['rule_checks'],14)
        self.assertGreater(later[0]['holds'],0)
        self.assertEqual(len(later[0]['roster']),14)
        self.assertEqual(sum(x['reviews'] for x in later[0]['roster']),later[0]['rule_checks'])
        self.assertEqual(sum(x['holds'] for x in later[0]['roster']),later[0]['holds'])

    def test_duplicate_slot_does_not_increment(self):
        self.tick()
        d=self.tick(T+1)['daily_operations']['days'][0]
        self.assertEqual(d['cycles'],1)
        self.assertEqual(d['rule_checks'],14)

    def test_approvals_are_counts_not_fills(self):
        first=self.tick(review=True);dr=first['approvals']['drafts'][0]
        self.assertEqual(first['daily_operations']['days'][0]['approvals']['created'],1)
        self.assertEqual(first['approvals']['pending_total'],1)
        runtime.decide_draft(self.db,dr['id'],dr['digest'],'APPROVE',
            dict(snap(T,b=None),synthetic_demo=True),spec,
            {**config(T),'chairman_review_only':True},mode='SYNTHETIC_DEMO',now=T+1)
        self.assertEqual(runtime.approval_snapshot(self.db,T+2)['pending_total'],0)
        result=self.tick(T+2,review=True)
        self.assertEqual(result['daily_operations']['days'][0]['approvals']['approved'],1)
        self.assertEqual(result['report']['buys'],0)
        self.assertEqual(result['paper']['positions'],{})
        self.assertTrue(runtime.inspect(self.db)['verified'])

    def test_pending_expires_without_poll_mutation(self):
        first=self.tick(review=True);d=first['approvals']['drafts'][0]
        self.assertEqual(runtime.approval_snapshot(self.db,d['expires']-1)['pending_total'],1)
        self.assertEqual(runtime.approval_snapshot(self.db,d['expires'])['pending_total'],0)
        next_day=self.tick(T+3600,review=True,missing=True)['daily_operations']['days'][1]
        self.assertEqual(next_day['approvals']['expired'],1)
        self.assertEqual(next_day['approvals']['pending_at_cutoff'],0)

    def test_faults_count_detected_not_uptime(self):
        self.tick()
        self.assertTrue(runtime.record_fault(self.db,'RuntimeError',T+1))
        self.assertTrue(runtime.record_fault(self.db,'RuntimeError',T+2))
        d=self.tick(T+3)['daily_operations']['days'][0]
        self.assertEqual(d['fault_attempts'],2)
        self.assertEqual(d['cycles'],1)

    def test_rollback_does_not_create_report_counts(self):
        self.tick()
        def fail():raise RuntimeError('test')
        with self.assertRaises(RuntimeError):
            runtime.run_tick(self.db,dict(snap(T+60,b=None),synthetic_demo=True),
                spec,config(T+60),mode='SYNTHETIC_DEMO',now=T+60,fault_hook=fail)
        d=self.tick(T+1)['daily_operations']['days'][0]
        self.assertEqual(d['cycles'],1)
        self.assertEqual(d['rule_checks'],14)
        self.assertTrue(runtime.inspect(self.db)['verified'])
