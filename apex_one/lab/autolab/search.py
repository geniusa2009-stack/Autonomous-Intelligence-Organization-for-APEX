"""Search under an equal compute budget.

Budget unit: one CASE-EVAL = one program run on one case. Every method (R0 random, R0 hill-climb, R1
random, R1 genetic, R1 counterexample-guided) is charged the same way, including CEGIS's cheap pre-checks on
a counterexample cluster, lexicon mining (one pass over the training cases) and the exact R0 ceiling
(charged per equivalence class it scores). Fitness is lexicographic: correct answers, then fewer confident
wrong answers (a wrong date is worse than an abstention), then smaller programs.
"""

from __future__ import annotations

import copy
import itertools
import json
import random
from dataclasses import dataclass, field

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.dsl import FILTER_KINDS, SELECTORS, Feat, Lexicon
from apex_one.lab.autolab.tasks import Task

TARGET_ACC = 0.95


class BudgetExhausted(Exception):
    pass


@dataclass
class Evaluator:
    feats: list[Feat]
    task: Task
    budget: int                      # case-evals
    used: int = 0
    trace: list = field(default_factory=list)  # (used, best_acc) at each improvement
    best: tuple | None = None
    best_prog: dict | None = None
    best_rep: str | None = None
    proposals: int = 0
    archive: list = field(default_factory=list)  # (fitness, rep, program) of every full evaluation
    clock: object = None                         # budget.Clock shared by a run (v4 exact CPU caps)

    def charge(self, n: int) -> None:
        if self.used + n > self.budget:
            raise BudgetExhausted
        if self.clock is not None and not self.clock.ok(n):
            raise BudgetExhausted
        self.used += n

    def predict(self, p: dict, rep: str, f: Feat) -> int | None:
        return dsl.run_r0(p, f) if rep == "R0" else dsl.run_r1(p, f, self.task)

    def fitness(self, p: dict, rep: str, idx: list[int] | None = None) -> tuple:
        fs = self.feats if idx is None else [self.feats[i] for i in idx]
        self.charge(len(fs))
        correct = wrong = 0
        for f in fs:
            out = self.predict(p, rep, f)
            if out == f.gold_idx:
                correct += 1
            elif out is not None:
                wrong += 1
        size = dsl.program_size(p) if rep == "R1" else bin(p["atoms"]).count("1") + 4
        fit = (correct, -wrong, -size)
        if idx is None:
            self.proposals += 1
            self.archive.append((fit, rep, copy.deepcopy(p)))
            if self.best is None or fit > self.best:
                self.best, self.best_prog, self.best_rep = fit, copy.deepcopy(p), rep
                self.trace.append((self.used, fit[0] / len(self.feats)))
        return fit

    def correct_mask(self, p: dict, rep: str) -> list[bool]:
        """Per-case correctness of a program; NOT charged (reuses the evaluation just paid for)."""
        return [self.predict(p, rep, f) == f.gold_idx for f in self.feats]

    def acc(self, fit: tuple) -> float:
        return fit[0] / len(self.feats)


def acc_on(p: dict, rep: str, feats: list[Feat], task: Task) -> dict:
    """Uncharged scoring for reporting (dev / protected splits never enter the search)."""
    correct = wrong = abstain = 0
    for f in feats:
        out = dsl.run_r0(p, f) if rep == "R0" else dsl.run_r1(p, f, task)
        if out == f.gold_idx:
            correct += 1
        elif out is None:
            abstain += 1
        else:
            wrong += 1
    n = max(len(feats), 1)
    return {"n": len(feats), "acc": correct / n, "wrong_rate": wrong / n, "abstain_rate": abstain / n}


# ------------------------------------------------------------------------------------------------- R0
def r0_random_point(task: Task, rng: random.Random) -> dict:
    return {"atoms": rng.randrange(1 << len(task.r0_atoms)), "veto": rng.choice(dsl.R0_VETO),
            "pick": rng.choice(SELECTORS), "range": bool(task.r0_range) and rng.random() < 0.5,
            "require": rng.random() < 0.5, "kind": bool(task.r0_kind) and rng.random() < 0.5}


def r0_neighbours(p: dict, task: Task) -> list[dict]:
    out = []
    for i in range(len(task.r0_atoms)):
        out.append({**p, "atoms": p["atoms"] ^ (1 << i)})
    for v in dsl.R0_VETO:
        if v != p["veto"]:
            out.append({**p, "veto": v})
    for s in SELECTORS:
        if s != p["pick"]:
            out.append({**p, "pick": s})
    out.append({**p, "require": not p["require"]})
    if task.r0_range:
        out.append({**p, "range": not p["range"]})
    if task.r0_kind:
        out.append({**p, "kind": not p["kind"]})
    return out


