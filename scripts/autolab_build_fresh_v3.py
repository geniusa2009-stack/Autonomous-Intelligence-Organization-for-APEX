"""Build the AutoLab v3 FRESH evaluation file (run once; committed and hash-pinned in gate_v3.py).

Third, independent wording: templates, event patterns and connectors written for v3 only. They appear nowhere
else in the repository: not in train/dev (tasks.py), the v1 protected set, or the v2 fresh set. v2's fresh data
was inspected while v2 results were analysed, so v3 treats it as development data.

Frozen twins per case, built with the fixed operators of metamorphic.py; the gate never generates tests:
  field-agnostic relations   shuffle_values, reorder_events, restyle_dates, restyle_money, change_case,
                             change_connectors
  per answered field         add_distractor (an event that does not answer the field)
  per answered field         absent (the answering event removed; the correct answer is "none")

Also a report-only real-source probe: one official page in the repository
(artifacts/real_sources/cncf-lfx-2027-term1/term-2027-01.md, CNCF's own repository at a pinned commit).
Labels come from its timeline table. No person has confirmed them (the real job is AWAITING_HUMAN), so the
probe never affects a verdict.

    .venv/bin/python scripts/autolab_build_fresh_v3.py
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apex_one.lab.autolab import metamorphic as M  # noqa: E402
from apex_one.lab.autolab import scenario as SC  # noqa: E402

V3_FIELDS = ("deadline", "decision", "fee", "deposit", "start", "interview")
TEMPLATES = {
    "DEADLINE": {"en": ["applications close at midnight on {D}", "your last chance to send the form is {D}",
                        "your submission window ends {D}", "we stop reviewing new files after {D}"],
                 "ar": ["ينتهي التقديم في {D}", "آخر فرصة للتقديم {D}"]},
    "OPEN": {"en": ["the application portal launches {D}", "you can begin applying from {D}"],
             "ar": ["يبدأ استقبال الطلبات {D}"]},
    "DECISION": {"en": ["admitted students are informed on {D}", "we release final results on {D}"],
                 "ar": ["تعلن النتائج النهائية {D}"]},
    "START": {"en": ["lectures commence {D}", "the first cohort arrives {D}"], "ar": ["تنطلق الدراسة {D}"]},
    "INTERVIEW": {"en": ["shortlisted candidates meet the panel on {D}", "video interviews are held on {D}"],
                  "ar": ["تعقد المقابلات {D}"]},
    "EXTENSION": {"en": ["the closing date has moved from {D0} to {D}"], "ar": ["مُدد الموعد النهائي من {D0} إلى {D}"]},
    "FEE": {"en": ["there is a processing fee of {M}", "each application carries a {M} charge"],
            "ar": ["رسوم معالجة الطلب {M}"]},
    "DEPOSIT": {"en": ["successful applicants remit a {M} enrolment deposit", "a {M} commitment deposit secures your seat"],
                "ar": ["دفعة تأكيد الحجز {M}"]},
    "DEPOSIT_DUE": {"en": ["the enrolment deposit is payable by {D}"]},
}
PATTERNS = [["OPEN", "DEADLINE", "DECISION", "START"], ["INTERVIEW", "DECISION"], ["FEE", "DEADLINE"],
            ["DEPOSIT", "DEPOSIT_DUE"], ["START", "INTERVIEW"], ["EXTENSION", "DECISION"], ["DEADLINE", "DEPOSIT", "FEE"],
            ["DECISION", "START"], ["INTERVIEW", "DEADLINE", "START"], ["FEE"], ["DEPOSIT"], ["START"],
            ["INTERVIEW", "OPEN"], ["DEADLINE", "INTERVIEW"], ["DEPOSIT_DUE", "DEADLINE", "FEE"], ["DEADLINE"],
            ["DECISION"], ["INTERVIEW"]]
CONNECTORS = {"en": [". Separately, ", "; note that ", " — and ", ". After that, "], "ar": [" ثم ", " وأيضاً "]}
POOLS = {"fresh3": (TEMPLATES, PATTERNS, CONNECTORS)}
AGNOSTIC = ("shuffle_values", "reorder_events", "restyle_dates", "restyle_money", "change_case", "change_connectors")
REAL_SOURCE = ROOT / "artifacts/real_sources/cncf-lfx-2027-term1/term-2027-01.md"
REAL_LABELS = {"deadline": "2027-02-16", "decision": "2027-03-03", "start": "2027-03-08", "fee": None,
               "deposit": None, "interview": None}


def _case(s):
    c = SC.render(s, POOLS)
    if c is None:
        return None
    return {**c.to_json(), "gold": {f: c.gold[f] for f in V3_FIELDS}}


def _twin(op, s, seed, field, base_text):
    t = M.apply([op], s, seed, field)
    if t is None or sum(1 for e in t.events if e in SC.FIELDS[field]) > 1:
        return None
    c = _case(t)
    return c if c is not None and c["text"] != base_text else None      # unchanged twins carry no test


def build(n: int = 500, seed: int = 20280315) -> dict:
    rng = random.Random(f"fresh-v3:{seed}")
    cases, twins = [], {op: [] for op in AGNOSTIC}
    distractor, absent = {f: [] for f in V3_FIELDS}, {f: [] for f in V3_FIELDS}
    while len(cases) < n:
        s = SC.sample("fresh3", rng, pools=POOLS)
        s.pool = "fresh3"
        c = _case(s)
        if c is None:
            continue
        c["split"] = "fresh_v3"
        cases.append(c)
        k = f"{seed}:{len(cases)}"
        for op in AGNOSTIC:
            twins[op].append(_twin(op, s, k, "deadline", c["text"]))
        for f in V3_FIELDS:
            answered = c["gold"][f] is not None
            distractor[f].append(_twin("add_distractor", s, k, f, c["text"]) if answered else None)
            absent[f].append(_twin("drop_target", s, k, f, c["text"]) if answered else None)
    raw = REAL_SOURCE.read_bytes()
    real = {"path": str(REAL_SOURCE.relative_to(ROOT)), "sha256": hashlib.sha256(raw).hexdigest(),
            "text": raw.decode("utf-8"), "labels": REAL_LABELS,
            "label_status": "from the official timeline table; not confirmed by a person"}
    return {"version": 3, "fields": list(V3_FIELDS), "cases": cases, "twins": twins, "distractor": distractor,
            "absent": absent, "real_source_probe": real}


if __name__ == "__main__":
    path = ROOT / "apex_one/lab/autolab/protected/fresh_v3.json"
    path.write_text(json.dumps(build(), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(path)
