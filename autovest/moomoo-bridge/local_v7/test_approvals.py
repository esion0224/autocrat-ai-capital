from contextlib import closing
import copy
import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from http.client import HTTPConnection

import approvals
import bridge_v7 as bridge
import runtime
from test_committee import config
from test_local import A,T,spec,snap

class ApprovalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.db=self.root/'paper.sqlite'
        self.cfg={**config(T),'chairman_review_only':True,'local_paper_auto':False}
        self.data=dict(snap(T,b=None),synthetic_demo=True)
    def tick(self,t=T,mode='SYNTHETIC_DEMO',cfg=None,data=None,**kw):
        return runtime.run_tick(self.db,self.data if data is None else data,spec,self.cfg if cfg is None else cfg,mode=mode,now=t,**kw)
    def draft(self):
        out=self.tick()
        self.assertEqual(out['paper']['cents'],30000)
        self.assertEqual(out['paper']['positions'],{})
        self.assertEqual(out['report']['buys'],0)
        self.assertEqual(out['paper']['committee']['mode'],'CHAIRMAN_REVIEW')
        d=out['approvals']['drafts'][0]
        self.assertEqual(d['status'],'PENDING')
        self.assertEqual(d['scope'],'PAPER_REVIEW_ONLY')
        self.assertGreater(d['qty'],0)
        self.assertLessEqual(d['cost_cents'],2100)
        return d
    def decide(self,d,decision='APPROVE',t=T+1,data=None,cfg=None,**kw):
        return runtime.decide_draft(self.db,d['id'],d['digest'],decision,
            self.data if data is None else data,spec,self.cfg if cfg is None else cfg,
            mode='SYNTHETIC_DEMO',now=t,**kw)
    def test_approve_record_only_no_execution(self):
        d=self.draft()
        a=self.decide(d)
        self.assertEqual(a['scope'],'DECISION_RECORD_ONLY_NO_EXECUTION')
        self.assertEqual(runtime.approval_snapshot(self.db,T+2)['drafts'][0]['status'],'APPROVE')
        with closing(sqlite3.connect(self.db)) as db, db:
            self.assertEqual(runtime.current_state(db)['cents'],30000)
            self.assertFalse(runtime.current_state(db)['positions'])
        out=self.tick(T+60,data=dict(snap(T+60,b=None),synthetic_demo=True))
        self.assertEqual(out['report']['buys'],0)
        self.assertTrue(runtime.inspect(self.db)['verified'])
    def test_review_overrides_auto(self):
        self.cfg['local_paper_auto']=True
        self.draft()
    def test_reject_offline(self):
        d=self.draft()
        self.assertEqual(self.decide(d,'REJECT',data={'source':'OFFLINE','status':'offline'})['status'],'REJECT')
        self.assertTrue(runtime.inspect(self.db)['verified'])
    def test_stale_quote_and_expiry(self):
        d=self.draft()
        with self.assertRaisesRegex(approvals.ApprovalError,'DRAFT_EXPIRED'):
            self.decide(d,t=d['expires'])
        self.assertEqual(runtime.approval_snapshot(self.db,d['expires'])['drafts'][0]['status'],'EXPIRED')
    def test_new_quote_even_same_price_requires_fresh_draft(self):
        d=self.draft()
        with self.assertRaisesRegex(approvals.ApprovalError,'DRAFT_CHANGED'):
            self.decide(d,data=dict(snap(T+1,b=None),synthetic_demo=True))
    def test_disconnected_blocks_approval(self):
        d=self.draft()
        with self.assertRaisesRegex(approvals.ApprovalError,'MARKET_NO_LONGER_VERIFIED'):
            self.decide(d,data={'status':'disconnected'})
    def test_bad_evidence_blocks(self):
        d=self.draft()
        cfg=copy.deepcopy(self.cfg);del cfg['evidence'][A]['news']
        with self.assertRaisesRegex(approvals.ApprovalError,'DRAFT_CHANGED'):
            self.decide(d,cfg=cfg)
    def test_risk_not_verified_no_draft(self):
        cfg=copy.deepcopy(self.cfg);del cfg['evidence'][A]['news']
        out=self.tick(cfg=cfg)
        self.assertFalse(out['approvals']['drafts'])
        self.assertFalse(out['paper']['positions'])
    def test_mode_disabled(self):
        d=self.draft()
        with self.assertRaisesRegex(approvals.ApprovalError,'REVIEW_MODE_DISABLED'):
            self.decide(d,cfg={**self.cfg,'chairman_review_only':False})
    def test_invalid_digest(self):
        d=self.draft();d['digest']='0'*64
        with self.assertRaisesRegex(approvals.ApprovalError,'DRAFT_MISMATCH'):
            self.decide(d)
    def test_idempotent_slot(self):
        d=self.draft()
        out=self.tick(T+1)
        self.assertEqual(len(out['approvals']['drafts']),1)
        self.assertEqual(out['approvals']['drafts'][0]['id'],d['id'])
    def test_duplicate_decision(self):
        d=self.draft();self.decide(d)
        with self.assertRaisesRegex(approvals.ApprovalError,'ALREADY_DECIDED'):
            self.decide(d,'REJECT',T+2)
    def test_parallel_decision_single_winner(self):
        d=self.draft()
        def submit(decision):
            try:return self.decide(d,decision)['status']
            except approvals.ApprovalError as e:return str(e)
        with ThreadPoolExecutor(2) as pool:result=list(pool.map(submit,['APPROVE','REJECT']))
        self.assertEqual(result.count('ALREADY_DECIDED'),1)
        self.assertTrue(runtime.inspect(self.db)['verified'])
    def test_transaction_rolls_back_draft(self):
        runtime.startup(self.db,'SYNTHETIC_DEMO',T)
        def crash():raise RuntimeError('test')
        with self.assertRaises(RuntimeError):self.tick(fault_hook=crash)
        self.assertFalse(runtime.approval_snapshot(self.db,T)['drafts'])
        self.assertTrue(runtime.inspect(self.db)['verified'])
    def test_tampered_decision_is_caught(self):
        d=self.draft();self.decide(d)
        with closing(sqlite3.connect(self.db)) as db, db:db.execute("UPDATE chairman_drafts SET decision='REJECT'")
        with self.assertRaises(runtime.AuditError):runtime.inspect(self.db)
    def test_synthetic_not_local(self):
        self.draft()
        d=runtime.approval_snapshot(self.db,T)['drafts'][0]
        with self.assertRaisesRegex(approvals.ApprovalError,'MODE_MISMATCH'):
            runtime.decide_draft(self.db,d['id'],d['digest'],'APPROVE',self.data,spec,self.cfg,now=T+1)
    def test_audit_halt_blocks(self):
        d=self.draft()
        with self.assertRaisesRegex(approvals.ApprovalError,'ENGINE_UNAVAILABLE'):
            self.decide(d,data={**self.data,'scheduler':{'status':'AUDIT_HALT'}})
    def test_loopback_api_origin_and_record(self):
        # Isolated synthetic fixture relabeled local ONLY within this test.
        # No broker calls, no user's ledger and no real quote/position.
        cfg={k:v for k,v in self.cfg.items() if k!='synthetic_demo'}
        data={k:v for k,v in self.data.items() if k!='synthetic_demo'}
        data['source']='MOOMOO_READ_ONLY'
        out=self.tick(T,mode='LOCAL_PAPER',cfg=cfg,data=data)
        d=out['approvals']['drafts'][0]
        (self.root/'committee.json').write_text(json.dumps(cfg))
        (self.root/'contracts.json').write_text(json.dumps(spec))
        payload={'id':d['id'],'digest':d['digest'],'decision':'APPROVE'}
        with bridge.ThreadingHTTPServer((bridge.HOST,0),bridge.Handler) as server,patch.object(bridge,'PORT',server.server_port),patch.object(bridge,'LOCAL',self.root),patch.object(bridge,'snapshot',return_value=data),patch.object(runtime.time,'time',return_value=T+1):
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            origin=f'http://127.0.0.1:{bridge.PORT}'
            def request(path,origin_value,body=payload):
                c=HTTPConnection(bridge.HOST,bridge.PORT,timeout=3)
                headers={'Content-Type':'application/json'}
                if origin_value is not None:headers['Origin']=origin_value
                c.request('POST',path,json.dumps(body),headers)
                r=c.getresponse();status=r.status;out=json.loads(r.read());c.close()
                return status,out
            try:
                path=f'/{bridge.TOKEN}/decision'
                self.assertEqual(request(path,None)[0],403)
                self.assertEqual(request(path,'https://evil.invalid')[0],403)
                self.assertEqual(request('/wrong/decision',origin)[0],404)
                self.assertEqual(request(path,origin,{'action':'BUY'})[0],400)
                status,out=request(path,origin)
                self.assertEqual(status,200)
                self.assertEqual(out['scope'],'DECISION_RECORD_ONLY_NO_EXECUTION')
                self.assertEqual(request(path,origin)[0],409)
            finally:
                server.shutdown();thread.join()
        with closing(sqlite3.connect(self.db)) as db, db:self.assertFalse(runtime.current_state(db)['positions'])
        self.assertTrue(runtime.inspect(self.db)['verified'])

if __name__=='__main__':unittest.main()
