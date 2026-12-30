from contextlib import closing
import json, tempfile, unittest
from pathlib import Path
from test_local import A,T,spec,snap
from test_committee import config
import approvals, runtime
from pause_entries import pause

class RehearsalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.db=self.root/'test.sqlite'
        self.cfg={**config(T),'chairman_review_only':True,'local_paper_auto':False}
        self.market=dict(snap(T,b=None),synthetic_demo=True)
    def tick(self,t=T,cfg=None,market=None):
        return runtime.run_tick(self.db,self.market if market is None else market,spec,
                               self.cfg if cfg is None else cfg,mode='SYNTHETIC_DEMO',now=t)
    def decide(self,d,decision='APPROVE',cfg=None):
        return runtime.decide_draft(self.db,d['id'],d['digest'],decision,self.market,spec,
                                    self.cfg if cfg is None else cfg,mode='SYNTHETIC_DEMO',now=T+1)
    def test_positive_receipt_is_not_fill(self):
        d=self.tick()['approvals']['drafts'][0]
        result=self.decide(d)
        receipt=result['rehearsal']
        self.assertEqual(receipt['status'],'SHADOW_CHECK_PASSED')
        self.assertEqual(receipt['estimated_cost_cents'],d['cost_cents'])
        self.assertEqual(receipt['qty'],d['qty'])
        self.assertEqual((receipt['broker_orders_sent'],receipt['paper_fills_committed']),(0,0))
        self.assertEqual(runtime.approval_snapshot(self.db,T+2)['drafts'][0]['rehearsal'],receipt)
        with closing(runtime.open_readonly(self.db)) as db:
            self.assertEqual(runtime.current_state(db)['cents'],30000)
            self.assertFalse(runtime.current_state(db)['positions'])
            self.assertEqual(db.execute("SELECT count(*) FROM audit_journal WHERE kind='BUY'").fetchone()[0],0)
        self.assertTrue(runtime.inspect(self.db)['verified'])
        with self.assertRaisesRegex(approvals.ApprovalError,'ALREADY_DECIDED'):
            self.decide(d)
    def test_rejection_no_receipt(self):
        d=self.tick()['approvals']['drafts'][0]
        self.assertNotIn('rehearsal',self.decide(d,'REJECT'))
        self.assertNotIn('rehearsal',runtime.approval_snapshot(self.db,T+2)['drafts'][0])
    def test_pause_prevents_new_draft_and_approval(self):
        d=self.tick()['approvals']['drafts'][0]
        cfg={**self.cfg,'pause_new_entries':True}
        with self.assertRaisesRegex(approvals.ApprovalError,'NEW_ENTRIES_PAUSED'):
            self.decide(d,cfg=cfg)
        x=self.tick(T+900,cfg=cfg,market=dict(snap(T+900,b=None),synthetic_demo=True))
        self.assertTrue(x['execution']['paused'])
        self.assertEqual(len(x['approvals']['drafts']),1)
        self.assertFalse(x['paper']['positions'])
    def test_pause_preserves_exit_risk(self):
        c=config(T)
        self.assertTrue(self.tick(cfg=c)['paper']['positions'])
        c={**config(T+60),'pause_new_entries':True}
        x=self.tick(T+60,cfg=c,market=dict(snap(T+60,a=8,b=None),synthetic_demo=True))
        self.assertFalse(x['paper']['positions'])
        self.assertEqual(x['report']['sells'],1)
    def test_pause_disables_auto_and_invalid_flag_fails_closed(self):
        cfg={**config(T),'pause_new_entries':'false'}
        x=self.tick(cfg=cfg)
        self.assertTrue(x['execution']['paused'])
        self.assertFalse(x['paper']['positions'])
        self.assertEqual(x['report']['buys'],0)
    def test_pause_file_preserves_config_and_model(self):
        f=self.root/'committee.json'; f.write_text(json.dumps(self.cfg))
        other=self.root/'local_ai.json';other.write_text('unchanged')
        pause(self.root)
        self.assertEqual(json.loads(f.read_text()),{**self.cfg,'pause_new_entries':True})
        self.assertEqual(other.read_text(),'unchanged')
        self.assertEqual(len(list(self.root.glob('committee.json.backup-*'))),1)
    def test_pause_file_invalid_config_not_overwritten(self):
        f=self.root/'committee.json';f.write_text('invalid')
        with self.assertRaises(ValueError):pause(self.root)
        self.assertEqual(f.read_text(),'invalid')
    def test_legacy_approval_without_receipt_still_verified(self):
        d=self.tick()['approvals']['drafts'][0];self.decide(d)
        # Construct a historical v7.18-compatible last journal record in the isolated test.
        with closing(runtime.connect(self.db)) as db,db:
            i,day,kind,slot,payload,prev=db.execute('SELECT id,utc_day,kind,slot,payload,prev_hash FROM audit_journal ORDER BY id DESC LIMIT 1').fetchone()
            data=json.loads(payload);data.pop('rehearsal')
            encoded=runtime.canonical(data);h=runtime.entry_hash(i,day,kind,slot,encoded,prev)
            db.execute('UPDATE audit_journal SET payload=?,row_hash=? WHERE id=?',(encoded,h,i))
            runtime.put_meta(db,'audit_head',h)
        self.assertTrue(runtime.inspect(self.db)['verified'])
        self.assertNotIn('rehearsal',runtime.approval_snapshot(self.db,T+2)['drafts'][0])
    def test_rehearsal_data_mismatch_detected(self):
        d=self.tick()['approvals']['drafts'][0];self.decide(d)
        with closing(runtime.connect(self.db)) as db,db:
            i,day,kind,slot,payload,prev=db.execute('SELECT id,utc_day,kind,slot,payload,prev_hash FROM audit_journal ORDER BY id DESC LIMIT 1').fetchone()
            data=json.loads(payload);data['rehearsal']['qty']+=1
            encoded=runtime.canonical(data);h=runtime.entry_hash(i,day,kind,slot,encoded,prev)
            db.execute('UPDATE audit_journal SET payload=?,row_hash=? WHERE id=?',(encoded,h,i))
            runtime.put_meta(db,'audit_head',h)
        with self.assertRaises(runtime.AuditError):runtime.inspect(self.db)
