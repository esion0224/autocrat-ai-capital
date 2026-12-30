"""Foreground supervisor. Offline by default. No Windows startup registration."""
import argparse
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


def supervise(run=subprocess.call,can_bind=available,sleep=time.sleep,*,flags=()):
    for attempt in range(4):
        if not can_bind():
            print('Local port 8768 busy. No second instance was started.')
            return 2
        command=[sys.executable,str(ROOT/'bridge_v7.py'),*flags]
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
        parser=argparse.ArgumentParser(description='Bounded local AUTOVEST supervisor')
        parser.add_argument('--connect-opend',action='store_true')
        parser.add_argument('--read-accounts',action='store_true')
        parser.add_argument('--no-browser',action='store_true')
        parser.add_argument('--local-advisory',action='store_true')
        args=parser.parse_args()
        if args.read_accounts and not args.connect_opend:
            parser.error('--read-accounts requires --connect-opend')
        flags=[name for name,on in (('--connect-opend',args.connect_opend),('--read-accounts',args.read_accounts),
                                    ('--no-browser',args.no_browser),('--local-advisory',args.local_advisory)) if on]
        raise SystemExit(supervise(flags=flags))
    except KeyboardInterrupt:
        raise SystemExit(0)
