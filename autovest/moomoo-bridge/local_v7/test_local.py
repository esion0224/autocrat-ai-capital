import unittest
import tempfile
from pathlib import Path
from datetime import datetime
import paper

A='US.ABC'
B='US.ABC270115C10000'
T=datetime(2026,12,29,10,tzinfo=paper.NY).timestamp()
spec={A:dict(kind='stock',currency='USD',authorized=True),
      B:dict(kind='option',currency='USD',authorized=True,owner=A,adjusted=False)}

def snap(t,a=9,b=.18):
    rows=[]
    for k,v in [(A,a),(B,b)]:
        if v is None:
            continue
        rows.append(dict(code=k,bid_price=v,ask_price=v,bid_vol=10,ask_vol=10,
                         suspension=False,option_valid=k==B,stock_owner=A,
                         option_contract_multiplier=100,option_contract_size=100,
                         strike_time='2027-01-15',update_time=datetime.fromtimestamp(t,paper.NY).strftime('%Y-%m-%d %H:%M:%S')))
    return dict(status='connected',updated=t,quotes=rows)

def vote(k,t):
    return dict(meeting_id='meeting_'+str(int(t)),mode='PAPER_ONLY',action='BUY',
                code=k,issued=t,votes=dict.fromkeys(paper.ROLES,'APPROVE'))

class Local(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'test.db'

    def run_at(self,t,meeting=None,data=None):
        return paper.run(self.path,data or snap(t),spec,meeting,t)

    def both(self):
        self.run_at(T,vote(A,T))
        return self.run_at(T+900,vote(B,T+900))

    def test_both(self):
        s=self.both()
        self.assertEqual((s['cash'],s['equity']),(262.92,297.84))
        self.assertEqual(s['positions'][B]['qty'],1)
        s=self.run_at(T+960,None,snap(T+960,8,.22))
        self.assertFalse(s['positions'])
        self.assertEqual(s['cash'],299.83)
        self.assertIn('TARGET',s['events'][-1]['message'])
        self.assertIn('STOP',s['events'][-2]['message'])

    def test_partial(self):
        self.both()
        s=self.run_at(T+960,None,snap(T+960,None,.10))
        self.assertIsNone(s['equity'])
        self.assertEqual(list(s['positions']),[A])
        self.assertEqual(s['missing'],[A])

    def test_floor(self):
        s=self.both()
        s['cents']=20000
        paper.cycle(s,snap(T+960),spec,None,T+960)
        self.assertTrue(s['halt'])
        self.assertFalse(s['positions'])
        paper.cycle(s,snap(T+1800),spec,vote(A,T+1800),T+1800)
        self.assertFalse(s['positions'])

    def test_replay(self):
        self.run_at(T,vote(A,T))
        self.run_at(T+60,None,snap(T+60,7))
        self.assertFalse(self.run_at(T+900,vote(A,T))['positions'])

    def test_cadence(self):
        self.run_at(T,vote(A,T))
        self.assertNotIn(B,self.run_at(T+899,vote(B,T+899))['positions'])

    def test_invalid(self):
        for patch in [dict(option_contract_multiplier=10),dict(stock_owner='US.BAD'),
                      dict(strike_time='2026-12-29'),dict(bid_price=float('nan')),
                      dict(ask_price=.21),dict(bid_price=.10),dict(suspension=True),
                      dict(update_time='2026-12-29 10:00:01'),dict(bid_vol=0)]:
            d=snap(T)
            d['quotes'][1].update(patch)
            self.assertFalse(paper.cycle(paper.initial(),d,spec,vote(B,T),T)['positions'],patch)

    def test_bad_vote(self):
        for patch in [dict(mode='REVIEW_ONLY'),dict(votes={}),dict(issued=T+1),
                      dict(issued=T-901),dict(code='US.X'),dict(action='SELL'),
                      dict(votes={**vote(A,T)['votes'],'cro':'DENY'})]:
            self.assertFalse(paper.cycle(paper.initial(),snap(T),spec,{**vote(A,T),**patch},T)['positions'])

    def test_reject_stale(self):
        for d in [snap(T-91),dict(snap(T),status='disconnected'),dict(snap(T),quotes=snap(T)['quotes']*2)]:
            self.assertFalse(paper.cycle(paper.initial(),d,spec,vote(A,T),T)['positions'])

    def test_no_permission(self):
        self.assertFalse(paper.cycle(paper.initial(),snap(T),{},vote(A,T),T)['positions'])

    def test_rollback(self):
        self.run_at(T,vote(A,T))
        with self.assertRaises(ValueError):
            self.run_at(T,vote(B,T))
        self.assertEqual(self.run_at(T+1)['cash'],281.46)

    def test_expiry(self):
        self.both()
        t=datetime(2027,1,15,10,tzinfo=paper.NY).timestamp()
        s=self.run_at(t)
        self.assertNotIn(B,s['positions'])
        self.assertIn('EXPIRY',s['events'][-1]['message'])

    def test_expired_no_settlement(self):
        self.both()
        t=datetime(2027,1,18,10,tzinfo=paper.NY).timestamp()
        s=self.run_at(t)
        self.assertIn(B,s['positions'])
        self.assertIsNone(s['equity'])

    def test_exit_liquidity(self):
        self.run_at(T,vote(A,T))
        d=snap(T+60,7)
        d['quotes'][0]['bid_vol']=1
        self.assertIn(A,self.run_at(T+60,None,d)['positions'])

    def test_bridge(self):
        import bridge_v7 as bridge
        from unittest.mock import Mock,patch
        q,t=Mock(),Mock()
        frame=Mock()
        frame.to_dict.return_value=snap(T)['quotes']
        q.get_market_snapshot.return_value=(0,frame)
        t.get_acc_list.return_value=(1,None)
        with patch.object(bridge,'LOCAL',self.path.parent),patch.object(bridge,'STATE',{}),patch.object(bridge,'SYMBOLS',[A,B]):
            bridge.poll(q,t,[])
            self.assertEqual(bridge.snapshot()['accounts'],{})
            self.assertEqual(bridge.snapshot()['quotes'],snap(T)['quotes'])
            self.assertEqual([x[0] for x in t.method_calls],['get_acc_list'])

    def test_http(self):
        import bridge_v7 as b
        import threading
        import http.client
        from unittest.mock import patch
        with b.ThreadingHTTPServer((b.HOST,0),b.Handler) as server,patch.object(b,'PORT',server.server_port):
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                for path,headers,status in [('/',{},404),('/'+b.TOKEN,{},200),
                    ('/'+b.TOKEN+'/data',{},200),('/'+b.TOKEN,{'Host':'evil.invalid'},403),
                    ('/'+b.TOKEN,{'Sec-Fetch-Site':'cross-site'},403)]:
                    client=http.client.HTTPConnection(b.HOST,b.PORT,timeout=2)
                    client.request('GET',path,headers=headers)
                    response=client.getresponse()
                    self.assertEqual(response.status,status)
                    response.read()
                    client.close()
            finally:
                server.shutdown()
                thread.join()
