"""One complete limit-crossing cycle: detect a limit, test competing explanations with discriminating
experiments, apply the intervention the evidence supports, and either verify that the limit was crossed
(on visible data; the experiment script then checks once on the fresh gate) or conclude UNRESOLVED and pause.

Explanations and the experiment that discriminates each:
  search          same mechanism, twice the budget          -> does the visible score rise?
  representation  exhaustive scan of the bounded R1 space    -> does ANY program (<= 1 filter, the run's
                  (every seg/bind/select/abstain, <= 1 filter)  lexicon) score higher on visible data?
                                                                if not, the limit is PROVEN for that space
  evidence        the train-equivalent set of that scan      -> do programs that the training data cannot
                  (train accuracy within 0.01 of the run's)     tell apart differ on visible data? if yes,
                                                                the training evidence does not discriminate
  evaluation      robust selection over the run's archive    -> would a better selector have picked better?
Interventions: search -> 2x budget; evidence -> co-evolving challenger (it manufactures the missing evidence);
evaluation -> robust selection; representation -> none available inside the trusted DSL: UNRESOLVED.
"""

from __future__ import annotations

import itertools
import json

from apex_one.lab.autolab import coevo, dsl
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.challenger import Challenger, Meter
from apex_one.lab.autolab.meta import FIXED_EVOLUTION

GAP, GAIN = 0.03, 0.02


def bounded_space(task, lex):
    gs = S.edit_groups(task, lex)
    sels = [[s] for s in dsl.SELECTORS] + [["nearest", g] for g in gs]
    abst = [["never"]] + [["require", g] for g in gs]
    filt = [[]] + [[[k, g]] for k in dsl.FILTER_KINDS for g in gs]
    for seg, bind, sel, ab, fl in itertools.product(("none", "clause"), ("nearest", "preceding"), sels, abst, filt):
        yield {"seg": seg, "bind": bind, "filters": fl, "select": sel, "abstain": ab}


def _acc(p, feats, task):
    return sum(dsl.run_r1(p, f, task) == f.gold_idx for f in feats) / max(1, len(feats))


def scan(task, lex, train_feats, dev_feats, suite_feats, base_train: float) -> dict:
    n, best, best_eq, n_eq, evals = 0, (-1, None), (-1, None), 0, 0
    for p in bounded_space(task, lex):
        n += 1
        tr = _acc(p, train_feats, task)
        vis = min(_acc(p, dev_feats, task), _acc(p, suite_feats, task))
        evals += len(train_feats) + len(dev_feats) + len(suite_feats)
        if vis > best[0]:
            best = (vis, p)
        if tr >= base_train - 0.01:
            n_eq += 1
            if vis > best_eq[0]:
                best_eq = (vis, p)
    return {"programs": n, "case_evals": evals, "best_visible": round(best[0], 4), "best_program": best[1],
            "train_equivalent": n_eq, "best_visible_train_equivalent": round(best_eq[0], 4),
            "best_train_equivalent_program": best_eq[1]}


def visible(r: dict) -> float:
    return min(r["dev_acc"], r["dev_suite_acc"])


def detect(task_name, r, d, budget: int = 6000) -> dict:
    task = SC.ALL_TASKS[task_name]
    lex = dsl.Lexicon(r["lexicon"])
    ch = Challenger("learned", 0)
    m = Meter(budget)
    ch.probe(r["program"], r["rep"], task, lex, d["train"][0], m, n_generators=10 ** 6)
    rm = Meter(budget)
    for k in sorted(ch.categories):
        ch.replicate(k, r["program"], r["rep"], task, lex, d["dev"][0], rm)
    genuine = sorted(k for k, v in ch.categories.items() if v["replication"]["genuine"])
    return {"genuine": genuine, "found": len(ch.categories), "case_evals": m.used + rm.used,
            "gap": round(r["train_acc"] - visible(r), 4)}


