from contextlib import closing
import concurrent.futures
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from test_local import A,B,T,spec,snap,vote
from test_committee import config
import runtime, paper, audit_export

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'demo.sqlite'
    def call(self,t=T,data=None,cfg=None,**kwargs):
        return runtime.run_tick(self.db,dict(snap(t) if data is None else data,synthetic_demo=True),
               spec,config(t) if cfg is None else cfg,mode='SYNTHETIC_DEMO',now=t,**kwargs)
    def test_atomic_buy_and_report(self):
        out=self.call()
        self.assertIn(A,out['paper']['positions'])
        self.assertEqual(out['report']['buys'],1)
        self.assertTrue(runtime.inspect(self.db)['verified'])
    def test_duplicate_slot_persists_after_restart(self):
        self.call()
        runtime.startup(self.db,'SYNTHETIC_DEMO',T+10)
        out=self.call(T+20)
        self.assertEqual(out['scheduler']['status'],'DUPLICATE_SLOT')
        self.assertEqual(out['report']['buys'],1)
        self.assertEqual(runtime.inspect(self.db)['slots'],1)
    def test_parallel_single_commit(self):
        with concurrent.futures.ThreadPoolExecutor(4) as ex:
            results=list(ex.map(lambda _:self.call(),range(4)))
        self.assertEqual(sum(r['scheduler']['status']=='READY' for r in results),1)
        self.assertEqual(runtime.inspect(self.db)['slots'],1)
    def test_failed_cycle_rollback_and_retry(self):
        runtime.startup(self.db,'SYNTHETIC_DEMO',T)
        before=runtime.inspect(self.db)
        def fail():
            raise RuntimeError('crash before commit')
        with self.assertRaises(RuntimeError):
            self.call(fault_hook=fail)
        self.assertEqual(runtime.inspect(self.db),before)
        self.assertEqual(self.call()['report']['buys'],1)
    def test_recovery_does_not_backfill(self):
        self.call()
        out=self.call(T+600,data=snap(T+600,a=8))
        self.assertEqual(out['scheduler']['missed_slots'],9)
        self.assertEqual(runtime.inspect(self.db)['slots'],2)
        self.assertEqual(out['report']['sells'],1)
    def test_clock_rollback(self):
        self.call(T+60)
        self.assertEqual(self.call(T)['scheduler']['status'],'CLOCK_ROLLBACK')
        self.assertEqual(runtime.inspect(self.db)['slots'],1)
    def test_stale_quote(self):
        out=self.call(data=snap(T-91))
        self.assertEqual(out['scheduler']['status'],'STALE_OR_DISCONNECTED')
        self.assertFalse(out['paper']['positions'])
    def test_no_verified_session_no_exit(self):
        self.call()
        out=self.call(T+60,data=snap(T+60,a=8),cfg={})
        self.assertEqual(out['scheduler']['status'],'CALENDAR_UNVERIFIED')
        self.assertIn(A,out['paper']['positions'])
        self.assertIsNone(out['paper']['equity'])
    def test_stop_after_early_close(self):
        self.call()
        c=config(T+60)
        c['verified_sessions']={next(iter(c['verified_sessions'])):601}
        out=self.call(T+60,data=snap(T+60,a=8),cfg=c)
        self.assertEqual(out['scheduler']['status'],'MARKET_CLOSED')
        self.assertIn(A,out['paper']['positions'])
    def test_verified_session_exit_independent_of_votes(self):
        self.call()
        c=config(T+60);c['evidence']={};c['local_paper_auto']=False
        out=self.call(T+60,data=snap(T+60,a=8),cfg=c)
        self.assertFalse(out['paper']['positions'])
        self.assertEqual(out['report']['sells'],1)
        self.assertEqual(out['report']['realized_pnl_usd'],-3.08)
    def test_invalid_calendar_fails_closed(self):
        c=config();c['verified_sessions']=[]
        out=self.call(cfg=c)
        self.assertEqual(out['scheduler']['status'],'CALENDAR_INVALID')
        self.assertFalse(out['paper']['positions'])
    def test_non_json_input_fails_closed(self):
        d=snap(T);d['quotes'][0]['last_price']=float('nan')
        out=self.call(data=d)
        self.assertEqual(out['scheduler']['status'],'NON_JSON_INPUT')
        self.assertFalse(out['paper']['positions'])
    def test_synthetic_excluded_from_local(self):
        out=runtime.run_tick(self.db,dict(snap(T),synthetic_demo=True,source='MOOMOO_READ_ONLY'),
                spec,config(),now=T)
        self.assertEqual(out['scheduler']['status'],'SOURCE_UNVERIFIED')
        self.assertFalse(out['paper']['positions'])
    def test_database_mode_lock(self):
        self.call()
        with self.assertRaises(runtime.AuditError):
            runtime.startup(self.db,'LOCAL_PAPER',T+60)
    def test_journal_tamper_detection(self):
        self.call()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE audit_journal SET payload='{}' WHERE id=1")
        with self.assertRaises(runtime.AuditError):
            runtime.startup(self.db,'SYNTHETIC_DEMO',T+60)
    def test_ledger_tamper_detection(self):
        self.call()
        with closing(sqlite3.connect(self.db)) as db, db:
            s=json.loads(db.execute('SELECT state FROM ledger WHERE id=1').fetchone()[0])
            s['cents']+=1000
            db.execute('UPDATE ledger SET state=? WHERE id=1',(json.dumps(s),))
        with self.assertRaises(runtime.AuditError):
            self.call(T+60)
    def test_legacy_migration_and_no_legacy_write(self):
        paper.run(self.db,snap(T),spec,vote(A,T),T)
        runtime.startup(self.db,'LOCAL_PAPER',T+60)
        out=runtime.run_tick(self.db,dict(snap(T+60),source='MOOMOO_READ_ONLY'),spec,{},now=T+60)
        self.assertEqual(out['report']['legacy_retained_count'],1)
        self.assertEqual(out['report']['buys'],1)
        with self.assertRaises(RuntimeError):
            paper.run(self.db,snap(T+120),spec,None,T+120)
    def test_report_survives_ui_event_cap(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            runtime.schema(db)
            s=paper.initial()
            s['events']=[dict(utc=runtime.utc(T),message='BLOCK legacy '+str(i)) for i in range(2000)]
            db.execute('INSERT INTO ledger VALUES(1,?)',(json.dumps(s),))
        out=runtime.run_tick(self.db,{},spec,{},now=T)
        self.assertEqual(len(out['paper']['events']),2000)
        self.assertEqual(out['report']['blocks'],2001)
        self.assertEqual(out['report']['legacy_retained_count'],2000)
    def test_export_read_only_no_overwrite(self):
        self.call()
        dest=self.db.with_suffix('.jsonl')
        verified=audit_export.export(self.db,dest)
        lines=[json.loads(x) for x in dest.read_text().splitlines()]
        self.assertEqual(len(lines),verified['entries']+1)
        self.assertEqual(lines[0]['mode'],'SYNTHETIC_DEMO')
        with self.assertRaises(FileExistsError):
            audit_export.export(self.db,dest)
        self.assertTrue(dest.exists())
    def test_runtime_failure_records(self):
        self.call()
        self.assertTrue(runtime.record_fault(self.db,'OperationalError',T+1))
        self.assertTrue(runtime.record_fault(self.db,'OperationalError',T+2))
        with closing(sqlite3.connect(self.db)) as db, db:
            self.assertEqual(db.execute('SELECT attempts FROM runtime_failures').fetchone()[0],2)
