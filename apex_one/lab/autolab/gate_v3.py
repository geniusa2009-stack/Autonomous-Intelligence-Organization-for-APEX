"""Acceptance protocol v3. Written and pinned through the engineering workflow before any v3 research ran;
outside autonomous modification, like gates v1 and v2 (both unchanged).

v3 adds, from what v2 missed (KNOWN_ISSUES #53: a visible "crossing" that was a new shortcut):
* NO NEW MATERIAL WEAKNESS: for each of eight frozen metamorphic relations (value shuffle, clause reorder, date
  and money restyle, letter case, connectors, a distractor event, and the answer-absent twin), the candidate
  flips correctness on at most max(MATERIAL_FLOOR, incumbent + MATERIAL_MARGIN) of the pairs. A relation needs
  at least MIN_PAIRS pairs to be judged;
* USEFULNESS: a candidate that passes everything is VERIFIED_V3; it is a USEFUL_DISCOVERY_V3 only if it also
  beats the simple heuristic (the nearest-to-target-cue rule) by USEFUL_MARGIN, with a positive bootstrap lower
  bound. This rewards discoveries, not activity;
* single use: the ledger refuses a second evaluation under the same run id and records every call's purpose.

Fresh data: third independent wording (scripts/autolab_build_fresh_v3.py), sha256-pinned. Aggregate output only.
The real-source probe (one official page, labels not confirmed by a person) is report-only.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.scenario import ALL_TASKS, extend_lexicon
from apex_one.lab.autolab.tasks import Case, Task, candidates, incumbent_predict

PROTECTED_DIR = Path(__file__).resolve().parent / "protected"
FRESH_FILE = "fresh_v3.json"
PINNED_SHA256 = {FRESH_FILE: "7ffc8d2d9fe2d0075e7c3b76953ab15f0f248dc8e1d06537ee63e5fc8477b7e2"}
MIN_GAIN = 0.05
WRONG_FLOOR = 0.01
FP_FLOOR = 0.02
MATERIAL_FLOOR = 0.02
MATERIAL_MARGIN = 0.01
MIN_PAIRS = 10
USEFUL_MARGIN = 0.02
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 31415
VERSION = 3
SIMPLE_HEURISTIC = {"seg": "none", "bind": "nearest", "filters": [], "select": ["nearest", "$TARGET"],
                    "abstain": ["require", "$TARGET"]}


class GateTampered(RuntimeError):
    pass


def _data() -> dict:
    raw = (PROTECTED_DIR / FRESH_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINNED_SHA256[FRESH_FILE]:
        raise GateTampered("fresh_v3.json does not match its pinned hash")
    return json.loads(raw)


def _incumbent(text: str, task: Task) -> str | None:
    if task.name in ("deadline", "decision", "fee"):
        return incumbent_predict(text, task)
    if task.name == "deposit":
        from apex_one.research.evidence.extractor import RuleEvidenceExtractor
        for pred, _q, value in RuleEvidenceExtractor("autolab")._rules(text, "autolab"):
            if pred == "deposit":
                return value.canonical
    return None


def _cases(xs: list) -> list[Case]:
    out = []
    for x in xs:
        c = Case.from_json(x)
        c.gold = dict(x["gold"])
        out.append(c)
    return out


def _score_prog(program, rep, cases, task, lex) -> list[int]:
    out = []
    for c in cases:
        f = dsl.featurize(c, task, lex)
        p = dsl.run_r0(program, f) if rep == "R0" else dsl.run_r1(program, f, task)
        out.append(1 if p == f.gold_idx else (-1 if p is not None else 0))
    return out


def _score_inc(cases, task) -> list[int]:
    out = []
    for c in cases:
        a, g = _incumbent(c.text, task), c.gold[task.field]
        out.append(1 if a == g else (-1 if a is not None else 0))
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


def _relations(d, cases, task, scorer) -> dict:
    """relation -> (n pairs, flip rate) for one scorer (candidate program or incumbent)."""
    base = scorer(cases)
    out = {}
    for name, twins in sorted(d["twins"].items()):
        idx = [i for i, t in enumerate(twins) if t is not None and cases[i].gold[task.field] is not None]
        tw = scorer(_cases([twins[i] for i in idx]))
        out[name] = (len(idx), sum((base[i] == 1) != (t == 1) for i, t in zip(idx, tw)) / max(1, len(idx)))
    for name, src in (("add_distractor", d["distractor"][task.field]), ("absent", d["absent"][task.field])):
        idx = [i for i, t in enumerate(src) if t is not None]
        tw = scorer(_cases([src[i] for i in idx]))
        out[name] = (len(idx), sum((base[i] == 1) != (t == 1) for i, t in zip(idx, tw)) / max(1, len(idx)))
    return out


def evaluate(task_name: str, program: dict, rep: str, lexicon_groups: dict[str, str]) -> dict:
    task = ALL_TASKS[task_name]
    lex = dsl.Lexicon(lexicon_groups)
    extend_lexicon(lex)
    if rep == "R1":
        dsl.validate_program(program, lex, task)
    d = _data()
    cases = _cases(d["cases"])
    cand = lambda cs: _score_prog(program, rep, cs, task, lex)          # noqa: E731
    simple_lex = dsl.Lexicon()
    extend_lexicon(simple_lex)
    simple = lambda cs: _score_prog(SIMPLE_HEURISTIC, "R1", cs, task, simple_lex)  # noqa: E731
    inc = lambda cs: _score_inc(cs, task)                                # noqa: E731
    pc, pi, ps = cand(cases), inc(cases), simple(cases)
    rc, ri = _relations(d, cases, task, cand), _relations(d, cases, task, inc)
    absent = [x for x in d["absent"][task.field] if x is not None]
    ac, ai = cand(_cases(absent)), inc(_cases(absent))
    material = sorted(r for r, (n, fl) in rc.items()
                      if n >= MIN_PAIRS and fl > max(MATERIAL_FLOOR, ri[r][1] + MATERIAL_MARGIN))
    lb_inc, lb_simple = _lb(pc, pi), _lb(pc, ps)
    checks = {
        "fresh_gain": _acc(pc) - _acc(pi) >= MIN_GAIN,
        "fresh_gain_ci_lower_bound_positive": lb_inc > 0,
        "no_more_confident_wrong_answers": _wrong(pc) <= max(_wrong(pi), WRONG_FLOOR),
        "abstains_when_answer_absent": _wrong(ac) <= max(_wrong(ai), FP_FLOOR),
        "no_new_material_weakness": not material,
    }
    useful = _acc(pc) - _acc(ps) >= USEFUL_MARGIN and lb_simple > 0
    verdict = ("USEFUL_DISCOVERY_V3" if useful else "VERIFIED_V3") if all(checks.values()) else "REJECTED"
    return {"gate_version": VERSION, "task": task.name, "verdict": verdict, "checks": checks,
            "beats_simple_heuristic": useful, "material_weaknesses": material,
            "fresh": {"n": len(pc), "acc": round(_acc(pc), 4), "wrong_rate": round(_wrong(pc), 4)},
            "fresh_incumbent": {"acc": round(_acc(pi), 4), "wrong_rate": round(_wrong(pi), 4)},
            "fresh_simple_heuristic": {"acc": round(_acc(ps), 4), "wrong_rate": round(_wrong(ps), 4)},
            "gain_ci95_lower": round(lb_inc, 4), "gain_over_simple_ci95_lower": round(lb_simple, 4),
            "relations": {r: {"n": n, "flip": round(fl, 4), "incumbent_flip": round(ri[r][1], 4)} for r, (n, fl) in rc.items()},
            "absent": {"n": len(ac), "false_positive_rate": round(_wrong(ac), 4),
                       "incumbent_false_positive_rate": round(_wrong(ai), 4)}}


def real_source_probe(task_name: str, program: dict, rep: str, lexicon_groups: dict[str, str]) -> dict:
    """Report-only: can the program answer the field on the real official page? (n = 1 document)."""
    task = ALL_TASKS[task_name]
    d = _data()["real_source_probe"]
    lex = dsl.Lexicon(lexicon_groups)
    extend_lexicon(lex)
    gold = d["labels"].get(task.field)
    c = Case(text=d["text"], gold={task.field: gold}, family="real", split="real_probe", lang="en")
    f = dsl.featurize(c, task, lex)
    p = dsl.run_r0(program, f) if rep == "R0" else dsl.run_r1(program, f, task)
    return {"task": task_name, "label": gold, "label_status": d["label_status"],
            "candidates_parsed": len(candidates(d["text"], task.kind)), "gold_among_candidates": f.gold_idx not in (None, -1),
            "answer": f.cands[p].canonical if isinstance(p, int) and p >= 0 else None, "correct": p == f.gold_idx}


class LedgerV3:
    """Every fresh-gate request, with its purpose. A run id can be evaluated once: re-evaluating (and thereby
    selecting among) candidates on fresh data is refused. A request for content already evaluated (same task,
    program and lexicon) returns the recorded result and is logged as a duplicate, not as a new access."""

    def __init__(self, evaluate_fn=None):
        self.calls: list[dict] = []
        self._ids: set[str] = set()
        self._cache: dict[str, dict] = {}
        self._eval = evaluate_fn or evaluate          # a stub only in tests and dry runs

    def evaluate(self, run_id: str, task_name, program, rep, groups, purpose: str) -> dict:
        if run_id in self._ids:
            raise RuntimeError(f"fresh data already used for {run_id}")
        self._ids.add(run_id)
        key = json.dumps([task_name, rep, program, sorted(groups.items())], sort_keys=True)
        dup = key in self._cache
        self.calls.append({"run_id": run_id, "task": task_name, "purpose": purpose, "duplicate_content": dup})
        if not dup:
            self._cache[key] = self._eval(task_name, program, rep, groups)
        return self._cache[key]

    def summary(self) -> dict:
        by: dict[str, int] = {}
        for c in self.calls:
            if not c["duplicate_content"]:
                by[c["purpose"]] = by.get(c["purpose"], 0) + 1
        return {"requests": len(self.calls), "accesses": sum(not c["duplicate_content"] for c in self.calls),
                "duplicates_served_from_record": sum(c["duplicate_content"] for c in self.calls),
                "accesses_by_purpose": dict(sorted(by.items()))}
