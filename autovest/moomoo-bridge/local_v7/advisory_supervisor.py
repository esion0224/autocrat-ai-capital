"""Managed local advisory child; no cloud, broker calls or automatic downloads.

The child only gets the existing local config/ledger paths. The stdin pipe is
a parent-lifetime lease; closing it interrupts a child even on watchdog exit.
Only the advisory child is recycled on model failures.
"""
import subprocess
import sys
import threading
import time
from pathlib import Path
from datetime import datetime
import model_router

ROOT=Path(__file__).resolve().parent
CHILD_LIMIT=270
RECOVERY_DELAY=120
MAX_FAILURES=3

def engine_ready(state,now):
    s=state.get('scheduler') or {}
    health=(state.get('service_health') or {}).get('paper') or {}
    try:
        stamp=datetime.fromisoformat(s['last_run'])
        age=now-stamp.timestamp() if stamp.tzinfo else -1
    except (KeyError,TypeError,ValueError,OverflowError):
        return False
    return (s.get('mode')=='LOCAL_PAPER' and s.get('startup_audit_verified') is True
            and s.get('status') not in ('AUDIT_HALT','RECOVERING','CLOCK_ROLLBACK')
            and health.get('state') in ('CHECKING','WAITING') and 0<=age<=90
            and bool((state.get('office') or {}).get('latest')))

class ManagedAdvisory:
    def __init__(self,home,health,snapshot,*,popen=subprocess.Popen,clock=time.monotonic,wall=time.time):
        self.home=Path(home);self.health=health;self.snapshot=snapshot
        self.popen=popen;self.clock=clock;self.wall=wall
        self.stop=threading.Event();self.thread=None;self.child=None
        self.started=0;self.retry_at=0;self.failures=0

    def mark(self,phase):
        self.health.mark('advisory',phase)

    def launch(self):
        cmd=[sys.executable,str(ROOT/'model_router.py'),'--managed-once',
             '--ledger',str(self.home/'paper.sqlite'),'--notes',str(self.home/'advisory.sqlite'),
             '--config',str(self.home/'local_ai.json')]
        self.child=self.popen(cmd,cwd=ROOT,stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.started=self.clock()

    def reap(self):
        child=self.child
        if child is None:return
        # Closing the parent's exclusive pipe interrupts the guardian in the child.
        try:
            if child.stdin is not None:child.stdin.close()
        except OSError:pass
        try:child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.terminate()
            try:child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill();child.wait(timeout=2)
        self.child=None

    def fault(self):
        self.failures+=1
        self.retry_at=self.clock()+RECOVERY_DELAY
        self.mark('ADVISORY_RESTART_LIMIT' if self.failures>=MAX_FAILURES else 'ADVISORY_RECOVERING')

    def read_config(self):
        path=self.home/'local_ai.json'
        if not path.exists():return {}
        import json
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):raise ValueError('Invalid config')
        return data

    def step(self):
        if self.stop.is_set():self.reap();self.mark('ADVISORY_STOPPED');return
        state=self.snapshot()
        if not engine_ready(state,self.wall()):
            self.reap();self.mark('ADVISORY_WAIT_ENGINE');return
        try:
            raw=self.read_config();cfg=model_router.config(raw)
        except (OSError,ValueError,TypeError):
            self.reap();self.mark('ADVISORY_CONFIG_ERROR');return
        if not cfg:
            self.reap();self.mark('ADVISORY_DISABLED');return
        if self.child is not None:
            code=self.child.poll()
            if code is None:
                if self.clock()-self.started>=CHILD_LIMIT:
                    self.reap();self.fault()
                else:self.mark('ADVISORY_CHILD_RUNNING')
                return
            self.reap()
            if code!=0:self.fault();return
            self.failures=0
        if self.failures>=MAX_FAILURES:
            self.mark('ADVISORY_RESTART_LIMIT');return
        if self.clock()<self.retry_at:
            self.mark('ADVISORY_RECOVERING');return
        meeting=state['office']['latest']
        view=model_router.queue_view(self.home/'advisory.sqlite',meeting,self.home/'paper.sqlite',raw,self.wall())
        queue=view['queue'];states={r['state'] for r in queue['rows']}
        if queue.get('meeting_id')!=meeting['meeting_id'] or view['status']=='ADVISORY_UNAVAILABLE':
            self.mark('ADVISORY_WAIT_ENGINE');return
        if 'RUNNING' in states:self.mark('ADVISORY_WAIT_REQUEST');return
        if 'COOLDOWN' in states:self.mark('ADVISORY_COOLDOWN');return
        if 'NOT_STARTED' not in states:
            self.mark('ADVISORY_BUDGET' if 'BUDGET_BLOCKED' in states else 'ADVISORY_IDLE');return
        self.launch();self.mark('ADVISORY_CHILD_RUNNING')

    def run(self):
        try:
            while not self.stop.is_set():
                try:self.step()
                except Exception:
                    # No exceptions, prompts, paths or credentials in public status.
                    try:self.reap()
                    except Exception:pass
                    self.fault()
                self.stop.wait(2)
        finally:
            try:self.reap()
            finally:self.mark('ADVISORY_STOPPED')

    def start(self):
        if self.thread is not None:raise RuntimeError('Already started')
        self.health.enable('advisory',20)
        self.thread=threading.Thread(target=self.run,name='local-advisory-supervisor',daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread is not None:self.thread.join(timeout=9)
