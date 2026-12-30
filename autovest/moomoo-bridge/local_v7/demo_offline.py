"""Offline synthetic demo: temporary ledger, no OpenD, no network."""
import json,tempfile
from pathlib import Path
import paper
from test_local import T,A,B,spec,snap
from test_committee import config
from reports import report

def main():
    with tempfile.TemporaryDirectory(prefix='autovest-demo-') as tmp:
        ledger=Path(tmp)/'demo.sqlite'
        scenarios=[(T,snap(T,b=None)),(T+60,snap(T+60,a=8,b=None)),
                   (T+900,snap(T+900,a=None,b=.18)),(T+960,snap(T+960,a=None,b=.22))]
        for now,raw in scenarios:
            data=dict(raw,synthetic_demo=True)
            result=paper.run(ledger,data,spec,now=now,committee_config=config(now))
        print(json.dumps({'warning':'SYNTHETIC DATA ONLY; TEMPORARY PAPER LEDGER','report':report(result,now),
          'events':result['events'],'committee':result['committee']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
