"""Challenger engine: autonomous weakness discovery for programs the Inventor produces.

A *test generator* is a pipeline of 1-3 metamorphic operators. The Challenger proposes generators, applies
them to base scenarios the program currently answers correctly, and keeps only INDUCED failures on VALID
tests (a transformation turned a right answer into a wrong one). Each failure is minimised (delta debugging
over the pipeline) to the smallest operator set that still breaks the program; that set plus the error type
(WRONG = confident wrong answer, MISS = abstained, FALSE_POSITIVE = answered when there is no answer) is the
failure CATEGORY. A category counts as a genuine weakness only after it REPLICATES on scenarios written with
different wording (the dev pool).

Policies for proposing generators (the evaluation intelligence that is compared and learned):
  fixed    every single operator once, in a fixed order (a conventional metamorphic test suite)
  random   random pipelines
  evolved  a population of pipelines; fitness = new categories, induced-failure rate, minus invalid rate
  learned  operator choice by Thompson sampling from a success prior that persists across rounds and tasks

`attribute` explains a category by intervention on the PROGRAM: each component is replaced in turn and the
failure is re-tested; components whose replacement removes the failure without losing the base cases are
the supported explanations (competing explanations are ranked, not asserted).
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.metamorphic import KNOWN_BEFORE, OPS, apply, classify
from apex_one.lab.autolab.scenario import Scenario, render

ERR = ("WRONG", "MISS", "FALSE_POSITIVE")


class ProbeBudgetExhausted(Exception):
    pass


@dataclass
class Meter:
    limit: int
    used: int = 0
    clock: object = None

    def charge(self, n: int = 1) -> None:
        if self.used + n > self.limit:
            raise ProbeBudgetExhausted
        if self.clock is not None and not self.clock.ok(n):
            raise ProbeBudgetExhausted
        self.used += n


def predict(prog: dict, rep: str, f, task) -> int | None:
    return dsl.run_r0(prog, f) if rep == "R0" else dsl.run_r1(prog, f, task)


def error_type(idx, f) -> str | None:
    if idx == f.gold_idx:
        return None
    if f.gold_idx is None:
        return "FALSE_POSITIVE"
    return "MISS" if idx is None else "WRONG"


@dataclass
class Challenger:
    policy: str
    seed: int = 0
    prior: dict = field(default_factory=dict)            # op -> [categories found, times tried]  (learned)
    categories: dict = field(default_factory=dict)       # "op+op|ERR" -> record
    stats: dict = field(default_factory=lambda: {"generators": 0, "tests": 0, "valid": 0, "invalid": 0,
                                                 "meaningless": 0, "skipped_base_wrong": 0, "induced": 0})
    population: list = field(default_factory=list)       # [[fitness, ops]]
    memo: object = None                                  # memo.Memo: skip recomputation, same results (v3)

    def __post_init__(self):
        self.rng = random.Random(f"challenger:{self.policy}:{self.seed}")
        self._fixed = [[op] for op in OPS]
        self._key = "*"

    def _table(self) -> dict:
        """Operator statistics the proposal reads and updates: the whole prior, or (conditioned, v3) the row for
        the program's structure, falling back to the pooled row for structures never seen."""
        if self.policy != "conditioned":
            return self.prior
        if self._key not in self.prior:
            self.prior[self._key] = {op: list(v) for op, v in self.prior.get("*", {}).items()}
        return self.prior[self._key]

    # ------------------------------------------------------------------ proposal policies
    def propose(self) -> list[str]:
        r, names = self.rng, list(OPS)
        if self.policy == "fixed":
            return self._fixed[self.stats["generators"] % len(self._fixed)]
        if self.policy == "random":
            return [r.choice(names) for _ in range(r.randint(1, 3))]
        if self.policy in ("learned", "conditioned"):
            tbl = self._table()

            def draw():
                return max(names, key=lambda o: r.betavariate(1 + tbl.get(o, [0, 0])[0],
                                                               1 + max(0, tbl.get(o, [0, 0])[1] - tbl.get(o, [0, 0])[0])))
            return sorted({draw() for _ in range(r.randint(1, 2))})
        # evolved
        if len(self.population) < 6 or r.random() < 0.25:
            return [r.choice(names) for _ in range(r.randint(1, 3))]
        parent = max(r.sample(self.population, 3), key=lambda x: x[0])[1]
        child = list(parent)
        move = r.randrange(3)
        if move == 0 and len(child) < 3:
            child.insert(r.randrange(len(child) + 1), r.choice(names))
        elif move == 1 and len(child) > 1:
            child.pop(r.randrange(len(child)))
        else:
            child[r.randrange(len(child))] = r.choice(names)
        return child

    # ------------------------------------------------------------------ testing
    def _feat(self, case, task, lex, meter):
        meter.charge()
        return self.memo.featurize(case, task, lex) if self.memo is not None else dsl.featurize(case, task, lex)

    def _render(self, s):
        return self.memo.render(s) if self.memo is not None else render(s)

    def _fails(self, ops, base, seed, prog, rep, task, lex, meter):
        new = apply(ops, base, seed, task.field)
        status, payload = classify(base, new, task.field, self.memo)
        if status != "VALID":
            return status, None, None
        f = self._feat(payload, task, lex, meter)
        return status, error_type(predict(prog, rep, f, task), f), payload

    def minimise(self, ops, base, seed, prog, rep, task, lex, meter, err) -> list[str]:
        cur = list(ops)
        changed = True
        while changed and len(cur) > 1:
            changed = False
            for i in range(len(cur)):
                trial = cur[:i] + cur[i + 1:]
                # keep the original per-operator seeds by position-independent naming
                st, e, _ = self._fails(trial, base, seed, prog, rep, task, lex, meter)
                if st == "VALID" and e == err:
                    cur, changed = trial, True
                    break
        return cur

    def probe(self, prog: dict, rep: str, task, lex, bases: list[Scenario], meter: Meter, n_generators: int,
              per_generator: int = 12, round_no: int = 0) -> list[dict]:
        """Run up to n_generators generators against `prog`; returns minimised counterexamples."""
        found = []
        from apex_one.lab.autolab.tasks import EVENTS
        bases = [b for b in bases if any(EVENTS[e][0] == task.kind for e in b.events)] or bases
        rich = informative(bases, task)
        self._key = program_key(prog, rep)
        try:
            for _ in range(n_generators):
                ops = self.propose()
                self.stats["generators"] += 1
                gid = self.stats["generators"]
                new_cats, induced, invalid, tests = 0, 0, 0, 0
                for j in range(per_generator):
                    pick = rich if rich and self.rng.random() < 0.8 else bases
                    base = pick[self.rng.randrange(len(pick))]
                    bc = self._render(base)
                    if bc is None:
                        continue
                    fb = self._feat(bc, task, lex, meter)
                    if error_type(predict(prog, rep, fb, task), fb) is not None:
                        self.stats["skipped_base_wrong"] += 1
                        continue
                    seed = f"{self.policy}:{self.seed}:{round_no}:{gid}:{j}"
                    st, err, case = self._fails(ops, base, seed, prog, rep, task, lex, meter)
                    tests += 1
                    self.stats["tests"] += 1
                    self.stats[st.lower()] += 1
                    invalid += st != "VALID"
                    if err is None:
                        continue
                    induced += 1
                    self.stats["induced"] += 1
                    minimal = self.minimise(ops, base, seed, prog, rep, task, lex, meter, err)
                    key = "+".join(sorted(minimal)) + "|" + err
                    rec = self.categories.setdefault(key, {"ops": sorted(minimal), "error": err, "count": 0,
                                                           "first_round": round_no, "rounds": [], "examples": [],
                                                           "known_before": tuple(sorted(minimal)) in KNOWN_BEFORE})
                    if rec["count"] == 0:
                        new_cats += 1
                    rec["count"] += 1
                    if round_no not in rec["rounds"]:
                        rec["rounds"].append(round_no)
                    if len(rec["examples"]) < 3:
                        rec["examples"].append(case.text)
                    m_case = self._render(apply(minimal, base, seed, task.field)) or case
                    found.append({"category": key, "case": m_case, "base": bc})
                tbl = self._table()
                for op in set(ops):
                    p = tbl.setdefault(op, [0, 0])
                    p[1] += 1
                    p[0] += int(new_cats > 0 or induced > 0)
                fit = 3 * new_cats + (induced / tests if tests else 0) - 0.5 * (invalid / tests if tests else 1)
                self.population.append([fit, ops])
                self.population = sorted(self.population, key=lambda x: -x[0])[:24]
        except ProbeBudgetExhausted:
            pass
        return found

    # ------------------------------------------------------------------ validation of categories
    def replicate(self, key: str, prog: dict, rep: str, task, lex, dev_bases: list[Scenario], meter: Meter,
                  n: int = 30) -> dict:
        """Does the category's minimal pipeline violate the same metamorphic relation on differently worded
        scenarios? A violation is a change of correctness between a scenario and its transformation (either
        direction: if the reordered scenario is answered and the original is not, the answer depends on order
        too); for an answer-mapping operator (drop_target) it is a wrong answer on the transformed case."""
        rec = self.categories[key]
        from apex_one.lab.autolab.tasks import EVENTS
        dev_bases = [b for b in dev_bases if any(EVENTS[e][0] == task.kind for e in b.events)] or dev_bases
        rich = informative(dev_bases, task) or dev_bases
        mapping = "drop_target" in rec["ops"]
        tried = fails = 0
        try:
            for j in range(n * 4):
                if tried >= n:
                    break
                src = rich if j % 5 else dev_bases
                base = src[(j * 7919 + len(key)) % len(src)]
                bc = self._render(base)
                if bc is None:
                    continue
                st, err, _ = self._fails(rec["ops"], base, f"rep:{key}:{j}", prog, rep, task, lex, meter)
                if st != "VALID":
                    continue
                fb = self._feat(bc, task, lex, meter)
                base_ok = error_type(predict(prog, rep, fb, task), fb) is None
                tried += 1
                fails += (err is not None) if mapping else (base_ok != (err is None))
        except ProbeBudgetExhausted:
            pass
        rate = fails / tried if tried else 0.0
        rec["replication"] = {"tried": tried, "violations": fails, "rate": round(rate, 3),
                              "genuine": tried >= 10 and fails >= 2 and rate >= 0.05}
        return rec["replication"]


