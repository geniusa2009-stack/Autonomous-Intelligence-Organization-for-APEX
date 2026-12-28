"""AutoLab v4 experiments: capability expansion, cross-family transfer, curriculum (E21–E30).

E21  exact equal CPU: V3's E18 comparison re-run under a hard CPU cap (budget.Clock), replacing v3's affine
     prediction; checks which v3 conclusions survive. Capped runs replay exactly from their stop point.
E22  capability-ceiling diagnostics (ceiling.py) for every span family, visible data only.
E23  the v4 families: adapter discovery, production incumbents on visible data, the fixture corpus.
E24  discovery time on the held-out families: anytime curves, CPU to reach the from-scratch result.
E25  transfer-policy search on the six development families (leave one family out), positive / negative transfer,
     source diversity; yields the evolved policy. Visible data only.
E26  independent validation at equal CPU: V3, independent learning, fixed transfer policies, the evolved policy,
     on held-out families (gate v4) and, in-sample for the policy, the development families (gate v3).
E27  curriculum: autonomous (gap, transfer potential, progress) vs random vs fixed order vs independent learning.
E28  capability records: contracts, preconditions, limitations, proven applications, lineage.
E29  domain discovery: candidate problem families from the repository, coverage gaps and structure.
E30  gate-access audit and resources.
Zero tokens. The gates are called only here, through ledgers; research and policy search never read them.
"""

from __future__ import annotations

import copy
import json
import platform
import random
import resource
import time
from pathlib import Path

from apex_one.lab.autolab import ceiling, coevo, dsl
from apex_one.lab.autolab import efficiency as E
from apex_one.lab.autolab import experiments_v3 as V3
from apex_one.lab.autolab import families as F
from apex_one.lab.autolab import gate_v3, gate_v4
from apex_one.lab.autolab import transfer as X
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab.tasks import EVENTS

DOCS = Path(__file__).resolve().parents[3] / "docs" / "autolab"
SEEDS = (0, 1, 2)
SEARCH_SEEDS = (0, 1)
CAP_S = 1.0            # policy search
VAL_CAP_S = 1.5        # validation
E21_BUDGET_S = 3.0     # V3's E18 budget
NEG = 0.01             # a transfer is negative when it loses more than this (visible) to independent learning
SPAN = X.OLD + ["cycle_year"]
V3_MECH = {"inventor": "cegis", "challenger": "fixed", "reuse": True}   # v3's best research config at equal CPU
# Gate-v4 accesses made while the gate was built, before any v4 research ran (recorded here, once).
DEVELOPMENT_ACCESSES_V4 = [
    {"data": "the pinned v4 fresh file", "families": ["cycle_year", "fee_conflict"],
     "program": "gate_v3.SIMPLE_HEURISTIC (nearest $TARGET, require $TARGET)",
     "purpose": "smoke test of gate_v4.evaluate and real_source_probe after pinning; no research choice depends on it"}]


def _rss_mb() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def _gate_row(g: dict) -> dict:
    return {"verdict": g["verdict"], "acc": g["fresh"]["acc"], "wrong": g["fresh"]["wrong_rate"],
            "incumbent_acc": g["fresh_incumbent"]["acc"], "simple_acc": g["fresh_simple_heuristic"]["acc"],
            "absent_fp": g["absent"]["false_positive_rate"], "failed_checks": sorted(k for k, v in g["checks"].items() if not v)}


class Gates:
    def __init__(self, ledger3=None, ledger4=None):
        self.l3 = ledger3 or gate_v3.LedgerV3()
        self.l4 = ledger4 or gate_v3.LedgerV3(evaluate_fn=gate_v4.evaluate)

    def evaluate(self, run_id, family, prog, groups, purpose) -> dict:
        led = self.l4 if family in gate_v4.FAMILIES else self.l3
        return _gate_row(led.evaluate(run_id, family, prog, "R1", groups, purpose))


