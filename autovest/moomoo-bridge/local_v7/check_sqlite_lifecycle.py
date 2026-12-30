"""Run the full test suite and fail if any SQLite handle wasn't explicitly closed.
Windows cannot remove an open SQLite file; POSIX often hides this defect.
No user ledger is opened by the test suite. No connection paths are printed.
"""
import itertools
import sqlite3
import threading
import unittest
from pathlib import Path

def main():
    original=sqlite3.connect
    opened=set()
    serial=itertools.count()
    lock=threading.Lock()

    class Tracked(sqlite3.Connection):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            with lock:
                self._handle_serial=next(serial)
                opened.add(self._handle_serial)
        def close(self):
            super().close()
            with lock:
                opened.discard(self._handle_serial)

    def connect(*args,**kwargs):
        if 'factory' in kwargs or len(args)>=6:
            raise AssertionError('Unexpected SQLite connection factory in lifecycle test')
        return original(*args,factory=Tracked,**kwargs)

    sqlite3.connect=connect
    try:
        root=Path(__file__).resolve().parent
        suite=unittest.defaultTestLoader.discover(str(root),pattern='test_*.py')
        result=unittest.TextTestRunner(verbosity=1).run(suite)
    finally:
        sqlite3.connect=original
    with lock:remaining=len(opened)
    if remaining:
        print('FAIL: SQLite handles not explicitly closed:',remaining,flush=True)
    else:
        print('PASS: all SQLite handles explicitly closed',flush=True)
    return 0 if result.wasSuccessful() and remaining==0 else 1

if __name__=='__main__':raise SystemExit(main())
