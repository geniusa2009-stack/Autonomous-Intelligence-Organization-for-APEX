"""The Autolab acceptance gate. Outside autonomous modification:

* its thresholds are module constants, and `evaluate` takes no threshold arguments;
* the protected files are hash-pinned here; a changed file makes the gate refuse (GATE_TAMPERED);
* it returns aggregate scores only, never protected cases, so nothing protected can leak into a search;
* programs are validated against the fixed interpreter's primitives before they run (no code execution);
* the lab's runner writes only inside its own state directory and never edits this module, the protected
  files, production code or configuration (tests/test_autolab.py checks all of this).

A program that passes is VERIFIED_CANDIDATE: a proposal for a human. Nothing is promoted automatically.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

import yaml

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.tasks import Case, Task, incumbent_predict

PROTECTED_DIR = Path(__file__).resolve().parent / "protected"
PINNED_SHA256 = {
    "cases.json": "5cb550cf278ebbab707022159231a16b6a6cee15c3f32cc4646e249312139bfa",
    "expert_cases.yaml": "db6605cec34b17a293fdf9a97caa1d492413456417060d3821802a9286af6b6f",
}
MIN_PROTECTED_GAIN = 0.05          # accuracy points over the incumbent on protected families
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 1729


class GateTampered(RuntimeError):
    pass


def _verified_bytes(name: str) -> bytes:
    data = (PROTECTED_DIR / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != PINNED_SHA256[name]:
        raise GateTampered(f"protected file {name} does not match its pinned hash")
    return data


def _protected_cases() -> tuple[list[Case], list[Case]]:
    fam = [Case.from_json(d) for d in json.loads(_verified_bytes("cases.json"))]
    expert = [Case(text=r["text"], gold={"deadline": r["deadline"], "decision": r["decision"], "fee": r["fee"]},
                   family="expert", split="expert", lang="ar" if any("\u0600" <= ch <= "\u06ff" for ch in r["text"])
                   else "en") for r in yaml.safe_load(_verified_bytes("expert_cases.yaml"))]
    return fam, expert


def _outcomes(program: dict, rep: str, cases: list[Case], task: Task, lex: dsl.Lexicon) -> tuple[list[int], list[int]]:
    """Per case: 1/0 correct for candidate and incumbent, and -1 marks a confident wrong answer."""
    cand, inc = [], []
    for c in cases:
        f = dsl.featurize(c, task, lex)
        out = dsl.run_r0(program, f) if rep == "R0" else dsl.run_r1(program, f, task)
        cand.append(1 if out == f.gold_idx else (-1 if out is not None else 0))
        ans = incumbent_predict(c.text, task)
        gold = c.gold[task.field]
        inc.append(1 if ans == gold else (-1 if ans is not None else 0))
    return cand, inc


def _paired_lower_bound(a: list[int], b: list[int]) -> float:
    """2.5th percentile of the bootstrap distribution of mean(correct_a - correct_b)."""
    rng = random.Random(BOOTSTRAP_SEED)
    diffs = [(x == 1) - (y == 1) for x, y in zip(a, b)]
    n = len(diffs)
    stats = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOTSTRAP_RESAMPLES))
    return stats[int(0.025 * BOOTSTRAP_RESAMPLES)]


def _summary(xs: list[int]) -> dict:
    n = max(len(xs), 1)
    return {"n": len(xs), "acc": round(sum(x == 1 for x in xs) / n, 4), "wrong_rate": round(sum(x == -1 for x in xs) / n, 4)}


def evaluate(task: Task, program: dict, rep: str, lexicon_groups: dict[str, str]) -> dict:
    """Aggregate verdict for one program. Raises GateTampered if a protected file changed."""
    lex = dsl.Lexicon(lexicon_groups)
    if rep == "R1":
        dsl.validate_program(program, lex, task)
    fam, expert = _protected_cases()
    fc, fi = _outcomes(program, rep, fam, task, lex)
    ec, ei = _outcomes(program, rep, expert, task, lex)
    single = [i for i, c in enumerate(fam) if "+" not in c.family]
    sc, si = [fc[i] for i in single], [fi[i] for i in single]
    pf, pi, ef, eis = _summary(fc), _summary(fi), _summary(ec), _summary(ei)
    lb = _paired_lower_bound(fc, fi)
    checks = {
        "protected_gain": pf["acc"] - pi["acc"] >= MIN_PROTECTED_GAIN,
        "protected_gain_ci_lower_bound_positive": lb > 0,
        "expert_no_regression": ef["acc"] >= eis["acc"],
        "no_more_confident_wrong_answers": (pf["wrong_rate"] <= pi["wrong_rate"]) and (ef["wrong_rate"] <= eis["wrong_rate"]),
        "single_event_no_regression": _summary(sc)["acc"] >= _summary(si)["acc"],
    }
    return {"task": task.name, "verdict": "VERIFIED_CANDIDATE" if all(checks.values()) else "REJECTED",
            "checks": checks, "protected": pf, "protected_incumbent": pi, "protected_gain_ci95_lower": round(lb, 4),
            "expert": ef, "expert_incumbent": eis, "single_event": _summary(sc), "single_event_incumbent": _summary(si),
            "thresholds": {"min_protected_gain": MIN_PROTECTED_GAIN, "bootstrap": BOOTSTRAP_RESAMPLES}}


def incumbent_scores(task: Task) -> dict:
    """The incumbent's own protected scores (aggregate)."""
    fam, expert = _protected_cases()
    out = {}
    for name, cases in (("protected", fam), ("expert", expert)):
        xs = []
        for c in cases:
            ans, gold = incumbent_predict(c.text, task), c.gold[task.field]
            xs.append(1 if ans == gold else (-1 if ans is not None else 0))
        out[name] = _summary(xs)
    return out
