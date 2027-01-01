import unittest, tempfile
from pathlib import Path
from datetime import datetime
import sessions, runtime, paper
from test_local import snap, spec, A
from test_committee import config

AUTO={'use_nyse_calendar':True}

def epoch(day,clock='10:00'):
    return datetime.fromisoformat(day+'T'+clock).replace(tzinfo=sessions.NY).timestamp()

class CalendarTests(unittest.TestCase):
    def test_opt_in(self):
        for cfg in ({},{'use_nyse_calendar':'true'},{'use_nyse_calendar':1}):
            self.assertEqual(runtime.session_status(cfg,epoch('2027-01-04')),'CALENDAR_UNVERIFIED')

    def test_override(self):
        day='2027-01-04'
        for val in [False,0,1000,None,'960']:
            self.assertEqual(runtime.session_status(dict(AUTO,verified_sessions={day:val}),epoch(day)),'CALENDAR_INVALID')
        self.assertEqual(runtime.session_status(dict(AUTO,verified_sessions={day:600}),epoch(day)),'MARKET_CLOSED')

    def test_closures(self):
        for day in ['2026-07-03','2027-01-01','2027-03-26','2027-06-18','2027-07-05','2027-12-24','2028-04-14','2028-06-19','2028-11-23','2027-01-02']:
            t=epoch(day)
            self.assertEqual(runtime.session_status(config(t),t),'MARKET_CLOSED')
            self.assertFalse(paper.quote(snap(t)['quotes'][0],t,spec))

    def test_out_of_range(self):
        t=epoch('2029-01-03')
        self.assertEqual(runtime.session_status(config(t),t),'CALENDAR_UNVERIFIED')
        self.assertFalse(paper.quote(snap(t)['quotes'][0],t,spec))

    def test_short_days(self):
        for day in sessions.EARLY:
            t=epoch(day,'13:00')
            self.assertEqual(runtime.session_status(config(t),t-1),'OPEN')
            self.assertEqual(runtime.session_status(config(t),t),'MARKET_CLOSED')
            self.assertFalse(paper.quote(snap(t-1)['quotes'][0],t,spec))

    def test_clock(self):
        for day,expected in [('2027-03-12','03-12 22:30 → 03-13 05:00'),('2027-03-15','03-15 21:30 → 03-16 04:00')]:
            t=epoch(day,'09:30')
            self.assertEqual(sessions.check(AUTO,t)['effective']['sg'],expected)
            self.assertEqual(runtime.session_status(AUTO,t-1),'MARKET_CLOSED')
            self.assertEqual(runtime.session_status(AUTO,t),'OPEN')
            self.assertEqual(runtime.session_status(AUTO,t+23400),'MARKET_CLOSED')

    def test_next(self):
        info=sessions.check(AUTO,epoch('2026-12-31','16:00'))
        self.assertTrue(info['scheduled']['ny'].startswith('01-04 09:30'))

    def test_no_auto_enable(self):
        t=epoch('2027-01-04')
        _,_,cfg,gate=runtime.safe_inputs(dict(snap(t),source='MOOMOO_READ_ONLY'),spec,AUTO,'LOCAL_PAPER',t)
        self.assertEqual(gate,'READY')
        self.assertFalse(cfg.get('local_paper_auto'))

    def test_audit_and_no_afterhours_exit(self):
        t=epoch('2026-12-24','12:59')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'demo.sqlite'
            def tick(now,price):
                return runtime.run_tick(path,dict(snap(now,a=price,b=None),synthetic_demo=True),
                                        spec,config(now),mode='SYNTHETIC_DEMO',now=now)
            first=tick(t,9)
            self.assertIn(A,first['paper']['positions'])
            self.assertEqual(first['scheduler']['session']['effective_close'],780)
            out=tick(t+60,7)
            self.assertEqual(out['scheduler']['status'],'MARKET_CLOSED')
            self.assertIn(A,out['paper']['positions'])
            self.assertIsNone(out['paper']['equity'])
            self.assertTrue(runtime.inspect(path)['verified'])
