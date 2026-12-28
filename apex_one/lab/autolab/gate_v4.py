"""Acceptance protocol v4 for the v4 problem families (cycle_year, fee_conflict). Written and pinned through the
engineering workflow before any v4 research ran; outside autonomous modification, like gates v1–v3 (unchanged).
The v1–v6 extraction tasks keep gate v3.

Same decision rule as gate v3, adapted to the families' outputs:
* cycle_year is scored on VALUES (a page often repeats its year; any occurrence of the right year is right);
  fee_conflict on the relation label (AGREE / CONFLICT / UNDETERMINED; a definite wrong label is "wrong",
  UNDETERMINED for a determinable pair is an abstention);
* fresh gain over the production incumbent >= MIN_GAIN with a positive bootstrap lower bound; no more confident
  wrong answers than max(incumbent, WRONG_FLOOR); abstains when the answer is absent (cycle_year) as often as
  the incumbent does, within FP_FLOOR;
* USEFUL_DISCOVERY_V4 only if it also beats the simple heuristic by USEFUL_MARGIN with a positive lower bound.
  For cycle_year the simple heuristic is the nearest-to-target-cue rule; for fee_conflict, that rule applied to
  both sources plus the equality adapter.

There are no metamorphic twins for these families (cycle_year has no scenario model), so there is no
material-weakness check: a v4 verdict is weaker evidence than a v3 one, and the report says so.
Fresh data: scripts/autolab_build_fresh_v4.py, sha256-pinned. Aggregate output only.
The real-source probe (two CNCF pages, labels from sources.yaml, not confirmed by a person) is report-only.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab import families as F
from apex_one.lab.autolab.gate_v3 import (BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED, FP_FLOOR, MIN_GAIN, SIMPLE_HEURISTIC,
                                          USEFUL_MARGIN, WRONG_FLOOR, GateTampered)
from apex_one.lab.autolab.scenario import extend_lexicon
from apex_one.lab.autolab.tasks import Case, candidates

PROTECTED_DIR = Path(__file__).resolve().parent / "protected"
FRESH_FILE = "fresh_v4.json"
PINNED_SHA256 = {FRESH_FILE: "5af1fa40bf205f189a1c9f8082d442407a60808875872a0953622ec1eb4c6aeb"}
VERSION = 4
FAMILIES = ("cycle_year", "fee_conflict")


def _data() -> dict:
    raw = (PROTECTED_DIR / FRESH_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINNED_SHA256[FRESH_FILE]:
        raise GateTampered("fresh_v4.json does not match its pinned hash")
    return json.loads(raw)


def _case(x: dict) -> Case:
    c = Case.from_json(x)
    c.gold = dict(x["gold"])
    return c


def _lex(groups: dict[str, str]):
    lex = dsl.Lexicon(groups)
    extend_lexicon(lex)
    for g, p in F.CYCLE_GROUPS.items():
        if g not in lex.groups:
            lex.add(g, p)
    return lex


def _score(pred, gold, none_label=None) -> int:
    return 1 if pred == gold else (-1 if pred != none_label else 0)


def _year_scores(program, cases, lex) -> list[int]:
    out = []
    for c in cases:
        f = dsl.featurize(c, F.CYCLE_TASK, lex)
        i = dsl.run_r1(program, f, F.CYCLE_TASK)
        out.append(_score(None if i is None else f.cands[i].canonical, c.gold["cycle_year"]))
    return out


def _pair_scores(program, pairs, lex) -> list[int]:
    out = []
    for x in pairs:
        pf = F.PairFeats(dsl.featurize(_case(x["a"]), F.FEE_TASK, lex), dsl.featurize(_case(x["b"]), F.FEE_TASK, lex),
                         x["label"])
        out.append(_score(F.predict_relation(program, pf), x["label"], "UNDETERMINED"))
    return out


def _acc(xs):
    return sum(x == 1 for x in xs) / max(1, len(xs))


def _wrong(xs):
    return sum(x == -1 for x in xs) / max(1, len(xs))


def _lb(a, b) -> float:
    rng = random.Random(BOOTSTRAP_SEED)
    d = [(x == 1) - (y == 1) for x, y in zip(a, b)]
    n = len(d)
    s = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOTSTRAP_RESAMPLES))
    return s[int(0.025 * BOOTSTRAP_RESAMPLES)]


def evaluate(family: str, program: dict, rep: str, lexicon_groups: dict[str, str]) -> dict:
    if family not in FAMILIES or rep != "R1":
        raise ValueError(f"gate v4 scores R1 programs on {FAMILIES}")
    lex, simple_lex = _lex(lexicon_groups), _lex({})
    d = _data()
    if family == "cycle_year":
        dsl.validate_program(program, lex, F.CYCLE_TASK)
        cases = [_case(x) for x in d["cycle_year"]]
        pc, ps = _year_scores(program, cases, lex), _year_scores(SIMPLE_HEURISTIC, cases, simple_lex)
        pi = [_score(F.cycle_incumbent(c.text), c.gold["cycle_year"]) for c in cases]
        absent = [i for i, c in enumerate(cases) if c.gold["cycle_year"] is None]
        unreachable = sum(1 for c in cases if c.gold["cycle_year"] is not None
                          and c.gold["cycle_year"] not in {x.canonical for x in candidates(c.text, "year")})
    else:
        dsl.validate_program(program, lex, F.FEE_TASK)
        pairs = d["fee_conflict"]
        pc, ps = _pair_scores(program, pairs, lex), _pair_scores(SIMPLE_HEURISTIC, pairs, simple_lex)
        pi = [_score(F.conflict_incumbent(_case(x["a"]), _case(x["b"])), x["label"], "UNDETERMINED") for x in pairs]
        absent, unreachable = [], None
    ac, ai = [pc[i] for i in absent], [pi[i] for i in absent]
    lb_inc, lb_simple = _lb(pc, pi), _lb(pc, ps)
    checks = {
        "fresh_gain": _acc(pc) - _acc(pi) >= MIN_GAIN,
        "fresh_gain_ci_lower_bound_positive": lb_inc > 0,
        "no_more_confident_wrong_answers": _wrong(pc) <= max(_wrong(pi), WRONG_FLOOR),
        "abstains_when_answer_absent": _wrong(ac) <= max(_wrong(ai), FP_FLOOR),
    }
    useful = _acc(pc) - _acc(ps) >= USEFUL_MARGIN and lb_simple > 0
    verdict = ("USEFUL_DISCOVERY_V4" if useful else "VERIFIED_V4") if all(checks.values()) else "REJECTED"
    return {"gate_version": VERSION, "task": family, "verdict": verdict, "checks": checks,
            "beats_simple_heuristic": useful,
            "fresh": {"n": len(pc), "acc": round(_acc(pc), 4), "wrong_rate": round(_wrong(pc), 4)},
            "fresh_incumbent": {"acc": round(_acc(pi), 4), "wrong_rate": round(_wrong(pi), 4)},
            "fresh_simple_heuristic": {"acc": round(_acc(ps), 4), "wrong_rate": round(_wrong(ps), 4)},
            "gain_ci95_lower": round(lb_inc, 4), "gain_over_simple_ci95_lower": round(lb_simple, 4),
            "absent": {"n": len(ac), "false_positive_rate": round(_wrong(ac), 4),
                       "incumbent_false_positive_rate": round(_wrong(ai), 4)},
            "answer_not_a_candidate": unreachable}


def real_source_probe(program: dict, lexicon_groups: dict[str, str]) -> dict:
    """Report-only: cycle_year on the two real CNCF pages (n = 2; labels not confirmed by a person)."""
    lex = _lex(lexicon_groups)
    rows = []
    for x in _data()["real_source_probe"]:
        c = Case(text=x["text"], gold=dict(x["gold"]), family="real", split="real_probe", lang="en")
        f = dsl.featurize(c, F.CYCLE_TASK, lex)
        i = dsl.run_r1(program, f, F.CYCLE_TASK)
        ans = None if i is None else f.cands[i].canonical
        rows.append({"file": x["file"], "label": x["gold"]["cycle_year"], "answer": ans,
                     "incumbent": F.cycle_incumbent(x["text"]), "correct": ans == x["gold"]["cycle_year"],
                     "label_status": x["label_status"]})
    return {"report_only": True, "rows": rows}