# ----------------------------------------------------------------------------------------------------- E21
def e21_exact_cpu(gates: Gates, budget: float, seeds, tasks, prior) -> dict:
    rows, replays, tails = [], [], {}
    data = {t: coevo.data(t) for t in tasks}
    for t in tasks:
        vis = E.Visible(t, data[t])
        for name, spec in V3.CONFIGS.items():
            if spec == "policy":
                continue
            tail = 0.0
            if spec is not None:            # the post-search scoring is fixed work: measure it once, reserve it
                mech, eff = spec
                c1 = time.process_time()
                rc = coevo.research(t, mech, seed=99, d=data[t], efficiency=eff, budget_case_evals=10 ** 12, cpu_cap_s=0.2,
                                    prior=copy.deepcopy(prior) if mech["challenger"] == "conditioned" else None)
                tail = max(0.0, time.process_time() - c1 - (rc["clock"]["search_cpu_s"] or 0.0))
                tails[f"{name}:{t}"] = round(tail, 3)
            for sd in seeds:
                c0 = time.process_time()
                if spec is None:
                    _, prog, _ = E.screen(vis)
                    groups, clock = dict(E.base_lex().groups), None
                else:
                    mech, eff = spec
                    pr = copy.deepcopy(prior) if mech["challenger"] == "conditioned" else None
                    r = coevo.research(t, mech, seed=sd, d=data[t], efficiency=eff, prior=pr, budget_case_evals=10 ** 12,
                                       cpu_cap_s=max(0.05, budget - tail))
                    prog, groups, clock = r["program"], r["lexicon"], r["clock"]
                cpu = round(time.process_time() - c0, 3)
                if spec is not None and sd == seeds[0] and t == tasks[0]:     # replay check, outside the timing
                        r2 = coevo.research(t, mech, seed=sd, d=data[t], efficiency=eff,
                                            prior=copy.deepcopy(prior) if pr is not None else None,
                                            budget_case_evals=10 ** 12, stop_at=clock["stop_point"])
                        replays.append({"config": name, "task": t, "stop_point": clock["stop_point"],
                                        "identical_program": r2["program"] == prog, "identical_dev": r2["dev_acc"] == r["dev_acc"]})
                g = gates.evaluate(f"E21:{name}:{t}:{sd}", t, prog, groups, f"E21 final program {name}")
                rows.append({"config": name, "task": t, "seed": sd, "cpu_s": cpu, "program": prog,
                             "search_cpu_s": clock["search_cpu_s"] if clock and clock["search_cpu_s"] is not None else cpu,
                             "stop_point": clock and clock["stop_point"], "fresh": g})
    summ = {}
    for split, ts in (("all_tasks", tasks), ("meta_train", V3.META_TRAIN), ("unseen", V3.UNSEEN)):
        summ[split] = {}
        for name in V3.CONFIGS:
            xs = [r for r in rows if r["config"] == name and r["task"] in ts]
            if not xs:
                continue
            n = len(xs)
            cpu = sum(r["cpu_s"] for r in xs)
            summ[split][name] = {
                "runs": n, "fresh_acc": round(sum(r["fresh"]["acc"] for r in xs) / n, 4),
                "gain_over_incumbent": round(sum(r["fresh"]["acc"] - r["fresh"]["incumbent_acc"] for r in xs) / n, 4),
                "gain_over_simple": round(sum(r["fresh"]["acc"] - r["fresh"]["simple_acc"] for r in xs) / n, 4),
                "useful": sum(r["fresh"]["verdict"] == "USEFUL_DISCOVERY_V3" for r in xs),
                "verified_or_useful": sum(r["fresh"]["verdict"] != "REJECTED" for r in xs),
                "cpu_s_mean": round(cpu / n, 3), "cpu_s_max": round(max(r["cpu_s"] for r in xs), 3),
                "search_cpu_s_mean": round(sum(r["search_cpu_s"] for r in xs) / n, 3),
                "search_cpu_s_max": round(max(r["search_cpu_s"] for r in xs), 3)}
    v3 = json.loads((DOCS / "RESULTS_V3.json").read_text())["E18"]["summary"]["all_tasks"] if (DOCS / "RESULTS_V3.json").exists() else {}
    research = {k: v for k, v in summ["all_tasks"].items() if k != "simple_heuristic"}
    best = max(research, key=lambda k: research[k]["fresh_acc"]) if research else None
    return {"budget_cpu_s": budget, "rows": rows, "summary": summ, "replays": replays, "scoring_tail_s": tails,
            "v3_reference": {k: {"fresh_acc": v["fresh_acc"], "cpu_s_mean": v["cpu_s_mean"], "cpu_s_max": v["cpu_s_max"]}
                             for k, v in v3.items()},
            "checks": {"best_research_config": best,
                       "simple_heuristic_best_on_unseen": bool(summ["unseen"]) and max(
                           summ["unseen"], key=lambda k: summ["unseen"][k]["fresh_acc"]) == "simple_heuristic",
                       "max_search_cpu_over_budget_s": round(max(r["search_cpu_s"] for r in rows) - budget, 3),
                       "max_total_cpu_over_budget_s": round(max(r["cpu_s"] for r in rows) - budget, 3),
                       "cap_rule": "search cap = budget - measured post-search scoring tail of that config and task",
                       "all_replays_identical": all(r["identical_program"] and r["identical_dev"] for r in replays)}}


# ----------------------------------------------------------------------------------------------------- E22
def e22_ceiling(fams: dict, cap: float, gates: Gates, max_programs=None) -> dict:
    out = {}
    for name in SPAN:
        fam = fams[name]
        run = X.learn(fam, cap, 0)
        d = ceiling.diagnose(fam.task, fam.lex(run["groups"]), fam.split("train"), fam.split("dev"), run["program"],
                             max_programs=max_programs)
        more = X.learn(fam, 4 * cap, 0)                     # does 4x the CPU change the visible result?
        d["found_dev_at_4x_cpu"] = round(fam.score(more["program"], "dev", more["groups"]), 4)
        # search hypothesis: exhaustive bounded search, selected on TRAINING data only, scored independently
        d["fresh_found"] = gates.evaluate(f"E22:found:{name}", name, run["program"], run["groups"], "E22 search hypothesis")
        d["fresh_best_train_in_space"] = gates.evaluate(f"E22:exhaustive:{name}", name, d["best_train_program"],
                                                        run["groups"], "E22 search hypothesis")
        out[name] = d
    counts = {}
    for d in out.values():
        top = max(d["errors"], key=d["errors"].get) if any(d["errors"].values()) else "none"
        counts[top] = counts.get(top, 0) + 1
    return {"by_family": out, "dominant_error_class_count": counts,
            "signal_limited": sorted(n for n, d in out.items() if d["oracle_gap_cause"] == "signal"),
            "search_limited": sorted(n for n, d in out.items() if d["oracle_gap_cause"] == "search")}