def program_key(prog: dict | None, rep: str = "R1") -> str:
    """Structure of a program, without task-specific groups: what the conditioned prior is keyed by (v3).
    The hypothesis (from v2, KNOWN_ISSUES #54): which operator breaks a program depends on its structure
    (first/last -> order, min/max -> values, abstain never -> absent answer), not on the task."""
    if not prog or rep != "R1":
        return f"{rep}"
    return (f"select={prog['select'][0]}|abstain={prog['abstain'][0]}|seg={prog['seg']}|"
            f"filters={'yes' if prog['filters'] else 'no'}")


def informative(bases: list[Scenario], task) -> list[Scenario]:
    """Scenarios where a transformation CAN change the answer: the field is answered and another value of
    the same kind is present (ordering, value permutation and distractors are then observable)."""
    from apex_one.lab.autolab.scenario import FIELDS
    from apex_one.lab.autolab.tasks import EVENTS
    return [b for b in bases if any(e in FIELDS[task.field] for e in b.events)
            and sum(EVENTS[e][0] == task.kind for e in b.events) >= 2]


# ---------------------------------------------------------------------- explanations by intervention
def program_variants(p: dict, task) -> list[tuple[str, dict]]:
    """Single-component replacements of an R1 program: the competing explanations of a failure."""
    out = []
    for s in ("first", "last", "min", "max"):
        if p["select"] != [s]:
            out.append((f"select->{s}", {**p, "select": [s]}))
    if p["select"] != ["nearest", "$TARGET"]:
        out.append(("select->nearest $TARGET", {**p, "select": ["nearest", "$TARGET"]}))
    for i, flt in enumerate(p["filters"]):
        out.append((f"remove filter {flt[0]}:{flt[1]}", {**p, "filters": p["filters"][:i] + p["filters"][i + 1:]}))
    out.append(("seg->" + ("clause" if p["seg"] == "none" else "none"), {**p, "seg": "clause" if p["seg"] == "none" else "none"}))
    out.append(("bind->" + ("preceding" if p["bind"] == "nearest" else "nearest"),
                {**p, "bind": "preceding" if p["bind"] == "nearest" else "nearest"}))
    for ab in (["never"], ["require", "$TARGET"]):
        if p["abstain"] != ab:
            out.append(("abstain->" + " ".join(ab), {**p, "abstain": ab}))
    return [(n, copy.deepcopy(v)) for n, v in out]


def attribute(prog: dict, task, failing_feats: list, base_feats: list) -> list[dict]:
    """Rank explanations: the share of failures each single replacement removes, and what it costs on the
    base cases. An explanation is SUPPORTED when it removes >= 80% of failures and keeps >= 95% of the
    base accuracy; otherwise it is a rejected hypothesis (also reported)."""
    if not failing_feats:
        return []
    base_acc = sum(dsl.run_r1(prog, f, task) == f.gold_idx for f in base_feats) / max(1, len(base_feats))
    out = []
    for name, v in program_variants(prog, task):
        fixed = sum(dsl.run_r1(v, f, task) == f.gold_idx for f in failing_feats) / len(failing_feats)
        b = sum(dsl.run_r1(v, f, task) == f.gold_idx for f in base_feats) / max(1, len(base_feats))
        out.append({"intervention": name, "failures_removed": round(fixed, 3), "base_acc": round(b, 3),
                    "supported": fixed >= 0.8 and b >= 0.95 * base_acc, "program": v})
    return sorted(out, key=lambda x: (-x["supported"], -x["failures_removed"], -x["base_acc"]))
