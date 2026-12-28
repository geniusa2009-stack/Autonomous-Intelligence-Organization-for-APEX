"""Inventor-Challenger co-evolution under one computational budget.

Inventor  = the existing CEGIS search (search.py) on a training pool of cases.
Challenger = challenger.py. Each round: the Inventor searches; the Challenger attacks the Inventor's best
program; counterexamples whose category REPLICATES on dev wording are added to the Inventor's pool; the
Inventor continues from its best program on the enlarged pool.

A *mechanism* (an inspectable dict, see `DEFAULT_MECHANISM`) says how research is done: which Inventor, which
Challenger policy, how many rounds, how many counterexamples per category, how the final program is chosen,
whether earlier capabilities seed the search. `meta.py` searches over mechanisms with the same kind of
mutation-and-selection the Inventor applies to programs.

Anti-loop rules: a category the Inventor was already trained on for RETIRE_AFTER rounds and that still
breaks it is RETIRED (no more counterexamples of it; it is reported as an unresolved limitation), so research
does not keep tuning against the same failure.

Budget unit: case evaluations (one program on one case), counted for the Inventor, the Challenger and
selection alike; CPU seconds are measured separately because the two units do not cost the same.
Nothing here reads gate data: fresh evaluation happens only in experiments_v2 (the authorized workflow).
"""

from __future__ import annotations

import copy
import json
import random
import time

from apex_one.lab.autolab import diagnostics as D
from apex_one.lab.autolab.budget import Clock
from apex_one.lab.autolab import dsl
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.challenger import Challenger, Meter, error_type, predict
from apex_one.lab.autolab.memo import Memo, NoMemo
from apex_one.lab.autolab.metamorphic import OPS, apply, classify

DEFAULT_MECHANISM = {"inventor": "cegis", "challenger": "evolved", "rounds": 4, "probe_share": 0.08,
                     "cap_per_category": 25, "selection": "pool", "reuse": False}
# v3 efficiency switches: change CPU only, never results (verified against v2 outputs in tests/test_autolab_v3.py)
EFFICIENCY = {"memo": False, "reuse_pool_features": False}
RETIRE_AFTER = 2
N_TRAIN, N_DEV, DATA_SEED = 600, 300, 0


def data(task_name: str, n_train: int = N_TRAIN, n_dev: int = N_DEV, seed: int = DATA_SEED):
    rng_t, rng_d = random.Random(f"coevo:train:{seed}"), random.Random(f"coevo:dev:{seed}")
    out = {}
    for name, pool, n, r in (("train", "train", n_train, rng_t), ("dev", "dev", n_dev, rng_d)):
        scn, cases = [], []
        while len(cases) < n:
            s = SC.sample(pool, r)
            c = SC.render(s)
            if c is not None:
                scn.append(s)
                cases.append(c)
        out[name] = (scn, cases)
    return out


def dev_suite(task, dev_scn, per_op: int = 25, memo=None) -> list:
    """Visible robustness probe: every single operator applied to dev scenarios (valid results only)."""
    out = []
    for op in OPS:
        k = 0
        for i, s in enumerate(dev_scn):
            if k >= per_op:
                break
            st, case = classify(s, apply([op], s, f"devsuite:{i}", task.field), task.field, memo)
            if st == "VALID":
                out.append((op, case))
                k += 1
    return out


def _acc(prog, rep, feats, task):
    return sum(predict(prog, rep, f, task) == f.gold_idx for f in feats) / max(1, len(feats))