def r0_random_search(ev: Evaluator, rng: random.Random) -> None:
    try:
        ev.fitness(dsl.r0_incumbent(ev.task), "R0")
        while True:
            ev.fitness(r0_random_point(ev.task, rng), "R0")
    except BudgetExhausted:
        pass


def r0_hill_climb(ev: Evaluator, rng: random.Random, start: dict | None = None, on_eval=None) -> None:
    """First-improvement hill climbing with random restarts (conventional optimisation)."""
    try:
        cur = start or dsl.r0_incumbent(ev.task)
        cur_fit = ev.fitness(cur, "R0")
        while True:
            nbrs = r0_neighbours(cur, ev.task)
            rng.shuffle(nbrs)
            moved = False
            for n in nbrs:
                fit = ev.fitness(n, "R0")
                if on_eval and on_eval(ev):
                    return
                if fit > cur_fit:
                    cur, cur_fit, moved = n, fit, True
                    break
            if not moved:
                cur = r0_random_point(ev.task, rng)
                cur_fit = ev.fitness(cur, "R0")
    except BudgetExhausted:
        pass


def r0_ceiling_charged(ev: Evaluator, feats: list[Feat] | None = None) -> tuple[float, dict]:
    """Exact R0 ceiling on `feats` (default: all training cases), charged per equivalence class scored."""
    feats = ev.feats if feats is None else feats
    if not feats:
        return 1.0, dsl.r0_incumbent(ev.task)
    classes = {}
    for f in feats:
        lo = min(range(len(f.cands)), key=lambda i: f.cands[i].order) if f.cands else -1
        hi = max(range(len(f.cands)), key=lambda i: f.cands[i].order) if f.cands else -1
        classes.setdefault((f.r0_atoms, len(f.cands), f.r0_range, f.r0_veto, f.r0_kind, f.gold_idx, lo, hi), f)
    n_cfg = sum(1 for _ in dsl.r0_configs(ev.task))
    ev.charge(len(feats) + 2 * n_cfg * len(classes))
    ceil, prog, _ = dsl.r0_ceiling(feats, ev.task)
    return ceil, prog


# ------------------------------------------------------------------------------------------------- R1
def edit_groups(task: Task, lex: Lexicon) -> list[str]:
    return ["$TARGET", "$VETO"] + [g for g in lex.names() if g not in (task.target, task.veto)]


def r1_edits(p: dict, task: Task, lex: Lexicon) -> list[tuple[str, dict]]:
    """Every single-step structural edit of a program, labelled by edit kind."""
    gs = edit_groups(task, lex)
    out: list[tuple[str, dict]] = []
    for key, vals in (("seg", ("none", "clause")), ("bind", ("nearest", "preceding"))):
        for v in vals:
            if v != p[key]:
                out.append((f"set:{key}:{v}", {**p, key: v}))
    if len(p["filters"]) < 4:
        for kind in FILTER_KINDS:
            for g in gs:
                if [kind, g] not in p["filters"]:
                    out.append((f"add:{kind}:{g}", {**p, "filters": p["filters"] + [[kind, g]]}))
    for i, (kind, g) in enumerate(p["filters"]):
        out.append((f"remove:{kind}:{g}", {**p, "filters": p["filters"][:i] + p["filters"][i + 1:]}))
    for s in SELECTORS:
        if p["select"] != [s]:
            out.append((f"select:{s}", {**p, "select": [s]}))
    for g in gs:
        if p["select"] != ["nearest", g]:
            out.append((f"select:nearest:{g}", {**p, "select": ["nearest", g]}))
    if p["abstain"] != ["never"]:
        out.append(("abstain:never", {**p, "abstain": ["never"]}))
    for g in gs:
        if p["abstain"] != ["require", g]:
            out.append((f"abstain:require:{g}", {**p, "abstain": ["require", g]}))
    # refactoring edit: substitute one group for another everywhere in the program (one concept -> another)
    for a in program_groups(p):
        for b in gs:
            if b != a:
                out.append((f"subst:{a}:{b}", substitute(p, a, b)))
    return out


def program_groups(p: dict) -> list[str]:
    gs = [g for _, g in p["filters"]]
    if p["select"][0] == "nearest":
        gs.append(p["select"][1])
    if p["abstain"][0] == "require":
        gs.append(p["abstain"][1])
    return list(dict.fromkeys(gs))


