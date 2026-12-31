"""Reproducibility instruments for the research runner.

`lockstep` drives two runners one step at a time and compares their complete serialised state after every
step, reporting the first step where they differ and which fields differ. Comparing the fast execution path
(live objects kept between steps) with `rebuild_each_step=True` (every object re-created from the JSON state
after each step, i.e. a resume at every step) tests resume equivalence at EVERY step, not just at a few
interruption points.

`fingerprint` hashes a finished library so two runs can be compared cheaply.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from apex_one.lab.autolab.runner import Runner


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=list)


def _diff(a, b, path="") -> list[str]:
    if type(a) is not type(b):
        return [f"{path}: type {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: missing on one side")
            elif _canon(a[k]) != _canon(b[k]):
                out.extend(_diff(a[k], b[k], f"{path}.{k}"))
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        for i, (x, y) in enumerate(zip(a, b)):
            if _canon(x) != _canon(y):
                return _diff(x, y, f"{path}[{i}]")
        return []
    return [] if a == b else [f"{path}: {str(a)[:80]} != {str(b)[:80]}"]


def _norm_state(st: dict | None) -> dict | None:
    if st is None:
        return None
    st = json.loads(_canon(st))
    st.pop("cpu_s", None)
    st.pop("started", None)
    return st


def _signature(r: Runner) -> str:
    if r.state is None:
        return f"idle:{len(r.lib['cycles'])}"
    lv = r._live
    if lv is None:
        st = r.state
        return _canon([st["cycle"], st["phase"], st["ev"]["used"], st["ev"]["best"], st["cegis"] and st["cegis"]["cur"],
                       st["cegis"] and st["cegis"]["rng"][1][:4]])
    ev, cs = lv["ev"], lv["cs"]
    return _canon([r.state["cycle"], r.state["phase"], ev.used, list(ev.best) if ev.best else None,
                   cs and cs.cur, cs and list(cs.rng[1][:4])])


def lockstep(dir_a: Path, dir_b: Path, cycles: int, max_steps: int = 10 ** 6, full_every: int = 250, **kw) -> dict:
    """Runner A = fast path, runner B = rebuild_each_step (a resume after every step). Same seed, data and
    budget. A cheap signature is compared after every step, the full state every `full_every` steps and at
    every cycle boundary; the first difference is reported with the differing fields."""
    a = Runner(dir_a, **kw)
    b = Runner(dir_b, rebuild_each_step=True, **kw)
    t_a = t_b = 0.0
    for step in range(max_steps):
        if len(a.lib["cycles"]) >= cycles and a.state is None:
            return {"equivalent": True, "steps_compared": step, "cycles": len(a.lib["cycles"]),
                    "cpu_fast_s": round(t_a, 2), "cpu_rebuild_s": round(t_b, 2),
                    "library_fingerprint": fingerprint(a.lib)}
        t0 = time.process_time()
        more_a = a.advance()
        t_a += time.process_time() - t0
        t0 = time.process_time()
        more_b = b.advance()
        t_b += time.process_time() - t0
        if not (more_a or more_b):
            return {"equivalent": True, "steps_compared": step, "cycles": len(a.lib["cycles"]),
                    "cpu_fast_s": round(t_a, 2), "cpu_rebuild_s": round(t_b, 2), "note": "no objective left",
                    "library_fingerprint": fingerprint(a.lib)}
        boundary = a.state is None or b.state is None
        if _signature(a) == _signature(b) and not boundary and step % full_every:
            continue
        a._sync()
        b._sync()
        sa, sb = _norm_state(a.state), _norm_state(b.state)
        la, lb = json.loads(_canon(a.lib)), json.loads(_canon(b.lib))
        for c in la["cycles"] + lb["cycles"]:
            c.pop("cpu_s", None)
        if _canon(sa) != _canon(sb) or _canon(la) != _canon(lb):
            return {"equivalent": False, "first_divergent_step": step,
                    "cycle": (sa or {}).get("cycle"), "phase": (sa or {}).get("phase"),
                    "state_diff": _diff(sa, sb, "state")[:8], "library_diff": _diff(la, lb, "lib")[:8]}
    return {"equivalent": None, "steps_compared": max_steps, "note": "step limit reached"}


def fingerprint(lib: dict) -> str:
    core = [(p["task"], p["program"], p["status"]) for p in lib["programs"]]
    return hashlib.sha256(_canon([core, lib.get("edit_log"), lib.get("policy")]).encode()).hexdigest()[:16]
