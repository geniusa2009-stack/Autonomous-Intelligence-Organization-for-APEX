"""Acceptance gate v2. Introduced through the engineering workflow (written and pinned by a person, before
any v2 search ran); outside autonomous modification like gate v1, which stays unchanged.

What v2 adds, from what v1 missed (KNOWN_ISSUES #50):
* fresh families only: v1's protected cases were inspected during development and are not fresh evidence;
* semantic-preserving permutation checks: on the frozen shuffle and reorder twins, accuracy may not drop by
  more than MAX_TWIN_DROP, AND the share of scenario/twin pairs whose correctness differs (either direction:
  a program that is right only after reordering is order-dependent too) may not exceed MAX_TWIN_FLIP;
* confident-error checks: wrong-answer rate no higher than the incumbent's (or WRONG_FLOOR), and on the
  target-absent twins the false-positive rate no higher than the incumbent's (or FP_FLOOR);
* tasks never used by v1 (deposit, start, interview).

Thresholds are module constants; `evaluate` takes none. The data file is sha256-pinned; output is aggregate.
Every call is counted in the caller's ledger (`EvaluationLedger`), so reuse of fresh evidence is visible.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.scenario import ALL_TASKS, extend_lexicon
from apex_one.lab.autolab.tasks import Case, Task, incumbent_predict

PROTECTED_DIR = Path(__file__).resolve().parent / "protected"
FRESH_FILE = "fresh_v2.json"
PINNED_SHA256 = {FRESH_FILE: "c2814d81a9e83a2c6e0c81aed016462bbe471adc0141689b4ff6ec38bbd8772e"}
MIN_GAIN = 0.05
MAX_TWIN_DROP = 0.02
MAX_TWIN_FLIP = 0.02
WRONG_FLOOR = 0.01
FP_FLOOR = 0.02
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 2718
VERSION = 2


class GateTampered(RuntimeError):
    pass


def _data() -> dict:
    raw = (PROTECTED_DIR / FRESH_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINNED_SHA256[FRESH_FILE]:
        raise GateTampered("fresh_v2.json does not match its pinned hash")
    return json.loads(raw)


def incumbent_v2(text: str, task: Task) -> str | None:
    """Production extractor answer; deposit uses its `deposit` predicate; start/interview: it has none."""
    if task.name in ("deadline", "decision", "fee"):
        return incumbent_predict(text, task)
    if task.name == "deposit":
        from apex_one.research.evidence.extractor import RuleEvidenceExtractor
        for pred, _q, value in RuleEvidenceExtractor("autolab")._rules(text, "autolab"):
            if pred == "deposit":
                return value.canonical
    return None


def _score(program, rep, cases: list[Case], task: Task, lex) -> tuple[list[int], list[int]]:
    cand, inc = [], []
    for c in cases:
        f = dsl.featurize(c, task, lex)
        out = dsl.run_r0(program, f) if rep == "R0" else dsl.run_r1(program, f, task)
        cand.append(1 if out == f.gold_idx else (-1 if out is not None else 0))
        a = incumbent_v2(c.text, task)
        g = c.gold[task.field]
        inc.append(1 if a == g else (-1 if a is not None else 0))
    return cand, inc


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


def evaluate(task_name: str, program: dict, rep: str, lexicon_groups: dict[str, str]) -> dict:
    task = ALL_TASKS[task_name]
    lex = dsl.Lexicon(lexicon_groups)
    extend_lexicon(lex)
    if rep == "R1":
        dsl.validate_program(program, lex, task)
    d = _data()
    cases = [Case.from_json(x) for x in d["cases"]]
    for c, x in zip(cases, d["cases"]):
        c.gold = dict(x["gold"])
    pc, pi = _score(program, rep, cases, task, lex)
    twin = {}
    for name in ("shuffle", "reorder"):
        idx = [i for i, t in enumerate(d["twins"][name]) if t is not None and cases[i].gold[task.field] is not None]
        tc = [Case.from_json(d["twins"][name][i]) for i in idx]
        for c, i in zip(tc, idx):
            c.gold = dict(d["twins"][name][i]["gold"])
        t_cand, _ = _score(program, rep, tc, task, lex)
        orig = [pc[i] for i in idx]
        flips = sum((a == 1) != (b == 1) for a, b in zip(orig, t_cand)) / max(1, len(idx))
        twin[name] = {"n": len(idx), "acc_original": round(_acc(orig), 4), "acc_twin": round(_acc(t_cand), 4),
                      "flip_rate": round(flips, 4),
                      "drop": round(_acc(orig) - _acc(t_cand), 4)}
    ab = [x for x in d["absent"][task.field] if x is not None]
    acs = [Case.from_json(x) for x in ab]
    for c, x in zip(acs, ab):
        c.gold = dict(x["gold"])
    a_cand, a_inc = _score(program, rep, acs, task, lex)
    fp, fp_inc = _wrong(a_cand), _wrong(a_inc)
    lb = _lb(pc, pi)
    checks = {
        "fresh_gain": _acc(pc) - _acc(pi) >= MIN_GAIN,
        "fresh_gain_ci_lower_bound_positive": lb > 0,
        "no_more_confident_wrong_answers": _wrong(pc) <= max(_wrong(pi), WRONG_FLOOR),
        "value_permutation_invariant": twin["shuffle"]["drop"] <= MAX_TWIN_DROP and twin["shuffle"]["flip_rate"] <= MAX_TWIN_FLIP,
        "clause_order_invariant": twin["reorder"]["drop"] <= MAX_TWIN_DROP and twin["reorder"]["flip_rate"] <= MAX_TWIN_FLIP,
        "abstains_when_answer_absent": fp <= max(fp_inc, FP_FLOOR),
    }
    return {"gate_version": VERSION, "task": task.name, "verdict": "VERIFIED_V2" if all(checks.values()) else "REJECTED",
            "checks": checks, "fresh": {"n": len(pc), "acc": round(_acc(pc), 4), "wrong_rate": round(_wrong(pc), 4)},
            "fresh_incumbent": {"acc": round(_acc(pi), 4), "wrong_rate": round(_wrong(pi), 4)},
            "gain_ci95_lower": round(lb, 4), "twins": twin,
            "absent": {"n": len(acs), "false_positive_rate": round(fp, 4), "incumbent_false_positive_rate": round(fp_inc, 4)}}


class EvaluationLedger:
    """Counts fresh-evidence use. Written by the experiment script (the authorized workflow), not by research."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def evaluate(self, task_name, program, rep, groups, purpose: str) -> dict:
        self.calls.append((task_name, purpose))
        return evaluate(task_name, program, rep, groups)