def substitute(p: dict, a: str, b: str) -> dict:
    q = copy.deepcopy(p)
    q["filters"] = [[k, b if g == a else g] for k, g in q["filters"]]
    if q["select"][0] == "nearest" and q["select"][1] == a:
        q["select"] = ["nearest", b]
    if q["abstain"][0] == "require" and q["abstain"][1] == a:
        q["abstain"] = ["require", b]
    return q


def r1_random_program(task: Task, lex: Lexicon, rng: random.Random) -> dict:
    p = dsl.simplest_program()
    for _ in range(rng.randrange(0, 5)):
        p = rng.choice(r1_edits(p, task, lex))[1]
    return p


def r1_random_search(ev: Evaluator, lex: Lexicon, rng: random.Random) -> None:
    try:
        ev.fitness(dsl.simplest_program(), "R1")
        while True:
            ev.fitness(r1_random_program(ev.task, lex, rng), "R1")
    except BudgetExhausted:
        pass


def r1_genetic(ev: Evaluator, lex: Lexicon, rng: random.Random, pop_size: int = 24, seeds: list | None = None) -> None:
    """Steady-state genetic programming: tournament selection, filter-list crossover, one structural
    mutation, elitism. Duplicate children are re-mutated (counted in `ev.proposals` only when evaluated)."""
    seen: set[str] = set()
    try:
        given = [copy.deepcopy(p) for p in (seeds or [])][: pop_size - 1]     # v4 transfer: seeded population
        pop = [dsl.simplest_program()] + given + [r1_random_program(ev.task, lex, rng) for _ in range(pop_size - 1 - len(given))]
        scored = [(ev.fitness(p, "R1"), p) for p in pop]
        for p in pop:
            seen.add(json.dumps(p, sort_keys=True))
        while True:
            def pick():
                return max(rng.sample(scored, 3), key=lambda x: x[0])[1]
            a, b = pick(), pick()
            child = {k: (a if rng.random() < 0.5 else b)[k] for k in ("seg", "bind", "select", "abstain")}
            cut_a, cut_b = rng.randrange(len(a["filters"]) + 1), rng.randrange(len(b["filters"]) + 1)
            child["filters"] = (a["filters"][:cut_a] + b["filters"][cut_b:])[:4]
            for _ in range(5):
                child = rng.choice(r1_edits(child, ev.task, lex))[1]
                key = json.dumps(child, sort_keys=True)
                if key not in seen:
                    break
            seen.add(key)
            fit = ev.fitness(child, "R1")
            worst = min(range(len(scored)), key=lambda i: scored[i][0])
            if fit > scored[worst][0]:
                scored[worst] = (fit, child)
    except BudgetExhausted:
        pass


# --------------------------------------------------------------------------------------- CEGIS (R1)
@dataclass
class CegisState:
    """JSON-serialisable state, so a research cycle can be checkpointed and resumed mid-search."""
    cur: dict
    cur_fit: list
    rng: list
    queue: list = field(default_factory=list)        # [(edit_label, program)] still to try on the cluster
    cluster: list = field(default_factory=list)
    signature: str | None = None
    resistant: list = field(default_factory=list)
    stuck: int = 0
    mined_rounds: int = 0
    pairs_tried: list = field(default_factory=list)
    gains: list = field(default_factory=list)        # [(gain, label, program)] for the current cluster
    edit_log: list = field(default_factory=list)     # [(abstract signature, edit kind, accepted)]
    done: bool = False

    def to_json(self) -> dict:
        return copy.deepcopy(self.__dict__)

    @classmethod
    def from_json(cls, d: dict) -> CegisState:
        return cls(**copy.deepcopy(d))


def rng_state(rng: random.Random) -> list:
    v, st, g = rng.getstate()
    return [v, list(st), g]


def rng_from(state: list) -> random.Random:
    r = random.Random()
    r.setstate((state[0], tuple(state[1]), state[2]))
    return r


def cegis_init(ev: Evaluator, rng: random.Random, seeds: list[dict] | None = None) -> CegisState:
    best_p, best_f = dsl.simplest_program(), None
    for p in [dsl.simplest_program()] + list(seeds or []):
        try:
            dsl.validate_program(p, ev._lex, ev.task)  # type: ignore[attr-defined]
        except (ValueError, KeyError, IndexError):
            continue
        f = ev.fitness(p, "R1")
        if best_f is None or f > best_f:
            best_p, best_f = p, f
    return CegisState(cur=best_p, cur_fit=list(best_f), rng=rng_state(rng))


