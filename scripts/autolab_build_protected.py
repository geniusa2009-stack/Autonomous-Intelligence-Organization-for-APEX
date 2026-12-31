"""Build the Autolab protected case file (run once; the output is committed and hash-pinned in gate.py).

The phrase templates, event patterns and connectors below exist ONLY in this script. Nothing under
apex_one/ imports it, so the search, the detectors and the diagnostics never see this wording; only
apex_one/lab/autolab/gate.py reads the generated file, and it returns aggregate scores only.

    .venv/bin/python scripts/autolab_build_protected.py
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apex_one.lab.autolab.tasks import assemble  # noqa: E402

TEMPLATES = {
    "DEADLINE": {"en": ["the closing date for applications is {D}", "we accept applications until {D}",
                        "your application has to reach us by {D}", "the last day for submissions is {D}"],
                 "ar": ["يغلق باب التقديم {D}", "آخر يوم لاستلام الطلبات {D}"]},
    "OPEN": {"en": ["the application cycle launches on {D}", "registration opens {D}"], "ar": ["يفتح باب التقديم {D}"]},
    "DECISION": {"en": ["successful candidates hear back by {D}", "the selection committee announces results on {D}"],
                 "ar": ["تصدر القرارات {D}"]},
    "START": {"en": ["the fellowship commences {D}"], "ar": ["تنطلق المنحة {D}"]},
    "INTERVIEW": {"en": ["the interview round runs on {D}"]},
    "EXTENSION": {"en": ["the closing date, originally {D0}, is now {D}", "we have pushed the deadline from {D0} to {D}"],
                  "ar": ["تم تأجيل آخر موعد من {D0} إلى {D}"]},
    "FEE": {"en": ["a non-refundable application fee of {M} applies", "applying costs {M}"],
            "ar": ["تبلغ رسوم التقديم {M}"]},
    "DEPOSIT": {"en": ["confirming your seat requires a {M} deposit"]},
    "DEPOSIT_DUE": {"en": ["the scholarship acceptance form is due {D}"]},
}
PATTERNS = [["DEADLINE"], ["DECISION", "OPEN", "DEADLINE"], ["EXTENSION", "START"], ["INTERVIEW", "DEADLINE", "DECISION"],
            ["DEPOSIT", "DEADLINE", "FEE"], ["DEPOSIT_DUE", "DEADLINE"], ["FEE", "DEPOSIT"], ["DECISION"],
            ["OPEN", "DEADLINE"], ["DEADLINE", "DECISION"], ["FEE"], ["START", "DECISION"]]
CONNECTORS = {"en": [", but ", "; however, ", " — "], "ar": ["، ثم "]}


def build(n: int = 400, seed: int = 20270101) -> list[dict]:
    rng = random.Random(f"protected:{seed}")
    out = []
    while len(out) < n:
        lang = "ar" if rng.random() < 0.25 else "en"
        c = assemble(rng.choice(PATTERNS), TEMPLATES, CONNECTORS, lang, rng, "protected")
        if c is not None:
            out.append(c.to_json())
    return out


if __name__ == "__main__":
    path = ROOT / "apex_one/lab/autolab/protected/cases.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(path)
