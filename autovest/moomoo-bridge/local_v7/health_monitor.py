"""Process-local monotonic worker watchdog. No I/O, no brokerage operations."""
import threading
import time


class HealthMonitor:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.workers = {}

    def enable(self, name, timeout):
        if timeout <= 0:
            raise ValueError("Invalid timeout")
        with self.lock:
            self.workers[name] = (self.clock(), timeout, "STARTING")

    def mark(self, name, phase):
        with self.lock:
            if name in self.workers:
                _, timeout, previous = self.workers[name]
                if previous != "AUDIT_HALT":
                    self.workers[name] = (self.clock(), timeout, phase)

    def status(self):
        with self.lock:
            now = self.clock()
            out = {}
            for name, (beat, timeout, phase) in self.workers.items():
                age = now - beat
                # A disabled audit ledger is a terminal safety state, not a crash.
                state = phase if phase == "AUDIT_HALT" or 0 <= age <= timeout else "STALLED"
                out[name] = {"state": state, "phase": phase,
                             "age_seconds": round(max(0, age), 1),
                             "timeout_seconds": timeout}
            return out

    def stalled(self):
        return [name for name, status in self.status().items()
                if status["state"] == "STALLED"]