def cegis_step(st: CegisState, ev: Evaluator, lex: Lexicon, diagnostic, mine) -> CegisState:
    """One unit of counterexample-guided refinement. Raises BudgetExhausted when the budget is spent."""
    rng = rng_from(st.rng)
    try:
        if st.done:
            raise BudgetExhausted
        if not st.queue:
            mask = ev.correct_mask(st.cur, "R1")
            fails = [i for i, ok in enumerate(mask) if not ok]
            if not fails:
                st.done = True
                return st
            pick = diagnostic.choose(fails, st, ev, lex, rng)
            if pick is None:                                   # every cluster resists single/pair edits
                if st.mined_rounds < 2 and mine is not None:
                    added = mine(ev, lex, st)
                    st.mined_rounds += 1
                    if added:
                        st.resistant = []
                        return st
                st.done = True
                return st
            st.signature, st.cluster = pick
            st.queue = [(lab, p) for lab, p in diagnostic.order(r1_edits(st.cur, ev.task, lex), st, ev, lex, rng)]
            st.gains = []
            return st
        label, cand = st.queue.pop(0)
        ev.charge(len(st.cluster))
        gain = sum(1 for i in st.cluster if ev.predict(cand, "R1", ev.feats[i]) == ev.feats[i].gold_idx)
        accepted = False
        if gain > 0:
            st.gains.append((gain, label, cand))
            fit = ev.fitness(cand, "R1")
            if fit > tuple(st.cur_fit):
                st.cur, st.cur_fit, accepted = cand, list(fit), True
                st.queue, st.stuck, st.resistant, st.pairs_tried = [], 0, [], []
        st.edit_log.append((diagnostic.abstract(st.signature), diagnostic.edit_kind(label, ev.task), accepted))
        if not st.queue and not accepted:
            # no single edit fixed this cluster: try pairs of the best partial fixes, once per signature
            if st.gains and st.signature not in st.pairs_tried:
                st.pairs_tried.append(st.signature)
                top = sorted(st.gains, key=lambda x: -x[0])[:6]
                st.queue = [(f"pair:{la}+{lb}", m) for (_, la, pa), (_, lb, pb) in itertools.combinations(top, 2)
                            if (m := _merge(pa, pb, st.cur)) is not None]
                st.gains = []
            if not st.queue:
                st.resistant.append(st.signature)
                st.stuck += 1
    finally:
        st.rng = rng_state(rng)
    return st


def _merge(a: dict, b: dict, base: dict) -> dict | None:
    """Combine two single edits of `base` into one program (filters appended, other fields from whichever
    edit changed them)."""
    out = copy.deepcopy(base)
    for p in (a, b):
        for k in ("seg", "bind", "select", "abstain"):
            if p[k] != base[k]:
                out[k] = p[k]
        extra = [f for f in p["filters"] if f not in base["filters"]]
        out["filters"] = [f for f in out["filters"] if f in p["filters"] or f not in base["filters"]] + extra
    out["filters"] = out["filters"][:4]
    return out if out != base else None


def cegis(ev: Evaluator, lex: Lexicon, rng: random.Random, diagnostic, mine=None, seeds=None,
          on_step=None, restarts: bool = True) -> CegisState:
    """Counterexample-guided refinement; when it converges with budget left, iterated local search:
    perturb the best program found so far by two random edits and refine again."""
    ev._lex = lex  # type: ignore[attr-defined]
    try:
        st = cegis_init(ev, rng, seeds)
    except BudgetExhausted:
        return CegisState(cur=ev.best_prog or dsl.simplest_program(), cur_fit=list(ev.best or (0, 0, 0)),
                          rng=rng_state(rng), done=True)
    st.restarts = 0  # type: ignore[attr-defined]
    try:
        while True:
            while not st.done:
                st = cegis_step(st, ev, lex, diagnostic, mine)
                if on_step:
                    on_step(st)
            if not restarts:
                break
            r = rng_from(st.rng)
            start = copy.deepcopy(ev.best_prog if ev.best_rep == "R1" else st.cur)
            for _ in range(2):
                start = r.choice(r1_edits(start, ev.task, lex))[1]
            fit = ev.fitness(start, "R1")
            log, mined = st.edit_log, st.mined_rounds
            st = CegisState(cur=start, cur_fit=list(fit), rng=rng_state(r), edit_log=log, mined_rounds=mined)
            ev.restarts = getattr(ev, "restarts", 0) + 1  # type: ignore[attr-defined]
    except BudgetExhausted:
        pass
    return st
