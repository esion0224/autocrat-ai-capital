import unittest
from unittest.mock import Mock, patch
import bridge_v7 as bridge
from health_monitor import HealthMonitor
import start_local

class Clock:
    def __init__(self): self.t=0
    def __call__(self): return self.t

class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock()
        self.health=HealthMonitor(self.clock)
        self.health.enable('quotes',180)
        self.health.enable('paper',300)
        self.health.mark('quotes','WAITING')
        self.health.mark('paper','WAITING')
        self.state={'status':'connected','updated':1000,'source':'MOOMOO_READ_ONLY',
                    'quotes':[{'code':'US.TEST'}],'accounts':{'REAL':{'funds':[]}},'accounts_updated':995}
    def test_timeout_and_monotonic(self):
        self.clock.t=180
        self.assertFalse(self.health.stalled())
        self.clock.t=181
        self.assertEqual(self.health.stalled(),['quotes'])
        self.health.mark('quotes','RECONNECTING')
        self.assertFalse(self.health.stalled())
        self.clock.t=301
        self.assertEqual(self.health.stalled(),['paper'])
    def check_snapshot(self,now):
        with patch.object(bridge,'STATE',self.state),patch.object(bridge,'HEALTH',self.health),patch.object(bridge.time,'time',return_value=now):
            return bridge.snapshot()
    def test_fresh(self):
        s=self.check_snapshot(1001)
        self.assertTrue(s['quotes'])
        self.assertTrue(s['accounts'])
        self.assertEqual(s['service_health']['paper']['state'],'WAITING')
    def test_stale_account_separate(self):
        s=self.check_snapshot(1086)
        self.assertTrue(s['quotes'])
        self.assertFalse(s['accounts'])
        self.assertIsNone(s['accounts_updated'])
    def test_stale_quote_blocks_accounts(self):
        for t in (1091,999):
            s=self.check_snapshot(t)
            self.assertEqual(s['status'],'stale')
            self.assertFalse(s['quotes'])
            self.assertFalse(s['accounts'])
        self.assertTrue(self.state['quotes'])
        self.assertTrue(self.state['accounts'])
    def test_disconnected_clears(self):
        self.state['status']='disconnected'
        self.assertFalse(self.check_snapshot(1001)['quotes'])
        self.assertFalse(self.check_snapshot(1001)['accounts'])
    def test_stalled_masks_quotes_even_when_wall_clock_fresh(self):
        self.clock.t=181
        s=self.check_snapshot(1001)
        self.assertEqual(s['status'],'worker_stalled')
        self.assertFalse(s['quotes'])
        self.assertFalse(s['accounts'])
    def test_watchdog_exit_is_bounded_by_supervisor(self):
        self.clock.t=181
        term=Mock()
        with patch.object(bridge,'STATE',self.state),patch.object(bridge,'HEALTH',self.health),patch('builtins.print'):
            self.assertTrue(bridge.watchdog_check(term))
        term.assert_called_once_with(75)
        self.assertFalse(self.state['quotes'])
        self.assertFalse(self.state['accounts'])
        run=Mock(side_effect=[75,75,75,75])
        with patch('builtins.print'):
            self.assertEqual(start_local.supervise(run,lambda:True,Mock(),flags=('--connect-opend',)),1)
        self.assertEqual(run.call_count,4)
        self.assertTrue(all('--connect-opend' in c.args[0] for c in run.call_args_list))
    def test_audit_halt_never_restart(self):
        self.health.mark('paper','AUDIT_HALT')
        self.health.mark('paper','WAITING')
        self.clock.t=500
        self.assertEqual(self.health.status()['paper']['state'],'AUDIT_HALT')
        term=Mock()
        with patch.object(bridge,'STATE',self.state),patch.object(bridge,'HEALTH',self.health):
            self.assertFalse(bridge.watchdog_check(term))
        term.assert_not_called()
    def test_quote_age_missing_invalid_future(self):
        for ts in (None,False,float('nan'),float('inf'),1002,'1000'):
            self.state['updated']=ts
            self.assertFalse(self.check_snapshot(1001)['quotes'])
    def test_offline_default_not_marked_stalled(self):
        self.health=HealthMonitor(self.clock)
        self.health.enable('paper',300)
        self.state['status']='offline'
        s=self.check_snapshot(1001)
        self.assertNotIn('quotes',s['service_health'])
        self.assertEqual(s['status'],'offline')
        self.assertFalse(s['quotes'])

if __name__=='__main__': unittest.main()
