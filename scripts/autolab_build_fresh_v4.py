"""Build the AutoLab v4 FRESH evaluation file (run once; committed and hash-pinned in gate_v4.py).

Protected acceptance data for the two v4 problem families. Autonomous research never reads it: only
`gate_v4.py` does, and only the experiment driver calls the gate, through a ledger.

cycle_year     Fourth, independent wording ("fresh4"): templates written for v4 only; none of their fragments
               appears in the development templates (families.py). It includes short ranges ("2026-27"), whose
               answer year is sometimes not a four-digit candidate at all: a representation limit the gate reports
               rather than hides.
fee_conflict   Source pairs rendered from the v3 fresh templates (gate-only wording since v3; never used by
               research), relation labels from the scenarios.

Also a report-only real-source probe for cycle_year: the two CNCF pages in artifacts/real_sources (the
programme operator's own repository, pinned commit), with the cycle_year labels of its sources.yaml.
No person has confirmed them, so the probe never affects a verdict.

    .venv/bin/python scripts/autolab_build_fresh_v4.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apex_one.lab.autolab import families as F  # noqa: E402
from apex_one.lab.autolab.tasks import candidates  # noqa: E402

CYCLE_TEMPLATES = {
    "CYCLE": {"en": ["enrolment for the incoming {Y} class is underway", "we welcome candidates who wish to begin in spring {Y}",
                     "the {Y}-{Y1} school year admits new scholars", "submissions for the {Y0}-{Y} selection season are welcome",
                     "this call concerns the group beginning {Y}", "candidates seeking matriculation in {Y} should read on",
                     "places in the {Y}-{YY1} session are limited", "the {Y0}-{YY} recruitment period has started"],
              "ar": ["التسجيل لعام {Y} متاح الآن", "يبدأ الفوج الجديد دراسته في {Y}"]},
    "DEADLINE": {"en": ["submit everything no later than 30 November {V}"], "ar": ["أرسل كل الأوراق قبل 30 نوفمبر {V}"]},
    "FOUNDED": {"en": ["our institute opened its doors in {V}"], "ar": ["افتتح المعهد أبوابه عام {V}"]},
    "COPYRIGHT": {"en": ["all material © {V} the institute"], "ar": ["كل المواد © {V} المعهد"]},
    "PAST": {"en": ["{V} saw twelve hundred applicants"], "ar": ["شهد عام {V} ألف متقدم"]},
    "UPDATED": {"en": ["information refreshed in {V}"], "ar": ["جرى تحديث المعلومات في {V}"]},
    "FUTURE": {"en": ["awards may be extended to {V}", "the grant term ends in {V}"], "ar": ["يمكن تمديد الجائزة إلى {V}"]},
}
CYCLE_CONNECTORS = {"en": [". Moreover, ", " | ", ". Please note that "], "ar": [". ", " كذلك "]}
REAL_DIR = ROOT / "artifacts/real_sources/cncf-lfx-2027-term1"


def _fill(tpl: str, y: int) -> str:
    return (tpl.replace("{YY1}", f"{(y + 1) % 100:02d}").replace("{YY}", f"{y % 100:02d}")
            .replace("{Y0}", str(y - 1)).replace("{Y1}", str(y + 1)).replace("{Y}", str(y)))


def cycle_case(rng: random.Random) -> dict | None:
    lang = "ar" if rng.random() < 0.25 else "en"
    y = rng.randrange(2026, 2034)
    events = rng.sample(F.DISTRACTORS, rng.randrange(1, 4))
    if rng.random() >= 0.2:
        events.insert(rng.randrange(len(events) + 1), "CYCLE")
    parts = []
    for ev in events:
        tpl = rng.choice(CYCLE_TEMPLATES[ev].get(lang) or CYCLE_TEMPLATES[ev]["en"])
        if ev == "CYCLE":
            parts.append(_fill(tpl, y))
        else:
            v = F._distractor_year(ev, y, rng)
            if v == y:
                return None
            parts.append(tpl.replace("{V}", str(v)))
    text = parts[0]
    for p in parts[1:]:
        text += rng.choice(CYCLE_CONNECTORS[lang]) + p
    text = (text[0].upper() + text[1:] if lang == "en" else text) + "."
    gold = str(y) if "CYCLE" in events else None
    if gold is not None and [c.canonical for c in candidates(text, "year")].count(gold) > 1:
        return None                                   # 0 is allowed: the answer is not a candidate (short range)
    return {"text": text, "gold": {"cycle_year": gold}, "family": "+".join(events), "split": "fresh_v4", "lang": lang}


def _v3_pools():
    spec = importlib.util.spec_from_file_location("fresh_v3_builder", ROOT / "scripts/autolab_build_fresh_v3.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.POOLS


def real_probe() -> list[dict]:
    import yaml

    from apex_one.research.documents.parsers import parse_any

    meta = yaml.safe_load((REAL_DIR / "sources.yaml").read_text(encoding="utf-8"))
    out = []
    for s in meta["sources"]:
        raw = (REAL_DIR / s["file"]).read_bytes()
        doc = parse_any(raw, "text/html")
        text = " ".join([s.get("title") or doc.title] + [b.text for b in doc.blocks[:6]])
        out.append({"url": s["url"], "file": s["file"], "sha256": hashlib.sha256(raw).hexdigest(), "text": text,
                    "gold": {"cycle_year": str(s["cycle_year"]) if s.get("cycle_year") else None},
                    "label_status": "cycle_year from the repository's sources.yaml; not confirmed by a person"})
    return out


def build(n_cycle: int = 400, n_pairs: int = 300, seed: int = 20290101) -> dict:
    rng = random.Random(f"fresh-v4:{seed}")
    cycle = []
    while len(cycle) < n_cycle:
        c = cycle_case(rng)
        if c is not None:
            cycle.append(c)
    pools = _v3_pools()
    prng, pairs, i = random.Random(f"fresh-v4-pairs:{seed}"), [], 0
    while len(pairs) < n_pairs:
        i += 1
        p = F.conflict_pair("fresh3", prng, i, pools)
        if p is not None:
            a, b, g = p
            pairs.append({"a": {**a.to_json(), "gold": {"fee": a.gold["fee"]}},
                          "b": {**b.to_json(), "gold": {"fee": b.gold["fee"]}}, "label": g})
    return {"version": 4, "cycle_year": cycle, "fee_conflict": pairs, "real_source_probe": real_probe()}


if __name__ == "__main__":
    path = ROOT / "apex_one/lab/autolab/protected/fresh_v4.json"
    path.write_text(json.dumps(build(), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(path, hashlib.sha256(path.read_bytes()).hexdigest())
