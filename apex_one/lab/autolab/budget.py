"""Exact equal-CPU budgets (AutoLab v4; replaces v3's affine prediction, KNOWN_ISSUES #56).

A `Clock` is shared by every meter of one research run: each charge asks `ok(n)`. It refuses once the run's CPU
time passes `cap_s`, or once the shared count would pass `stop_at`. When the cap refuses, the count reached is
recorded in `stop_point`; a replay with `stop_at=stop_point` and no cap refuses at the same charge, so a CPU-capped
run is reproducible from one integer although CPU time is not.
"""

from __future__ import annotations

import time


class Clock:
    def __init__(self, cap_s: float | None = None, stop_at: int | None = None):
        self.cap_s, self.stop_at = cap_s, stop_at
        self.t0 = time.process_time()
        self.count = 0
        self.tripped = False
        self.stop_point: int | None = None
        self.reason: str | None = None
        self.trip_cpu_s: float | None = None      # CPU when the cap refused: the search's own CPU

    def ok(self, n: int) -> bool:
        if self.tripped:
            return False
        new = self.count + n
        if self.stop_at is not None and new > self.stop_at:
            self.tripped, self.stop_point, self.reason = True, self.count, "stop_at"
            self.trip_cpu_s = round(time.process_time() - self.t0, 4)
            return False
        if self.cap_s is not None and time.process_time() - self.t0 > self.cap_s:
            self.tripped, self.stop_point, self.reason = True, self.count, "cpu_cap"
            self.trip_cpu_s = round(time.process_time() - self.t0, 4)
            return False
        self.count = new
        return True

    def to_json(self) -> dict:
        return {"cap_s": self.cap_s, "stop_at": self.stop_at, "count": self.count, "tripped": self.tripped,
                "stop_point": self.stop_point, "reason": self.reason, "search_cpu_s": self.trip_cpu_s,
                "cpu_s": round(time.process_time() - self.t0, 3)}
