"""AutoLab v3: research-efficiency policies, and when not to evolve.

A research policy is a structure of stages, not a parameter vector:

    screen       score a library of simple heuristics on visible data; keep the best
    sufficiency  probe that heuristic with the challenger; with no genuine weakness, stop and keep it
    engine       search: CEGIS alone, or co-evolution with a challenger (evolved or program-conditioned)
    staged stop  after each co-evolution round, stop when the visible gain of the round is below epsilon
    simplify     Occam: drop filters while the visible score does not fall
    value check  keep the researched program only if it beats the heuristic by delta on visible data and has
                 no more genuine weaknesses than the heuristic; otherwise return the heuristic

Every decision reads visible data only (train, dev, the dev metamorphic suite, challenger replication on dev).
No gate is imported (enforced by tests/test_autolab_v3.py). `synthesise` searches the structure space on
meta-train runs; the objective is visible robustness minus a stated CPU price (LAMBDA_PER_CPU_S).
"""

from __future__ import annotations

import copy
import itertools
import time

from apex_one.lab.autolab import coevo, dsl
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab.challenger import Challenger, Meter, predict
from apex_one.lab.autolab.memo import Memo

HEURISTICS = {
    "first": {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"], "abstain": ["require", "$TARGET"]},
    "last": {"seg": "none", "bind": "nearest", "filters": [], "select": ["last"], "abstain": ["require", "$TARGET"]},
    "min": {"seg": "none", "bind": "nearest", "filters": [], "select": ["min"], "abstain": ["require", "$TARGET"]},
    "max": {"seg": "none", "bind": "nearest", "filters": [], "select": ["max"], "abstain": ["require", "$TARGET"]},
    "nearest_target": {"seg": "none", "bind": "nearest", "filters": [], "select": ["nearest", "$TARGET"],
                       "abstain": ["require", "$TARGET"]},
    "nearest_target_clause": {"seg": "clause", "bind": "nearest", "filters": [], "select": ["nearest", "$TARGET"],
                              "abstain": ["require", "$TARGET"]},
    "first_bound_target": {"seg": "clause", "bind": "nearest", "filters": [["keep_bound", "$TARGET"]],
                           "select": ["first"], "abstain": ["require", "$TARGET"]},
}
LAMBDA_PER_CPU_S = 0.01          # stated price: one CPU-second of research must buy 0.01 visible accuracy
SUFFICIENCY_PROBE = 1500         # featurisations for the sufficiency probe (the replication gets half again)
SPACE = {"engine": ["cegis", "coevo_evolved", "coevo_conditioned"], "sufficiency": [False, True],
         "staged_eps": [None, 0.0, 0.005], "simplify": [False, True], "value_delta": [None, 0.0, 0.02]}
ENGINES = {"cegis": {"inventor": "cegis", "challenger": "none"},
           "coevo_evolved": {"inventor": "cegis", "challenger": "evolved"},
           "coevo_conditioned": {"inventor": "cegis", "challenger": "conditioned"}}
EFFICIENT = {"memo": True, "reuse_pool_features": True}


class Visible:
    """Visible-data scorer for one task, with features kept up to date as the lexicon grows."""

    def __init__(self, task_name: str, d: dict):
        self.task = SC.ALL_TASKS[task_name]
        self.d = d
        self.suite = coevo.dev_suite(self.task, d["dev"][0])
        self._f: dict = {}

    def _feats(self, lex):
        key = tuple(sorted(lex.groups.items()))
        if key not in self._f:
            self._f = {key: ([dsl.featurize(c, self.task, lex) for c in self.d["dev"][1]],
                             [dsl.featurize(c, self.task, lex) for _, c in self.suite])}
        return self._f[key]

    def score(self, prog, rep, lex) -> float:
        """min(dev accuracy, dev-suite accuracy): accuracy that survives the visible metamorphic suite."""
        dev, suite = self._feats(lex)
        acc = lambda fs: sum(predict(prog, rep, f, self.task) == f.gold_idx for f in fs) / max(1, len(fs))  # noqa: E731
        return round(min(acc(dev), acc(suite)), 4)


def base_lex(groups: dict | None = None):
    lex = dsl.Lexicon(groups) if groups else dsl.Lexicon()
    SC.extend_lexicon(lex)
    return lex


def screen(vis: Visible) -> tuple[str, dict, float]:
    lex = base_lex()
    scored = sorted(((vis.score(p, "R1", lex), -dsl.program_size(p), name) for name, p in HEURISTICS.items()),
                    reverse=True)
    s, _, name = scored[0]
    return name, copy.deepcopy(HEURISTICS[name]), s


def weaknesses(prog, rep, lex, vis: Visible, prior: dict | None, seed: int, units: int = SUFFICIENCY_PROBE) -> list[str]:
    """Genuine (replicated on dev wording) weakness categories the challenger finds in `prog`."""
    policy = "conditioned" if prior else "fixed"
    ch = Challenger(policy, seed, prior=copy.deepcopy(prior) if prior else {}, memo=Memo())
    found = ch.probe(prog, rep, vis.task, lex, vis.d["train"][0], Meter(units), n_generators=10 ** 6)
    rep_meter = Meter(units // 2)
    out = []
    for key in sorted({x["category"] for x in found}):
        ch.replicate(key, prog, rep, vis.task, lex, vis.d["dev"][0], rep_meter)
        if ch.categories[key]["replication"]["genuine"]:
            out.append(key)
    return out


def simplify(prog, rep, lex, vis: Visible) -> dict:
    if rep != "R1":
        return prog
    cur, s = copy.deepcopy(prog), vis.score(prog, rep, lex)
    changed = True
    while changed and cur["filters"]:
        changed = False
        for i in range(len(cur["filters"])):
            trial = copy.deepcopy(cur)
            trial["filters"].pop(i)
            if vis.score(trial, rep, lex) >= s:
                cur, changed = trial, True
                break
    return cur


def structures() -> list[dict]:
    keys = list(SPACE)
    out = []
    for vals in itertools.product(*(SPACE[k] for k in keys)):
        st = dict(zip(keys, vals))
        if st["engine"] == "cegis" and st["staged_eps"] is not None:
            continue                          # one inventor round: nothing to stop between
        out.append(st)
    return out


def run_policy(struct: dict, task_name: str, seed: int, budget_case_evals: int, d: dict, prior: dict | None,
               vis: Visible | None = None) -> dict:
    """Execute one research policy for real (early stopping saves the CPU it reports)."""
    t0 = time.process_time()
    vis = vis or Visible(task_name, d)
    log = {"structure": struct}
    hname, hprog, hscore = screen(vis)
    lex0 = base_lex()
    log.update(heuristic=hname, heuristic_visible=hscore)
    h_weak = None
    if struct["sufficiency"]:
        h_weak = weaknesses(hprog, "R1", lex0, vis, prior, seed)
        log["heuristic_weaknesses"] = h_weak
        if not h_weak:
            return _done(log, hprog, "R1", dict(lex0.groups), "stopped: heuristic sufficient", t0)
    eps = struct["staged_eps"]
    hist = []

    def on_round(r, best, rep, lex):
        hist.append(vis.score(best, rep, lex) if best else 0.0)
        return eps is not None and len(hist) >= 2 and hist[-1] - hist[-2] <= eps

    pr = copy.deepcopy(prior) if (prior and struct["engine"] == "coevo_conditioned") else None
    res = coevo.research(task_name, ENGINES[struct["engine"]], seed=seed, d=d, budget_case_evals=budget_case_evals,
                         prior=pr, efficiency=EFFICIENT, on_round=on_round if eps is not None else None)
    prog, rep, lex = res["program"], res["rep"], base_lex(res["lexicon"])
    log.update(rounds_run=len(res["rounds"]), case_evals=res["case_evals"]["total"])
    if struct["simplify"]:
        prog = simplify(prog, rep, lex, vis)
    if struct["value_delta"] is not None:
        s_res = vis.score(prog, rep, lex)
        if h_weak is None:
            h_weak = weaknesses(hprog, "R1", lex0, vis, prior, seed)
        r_weak = weaknesses(prog, rep, lex, vis, prior, seed)
        log.update(researched_visible=s_res, researched_weaknesses=r_weak, heuristic_weaknesses=h_weak)
        if s_res < hscore + struct["value_delta"] or len(r_weak) > len(h_weak):
            return _done(log, hprog, "R1", dict(lex0.groups), "kept heuristic: research did not pay", t0)
    return _done(log, prog, rep, dict(lex.groups), "researched program", t0)


def _done(log, prog, rep, groups, decision, t0) -> dict:
    return {**log, "program": prog, "rep": rep, "lexicon": groups, "decision": decision,
            "cpu_s": round(time.process_time() - t0, 3)}


def evaluate_structure_offline(struct: dict, runs: dict) -> list[dict]:
    """Outcome of `struct` on recorded meta-train runs, without re-running research: the trace of each engine
    run holds every round's program and CPU, and staged stopping only truncates that trace (rounds are a pure
    prefix: tests/test_autolab_v3.py checks a truncated real run against its trace)."""
    out = []
    for (task, seed), rec in sorted(runs.items()):
        cpu = rec["screen_cpu"]
        if struct["sufficiency"]:
            cpu += rec["h_weak_cpu"]
            if not rec["h_weak"]:
                out.append({"task": task, "seed": seed, "visible": rec["h_visible"], "weak": 0, "cpu_s": cpu,
                            "decision": "stopped"})
                continue
        tr = rec["engines"][struct["engine"]]
        k = len(tr["rounds"]) - 1
        if struct["staged_eps"] is not None:
            hist = [x["visible"] for x in tr["rounds"]]
            for i in range(1, len(hist)):
                if hist[i] - hist[i - 1] <= struct["staged_eps"]:
                    k = i
                    break
        rnd = tr["rounds"][k]
        cpu += rnd["cpu_s"]
        if struct["staged_eps"] is not None:      # the per-round visible check is part of the price
            cpu += sum(x["score_cpu"] for x in tr["rounds"][:k + 1])
        key = "simple" if struct["simplify"] else "raw"
        vis, weak, extra = rnd[key]["visible"], rnd[key]["weak"], rnd[key]["cpu_s"]
        cpu += extra if struct["simplify"] else 0.0
        decision = "researched"
        if struct["value_delta"] is not None:
            cpu += rnd[key]["weak_cpu"] + (0.0 if struct["sufficiency"] else rec["h_weak_cpu"])
            if vis < rec["h_visible"] + struct["value_delta"] or weak > len(rec["h_weak"]):
                vis, weak, decision = rec["h_visible"], len(rec["h_weak"]), "kept heuristic"
        out.append({"task": task, "seed": seed, "visible": vis, "weak": weak, "cpu_s": round(cpu, 3),
                    "decision": decision})
    return out


def objective(rows: list[dict], signal_tasks: set[str]) -> float:
    """Visible robustness minus the CPU price, with a penalty per genuine weakness left in the result; tasks
    whose visible scores never differ across structures carry no signal and are excluded (v2 diagnosis H1)."""
    rs = [r for r in rows if r["task"] in signal_tasks] or rows
    return round(sum(r["visible"] - 0.01 * r["weak"] - LAMBDA_PER_CPU_S * r["cpu_s"] for r in rs) / len(rs), 5)


def synthesise(runs: dict) -> dict:
    structs = structures()
    table = [(s, evaluate_structure_offline(s, runs)) for s in structs]
    tasks = sorted({t for t, _ in runs})
    spread = {t: max(r["visible"] for _, rows in table for r in rows if r["task"] == t)
              - min(r["visible"] for _, rows in table for r in rows if r["task"] == t) for t in tasks}
    signal = {t for t, v in spread.items() if v >= 0.01}
    scored = sorted(((objective(rows, signal), -i, s) for i, (s, rows) in enumerate(table)), key=lambda x: x[:2],
                    reverse=True)
    best = scored[0][2]
    return {"best": best, "objective": scored[0][0], "signal_tasks": sorted(signal), "visible_spread": spread,
            "n_structures": len(structs),
            "top5": [{"structure": s, "objective": o} for o, _, s in scored[:5]],
            "reference": {name: objective(evaluate_structure_offline(s, runs), signal) for name, s in {
                "always_evolve_coevo_evolved": {"engine": "coevo_evolved", "sufficiency": False, "staged_eps": None,
                                                "simplify": False, "value_delta": None},
                "always_cegis": {"engine": "cegis", "sufficiency": False, "staged_eps": None, "simplify": False,
                                 "value_delta": None}}.items()}}
