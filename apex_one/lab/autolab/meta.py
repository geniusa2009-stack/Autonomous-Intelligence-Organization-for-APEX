"""Recursive layer: the same evolutionary operator that improves programs and test generators is applied to
research MECHANISMS (coevo.DEFAULT_MECHANISM-shaped dicts: inspectable data, never code).

`evolve` is one generic quality-diversity loop (MAP-Elites cells + mutation + crossover + a progress monitor
that pauses the search when the best score stops improving). It is used here for mechanisms; challenger.py
uses its own small population for test generators. There is exactly one meta level: mechanisms are scored by
running research with them; nothing scores the meta-search itself except the experiments (no endless tower).

Meta-score (visible data only, never the fresh gate): mean over meta-training tasks of
min(dev accuracy, dev metamorphic-suite accuracy) — a program must be right AND robust on unseen wording.
Every research run spends the same case-evaluation budget; the meta-search's own cost is reported separately.
"""

from __future__ import annotations

import copy
import json
import random
import time

from apex_one.lab.autolab import coevo

SPACE = {
    "inventor": ["cegis", "ga", "random"],
    "challenger": ["none", "fixed", "random", "evolved", "learned"],
    "rounds": [2, 3, 4, 6],
    "probe_share": [0.04, 0.08, 0.15],
    "cap_per_category": [10, 25, 60],
    "selection": ["pool", "robust"],
    "reuse": [False, True],
}
FIXED_EVOLUTION = {"inventor": "cegis", "challenger": "none", "selection": "pool", "reuse": False}
MIN_IMPROVEMENT, PATIENCE = 0.005, 2


def cell(m: dict) -> tuple:
    """Behaviour descriptor for quality-diversity: which kind of research the mechanism does."""
    return (m["inventor"], m["challenger"] if m["challenger"] in ("none", "fixed") else "adaptive", m["selection"])


def mutate(m: dict, rng: random.Random) -> dict:
    out = copy.deepcopy(m)
    for k in rng.sample(sorted(SPACE), rng.choice([1, 1, 2])):
        out[k] = rng.choice([v for v in SPACE[k] if v != out[k]])
    return out


def crossover(a: dict, b: dict, rng: random.Random) -> dict:
    """Structural composition: each component of the research process comes from one parent."""
    return {k: copy.deepcopy((a if rng.random() < 0.5 else b)[k]) for k in SPACE}


def evolve(score, seeds: list[dict], rng: random.Random, generations: int = 4, offspring: int = 5) -> dict:
    archive: dict[tuple, tuple[float, dict]] = {}
    lineage, history, cache = [], [], {}

    def ev(m, parent, how):
        k = json.dumps(m, sort_keys=True)
        if k not in cache:
            cache[k] = score(m)
        s = cache[k]
        c = cell(m)
        lineage.append({"mechanism": m, "score": s, "parent": parent, "how": how, "cell": list(c)})
        if c not in archive or s > archive[c][0]:
            archive[c] = (s, m)
        return s

    for m in seeds:
        ev({**coevo.DEFAULT_MECHANISM, **m}, None, "seed")
    best, stale, status = max(v[0] for v in archive.values()), 0, "BUDGET_DONE"
    history.append(best)
    for g in range(generations):
        elites = sorted(archive.values(), key=lambda x: -x[0])
        for _ in range(offspring):
            if len(elites) > 1 and rng.random() < 0.4:
                a, b = rng.sample(elites[:4], 2)
                child, how, parent = crossover(a[1], b[1], rng), "crossover", [cell(a[1]), cell(b[1])]
            else:
                p = elites[min(len(elites) - 1, int(rng.random() ** 2 * len(elites)))]
                child, how, parent = mutate(p[1], rng), "mutate", [cell(p[1])]
            ev(child, parent, how)
        nb = max(v[0] for v in archive.values())
        history.append(nb)
        if nb < best + MIN_IMPROVEMENT:
            stale += 1
        else:
            stale = 0
        best = max(best, nb)
        if stale >= PATIENCE:
            status = "PAUSED_NO_PROGRESS"
            break
    top = max(archive.values(), key=lambda x: x[0])
    return {"best": top[1], "best_score": top[0], "status": status, "history": history,
            "archive": [{"cell": list(c), "score": s, "mechanism": m} for c, (s, m) in sorted(archive.items())],
            "lineage": lineage, "evaluated": len(cache)}


def meta_search(tasks: list[str], seeds_rs: list[int], budget_evals: int, generations: int = 4,
                rng_seed: int = 0, data_cache: dict | None = None) -> dict:
    data_cache = data_cache if data_cache is not None else {}
    cost = {"case_evals": 0, "cpu_s": 0.0, "runs": 0}

    def score(m):
        vals = []
        for t in tasks:
            d = data_cache.setdefault(t, coevo.data(t))
            for s in seeds_rs:
                t0 = time.process_time()
                r = coevo.research(t, m, seed=s, budget_evals=budget_evals, d=d)
                cost["cpu_s"] += time.process_time() - t0
                cost["case_evals"] += r["case_evals"]["total"]
                cost["runs"] += 1
                vals.append(min(r["dev_acc"], r["dev_suite_acc"]))
        return round(sum(vals) / len(vals), 4)

    seeds = [FIXED_EVOLUTION, {"challenger": "fixed"}, {"challenger": "evolved"}, {"challenger": "learned"},
             {"inventor": "ga"}]
    out = evolve(score, seeds, random.Random(f"meta:{rng_seed}"), generations=generations)
    out["cost"] = {**cost, "cpu_s": round(cost["cpu_s"], 2)}
    return out
