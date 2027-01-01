"""Manual integration smoke: temporary home, no OpenD or model, no persistent account data.
Run after stopping any existing local instance; never attach to an existing service.
"""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import runtime

ROOT=Path(__file__).resolve().parent

def main():
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,HOME=tmp,USERPROFILE=tmp)
        with subprocess.Popen([sys.executable,str(ROOT/'bridge_v7.py'),'--no-browser'],
                              cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,env=env) as child:
            q=queue.Queue()
            def collect():
                for line in child.stdout:
                    q.put(line)
            threading.Thread(target=collect,daemon=True).start()
            try:
                url=None
                limit=time.monotonic()+10
                while time.monotonic()<limit:
                    if child.poll() is not None:
                        raise RuntimeError('Service failed to bind or start')
                    try: line=q.get(timeout=.2)
                    except queue.Empty: continue
                    if line.startswith('http://127.0.0.1:8768/'):
                        url=line.strip();break
                assert url,'No local startup URL'
                for _ in range(20):
                    with urllib.request.urlopen(url+'/data',timeout=3) as res:
                        data=json.load(res)
                    if data.get('scheduler') and data['service_health']['paper']['state']=='WAITING':
                        break
                    time.sleep(.1)
                assert data['source']=='OFFLINE' and not data['quotes'] and not data['accounts']
                assert data['service_health']['paper']['state']=='WAITING'
                assert 'quotes' not in data['service_health']
                assert data['scheduler']['mode']=='LOCAL_PAPER'
                assert data['daily_operations']['timezone']=='Asia/Singapore'
                assert len(data['daily_operations']['days'][0]['roster'])==14
                assert data['approvals']['pending_total']==0
                assert data['inbox']['scope']=='LOCAL_HISTORY_RECEIPTS_ONLY'
                assert data['inbox']['unread']==0
                with urllib.request.urlopen(url+'/status-export',timeout=3) as res:
                    exported=json.load(res)
                    assert 'attachment' in res.headers.get('Content-Disposition','')
                assert exported['schema']=='AUTOVEST_OPERATION_STATUS_V1'
                assert len(exported['roles'])==14 and 'accounts' not in exported
                with urllib.request.urlopen(url,timeout=3) as res:
                    assert 'service_health' in res.read().decode()
                try:
                    urllib.request.urlopen('http://127.0.0.1:8768/wrong/data',timeout=3)
                    raise AssertionError('Non-secret route accepted')
                except urllib.error.HTTPError as err:
                    assert err.code==404
                assert runtime.inspect(Path(tmp)/'.autovest-v7/paper.sqlite')['verified']
                print('PASS: isolated loopback HTTP, offline startup, heartbeat, access guard, verified ledger')
            finally:
                child.terminate()
                try: child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill();child.wait(timeout=5)
    proc=subprocess.run([sys.executable,'-c',
        'import bridge_v7 as b; from health_monitor import HealthMonitor; t=[0]; b.HEALTH=HealthMonitor(lambda:t[0]); b.HEALTH.enable("quotes",180); t[0]=181; b.watchdog_check()'],
        cwd=ROOT,capture_output=True,text=True,timeout=5)
    assert proc.returncode==75,proc.returncode
    print('PASS: isolated child watchdog exit 75')

if __name__=='__main__': main()
