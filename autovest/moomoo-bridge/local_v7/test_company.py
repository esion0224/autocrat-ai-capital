"""Unified startup and broker read-only separation, isolated fixtures only."""
import io,json,os,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import advisory_supervisor as a
import bridge_v7 as b
import model_router as m
import runtime
from health_monitor import HealthMonitor

class Company(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name);self.t=int(time.time())
        self.state=runtime.run_tick(self.home/'paper.sqlite',{'source':'OFFLINE','status':'offline','quotes':[]},{},{},now=self.t)
        self.state['scheduler']['startup_audit_verified']=True
        self.state['service_health']={'paper':{'state':'WAITING'}}
        self.clock=Mock(return_value=0);self.wall=Mock(return_value=self.t)
        self.health=HealthMonitor(self.clock);self.health.enable('advisory',20)
        self.spawn=Mock();self.child=self.spawn.return_value
        self.child.poll.return_value=None
        self.sup=a.ManagedAdvisory(self.home,self.health,lambda:self.state,popen=self.spawn,clock=self.clock,wall=self.wall)
        self.cfg={'enabled':True,'provider':'ollama-local','offline_server_confirmed':True,'role_models':{'news':'fixture:local'}}
    def config(self,raw=None):
        (self.home/'local_ai.json').write_text(json.dumps(self.cfg if raw is None else raw))
    def phase(self):return self.health.status()['advisory']['state']
    def test_disabled_and_invalid(self):
        self.sup.step();self.assertEqual(self.phase(),'ADVISORY_DISABLED')
        self.config({'enabled':True});self.sup.step();self.assertEqual(self.phase(),'ADVISORY_CONFIG_ERROR')
        self.spawn.assert_not_called()
    def test_wait_engine_audit(self):
        self.config();self.state['scheduler']['startup_audit_verified']=False
        self.sup.step();self.assertEqual(self.phase(),'ADVISORY_WAIT_ENGINE');self.spawn.assert_not_called()
    def test_managed_starts_only_one_and_stops_on_audit_halt(self):
        self.config();self.sup.step();self.sup.step()
        self.spawn.assert_called_once();cmd=self.spawn.call_args.args[0]
        self.assertIn('--managed-once',cmd);self.assertNotIn('--connect-opend',cmd)
        self.assertEqual(self.phase(),'ADVISORY_CHILD_RUNNING')
        self.state['scheduler']['status']='AUDIT_HALT';self.sup.step()
        self.child.stdin.close.assert_called_once();self.child.wait.assert_called_once()
        self.assertIsNone(self.sup.child);self.assertEqual(self.phase(),'ADVISORY_WAIT_ENGINE')
    def test_stop_or_config_disable_reaps_child(self):
        self.config();self.sup.step()
        self.config({'enabled':False});self.sup.step();self.assertIsNone(self.sup.child)
        self.assertEqual(self.phase(),'ADVISORY_DISABLED')
        self.config();self.sup.step();self.sup.stop.set();self.sup.step()
        self.assertIsNone(self.sup.child);self.assertEqual(self.phase(),'ADVISORY_STOPPED')
    def test_timeout_bounded_restart(self):
        self.config();self.sup.step()
        for i in range(3):
            self.clock.return_value+=a.CHILD_LIMIT
            self.sup.step();self.assertIsNone(self.sup.child)
            self.assertEqual(self.sup.failures,i+1)
            self.sup.step()
            self.clock.return_value+=a.RECOVERY_DELAY
            self.sup.step()
        self.assertEqual(self.spawn.call_count,3)
        self.assertEqual(self.phase(),'ADVISORY_RESTART_LIMIT')
    def test_engine_freshness(self):
        self.wall.return_value+=91;self.config();self.sup.step()
        self.assertEqual(self.phase(),'ADVISORY_WAIT_ENGINE');self.spawn.assert_not_called()
    def test_single_role_limit(self):
        self.cfg['role_models']['ceo']='fixture:local'
        p=Mock();p.generate.return_value={'note':'Fixture only'}
        notes=self.home/'advisory.sqlite'
        first=m.run_once(self.home/'paper.sqlite',notes,self.cfg,p,self.t,max_attempts=1)
        second=m.run_once(self.home/'paper.sqlite',notes,self.cfg,p,self.t,max_attempts=1)
        self.assertEqual((first['completed'],second['completed']),(1,1))
        self.assertEqual(p.generate.call_count,2)
    def test_pipe_lifetime_actual_process(self):
        child=subprocess.Popen([sys.executable,'-c','import model_router,sys; model_router.parent_guard(sys.stdin.fileno())'],
                               stdin=subprocess.PIPE,cwd=Path(__file__).parent)
        try:
            self.assertIsNone(child.poll())
            child.stdin.close()
            self.assertEqual(child.wait(timeout=5),76)
        finally:
            if child.poll() is None:child.kill();child.wait()
    def test_advisory_stall_does_not_restart_paper(self):
        health=HealthMonitor(self.clock);health.enable('paper',300);health.enable('advisory',20)
        self.clock.return_value=21
        terminate=Mock()
        with patch.object(b,'HEALTH',health):
            self.assertFalse(b.watchdog_check(terminate))
        terminate.assert_not_called()

