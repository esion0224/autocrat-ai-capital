from contextlib import closing
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.client import HTTPConnection
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import inbox
import runtime
import bridge_v7 as bridge
from test_committee import config
from test_local import T,spec,snap,A

class InboxTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.db=self.root/'paper.sqlite'

    def tick(self,t=T,mode='LOCAL_PAPER',review=False,missing=False):
        # Entirely synthetic prices passed to isolated local-mode test database.
        cfg={**config(t),'chairman_review_only':review,'local_paper_auto':False}
        data=snap(t,b=None)
        if mode=='LOCAL_PAPER':
            cfg.pop('synthetic_demo',None);data['source']='MOOMOO_READ_ONLY'
        else:data['synthetic_demo']=True
        if missing:del cfg['evidence'][A]['news']
        out=runtime.run_tick(self.db,data,spec,cfg,mode=mode,now=t)
        return out,data,cfg

    def history(self):
        self.tick()
        out,_,_=self.tick(T+180)
        self.assertEqual(out['inbox']['unread'],1)
        self.assertEqual(out['inbox']['items'][0]['kind'],'RECOVERY')
        self.assertEqual(out['inbox']['items'][0]['details']['missed_slots'],2)
        return out['inbox']['items'][0]['id']

    def test_read_receipt_persists_and_does_not_mutate_audit(self):
        ident=self.history();before=runtime.inspect(self.db)
        self.assertTrue(runtime.read_inbox_item(self.db,ident,T+181)['read'])
        runtime.startup(self.db,'LOCAL_PAPER',T+182)
        after=runtime.inspect(self.db)
        self.assertEqual(before,after)
        self.assertEqual(runtime.inbox_snapshot(self.db,T+182)['unread'],0)
        self.assertTrue(runtime.inbox_snapshot(self.db,T+182)['items'][0]['read'])

    def test_concurrent_idempotent_receipts(self):
        ident=self.history()
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda _:runtime.read_inbox_item(self.db,ident,T+181),range(2)))
        self.assertTrue(all(r['read'] for r in results))
        self.assertEqual(runtime.inbox_snapshot(self.db,T+182)['unread'],0)

    def test_unknown_and_expired_events_rejected(self):
        ident=self.history()
        for event,clock in [('x',T+181),('0'*64,T+181),(ident,T+180+inbox.WINDOW+1)]:
            with self.assertRaises(inbox.InboxError):runtime.read_inbox_item(self.db,event,clock)
        self.assertEqual(runtime.inbox_snapshot(self.db,T+180+inbox.WINDOW+1)['items'],[])

    def test_no_synthetic_read_or_cross_mode(self):
        self.tick(mode='SYNTHETIC_DEMO')
        out,_,_=self.tick(T+180,mode='SYNTHETIC_DEMO')
        ident=out['inbox']['items'][0]['id']
        self.assertIsNone(runtime.inbox_snapshot(self.db,T+181))
        with self.assertRaisesRegex(inbox.InboxError,'LOCAL_MODE_REQUIRED'):
            runtime.read_inbox_item(self.db,ident,T+181)

    def test_decision_record_and_pending_draft_are_distinct(self):
        out,data,cfg=self.tick(review=True)
        self.assertEqual(out['approvals']['pending_total'],1)
        self.assertEqual(out['inbox']['items'],[])
        d=out['approvals']['drafts'][0]
        runtime.decide_draft(self.db,d['id'],d['digest'],'APPROVE',data,spec,cfg,now=T+1)
        item=runtime.inbox_snapshot(self.db,T+2)['items'][0]
        self.assertEqual(item['kind'],'CHAIRMAN_DECISION')
        self.assertEqual(item['details'],{'decision':'APPROVE'})
        self.assertNotIn('code',item)
        self.assertTrue(runtime.read_inbox_item(self.db,item['id'],T+2)['read'])
        result,_,_=self.tick(T+3,review=True)
        self.assertEqual(result['report']['buys'],0)
        self.assertEqual(result['paper']['positions'],{})

    def test_tampered_journal_blocks_receipt(self):
        ident=self.history()
        with closing(runtime.connect(self.db)) as db, db:
            db.execute("UPDATE audit_journal SET payload='{}' WHERE kind='RECOVERY'")
        with self.assertRaises(runtime.AuditError):runtime.read_inbox_item(self.db,ident,T+181)

    def test_existing_schema_migration(self):
        ident=self.history()
        with closing(runtime.connect(self.db)) as db, db:db.execute('DROP TABLE notification_receipts')
        self.assertTrue(runtime.startup(self.db,'LOCAL_PAPER',T+181)['verified'])
        self.assertEqual(runtime.inbox_snapshot(self.db,T+181)['items'][0]['id'],ident)

    def test_http_origin_and_no_order_side_effect(self):
        ident=self.history()
        with bridge.ThreadingHTTPServer((bridge.HOST,0),bridge.Handler) as server,patch.object(bridge,'PORT',server.server_port),patch.object(bridge,'LOCAL',self.root),patch.object(runtime.time,'time',return_value=T+181):
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            origin=f'http://{bridge.HOST}:{bridge.PORT}'
            def post(path,payload,src=origin):
                c=HTTPConnection(bridge.HOST,bridge.PORT,timeout=3)
                try:
                    c.request('POST',path,json.dumps(payload),{'Origin':src,'Content-Type':'application/json','Sec-Fetch-Site':'same-origin'})
                    res=c.getresponse();return res.status,json.loads(res.read())
                finally:c.close()
            try:
                route=f'/{bridge.TOKEN}/inbox-read'
                self.assertEqual(post(route,{'id':ident},'https://example.com')[0],403)
                self.assertEqual(post('/wrong/inbox-read',{'id':ident})[0],404)
                self.assertEqual(post(route,{'id':ident,'decision':'APPROVE'})[0],400)
                self.assertEqual(post(route,{'id':ident})[0],200)
                self.assertEqual(runtime.inbox_snapshot(self.db,T+181)['unread'],0)
                self.assertEqual(post(route,{'id':ident})[0],200)
                self.assertTrue(runtime.inspect(self.db)['verified'])
            finally:server.shutdown();thread.join(timeout=2)

    def test_visible_history_is_bounded(self):
        self.tick()
        for i in range(1,33):self.tick(T+i*120,missing=True)
        view=runtime.inbox_snapshot(self.db,T+32*120)
        self.assertEqual(len(view['items']),30)
        self.assertEqual(view['unread'],30)
        self.assertEqual(view['items'][0]['kind'],'RECOVERY')
