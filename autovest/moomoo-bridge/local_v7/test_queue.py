"""Durable cooldown and honest 14-role task projection using isolated ledgers."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import model_router as ai, runtime, bridge_v7 as bridge
from test_local import T,spec,snap
from test_committee import config

class Queue(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name);self.ledger=self.home/'paper.sqlite';self.notes=self.home/'advisory.sqlite'
        self.state=self.tick(T)
        self.meeting=self.state['office']['latest']
        self.cfg={'enabled':True,'provider':'ollama-local','offline_server_confirmed':True,
                  'role_models':{'news':'test','earnings':'test','ceo':'test'},'max_calls_per_utc_day':2}
        self.provider=Mock();self.provider.generate.return_value={'note':'Fixture only'}
    def tick(self,t):
        return runtime.run_tick(self.ledger,dict(snap(t),synthetic_demo=True),spec,config(t),mode='SYNTHETIC_DEMO',now=t)
    def view(self,t,raw=None):
        return ai.queue_view(self.notes,self.meeting,self.ledger,self.cfg if raw is None else raw,t)
    def roles(self,t,raw=None):
        return {r['role']:r['state'] for r in self.view(t,raw)['queue']['rows']}
    def run_model(self,t):
        return ai.run_once(self.ledger,self.notes,self.cfg,self.provider,t)
    def test_config_projection_no_io(self):
        before=self.ledger.read_bytes()
        self.assertEqual(set(self.roles(T,{}).values()),{'DISABLED'})
        self.assertEqual(set(self.roles(T,{'enabled':True}).values()),{'CONFIG_ERROR'})
        roles=self.roles(T)
        self.assertEqual(len(roles),14)
        self.assertEqual(roles['news'],'NOT_STARTED')
        self.assertEqual(roles['cro'],'NOT_CONFIGURED')
        self.assertEqual(self.view(T)['queue']['remaining'],2)
        self.assertFalse(self.notes.exists());self.provider.generate.assert_not_called()
        self.assertEqual(self.ledger.read_bytes(),before)
    def test_failure_pauses_and_restart_preserves_budget(self):
        self.provider.generate.side_effect=TimeoutError
        out=self.run_model(T);self.assertEqual(out['calls'],1)
        self.assertEqual(out['status'],'FAILURE_BACKOFF')
        self.assertEqual(self.view(T+1)['queue']['backoff_until'],T+120)
        self.assertEqual(self.roles(T+1)['news'],'FAILED')
        self.assertEqual(self.roles(T+1)['earnings'],'COOLDOWN')
        self.assertEqual(self.run_model(T+119)['calls'],0)
        self.provider.generate.side_effect=None
        self.assertEqual(self.run_model(T+120)['completed'],1)
        self.assertEqual(self.roles(T+120)['earnings'],'COMPLETED')
        self.assertEqual(self.roles(T+120)['ceo'],'BUDGET_BLOCKED')
        self.assertEqual(self.view(T+120)['queue']['remaining'],0)
        self.assertEqual(self.provider.generate.call_count,2)
    def test_failure_cooldown_survives_next_meeting(self):
        self.provider.generate.side_effect=TimeoutError
        self.run_model(T)
        self.meeting=self.tick(T+900)['office']['latest']
        self.assertIsNone(self.view(T+900)['queue']['backoff_until'])
        self.assertEqual(self.roles(T+900)['news'],'NOT_STARTED')
    def test_budget_uses_utc_day(self):
        self.run_model(T)
        # Fixed ledger still older than the query time; no new requests are made.
        self.assertEqual(self.view(T+86400)['queue']['remaining'],2)
    def test_clock_rollback_fails_closed(self):
        self.provider.generate.side_effect=TimeoutError
        self.run_model(T)
        self.assertEqual(self.run_model(T-1)['status'],'CLOCK_ROLLBACK')
        q=self.view(T-1)['queue'];self.assertIsNone(q['remaining'])
        self.assertEqual({r['state'] for r in q['rows']},{'UNAVAILABLE'})
    def test_superseded_no_database(self):
        self.tick(T+900)
        self.assertEqual(set(self.roles(T+900).values()),{'UNAVAILABLE'})
    def test_bridge_config_error_is_read_only(self):
        (self.home/'local_ai.json').write_text('{bad')
        with patch.object(bridge,'LOCAL',self.home),patch.object(bridge,'snapshot',return_value=self.state.copy()):
            q=bridge.dashboard_snapshot()['advisory']['queue']
        self.assertEqual(q['config'],'INVALID')
        self.assertFalse(self.notes.exists())
    def test_active_request_blocks_other_roles(self):
        ident,m=ai.source(self.ledger)
        ai.reserve(self.notes,ident,m,'news','test',2,T)
        out=self.run_model(T+2)
        self.assertEqual(out['status'],'ACTIVE_REQUEST');self.assertEqual(out['calls'],0)
        self.assertEqual(self.roles(T+2)['news'],'RUNNING')
    def test_crashed_reservation_is_not_reissued(self):
        ident,m=ai.source(self.ledger)
        ai.reserve(self.notes,ident,m,'news','test',2,T)
        self.assertEqual(self.roles(T+9)['news'],'INTERRUPTED')
        self.assertEqual(self.run_model(T+9)['completed'],1)
        self.assertEqual(self.provider.generate.call_count,1)

if __name__=='__main__':unittest.main()