# ----------------------------------------------------------------------------------------------------- E23
def e23_families(fams: dict) -> dict:
    cy, cf = fams["cycle_year"], fams["fee_conflict"]
    fx = F.fixture_documents()
    simple = gate_v3.SIMPLE_HEURISTIC
    out = {"cycle_year": {
        "adapter": F.discover_adapter(cy.split("train"), F.with_kind(F.CYCLE_TASK, "date")),
        "incumbent_visible": {s: round(sum(F.cycle_incumbent(c.text) == c.gold["cycle_year"] for c in cy.split(s))
                                       / len(cy.split(s)), 4) for s in ("train", "dev")},
        "simple_heuristic_visible": {s: round(F.value_acc(simple, cy.split(s), F.CYCLE_TASK, cy.lex()), 4) for s in ("train", "dev")},
        "fixtures": [{"doc": c.family, "label": c.gold["cycle_year"], "incumbent": F.cycle_incumbent(c.text),
                      "candidates": len(F.candidates(c.text, "year"))} for c in fx],
        "fixture_note": "SYNTHETIC project-authored corpus; development evidence only"},
        "fee_conflict": {
        "labels": {s: {lab: sum(g == lab for *_, g in cf.split(s)) for lab in F.LABELS} for s in ("train", "dev")},
        "incumbent_visible": {s: round(sum(F.conflict_incumbent(a, b) == g for a, b, g in cf.split(s)) / len(cf.split(s)), 4)
                              for s in ("train", "dev")},
        "simple_heuristic_visible": {s: round(cf.score(simple, s), 4) for s in ("train", "dev")}}}
    return out


