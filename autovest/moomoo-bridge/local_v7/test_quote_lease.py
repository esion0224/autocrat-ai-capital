"""Synthetic SDK responses; no brokerage connection, no user ledger."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import bridge_v7 as bridge
import runtime
from test_local import A, B, T, snap, spec
from test_committee import config


def frame(items):
    data=Mock()
    data.to_dict.return_value=items
    return 0,data


class QuoteLeaseTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db=Path(root.name)/'test-only.sqlite'
        self.wall=T
        self.mono=1000.
        self.sdk=Mock()
        self.state={'source':'MOOMOO_READ_ONLY','status':'connecting','launch':{'opend_requested':True}}
        for target, attr, value in (
            (bridge,'STATE',self.state),
            (bridge,'SYMBOLS',[A]),
            (bridge,'read_local',Mock(return_value=spec)),
            (bridge.time,'time',lambda:self.wall),
            (bridge.time,'monotonic',lambda:self.mono),
        ):
            p=patch.object(target,attr,value)
            p.start()
            self.addCleanup(p.stop)

    def batches(self, delay=0, wall_delay=None):
        self.sdk.get_market_snapshot.side_effect=self.response(delay,wall_delay)

    def delayed(self,delay,wall_delay):
        self.mono+=delay
        self.wall+=delay if wall_delay is None else wall_delay
        return frame(snap(T,a=None)['quotes'])

    def response(self,delay,wall_delay):
        def reply(codes):
            if codes==[A]:
                return frame(snap(T,b=None)['quotes'])
            self.assertEqual(codes,[B])
            return self.delayed(delay,wall_delay)
        return reply

    def poll(self,delay=0,wall_delay=None):
        self.batches(delay,wall_delay)
        bridge.poll(self.sdk,None,[])

    def assert_blocked(self):
        view=bridge.snapshot()
        self.assertNotEqual(view['status'],'connected')
        self.assertEqual(view['quotes'],[])
        self.assertEqual(view['accounts'],{})
        inputs=bridge.paper_input()
        self.assertEqual(inputs['quotes'],[])
        self.assertNotIn('_quote_monotonic_start',inputs)

    def test_start_time_not_completion_and_expiry(self):
        self.poll(60)
        view=bridge.snapshot()
        self.assertEqual(view['updated'],T)
        self.assertEqual([q['code'] for q in view['quotes']],[A,B])
        self.assertNotIn('_quote_monotonic_start',view)
        self.mono+=30;self.wall+=30
        self.assertEqual(bridge.snapshot()['status'],'connected')
        self.mono+=1;self.wall+=1
        self.assert_blocked()

    def test_slow_extra_batch_rejects_and_clears_previous(self):
        self.poll()
        self.state.update(accounts={'REAL':{'funds':[]}},accounts_updated=T)
        with self.assertRaisesRegex(ValueError,'expired'):
            self.poll(91)
        self.assert_blocked()
        self.assertIsNone(self.state['updated'])

    def test_clock_change_during_acquisition(self):
        for delay,wall_delay in [(20,0),(20,-1),(0,20),(100,1)]:
            with self.subTest(delay=delay,wall_delay=wall_delay):
                with self.assertRaisesRegex(ValueError,'clock changed'):
                    self.poll(delay,wall_delay)
                self.assert_blocked()

    def test_clock_change_after_acquisition_invalidates_generation(self):
        self.poll()
        self.mono+=20;self.wall+=1
        self.assert_blocked()
        self.wall+=19
        self.assert_blocked()
        self.poll()
        self.assertEqual(bridge.snapshot()['status'],'connected')

    def test_failed_extra_reconnect_can_only_publish_new_batch(self):
        self.poll()
        self.sdk.get_market_snapshot.side_effect=[
            frame(snap(T,b=None)['quotes']),(1,None)]
        with self.assertRaises(RuntimeError):
            bridge.poll(self.sdk,None,[])
        self.assert_blocked()
        self.poll()
        self.assertEqual(len(bridge.snapshot()['quotes']),2)
        self.assertEqual([call.args[0] for call in self.sdk.get_market_snapshot.call_args_list[-2:]],[[A],[B]])

    def test_empty_unrequested_duplicate_or_missing_symbol(self):
        q=snap(T,b=None)['quotes'][0]
        for items in ([],[{'code':'US.OTHER'}],[q,q],[{}]):
            with self.subTest(items=items):
                self.poll()
                self.sdk.get_market_snapshot.side_effect=None
                self.sdk.get_market_snapshot.return_value=frame(items)
                with self.assertRaises(ValueError):
                    bridge.poll(self.sdk,None,[])
                self.assert_blocked()

    def test_live_missing_monotonic_lease_is_rejected(self):
        self.state.update(status='connected',updated=T,quotes=snap(T)['quotes'])
        self.assert_blocked()

    def test_lease_block_reaches_temporary_paper_ledger(self):
        self.poll()
        self.mono+=20;self.wall+=1
        inputs=bridge.paper_input()
        out=runtime.run_tick(self.db,inputs,spec,config(self.wall),now=self.wall)
        self.assertEqual(out['scheduler']['status'],'STALE_OR_DISCONNECTED')
        self.assertEqual(out['paper']['cents'],30000)
        self.assertFalse(out['paper']['positions'])
        self.assertEqual(out['report']['buys'],0)
        self.assertTrue(runtime.inspect(self.db)['verified'])

if __name__=='__main__':
    unittest.main()