def research(task_name: str, mech: dict | None = None, seed: int = 0, budget_evals: int = 300,
             library: dict | None = None, prior: dict | None = None, d=None, efficiency: dict | None = None,
             budget_case_evals: int | None = None, probe_units: int | None = None, on_round=None,
             trace: bool = False, task_obj=None, extra_groups: dict | None = None, cpu_cap_s: float | None = None,
             stop_at: int | None = None, keep_archive: int = 0) -> dict:
    """One research run on one task under one mechanism. `library` = capabilities from earlier tasks
    (programs + mined groups) used when mech['reuse']; `prior` = the learned Challenger's operator prior,
    updated in place (meta-learning across runs)."""
    clock = Clock(cpu_cap_s, stop_at) if (cpu_cap_s is not None or stop_at is not None) else None
    mech = {**DEFAULT_MECHANISM, **(mech or {})}
    eff = {**EFFICIENCY, **(efficiency or {})}
    mm = Memo() if eff["memo"] else NoMemo()
    task = task_obj or SC.ALL_TASKS[task_name]
    d = d or data(task_name)
    train_scn, train_cases = d["train"]
    dev_scn, dev_cases = d["dev"]
    lex = dsl.Lexicon()
    SC.extend_lexicon(lex)
    for g, pat in (extra_groups or {}).items():          # a new problem family's own (initial) cue groups
        if g not in lex.groups:
            lex.add(g, pat)
    seeds = []
    if mech["reuse"] and library:
        for g, pat in library.get("groups", {}).items():
            if g not in lex.groups:
                lex.add(g, pat)
        seeds = [copy.deepcopy(p) for p in library.get("programs", [])]
    total = budget_case_evals if budget_case_evals is not None else budget_evals * len(train_cases)
    scenarios = bool(dev_scn) and dev_scn[0] is not None     # families without scenarios have no metamorphic suite
    suite = dev_suite(task, dev_scn, memo=mm if eff["memo"] else None) if scenarios else []
    n_select = 15 * (len(dev_cases) + len(suite)) if mech["selection"] == "robust" else 0
    t0 = time.process_time()
    rng = random.Random(f"research:{task_name}:{seed}:{json.dumps(mech, sort_keys=True)}")
    pool = list(train_cases)
    counter = {"inventor": 0, "challenger": 0, "selection": 0}
    rounds_log, categories = [], {}
    if mech["challenger"] == "fixed" and scenarios:         # one fixed metamorphic augmentation, no feedback
        for op in OPS:
            k = 0
            for i, s in enumerate(train_scn):
                if k >= mech["cap_per_category"]:
                    break
                st, case = classify(s, apply([op], s, f"fixedaug:{i}", task.field), task.field, mm if eff["memo"] else None)
                if st == "VALID":
                    pool.append(case)
                    k += 1
    ch = None
    if mech["challenger"] in ("random", "evolved", "learned", "conditioned"):
        ch = Challenger(mech["challenger"], seed, prior=prior if prior is not None else {},
                        memo=mm if eff["memo"] else None)
    rounds = mech["rounds"] if ch else 1
    probe_budget = int(total * mech["probe_share"] / rounds) if ch else 0
    if ch and probe_units is not None:          # v3 cost regime: the probe share is set in its own units
        probe_budget = probe_units // max(1, rounds - 1)
    pool_feats: list = []
    best, best_rep, archive = None, "R1", []
    fed: dict[str, list[int]] = {}
    retired: set[str] = set()
    for r in range(rounds):
        remaining = total - n_select - sum(counter.values())
        # the inventor's share of what is left is split evenly over the rounds still to run
        inv_budget = (remaining - probe_budget * (rounds - 1 - r)) // (rounds - r) if ch else remaining
        if eff["reuse_pool_features"]:      # earlier features already carry every group mined since
            pool_feats += [dsl.featurize(c, task, lex) for c in pool[len(pool_feats):]]
            feats = list(pool_feats)
        else:
            feats = [dsl.featurize(c, task, lex) for c in pool]
        ev = S.Evaluator(feats, task, max(len(feats), inv_budget))
        ev.clock = clock
        if mech["inventor"] == "ga":
            S.r1_genetic(ev, lex, rng)
        elif mech["inventor"] == "random":
            S.r1_random_search(ev, lex, rng)
        else:
            S.cegis(ev, lex, rng, D.D2Confusion(), mine=D.mine_groups, seeds=([best] if best else []) + seeds)
        counter["inventor"] += ev.used
        if ev.best_prog is not None:
            best, best_rep = ev.best_prog, ev.best_rep
        archive.extend(a for a in sorted(ev.archive, key=lambda a: a[0], reverse=True)[:40])
        log = {"round": r, "pool": len(pool), "train_fit": list(ev.best) if ev.best else None}
        if clock is not None and clock.tripped:
            rounds_log.append(log)
            break
        if ch and r < rounds - 1:
            meter = Meter(probe_budget * 2 // 3, clock=clock)
            found = ch.probe(best, best_rep, task, lex, train_scn, meter, n_generators=10 ** 6, round_no=r)
            rep_meter = Meter(max(1, probe_budget - probe_budget * 2 // 3), clock=clock)
            new_cases = 0
            for key in sorted({x["category"] for x in found}):
                if key in retired:
                    continue
                if "replication" not in ch.categories[key] or not ch.categories[key]["replication"]["genuine"]:
                    ch.replicate(key, best, best_rep, task, lex, dev_scn, rep_meter)
                if not ch.categories[key]["replication"]["genuine"]:
                    continue
                if len(fed.get(key, [])) >= RETIRE_AFTER:
                    retired.add(key)
                    continue
                xs = [x["case"] for x in found if x["category"] == key][: mech["cap_per_category"]]
                pool.extend(xs)
                new_cases += len(xs)
                fed.setdefault(key, []).append(r)
            counter["challenger"] += meter.used + rep_meter.used
            log.update({"probe_evals": meter.used + rep_meter.used, "categories_seen": len(ch.categories),
                        "added_counterexamples": new_cases, "retired": sorted(retired)})
        if trace:
            log["program"] = copy.deepcopy(best)
            log["cpu_s"] = round(time.process_time() - t0, 4)
        rounds_log.append(log)
        if on_round is not None and r < rounds - 1 and on_round(r, best, best_rep, lex):
            break                                   # staged stopping (v3): later rounds are a pure suffix
    if best is None:                                # a CPU cap can trip before the first evaluation
        best, best_rep = dsl.simplest_program(), "R1"
    dev_feats = [mm.featurize(c, task, lex) for c in dev_cases]
    suite_feats = [mm.featurize(c, task, lex) for _, c in suite]
    if mech["selection"] == "robust" and archive:
        seen, cands = set(), []
        for fit, rep, p in sorted(archive, key=lambda a: a[0], reverse=True):
            k = json.dumps(p, sort_keys=True)
            if k not in seen:
                seen.add(k)
                cands.append((rep, p))
            if len(cands) >= 15:
                break
        scored = []
        for rep, p in cands:
            counter["selection"] += len(dev_feats) + len(suite_feats)
            scored.append((min(_acc(p, rep, dev_feats, task), _acc(p, rep, suite_feats, task)), -dsl.program_size(p), rep, p))
        _, _, best_rep, best = max(scored, key=lambda x: (x[0], x[1]))
    if ch:
        categories = ch.categories
    by_op = {}
    for (op, _), f in zip(suite, suite_feats):
        by_op.setdefault(op, []).append(predict(best, best_rep, f, task) == f.gold_idx)
    return {"task": task_name, "seed": seed, "mechanism": mech, "program": best, "rep": best_rep,
            "lexicon": dict(lex.groups), "mined": dict(lex.mined_terms),
            "train_acc": round(_acc(best, best_rep, (pool_feats[:len(train_cases)] if eff["reuse_pool_features"] and pool_feats
                                                     else [mm.featurize(c, task, lex) for c in train_cases]), task), 4),
            "dev_acc": round(_acc(best, best_rep, dev_feats, task), 4),
            "dev_suite_acc": round(_acc(best, best_rep, suite_feats, task), 4),
            "dev_suite_by_op": {k: round(sum(v) / len(v), 3) for k, v in sorted(by_op.items())},
            "case_evals": dict(counter, total=sum(counter.values()), budget=total),
            "cpu_s": round(time.process_time() - t0, 3), "rounds": rounds_log,
            "categories": {k: {kk: vv for kk, vv in v.items() if kk != "examples"} | {"example": (v.get("examples") or [None])[0]}
                           for k, v in categories.items()},
            "retired": sorted(retired), "challenger_stats": dict(ch.stats) if ch else None,
            **({"clock": clock.to_json()} if clock is not None else {}),
            **({"archive": _top_unique(archive, keep_archive)} if keep_archive else {})}


def _top_unique(archive, k: int) -> list[dict]:
    """The k best distinct programs evaluated on the training pool (v4 transfer selects among them)."""
    seen, out = set(), []
    for fit, rep, p in sorted(archive, key=lambda a: a[0], reverse=True):
        key = json.dumps(p, sort_keys=True)
        if rep == "R1" and key not in seen:
            seen.add(key)
            out.append({"fit": list(fit), "program": p})
        if len(out) >= k:
            break
    return out