def limit_cycle(task_name: str, budget_evals: int = 150, seed: int = 0) -> dict:
    d = coevo.data(task_name)
    task = SC.ALL_TASKS[task_name]
    log = {"task": task_name, "steps": []}
    base = coevo.research(task_name, FIXED_EVOLUTION, seed=seed, budget_evals=budget_evals, d=d)
    det = detect(task_name, base, d)
    log["baseline"] = {"program": base["program"], "train": base["train_acc"], "visible": visible(base),
                       "detection": det}
    if det["gap"] < GAP and not det["genuine"]:
        log["verdict"] = "NO_LIMIT_DETECTED"
        return log
    # ---- discriminating experiments
    lex = dsl.Lexicon(base["lexicon"])
    trf = [dsl.featurize(c, task, lex) for c in d["train"][1]]
    dvf = [dsl.featurize(c, task, lex) for c in d["dev"][1]]
    suf = [dsl.featurize(c, task, lex) for _, c in coevo.dev_suite(task, d["dev"][0])]
    big = coevo.research(task_name, FIXED_EVOLUTION, seed=seed, budget_evals=2 * budget_evals, d=d)
    sc = scan(task, lex, trf, dvf, suf, base["train_acc"])
    rob = coevo.research(task_name, {**FIXED_EVOLUTION, "selection": "robust"}, seed=seed, budget_evals=budget_evals, d=d)
    v0 = visible(base)
    support = {
        "search": round(visible(big) - v0, 4),
        "representation_headroom": round(sc["best_visible"] - v0, 4),
        "evidence_headroom": round(sc["best_visible_train_equivalent"] - v0, 4),
        "evaluation": round(visible(rob) - v0, 4),
    }
    explanations = {
        "search": support["search"] >= GAIN,
        "representation": support["representation_headroom"] < GAIN,      # nothing better exists in the space
        "evidence": support["evidence_headroom"] >= GAIN,                  # train cannot tell better from worse
        "evaluation": support["evaluation"] >= GAIN,
    }
    log["experiments"] = {"double_budget_visible": visible(big), "scan": {k: v for k, v in sc.items()},
                          "robust_selection_visible": visible(rob), "support": support,
                          "explanations_supported": explanations,
                          "case_evals": {"double_budget": big["case_evals"]["total"], "scan": sc["case_evals"],
                                         "robust": rob["case_evals"]["total"]}}
    # ---- interventions, in order of evidence
    plan = []
    if explanations["evidence"]:
        plan += [("evidence", {"challenger": "evolved"}), ("evidence", {"challenger": "learned"})]
    if explanations["evaluation"]:
        plan.append(("evaluation", {"selection": "robust"}))
    if explanations["evidence"] and explanations["evaluation"]:
        plan.append(("evidence+evaluation", {"challenger": "evolved", "selection": "robust"}))
    if explanations["search"]:
        plan.append(("search", {"inventor": "ga"}))
    for why, mech in plan:
        r = coevo.research(task_name, {**FIXED_EVOLUTION, **mech}, seed=seed, budget_evals=budget_evals, d=d)
        det2 = detect(task_name, r, d)
        removed = sorted(set(det["genuine"]) - set(det2["genuine"]))
        step = {"explanation": why, "mechanism": mech, "visible": visible(r), "gain": round(visible(r) - v0, 4),
                "program": r["program"], "categories_removed": removed, "categories_remaining": det2["genuine"],
                "case_evals": r["case_evals"]["total"]}
        log["steps"].append(step)
        if step["gain"] >= GAIN:
            log["verdict"] = "CROSSED_VISIBLE"
            log["crossing"] = {**step, "result": {k: r[k] for k in ("program", "rep", "lexicon", "dev_acc", "dev_suite_acc", "train_acc")}}
            return log
    log["verdict"] = "UNRESOLVED_PAUSED"
    log["reason"] = ("representation: no program in the bounded R1 space does better on visible data"
                     if explanations["representation"] else "no supported intervention improved visible robustness")
    return log


def summarise(log: dict) -> str:
    return json.dumps({k: log.get(k) for k in ("task", "verdict", "reason")}, ensure_ascii=False)
