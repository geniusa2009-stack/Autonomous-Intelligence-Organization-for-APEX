"""Build the Autolab v2 FRESH evaluation file (run once; the output is committed and hash-pinned in gate_v2.py).

Fresh families: wording, event patterns and connectors written for v2 only. They appear nowhere else in the
repository: not in train/dev (tasks.py), not in the v1 protected set (autolab_build_protected.py, whose cases
were inspected during v1 development and are therefore NOT used as fresh evidence). Nothing under apex_one/
imports this script; only gate_v2.py reads its output, and it returns aggregate scores only.

Besides each case, the file stores semantic-preserving twins of the same scenario:
  shuffle  dates (and amounts) reassigned among the events; the answer follows its event
  reorder  the events' clauses in a different order
  absent   per field: the answering event removed, so the correct answer is "none"
These are built with the fixed operators in metamorphic.py and frozen here; the gate never generates tests.

    .venv/bin/python scripts/autolab_build_fresh_v2.py
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apex_one.lab.autolab import metamorphic as M  # noqa: E402
from apex_one.lab.autolab import scenario as SC  # noqa: E402

TEMPLATES = {
    "DEADLINE": {"en": ["entries will be accepted through {D}", "the portal stops taking applications on {D}",
                        "make sure your file is complete before {D}", "the cut-off for applying is {D}"],
                 "ar": ["تُقبل الطلبات حتى {D}", "الموعد الأخير لإرسال الطلب {D}"]},
    "OPEN": {"en": ["the call for applications goes live {D}", "the form becomes available on {D}"],
             "ar": ["يتاح النموذج {D}"]},
    "DECISION": {"en": ["outcomes are emailed on {D}", "the panel publishes its choices on {D}"],
                 "ar": ["يُبلَّغ المتقدمون بالنتيجة {D}"]},
    "START": {"en": ["the first term begins {D}", "students arrive on campus {D}"], "ar": ["يبدأ الفصل الأول {D}"]},
    "INTERVIEW": {"en": ["candidates are interviewed online on {D}", "the interview day is {D}"],
                  "ar": ["تُجرى المقابلات {D}"]},
    "EXTENSION": {"en": ["the cut-off was moved from {D0} to {D}"], "ar": ["أُرجئ الموعد الأخير من {D0} إلى {D}"]},
    "FEE": {"en": ["submitting an application costs {M}", "an application fee of {M} is charged"],
            "ar": ["رسم التقديم {M}"]},
    "DEPOSIT": {"en": ["a {M} deposit is needed to hold your place", "the seat deposit amounts to {M}"],
                "ar": ["العربون المطلوب {M}"]},
    "DEPOSIT_DUE": {"en": ["the seat deposit must be paid by {D}"]},
}
PATTERNS = [["DEADLINE"], ["INTERVIEW", "DEADLINE"], ["DEADLINE", "START"], ["START", "DECISION", "DEADLINE"],
            ["FEE", "DEPOSIT"], ["DEPOSIT", "FEE"], ["DEPOSIT"], ["EXTENSION", "INTERVIEW"], ["OPEN", "DECISION"],
            ["DEADLINE", "FEE", "DEPOSIT"], ["INTERVIEW"], ["START"], ["DECISION", "INTERVIEW", "START"],
            ["DEPOSIT_DUE", "DEPOSIT"], ["OPEN", "DEADLINE", "INTERVIEW"]]
CONNECTORS = {"en": [". Also, ", "; in addition, ", " (and ", ", plus "], "ar": [" كما ", "؛ "]}
FRESH_POOLS = {"fresh": (TEMPLATES, PATTERNS, CONNECTORS)}


def _twin(op: str, s, seed: str, field: str):
    t = M.apply([op], s, seed, field)
    if t is None or sum(1 for e in t.events if e in SC.FIELDS[field]) > 1:
        return None
    c = SC.render(t, FRESH_POOLS)
    return c.to_json() if c else None


def build(n: int = 600, seed: int = 20271231) -> dict:
    rng = random.Random(f"fresh-v2:{seed}")
    cases, shuffle, reorder, absent = [], [], [], {f: [] for f in SC.FIELDS}
    while len(cases) < n:
        s = SC.sample("fresh", rng, pools=FRESH_POOLS)
        s.pool = "fresh"
        c = SC.render(s, FRESH_POOLS)
        if c is None:
            continue
        c.split = "fresh_v2"
        cases.append({**c.to_json(), "gold": c.gold})
        k = f"{seed}:{len(cases)}"
        shuffle.append(_twin("shuffle_values", s, k, "deadline"))
        reorder.append(_twin("reorder_events", s, k, "deadline"))
        for f in SC.FIELDS:
            absent[f].append(_twin("drop_target", s, k, f) if c.gold[f] is not None else None)
    return {"version": 2, "cases": cases, "twins": {"shuffle": shuffle, "reorder": reorder}, "absent": absent}


if __name__ == "__main__":
    path = ROOT / "apex_one/lab/autolab/protected/fresh_v2.json"
    path.write_text(json.dumps(build(), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(path)