# ----------------------------------------------------------------------------------------------------- E24
def e24_discovery_time(fams, lib, sigs, caps, seeds, evolved) -> dict:
    out = {}
    pols = {"independent": X.SCRATCH, "seed_all": X.FIXED["seed_all"], "direct_nearest": X.FIXED["direct_nearest"],
            "seed_nearest3_general": X.FIXED["seed_nearest3_general"]}
    if evolved != X.SCRATCH:
        pols["evolved"] = evolved
    else:                                    # the same policy twice: measures the noise of the metric itself
        pols["independent_repeat"] = dict(X.SCRATCH)
    pool = {n: fams[n] for n in X.OLD}
    for t in X.HELDOUT:
        fam = fams[t]
        curves = {}
        for name, pol in pols.items():
            pts = []
            for cap in (caps if pol["use"] == "seed" else caps[:1]):
                for sd in seeds:
                    r = X.run_policy(pol, fam, lib, sigs, cap, sd, X.OLD, pool)
                    pts.append({"cap_s": cap, "seed": sd, "cpu_s": r["cpu_s"], "dev": round(fam.score(r["program"], "dev", r["groups"]), 4)})
            curves[name] = pts
        def med(xs):
            xs = sorted(xs)
            return xs[len(xs) // 2]
        ref = med([p["dev"] for p in curves["independent"] if p["cap_s"] == caps[-1]])
        reach = {}
        for name, pts in curves.items():           # first cap whose MEDIAN (over seeds) reaches the target
            reach[name] = None
            for cap in sorted({p["cap_s"] for p in pts}):
                at = [p for p in pts if p["cap_s"] == cap]
                if med([p["dev"] for p in at]) >= ref - 0.005:
                    reach[name] = round(sum(p["cpu_s"] for p in at) / len(at), 4)
                    break
        base = reach["independent"]
        out[t] = {"curves": curves, "target_dev": ref, "cpu_to_reach_target_s": reach, "rule": "first cap whose median "
                  "visible dev over seeds reaches the independent learner's median at the largest cap; mean CPU there",
                  "cpu_saved_vs_independent": {k: (round(1 - v / base, 3) if v and base else None) for k, v in reach.items()}}
    return out


# ----------------------------------------------------------------------------------------------------- E25
def e25_policy_search(fams, lib, sigs, cap, seeds) -> dict:
    memo, rows = {}, []
    for t in X.OLD:
        allowed = [n for n in X.OLD if n != t]
        pool = {n: fams[n] for n in allowed}
        for sd in seeds:
            for pol in X.POLICY_SPACE:
                r = X.run_policy(pol, fams[t], lib, sigs, cap, sd, allowed, pool, memo=memo)
                rows.append({"target": t, "seed": sd, "policy": X.policy_name(pol), "cpu_s": r["cpu_s"],
                             "dev": round(fams[t].score(r["program"], "dev", r["groups"]), 4),
                             "from_library": r["from_library"], "hedge_rejected": r["transfer_rejected_by_hedge"],
                             "selected_by": r["selected_by"], "rejected_seeds": r.get("rejected_seeds", 0)})
    base = {(r["target"], r["seed"]): r["dev"] for r in rows if r["policy"] == X.policy_name(X.SCRATCH)}
    table = {}
    for pol in X.POLICY_SPACE:
        name = X.policy_name(pol)
        xs = [r for r in rows if r["policy"] == name]
        d = [r["dev"] - base[(r["target"], r["seed"])] for r in xs]
        cpu = sum(r["cpu_s"] for r in xs)
        table[name] = {"policy": pol, "mean_delta_dev": round(sum(d) / len(d), 4),
                       "positive_rate": round(sum(x > NEG for x in d) / len(d), 3),
                       "negative_rate": round(sum(x < -NEG for x in d) / len(d), 3),
                       "mean_cpu_s": round(cpu / len(xs), 4), "mean_dev": round(sum(r["dev"] for r in xs) / len(xs), 4),
                       "library_program_chosen": round(sum(r["from_library"] for r in xs) / len(xs), 3),
                       "hedge_rejections": sum(r["hedge_rejected"] for r in xs)}
    obj = {k: v["mean_delta_dev"] - 0.5 * v["negative_rate"] for k, v in table.items()}
    best = max(table, key=lambda k: (round(obj[k], 4), -table[k]["mean_cpu_s"]))
    by_sources = {}
    for s in X.SOURCES:
        xs = [v for v in table.values() if v["policy"]["sources"] == s]
        by_sources[s] = round(sum(v["mean_delta_dev"] for v in xs) / len(xs), 4)
    return {"rows": rows, "table": table, "objective": {k: round(v, 4) for k, v in obj.items()},
            "evolved": table[best]["policy"], "evolved_name": best, "mean_delta_by_sources": by_sources,
            "search": f"exhaustive over {len(X.POLICY_SPACE)} policies, leave-one-family-out, seeds {list(seeds)}"}


# ----------------------------------------------------------------------------------------------------- E26
def e26_validation(gates, fams, lib, sigs, evolved, cap, seeds, families) -> dict:
    configs = {"v3": None, "independent": X.SCRATCH, **X.FIXED, "evolved": evolved}
    rows = []
    for t in families:
        fam = fams[t]
        allowed = [n for n in X.OLD if n != t]
        pool = {n: fams[n] for n in allowed}
        for name, pol in configs.items():
            for sd in seeds:
                if pol is None:
                    c0 = time.process_time()
                    run = X.learn(fam, cap, sd, mech=V3_MECH if t in X.OLD else None)
                    r = {"program": run["program"], "groups": run["groups"], "cpu_s": round(time.process_time() - c0, 4),
                         "from_library": False}
                else:
                    r = X.run_policy(pol, fam, lib, sigs, cap, sd, allowed, pool)
                g = gates.evaluate(f"E26:{name}:{t}:{sd}", t, r["program"], r["groups"], f"E26 final program {name}")
                rows.append({"config": name, "family": t, "seed": sd, "cpu_s": r["cpu_s"], "program": r["program"],
                             "groups": r["groups"], "dev": round(fam.score(r["program"], "dev", r["groups"]), 4),
                             "from_library": r["from_library"], "fresh": g})
    summ = {}
    for split, ts in (("heldout", X.HELDOUT), ("development_in_sample", X.OLD)):
        summ[split] = {}
        for name in configs:
            xs = [r for r in rows if r["config"] == name and r["family"] in ts]
            if not xs:
                continue
            ind = {(r["family"], r["seed"]): r["fresh"]["acc"] for r in rows if r["config"] == "independent"}
            dt = [r["fresh"]["acc"] - ind[(r["family"], r["seed"])] for r in xs]
            n, cpu = len(xs), sum(r["cpu_s"] for r in xs)
            summ[split][name] = {
                "runs": n, "fresh_acc": round(sum(r["fresh"]["acc"] for r in xs) / n, 4),
                "dev_acc": round(sum(r["dev"] for r in xs) / n, 4),
                "gain_over_incumbent": round(sum(r["fresh"]["acc"] - r["fresh"]["incumbent_acc"] for r in xs) / n, 4),
                "gain_over_simple": round(sum(r["fresh"]["acc"] - r["fresh"]["simple_acc"] for r in xs) / n, 4),
                "transfer_delta_vs_independent": round(sum(dt) / n, 4),
                "positive_transfer_runs": sum(x > NEG for x in dt), "negative_transfer_runs": sum(x < -NEG for x in dt),
                "useful": sum(r["fresh"]["verdict"].startswith("USEFUL") for r in xs),
                "verified_or_useful": sum(r["fresh"]["verdict"] != "REJECTED" for r in xs),
                "cpu_s_mean": round(cpu / n, 4), "cpu_s_max": round(max(r["cpu_s"] for r in xs), 4),
                "fresh_gain_over_incumbent_per_cpu_hour": round(sum(r["fresh"]["acc"] - r["fresh"]["incumbent_acc"] for r in xs)
                                                                / (cpu / 3600), 1) if cpu else None}
        by_family = {}
        for t in ts:
            by_family[t] = {name: {"fresh_acc": round(sum(r["fresh"]["acc"] for r in rows if r["config"] == name and r["family"] == t)
                                                      / max(1, sum(1 for r in rows if r["config"] == name and r["family"] == t)), 4),
                                   "verdicts": sorted({r["fresh"]["verdict"] for r in rows if r["config"] == name and r["family"] == t})}
                            for name in configs}
            first = next((r for r in rows if r["family"] == t), None)
            if first:
                by_family[t]["incumbent_acc"] = first["fresh"]["incumbent_acc"]
                by_family[t]["simple_acc"] = first["fresh"]["simple_acc"]
        summ[split + "_by_family"] = by_family
    probe = {}
    if "cycle_year" in families and gates.l4._eval is gate_v4.evaluate:
        for name in configs:
            r = next(r for r in rows if r["config"] == name and r["family"] == "cycle_year" and r["seed"] == seeds[0])
            probe[name] = gate_v4.real_source_probe(r["program"], r["groups"])
    return {"cap_s": cap, "rows": rows, "summary": summ, "real_source_probe_cycle_year": probe}


# ----------------------------------------------------------------------------------------------------- E27
def _transferable(prog, task) -> dict | None:
    a = X.abstract(prog, task)
    return None if X.is_shortcut(a) else a


def e27_curriculum(gates, fams, slices: int, cap: float, seeds) -> dict:
    names = SPAN
    out = {}
    for strategy in ("autonomous", "random", "fixed_order", "independent"):
        runs = []
        for sd in seeds:
            rng = random.Random(f"curriculum:{strategy}:{sd}")
            best = {n: {"dev": 0.0, "program": None, "groups": None} for n in names}
            last_gain = {n: 1.0 for n in names}
            library: list[dict] = []
            curve, picks, c0 = [], [], time.process_time()
            for k in range(slices):
                if strategy == "autonomous":
                    def prio(n):
                        gap = 1 - best[n]["dev"]
                        pot = 0.0
                        if library:
                            ok = [p for p in library if X.precondition_ok(p, fams[n])]
                            if ok:
                                pot = max(0.0, max(fams[n].score(p, "train") for p in ok) - best[n]["dev"])
                        return gap * (0.5 + last_gain[n]) * (1 + pot)
                    n = max(names, key=lambda m: (round(prio(m), 6), -names.index(m)))
                elif strategy == "random":
                    n = rng.choice(names)
                else:
                    n = names[k % len(names)]
                seeds_ = [] if strategy == "independent" else list(library)
                own = best[n]["program"] and _transferable(best[n]["program"], fams[n].task)
                if own:
                    seeds_.append(own)
                run = X.learn(fams[n], cap, sd * 1000 + k, seeds=seeds_)
                dev = fams[n].score(run["program"], "dev", run["groups"])
                gain = max(0.0, dev - best[n]["dev"])
                last_gain[n] = gain
                if dev > best[n]["dev"] or best[n]["program"] is None:
                    best[n] = {"dev": dev, "program": run["program"], "groups": run["groups"]}
                if strategy != "independent":
                    for p in [run["program"]] + [a["program"] for a in run["archive"][:5]]:
                        a = _transferable(p, fams[n].task)
                        if a is not None and a not in library:
                            library.append(a)
                picks.append(n)
                curve.append(round(sum(b["dev"] for b in best.values()) / len(names), 4))
            cpu = round(time.process_time() - c0, 3)
            fresh = {}
            for n in names:
                if best[n]["program"] is not None:
                    fresh[n] = gates.evaluate(f"E27:{strategy}:{n}:{sd}", n, best[n]["program"], best[n]["groups"],
                                              f"E27 curriculum final {strategy}")
            runs.append({"seed": sd, "picks": picks, "curve": curve, "cpu_s": cpu,
                         "final_mean_dev": curve[-1], "auc_dev": round(sum(curve) / len(curve), 4),
                         "families_never_trained": sorted(set(names) - set(picks)),
                         "fresh_mean_acc": round(sum(g["acc"] for g in fresh.values()) / len(names), 4),
                         "fresh_gain_over_incumbent": round(sum(g["acc"] - g["incumbent_acc"] for g in fresh.values()) / len(names), 4),
                         "verified_or_useful": sum(g["verdict"] != "REJECTED" for g in fresh.values()),
                         "useful": sum(g["verdict"].startswith("USEFUL") for g in fresh.values()),
                         "fresh_by_family": {n: g["acc"] for n, g in fresh.items()}})
        m = len(runs)
        out[strategy] = {"runs": runs, "mean": {k: round(sum(r[k] for r in runs) / m, 4) for k in
                                                ("final_mean_dev", "auc_dev", "fresh_mean_acc", "fresh_gain_over_incumbent",
                                                 "verified_or_useful", "useful", "cpu_s")}}
    return {"slices": slices, "slice_cap_s": cap, "families": names, "strategies": out}


# ----------------------------------------------------------------------------------------------------- E28
def e28_capabilities(lib: dict, fams: dict, e25: dict, e26: dict) -> dict:
    used = {}
    for r in e26["rows"]:
        if r["from_library"]:
            a = json.dumps(X.abstract(r["program"], fams[r["family"]].task), sort_keys=True)
            ind = next(x for x in e26["rows"] if x["config"] == "independent" and x["family"] == r["family"] and x["seed"] == r["seed"])
            used.setdefault(a, []).append({"family": r["family"], "config": r["config"], "seed": r["seed"],
                                           "fresh_delta_vs_independent": round(r["fresh"]["acc"] - ind["fresh"]["acc"], 4),
                                           "cpu_s": r["cpu_s"], "independent_cpu_s": ind["cpu_s"]})
    records = []
    for key, c in sorted(lib["capabilities"].items(), key=lambda kv: (kv[1]["origin"] or "", kv[0])):
        p = c["program"]
        kinds = sorted({fams[n].task.kind for n in c["visible"]}) if c["visible"] else []
        good = sorted(n for n, v in c["visible"].items() if v >= 0.85)
        cls = ("domain-specific shortcut (mined cue n-grams of its origin family)" if c["shortcut"] else
               "general principle" if len({fams[n].task.kind for n in good}) >= 2 else
               "family-specific" if good else "weak")
        t0 = time.process_time()
        nev = 0
        if not c["shortcut"]:
            for n in c["visible"]:
                fams[n].score(p, "dev")
                nev += len(fams[n].split("dev"))
        us = round((time.process_time() - t0) / max(1, nev) * 1e6, 2) if nev else None
        records.append({
            "id": _cid(key), "program": p, "class": cls,
            "lineage": {"origin_family": c["origin"], "also_found_in": sorted(set(c["origins"]) - {c["origin"]}),
                        "how": "abstracted from a scratch CEGIS run (library build, cap 1.0 s, seed 0)"},
            "preconditions": {"roles": sorted({g for g in json.dumps(p).split('"') if g.startswith("$")}),
                              "groups": X.needed_groups(p), "candidate_kinds_applied": kinds},
            "io_contract": "text + the family's $TARGET/$VETO cue groups -> index of one candidate, or abstain",
            "transformation": _describe(p), "complexity": {"program_size": dsl.program_size(p), "us_per_case": us},
            "visible_by_family": c["visible"],
            "limitations": sorted(n for n, v in c["visible"].items() if v < 0.6),
            "proven_applications": used.get(key, [])})
    return {"records": records, "n": len(records),
            "by_class": {k: sum(r["class"] == k for r in records) for k in sorted({r["class"] for r in records})}}


def _cid(key: str) -> str:
    import hashlib

    return hashlib.sha256(key.encode()).hexdigest()[:10]


def _describe(p: dict) -> str:
    parts = [f"segments={p['seg']}", f"binding={p['bind']}"]
    parts += [f"{k}({g})" for k, g in p["filters"]]
    parts.append("select " + " ".join(p["select"]))
    parts.append("abstain unless " + p["abstain"][1] if p["abstain"][0] == "require" else "never abstain")
    return "; ".join(parts)


# ----------------------------------------------------------------------------------------------------- E29
INVENTORY = [
    {"problem": "cycle_year", "subsystem": "apex_one/research/authority.py detect_cycle_year", "labels": "fixture manifest + generator",
     "status": "implemented in v4"},
    {"problem": "fee_conflict", "subsystem": "apex_one/research/contradiction/hunter.py VALUE_CONFLICT", "labels": "scenario pairs",
     "status": "implemented in v4"},
    {"problem": "stale_cycle", "subsystem": "hunter.py STALE_CYCLE + verification/verifier.py freshness",
     "labels": "composition: cycle_year output compared with Mission.cycle_year", "status": "candidate (composition)"},
    {"problem": "scope_difference", "subsystem": "hunter.py 'domestic' qualifier rule", "labels": "none in repository",
     "status": "no labelled formulation"},
    {"problem": "source_authority", "subsystem": "research/authority.py classify (URL rules)", "labels": "none beyond the rule itself",
     "status": "no labelled formulation"},
    {"problem": "opportunity_insights", "subsystem": "apex_one/opportunity/modeler.py", "labels": "rule-built from FactLocks",
     "status": "no learnable target"},
    {"problem": "requirement_matching / achievement_ranking / decision_optimization", "subsystem": "not in APEX ONE",
     "labels": "-", "status": "not available (expected in the APEX CV engine, which this session could not locate)"},
]


def e29_discovery(fams: dict, sigs: dict, e22: dict, e26: dict) -> dict:
    covered = {e for evs in SC.FIELDS.values() for e in evs}
    gaps = [{"event": e, "kind": EVENTS[e][0], "assessment": "procedural variant of a known family (same candidate kind, "
             "same generator): not evidence of cross-domain generalisation"} for e in sorted(EVENTS) if e not in covered]
    novelty = {n: round(min(X.distance(sigs[n], sigs[m]) for m in X.OLD if m != n), 3) for n in fams}
    unsolved = sorted({r["family"] for r in e26["rows"]} - {r["family"] for r in e26["rows"] if r["fresh"]["verdict"] != "REJECTED"})
    ranked = sorted(fams, key=lambda n: -novelty[n])
    return {"inventory": INVENTORY, "coverage_gaps": gaps, "structural_novelty": novelty, "ranked_by_novelty": ranked,
            "unsolved_by_any_v4_config": unsolved,
            "ceiling_limited": {n: max(d["errors"], key=d["errors"].get) for n, d in e22["by_family"].items() if any(d["errors"].values())}}


# ----------------------------------------------------------------------------------------------------- run
def run_all(out_dir: Path, quick: bool = False, gates: Gates | None = None) -> dict:
    t0, c0 = time.time(), time.process_time()
    gates = gates or Gates()
    res = {"schema": "autolab-v4", "zero_token": True, "gates": {"extraction_tasks": 3, "v4_families": 4},
           "environment": {"python": platform.python_version(), "machine": platform.machine()}, "resources": {}}

    def mark(name, c):
        res["resources"][name] = {"cpu_s": round(time.process_time() - c, 2), "peak_rss_mb": _rss_mb()}

    seeds = (0,) if quick else SEEDS
    c = time.process_time()
    prior = json.loads((DOCS / "RESULTS_V3.json").read_text())["E16_prior"]["conditioned"]
    res["E21"] = e21_exact_cpu(gates, 0.4 if quick else E21_BUDGET_S, seeds, ["fee"] if quick else V3.TASKS, prior)
    mark("E21", c)
    c = time.process_time()
    fams = {n: X.Family(n) for n in X.OLD + X.HELDOUT}
    sigs = {n: f.signature() for n, f in fams.items()}
    for f in fams.values():
        f.feats("train"), f.feats("dev")
    res["signatures"] = {n: [round(x, 3) for x in s] for n, s in sigs.items()}
    mark("setup", c)
    c = time.process_time()
    res["E22"] = e22_ceiling(fams, 0.2 if quick else CAP_S, gates, max_programs=500 if quick else None)
    mark("E22", c)
    res["E23"] = e23_families(fams)
    c = time.process_time()
    lib = X.build_library({n: fams[n] for n in X.OLD}, 0.2 if quick else CAP_S)
    res["library"] = {"n_capabilities": len(lib["capabilities"]), "shortcuts": sum(v["shortcut"] for v in lib["capabilities"].values()),
                      "runs": lib["runs"], "cpu_s": lib["cpu_s"]}
    mark("library", c)
    c = time.process_time()
    res["E25"] = e25_policy_search(fams, lib, sigs, 0.2 if quick else CAP_S, (0,) if quick else SEARCH_SEEDS)
    evolved = res["E25"]["evolved"]
    mark("E25", c)
    c = time.process_time()
    res["E24"] = e24_discovery_time(fams, lib, sigs, (0.05, 0.1) if quick else (0.05, 0.1, 0.2, 0.4, 0.8, 1.6), seeds, evolved)
    mark("E24", c)
    c = time.process_time()
    res["E26"] = e26_validation(gates, fams, lib, sigs, evolved, 0.2 if quick else VAL_CAP_S, seeds,
                                X.HELDOUT + (["fee"] if quick else X.OLD))
    mark("E26", c)
    c = time.process_time()
    res["E27"] = e27_curriculum(gates, fams, 4 if quick else 14, 0.1 if quick else 0.5, seeds)
    mark("E27", c)
    res["E28"] = e28_capabilities(lib, fams, res["E25"], res["E26"])
    res["E29"] = e29_discovery(fams, sigs, res["E22"], res["E26"])
    res["E30"] = {"v3_fresh_gate_v4_session": gates.l3.summary(),
                  "v4_fresh_gate": {**gates.l4.summary(), "gate_development": DEVELOPMENT_ACCESSES_V4,
                                    "tests": "tests/test_autolab_v4.py reads the gate file for pin/tamper checks and "
                                             "evaluates one fixed heuristic (no selection)"},
                  "research_reads_protected_data": False}
    for r in res["E26"]["rows"]:
        r.pop("groups", None)
    res["compute"] = {"wall_s": round(time.time() - t0, 1), "cpu_s": round(time.process_time() - c0, 1), "peak_rss_mb": _rss_mb()}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "RESULTS_V4.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n")
    (out_dir / "RESULTS_V4.md").write_text(markdown(res))
    return res