def frame(rows):
    f=Mock();f.to_dict.return_value=rows;return (0,f)

class Account(unittest.TestCase):
    def sdk(self):
        sdk=Mock()
        sdk.get_acc_list.return_value=frame([{'trd_env':'REAL','acc_status':'ACTIVE','acc_id':42},
                                              {'trd_env':'SIMULATE','acc_status':'ACTIVE','acc_id':43}])
        sdk.accinfo_query.side_effect=lambda **kw:frame([{'currency':'USD','cash':123,'acc_id':kw['acc_id']}])
        sdk.position_list_query.side_effect=lambda **kw:frame([{'code':'US.FIXTURE','qty':1,'acc_id':kw['acc_id']}])
        sdk.order_list_query.side_effect=lambda **kw:frame([{'code':'US.FIXTURE','qty':1,'order_id':'secret-order','acc_id':kw['acc_id']}])
        sdk.deal_list_query.side_effect=lambda **kw:frame([{'code':'US.FIXTURE','qty':1,'deal_id':'secret-deal','order_id':'secret-order'}])
        return sdk
    def test_environment_separation_and_whitelisted_fields(self):
        sdk=self.sdk();out=b.balances(sdk,[('REAL','REAL'),('SIMULATE','SIMULATE')])
        self.assertEqual(set(out),{'REAL','SIMULATE'})
        self.assertNotIn('acc_id',json.dumps(out))
        self.assertEqual([c.kwargs['acc_id'] for c in sdk.accinfo_query.call_args_list],[42,43])
        self.assertEqual([c.kwargs['trd_env'] for c in sdk.position_list_query.call_args_list],['REAL','SIMULATE'])
        self.assertTrue(all(c.kwargs['refresh_cache'] is False for c in sdk.accinfo_query.call_args_list))
        self.assertEqual({c[0] for c in sdk.method_calls},{'get_acc_list','accinfo_query','position_list_query','order_list_query','deal_list_query'})
        self.assertNotIn('secret-order',json.dumps(out));self.assertNotIn('secret-deal',json.dumps(out))
        self.assertIn('deals',out['REAL']['activity']);self.assertNotIn('deals',out['SIMULATE']['activity'])
        sdk.deal_list_query.assert_called_once_with(trd_env='REAL',acc_id=42,refresh_cache=False)
    def test_failed_sim_does_not_hide_real(self):
        sdk=self.sdk()
        sdk.accinfo_query.side_effect=[frame([{'cash':1}]),(1,None)]
        out=b.balances(sdk,[('REAL','REAL'),('SIMULATE','SIMULATE')])
        self.assertIn('funds',out['REAL']);self.assertIn('error',out['SIMULATE'])
    def test_order_activity_failure_keeps_account_and_fills(self):
        sdk=self.sdk();sdk.order_list_query.return_value=None;sdk.order_list_query.side_effect=RuntimeError
        out=b.balances(sdk,[('REAL','REAL')])['REAL']
        self.assertIn('funds',out);self.assertIn('error',out['activity']['orders'])
        self.assertEqual(out['activity']['deals']['returned_count'],1)
    def test_activity_limit_and_expiry(self):
        sdk=self.sdk();sdk.order_list_query.side_effect=None;sdk.order_list_query.return_value=frame([{'code':'US.TEST'}]*101)
        part=b.balances(sdk,[('REAL','REAL')])['REAL']['activity']['orders']
        self.assertEqual(part['returned_count'],101);self.assertEqual(len(part['rows']),100)
        state={'status':'connected','updated':1000,'accounts_updated':1000,
               'launch':{'accounts_requested':True},'accounts':{'REAL':{'queried_at':999,'activity':{'orders':{**part,'received_at':900}}}}}
        with patch.object(b,'STATE',state),patch.object(b.time,'time',return_value=1000):
            self.assertEqual(b.snapshot()['accounts']['REAL']['activity']['orders'],{'error':'Snapshot expired'})
    def test_ambiguous_accounts_not_queried(self):
        sdk=self.sdk()
        sdk.get_acc_list.return_value=frame([{'trd_env':'REAL','acc_status':'ACTIVE','acc_id':42},
                                             {'trd_env':'REAL','acc_status':'ACTIVE','acc_id':43}])
        out=b.balances(sdk,[('REAL','REAL')])
        self.assertIn('error',out['REAL']);sdk.accinfo_query.assert_not_called()
    def test_account_receipt_expiry_and_isolation(self):
        state={'source':'MOOMOO_READ_ONLY','status':'connected','updated':1000,'accounts_updated':1000,
               'quotes':[],'launch':{'accounts_requested':True},
               'accounts':{'REAL':{'queried_at':900,'funds':[{'cash':999}]},'SIMULATE':{'queried_at':999,'funds':[{'cash':88}]}}}
        with patch.object(b,'STATE',state),patch.object(b.time,'time',return_value=1000):
            view=b.snapshot();paper=b.paper_input();ad=b.advisory_input()
        self.assertNotIn('REAL',view['accounts']);self.assertEqual(view['account_sync']['SIMULATE']['state'],'READ_ONLY_CACHE')
        self.assertNotIn('accounts',paper);self.assertNotIn('accounts',ad)
        self.assertNotIn('account_sync',paper)

if __name__=='__main__':unittest.main()
