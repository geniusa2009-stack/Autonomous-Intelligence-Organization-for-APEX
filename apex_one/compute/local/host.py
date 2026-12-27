"""What this machine can spare right now, on Linux and macOS, and a cooperative gate for browser work.

`resources.py` admits local models. This module answers the smaller question the document pipeline asks before it
opens a browser: is there room for one more renderer? Readings come from the operating system (psutil, and the kernel's
own memory-pressure level on macOS); nothing is estimated and nothing belonging to another project is ever touched. When
the machine is under critical pressure the gate waits, for a bounded time, and then refuses with `HostBusy`."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import psutil

GB = 1e9
PRESSURE = {1: "normal", 2: "warning", 4: "critical"}        # kern.memorystatus_vm_pressure_level
MIN_DISK_GB = 2.0
RENDER_PEAK_GB = 0.6         # one Chromium plus the worker (measured peaks are recorded with every composition)


class HostBusy(RuntimeError):
    """The machine stayed under critical pressure for the whole waiting time."""


@dataclass(frozen=True)
class HostState:
    platform: str
    cpus: int
    load_per_cpu: float
    total_gb: float
    available_gb: float
    swap_used_gb: float
    pressure: str
    disk_free_gb: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def can_render(self) -> bool:
        return self.pressure != "critical" and self.disk_free_gb >= MIN_DISK_GB

    @property
    def workers(self) -> int:
        """Renderers that fit now: one, or two when memory, CPU and pressure all show real headroom."""
        roomy = self.pressure == "normal" and self.available_gb >= 4 * RENDER_PEAK_GB + 2 and self.load_per_cpu < 0.5
        return 2 if roomy else 1


def _pressure(available: float, total: float) -> str:
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"], capture_output=True,
                                 text=True, timeout=5).stdout.strip()
            return PRESSURE.get(int(out), "warning")
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    share = available / total if total else 0.0
    return "critical" if share < 0.05 else "warning" if share < 0.12 else "normal"


def host_state(path: Path | str = ".") -> HostState:
    vm, cpus = psutil.virtual_memory(), psutil.cpu_count() or 1
    return HostState(platform=sys.platform, cpus=cpus, load_per_cpu=round(os.getloadavg()[0] / cpus, 2),
                     total_gb=round(vm.total / GB, 2), available_gb=round(vm.available / GB, 2),
                     swap_used_gb=round(psutil.swap_memory().used / GB, 2),
                     pressure=_pressure(vm.available, vm.total),
                     disk_free_gb=round(psutil.disk_usage(str(path)).free / GB, 1))


def wait_for_room(*, timeout_s: float = 120.0, poll_s: float = 5.0, probe: Callable[[], HostState] = host_state,
                  sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Return once a renderer may start. Waits while pressure is critical; never longer than `timeout_s`."""
    waited = 0.0
    while True:
        st = probe()
        if st.can_render:
            return {"waited_s": round(waited, 1), "state": st.as_dict()}
        if waited >= timeout_s:
            raise HostBusy(f"no room to render after {waited:.0f} s: pressure {st.pressure}, "
                           f"disk {st.disk_free_gb} GB free")
        sleep(poll_s)
        waited += poll_s


@contextlib.contextmanager
def render_slot(lock_path: Path, *, timeout_s: float = 600.0) -> Iterator[None]:
    """One composition renderer at a time across processes of this user (an advisory lock, freed on exit or crash)."""
    import fcntl

    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as fh:
        end = time.monotonic() + timeout_s
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > end:
                    raise HostBusy("another composition renderer kept the slot") from None
                time.sleep(0.25)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


class Meter:
    """Measured cost of a block of work: wall time, CPU time and the peak resident memory of this process and its
    children (Chromium), sampled every 100 ms. Shared pages are counted once per process, so the peak is an upper bound."""

    def __init__(self, interval_s: float = 0.1):
        self.interval, self.peak, self.browsers = interval_s, 0, 0
        self._cpu: dict[int, float] = {}
        self._stop = threading.Event()
        self._me = psutil.Process()

    def _sample(self) -> None:
        total = chromes = 0
        for p in [self._me, *self._me.children(recursive=True)]:
            with contextlib.suppress(psutil.Error):
                total += p.memory_info().rss
                t = p.cpu_times()
                self._cpu[p.pid] = t.user + t.system
                chromes += "chrom" in p.name().lower() and "--type=" not in " ".join(p.cmdline()[:3])
        self.peak, self.browsers = max(self.peak, total), max(self.browsers, chromes)

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            self._sample()

    def __enter__(self) -> Meter:
        self._sample()
        self._base = dict(self._cpu)
        self._t0 = time.perf_counter()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.wall = time.perf_counter() - self._t0
        self._stop.set()
        self._thread.join()
        self._sample()

    def as_dict(self) -> dict[str, float]:
        cpu = sum(v - self._base.get(k, 0.0) for k, v in self._cpu.items())
        return {"wall_s": round(self.wall, 2), "cpu_s": round(cpu, 2), "peak_rss_gb": round(self.peak / GB, 3),
                "browsers": self.browsers}
