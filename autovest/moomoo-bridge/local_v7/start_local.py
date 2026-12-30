"""Foreground supervisor. Offline by default. No Windows startup registration."""
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def available():
    try:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',8768))
        return True
    except OSError:
        return False


def supervise(run=subprocess.call,can_bind=available,sleep=time.sleep):
    for attempt in range(4):
        if not can_bind():
            print('Local port 8768 busy. No second instance was started.')
            return 2
        command=[sys.executable,str(ROOT/'bridge_v7.py')]
        result=run(command,cwd=ROOT)
        if result==0 or result in (-2,130,3221225786,-1073741510):
            return 0
        if attempt<3:
            delay=(5,15,45)[attempt]
            print('Local service exited. Retrying in',delay,'seconds. Ctrl+C stops.')
            sleep(delay)
    print('Restart limit reached. Check the preceding error.')
    return 1


if __name__=='__main__':
    try:
        raise SystemExit(supervise())
    except KeyboardInterrupt:
        raise SystemExit(0)
