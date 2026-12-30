"""Synthetic end-to-end scheduler/transaction recovery demonstration."""
import json
import tempfile
from pathlib import Path
import runtime
from test_local import T,spec,snap
from test_committee import config

def main():
    with tempfile.TemporaryDirectory(prefix='autovest-v72-demo-') as root:
        path=Path(root)/'simulation.sqlite'
        mode='SYNTHETIC_DEMO'
        runtime.startup(path,mode,T)
        ticks=[]
        def run(t,q):
            result=runtime.run_tick(path,dict(q,synthetic_demo=True),spec,config(t),mode=mode,now=t)
            ticks.append(dict(at=runtime.utc(t),status=result['scheduler']['status'],
                              missed_slots=result['scheduler']['missed_slots'],
                              buys=result['report']['buys'],sells=result['report']['sells'],
                              equity_usd=result['paper']['equity']))
            return result
        run(T,snap(T,b=None))
        run(T+20,snap(T+20,b=None))
        # Reopen same database after simulated restart.
        runtime.startup(path,mode,T+60)
        run(T+60,snap(T+60,a=8,b=None))
        run(T+900,snap(T+900,a=None,b=.18))
        last=run(T+960,snap(T+960,a=None,b=.22))
        print(json.dumps(dict(warning='SYNTHETIC FIXTURE; NOT A REAL INVESTMENT RETURN',
              ticks=ticks,audit=runtime.inspect(path),report=last['report'],
              events=last['paper']['events']),ensure_ascii=False,indent=2))
if __name__=='__main__': main()