def markdown(res: dict) -> str:
    L = ["# AutoLab v4 results (generated by `apex-one lab autolab-v4-experiments`)", "",
         "Zero tokens: no hosted or local model inference. Gate v3 scores the six extraction tasks; gate v4 (its own pinned "
         "fresh file) scores cycle_year and fee_conflict. Every CPU budget is a hard cap (budget.Clock).", ""]
    e = res["E21"]
    L += [f"## E21 V3's equal-CPU comparison under an exact {e['budget_cpu_s']} s cap", "",
          "| config | fresh acc | gain vs incumbent | gain vs simple | VERIFIED+ | USEFUL | search CPU s mean / max | total CPU s mean / max | v3 CPU s mean / max |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k, v in e["summary"]["all_tasks"].items():
        ref = e["v3_reference"].get(k, {})
        L.append(f"| {k} | {v['fresh_acc']} | {v['gain_over_incumbent']} | {v['gain_over_simple']} | {v['verified_or_useful']} | "
                 f"{v['useful']} | {v['search_cpu_s_mean']} / {v['search_cpu_s_max']} | {v['cpu_s_mean']} / {v['cpu_s_max']} | "
                 f"{ref.get('cpu_s_mean')} / {ref.get('cpu_s_max')} |")
    L += ["", f"Checks: `{json.dumps(e['checks'])}`", ""]
    L += ["## E22 Capability ceiling (visible data)", "",
          "| family | found dev | 4x CPU | dev oracle | union | train-equivalent programs (dev range) | recall | cue | token ties | errors | cause |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, d in res["E22"]["by_family"].items():
        L.append(f"| {n} | {d['found_dev']} | {d['found_dev_at_4x_cpu']} | {d['dev_oracle']} | {d['union_coverage']} | "
                 f"{d['train_equivalent_programs']} {d['train_equivalent_dev_range']} | {d['candidate_recall']} | {d['cue_presence']} | "
                 f"{d['token_ties_dev']} | {json.dumps(d['errors'])} | {d['oracle_gap_cause']} |")
    L += ["", "Search hypothesis (exhaustive bounded search, selected on training data):", ""]
    for n, d in res["E22"]["by_family"].items():
        L.append(f"- {n}: found train {d['found_train']} / dev {d['found_dev']} / fresh {d['fresh_found']['acc']}; "
                 f"exhaustive best-train {d['max_train_in_space']} / dev {d['best_train_program_dev']} / fresh "
                 f"{d['fresh_best_train_in_space']['acc']} ({d['fresh_best_train_in_space']['verdict']})")
    e23 = res["E23"]
    L += ["", "## E23 New families", "", f"cycle_year adapter (start kind 'date'): `{json.dumps(e23['cycle_year']['adapter'])}`",
          f"incumbent visible {e23['cycle_year']['incumbent_visible']}, simple heuristic {e23['cycle_year']['simple_heuristic_visible']}",
          f"fee_conflict incumbent visible {e23['fee_conflict']['incumbent_visible']}, simple {e23['fee_conflict']['simple_heuristic_visible']}", ""]
    s = res["E25"]
    L += ["## E25 Transfer-policy search (development families, visible dev)", "", s["search"], "",
          "| policy | mean Δdev vs independent | positive | negative | library program chosen | hedge rejections | CPU s |", "|---|---|---|---|---|---|---|"]
    for k, v in sorted(s["table"].items(), key=lambda kv: -s["objective"][kv[0]])[:12]:
        L.append(f"| {k} | {v['mean_delta_dev']} | {v['positive_rate']} | {v['negative_rate']} | {v['library_program_chosen']} | "
                 f"{v['hedge_rejections']} | {v['mean_cpu_s']} |")
    L += ["", f"Evolved: `{s['evolved_name']}`. Mean Δ by sources: {s['mean_delta_by_sources']}", ""]
    L += ["## E24 Discovery time (held-out families)", ""]
    for t, v in res["E24"].items():
        L.append(f"- {t}: target dev {v['target_dev']}; CPU to reach it {v['cpu_to_reach_target_s']}; saved {v['cpu_saved_vs_independent']}")
    for split in ("heldout", "development_in_sample"):
        L += ["", f"## E26 Validation at equal CPU ({split})", "",
              "| config | fresh acc | dev | gain vs incumbent | gain vs simple | Δ vs independent | +/- transfer runs | VERIFIED+ | USEFUL | CPU s mean / max |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for k, v in res["E26"]["summary"].get(split, {}).items():
            L.append(f"| {k} | {v['fresh_acc']} | {v['dev_acc']} | {v['gain_over_incumbent']} | {v['gain_over_simple']} | "
                     f"{v['transfer_delta_vs_independent']} | {v['positive_transfer_runs']}/{v['negative_transfer_runs']} | "
                     f"{v['verified_or_useful']} | {v['useful']} | {v['cpu_s_mean']} / {v['cpu_s_max']} |")
        L += ["", f"By family: `{json.dumps(res['E26']['summary'].get(split + '_by_family', {}))}`"]
    L += ["", "## E27 Curriculum", "", "| strategy | final mean dev | AUC dev | fresh acc | gain vs incumbent | VERIFIED+ | USEFUL | CPU s |",
          "|---|---|---|---|---|---|---|---|"]
    for k, v in res["E27"]["strategies"].items():
        m = v["mean"]
        L.append(f"| {k} | {m['final_mean_dev']} | {m['auc_dev']} | {m['fresh_mean_acc']} | {m['fresh_gain_over_incumbent']} | "
                 f"{m['verified_or_useful']} | {m['useful']} | {m['cpu_s']} |")
    L += ["", f"## E28 Capabilities: {res['E28']['n']} records, {res['E28']['by_class']}", "",
          f"## E29 Domain discovery: novelty {res['E29']['structural_novelty']}; unsolved {res['E29']['unsolved_by_any_v4_config']}", "",
          f"## E30 Audit: `{json.dumps(res['E30'], default=str)[:1500]}`", "", f"Resources: `{json.dumps(res['resources'])}`",
          f"Compute: {res['compute']}", ""]
    return "\n".join(L)
