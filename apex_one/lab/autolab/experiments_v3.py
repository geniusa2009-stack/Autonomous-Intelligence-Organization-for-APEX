"""AutoLab v3 experiments: research efficiency, when not to evolve, transferable learning from failure.

E14 cost diagnosis        where the CPU of each mechanism goes; how much work is repeated
E15 efficiency mechanisms memoisation and pool-feature reuse: identical outputs (fingerprints), CPU saved
E16 learning from failure the v2 learned prior and the v3 structure-conditioned prior, learned on meta-train
                          tasks; judged on unseen tasks by genuine weaknesses per CPU-second and by prediction
                          of the weaknesses the fresh v3 gate finds
E17 policy synthesis      exhaustive search over research-policy structures on meta-train traces (visible data)
E18 equal-CPU comparison  eight configurations, same CPU budget per run, judged once each by gate v3
E19 v2 meta diagnosis     why v2's meta-learning did not transfer (published v2 aggregates only)
E20 gate-access audit     every protected-gate access of v1, v2 and v3, by kind

This orchestration module is not autonomous research: it holds the gate ledger and calls gate v3 once per
final program. Autonomous modules (efficiency, metalearn, costmodel, coevo, challenger) never import a gate.
"""

from __future__ import annotations

import copy
import hashlib
import json
import platform
import time
from pathlib import Path

from apex_one.lab.autolab import coevo, costmodel, gate_v3, metalearn
from apex_one.lab.autolab import efficiency as E
from apex_one.lab.autolab.scenario import ALL_TASKS

META_TRAIN = ["deadline", "decision", "fee"]
UNSEEN = ["deposit", "start", "interview"]
TASKS = META_TRAIN + UNSEEN
CPU_BUDGET_S = 3.0
SEEDS = (0, 1, 2)
SYNTH_SEEDS = (100, 101)
CONFIGS = {   # name -> (mechanism, efficiency switches); simple_heuristic and adaptive_policy are special
    "simple_heuristic": None,
    "standard_evolution_ga": ({"inventor": "ga", "challenger": "none"}, None),
    "cegis": ({"inventor": "cegis", "challenger": "none"}, None),
    "fixed_adversarial": ({"inventor": "cegis", "challenger": "fixed"}, None),
    "v2_coevolution": ({"inventor": "cegis", "challenger": "evolved"}, None),
    "v2_coevolution_efficient": ({"inventor": "cegis", "challenger": "evolved"}, E.EFFICIENT),
    "conditioned_coevolution_efficient": ({"inventor": "cegis", "challenger": "conditioned"}, E.EFFICIENT),
    "adaptive_policy": "policy",
}
ENGINE_COST_KEY = {"cegis": "cegis_efficient", "coevo_evolved": "v2_coevolution_efficient",
                   "coevo_conditioned": "conditioned_coevolution_efficient"}
# Gate-v3 accesses made while the gate was built, before any v3 research ran (recorded by hand, here, once).
DEVELOPMENT_ACCESSES_V3 = [
    {"data": "first build of the v3 fresh file (superseded)", "task": "interview", "program": "nearest_target heuristic",
     "purpose": "smoke test of the gate implementation; no gate rule changed afterwards"},
    {"data": "first build (superseded)", "event": "tests/test_autolab_v3.py found two template fragments shared with "
     "train/dev wording; two templates were reworded and the file rebuilt and re-pinned before any v3 research"},
    {"data": "pinned build", "task": "interview", "program": "nearest_target heuristic",
     "purpose": "tests/test_autolab_v3.py::test_gate_v3_output_is_aggregate_only (fixed program, every test run)"}]


def _fp(r: dict) -> str:
    return hashlib.sha256(json.dumps({k: v for k, v in r.items() if k != "cpu_s"}, sort_keys=True,
                                     default=str).encode()).hexdigest()[:16]


# ------------------------------------------------------------------------------------------- E14, E15
def e14_cost(data) -> dict:
    out = {"profiles": [], "redundancy": []}
    for t in ("interview", "fee"):
        for mech, eff in (({"challenger": "none"}, None), ({"challenger": "fixed"}, None),
                          ({"challenger": "evolved"}, None), ({"challenger": "evolved"}, E.EFFICIENT)):
            out["profiles"].append(costmodel.profile(t, mech, 0, 150, data[t], eff))
        out["redundancy"].append(costmodel.redundancy(t, {"challenger": "evolved"}, 0, 150, data[t]))
    return out


def e15_equivalence(data, quick=False) -> dict:
    rows = []
    mechs = [{"challenger": "evolved"}, {"challenger": "learned", "selection": "robust"}, {"challenger": "fixed"},
             {"challenger": "none"}, {"inventor": "ga", "challenger": "none"}]
    for t in (TASKS[:2] if quick else TASKS):
        small = coevo.data(t, n_train=200, n_dev=100)
        for m in mechs:
            ref = None
            for name, eff in (("off", {}), ("memo", {"memo": True}), ("reuse", {"reuse_pool_features": True}),
                              ("both", E.EFFICIENT)):
                c = time.process_time()
                r = coevo.research(t, m, seed=3, budget_evals=40, d=small, efficiency=eff)
                cpu = time.process_time() - c
                fp = _fp(r)
                ref = ref or fp
                rows.append({"task": t, "mechanism": m, "switches": name, "fingerprint": fp, "identical": fp == ref,
                             "cpu_s": round(cpu, 3)})
    by = {}
    for r in rows:
        by.setdefault(r["switches"], []).append(r["cpu_s"])
    return {"rows": rows, "all_identical": all(r["identical"] for r in rows),
            "cpu_total_by_switches": {k: round(sum(v), 2) for k, v in by.items()}}


# ------------------------------------------------------------------------------------------- E16a, E17
def collect_traces(data, prior, k: dict, budget_s: float, quick=False) -> dict:
    runs = {}
    for t in META_TRAIN:
        vis = E.Visible(t, data[t])
        for sd in (SYNTH_SEEDS[:1] if quick else SYNTH_SEEDS):
            c = time.process_time()
            _, hprog, hvis = E.screen(vis)
            screen_cpu = time.process_time() - c
            c = time.process_time()
            hweak = E.weaknesses(hprog, "R1", E.base_lex(), vis, prior["conditioned"], sd)
            rec = {"screen_cpu": round(screen_cpu, 3), "h_visible": hvis, "h_weak": hweak,
                   "h_weak_cpu": round(time.process_time() - c, 3), "engines": {}}
            for eng, mech in E.ENGINES.items():
                res = coevo.research(t, mech, seed=sd, d=data[t], efficiency=E.EFFICIENT, trace=True,
                                     budget_case_evals=costmodel.case_evals_for(budget_s, k[ENGINE_COST_KEY[eng]]),
                                     prior=copy.deepcopy(prior["conditioned"]) if eng == "coevo_conditioned" else None)
                lex = E.base_lex(res["lexicon"])
                rounds = []
                for log in res["rounds"]:
                    p = log["program"]
                    c = time.process_time()
                    v = vis.score(p, res["rep"], lex) if p else 0.0
                    score_cpu = time.process_time() - c
                    item = {"cpu_s": log["cpu_s"], "visible": v, "score_cpu": round(score_cpu, 3)}
                    for key, prog in (("raw", p), ("simple", None)):
                        c = time.process_time()
                        prog = prog if key == "raw" else E.simplify(p, res["rep"], lex, vis)
                        simp_cpu = time.process_time() - c
                        c = time.process_time()
                        w = E.weaknesses(prog, res["rep"], lex, vis, prior["conditioned"], sd) if prog else []
                        item[key] = {"visible": vis.score(prog, res["rep"], lex) if prog else 0.0, "weak": len(w),
                                     "weak_cpu": round(time.process_time() - c, 3), "cpu_s": round(simp_cpu, 3)}
                    rounds.append(item)
                rec["engines"][eng] = {"rounds": rounds, "case_evals": res["case_evals"]["total"]}
            runs[(t, sd)] = rec
    return runs


def e17_synthesis(runs) -> dict:
    syn = E.synthesise(runs)
    overhead = [r["screen_cpu"] + r["h_weak_cpu"] for r in runs.values()]
    syn["mean_policy_overhead_cpu_s"] = round(sum(overhead) / len(overhead), 3)
    syn["runs"] = {f"{t}:{s}": {"h_visible": r["h_visible"], "h_weak": r["h_weak"],
                                "engines": {e: [x["visible"] for x in v["rounds"]] for e, v in r["engines"].items()}}
                   for (t, s), r in sorted(runs.items())}
    return syn


# ------------------------------------------------------------------------------------------- E18
def _fresh_row(g: dict) -> dict:
    rel = {k: v for k, v in g["relations"].items() if v["n"] >= gate_v3.MIN_PAIRS}
    return {"verdict": g["verdict"], "acc": g["fresh"]["acc"], "wrong": g["fresh"]["wrong_rate"],
            "incumbent_acc": g["fresh_incumbent"]["acc"], "simple_acc": g["fresh_simple_heuristic"]["acc"],
            "max_flip": max((v["flip"] for v in rel.values()), default=0.0),
            "material": g["material_weaknesses"], "absent_fp": g["absent"]["false_positive_rate"],
            "failed_checks": sorted(k for k, v in g["checks"].items() if not v)}


def e18_equal_cpu(ledger, data, prior, k, best_struct, overhead_s, budget_s, seeds=SEEDS, tasks=TASKS) -> dict:
    rows = []
    for t in tasks:
        vis = E.Visible(t, data[t])
        for name, spec in CONFIGS.items():
            for sd in seeds:
                c0 = time.process_time()
                extra = {}
                if spec is None:
                    _, prog, _ = E.screen(vis)
                    rep, groups = "R1", dict(E.base_lex().groups)
                elif spec == "policy":
                    eng_k = k[ENGINE_COST_KEY[best_struct["engine"]]]
                    bce = costmodel.case_evals_for(budget_s - overhead_s, eng_k)
                    pol = E.run_policy(best_struct, t, sd, bce, data[t], prior["conditioned"], vis)
                    prog, rep, groups = pol["program"], pol["rep"], pol["lexicon"]
                    extra = {"decision": pol["decision"], "rounds_run": pol.get("rounds_run"), "budget_case_evals": bce}
                else:
                    mech, eff = spec
                    pr = copy.deepcopy(prior["conditioned"]) if mech["challenger"] == "conditioned" else None
                    bce = costmodel.case_evals_for(budget_s, k[name])
                    r = coevo.research(t, mech, seed=sd, d=data[t], efficiency=eff, prior=pr, budget_case_evals=bce)
                    prog, rep, groups = r["program"], r["rep"], r["lexicon"]
                    extra = {"case_evals": r["case_evals"]["total"], "budget_case_evals": bce}
                cpu = round(time.process_time() - c0, 3)
                g = ledger.evaluate(f"E18:{name}:{t}:{sd}", t, prog, rep, groups, f"E18 final program {name}")
                rows.append({"config": name, "task": t, "seed": sd, "cpu_s": cpu, "program": prog, "rep": rep,
                             "groups": groups, **extra, "fresh": _fresh_row(g)})
    return {"budget_cpu_s": budget_s, "rows": rows, "summary": {
        "all_tasks": summarise(rows), "meta_train": summarise([r for r in rows if r["task"] in META_TRAIN]),
        "unseen": summarise([r for r in rows if r["task"] in UNSEEN])}}


def summarise(rows) -> dict:
    out = {}
    for name in CONFIGS:
        xs = [r for r in rows if r["config"] == name]
        if not xs:
            continue
        n = len(xs)
        cpu = sum(r["cpu_s"] for r in xs)
        gain = sum(r["fresh"]["acc"] - r["fresh"]["incumbent_acc"] for r in xs) / n
        over_simple = sum(r["fresh"]["acc"] - r["fresh"]["simple_acc"] for r in xs) / n
        useful = sum(r["fresh"]["verdict"] == "USEFUL_DISCOVERY_V3" for r in xs)
        verified = sum(r["fresh"]["verdict"] in ("USEFUL_DISCOVERY_V3", "VERIFIED_V3") for r in xs)
        hours = cpu / 3600
        out[name] = {"runs": n, "fresh_acc": round(sum(r["fresh"]["acc"] for r in xs) / n, 4),
                     "wrong_rate": round(sum(r["fresh"]["wrong"] for r in xs) / n, 4),
                     "gain_over_incumbent": round(gain, 4), "gain_over_simple_heuristic": round(over_simple, 4),
                     "mean_max_flip": round(sum(r["fresh"]["max_flip"] for r in xs) / n, 4),
                     "mean_material_weaknesses": round(sum(len(r["fresh"]["material"]) for r in xs) / n, 3),
                     "verified_v3": verified, "useful_discoveries_v3": useful,
                     "cpu_s_mean": round(cpu / n, 3), "cpu_s_max": round(max(r["cpu_s"] for r in xs), 3),
                     "gain_over_incumbent_per_cpu_hour": round(gain * n / hours, 1) if hours else None,
                     "gain_over_simple_per_cpu_hour": round(over_simple * n / hours, 1) if hours else None,
                     "useful_discoveries_per_cpu_hour": round(useful / hours, 1) if hours else None,
                     "decisions": _count(r.get("decision") for r in xs if r.get("decision"))}
    return out


def _count(xs) -> dict:
    out = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


# ------------------------------------------------------------------------------------------- E16b
def e16_transfer(prior, data, e18_rows, units=1500, quick=False) -> dict:
    policies = {"fixed": None, "random": None, "evolved": None, "learned_flat_v2_style": prior["flat"],
                "conditioned_v3": prior["conditioned"]}
    seen, progs = set(), []
    for r in e18_rows:
        key = json.dumps([r["task"], r["program"], r["rep"], sorted(r["groups"].items())], sort_keys=True)
        if key not in seen:
            seen.add(key)
            progs.append(r)
    if quick:
        progs = progs[:4]
    out = {}
    for split, tasks in (("unseen", UNSEEN), ("meta_train_in_sample", META_TRAIN)):
        res = {}
        for pol, pr in policies.items():
            tp = fp = fn = genuine = 0
            cpu = 0.0
            n = 0
            for r in progs:
                if r["task"] not in tasks:
                    continue
                vis = _vis_cache(r["task"], data)
                policy = "learned" if pol.startswith("learned") else ("conditioned" if pol.startswith("conditioned") else pol)
                g = metalearn.probe_genuine(policy, r["program"], r["rep"], E.base_lex(r["groups"]), vis, pr,
                                            seed=4242, units=units)
                pred, act = metalearn.predicted_relations(g["genuine"]), set(r["fresh"]["material"])
                tp, fp, fn = tp + len(pred & act), fp + len(pred - act), fn + len(act - pred)
                genuine += len(g["genuine"])
                cpu += g["cpu_s"]
                n += 1
            prec = tp / (tp + fp) if tp + fp else None
            rec = tp / (tp + fn) if tp + fn else None
            res[pol] = {"programs": n, "genuine_weaknesses": genuine, "cpu_s": round(cpu, 2),
                        "genuine_per_cpu_s": round(genuine / cpu, 3) if cpu else None,
                        "fresh_material_precision": round(prec, 3) if prec is not None else None,
                        "fresh_material_recall": round(rec, 3) if rec is not None else None,
                        "tp": tp, "fp": fp, "fn": fn}
        out[split] = res
    return out


_VIS: dict = {}


def _vis_cache(t, data):
    if t not in _VIS:
        _VIS[t] = E.Visible(t, data[t])
    return _VIS[t]


# ------------------------------------------------------------------------------------------- E19, E20
def _rank(v):
    s = sorted(range(len(v)), key=lambda i: v[i])
    out = [0.0] * len(v)
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and v[s[j + 1]] == v[s[i]]:
            j += 1
        for q in range(i, j + 1):
            out[s[q]] = (i + j) / 2
        i = j + 1
    return out


def spearman(a, b):
    if len(set(a)) < 2 or len(set(b)) < 2:
        return None
    ra, rb = _rank(a), _rank(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(num / den, 3)


def e19_v2_meta_diagnosis(docs: Path) -> dict:
    """Did the visible signals v2's meta-search optimised predict fresh outcomes? (v2 published aggregates)"""
    r = json.loads((docs / "RESULTS_V2.json").read_text())
    rows = [x for k in ("E9", "E10", "E11") for x in r[k]["rows"] if x.get("dev") is not None and x.get("fresh")]
    out = {}
    for t in sorted({x["task"] for x in rows}):
        xs = [x for x in rows if x["task"] == t]
        fr = [x["fresh"]["acc"] - x["fresh"]["wrong"] for x in xs]
        vis = [min(x["dev"], x["suite"]) for x in xs]
        out[t] = {"runs": len(xs), "meta_role": "meta-train" if t in META_TRAIN else "unseen",
                  "fresh_spread": round(max(fr) - min(fr), 3), "visible_spread": round(max(vis) - min(vis), 3),
                  "spearman_visible_vs_fresh": spearman(vis, fr),
                  "spearman_dev_vs_fresh": spearman([x["dev"] for x in xs], fr),
                  "spearman_neg_size_vs_fresh": spearman([-(len(x["program"]["filters"])) for x in xs], fr)}
    return out


def e20_audit(docs: Path, ledger: gate_v3.LedgerV3) -> dict:
    v1 = json.loads((docs / "RESULTS.json").read_text())
    v2 = json.loads((docs / "RESULTS_V2.json").read_text())
    e1 = sum(len(v) for v in v1["e1_runs"].values())
    e3 = sum(len(v) for v in v1["e3_reuse"].values())
    e5 = sum(len(v) for v in v1["e5_selection"].values())
    e6 = len(v1["e6_cycles"]["cycles"])
    led2 = v2["fresh_gate_ledger"]
    by2 = led2["by_purpose"]
    v2_rep = sum(n for p, n in by2.items() if p.startswith("E8"))
    v2_ind = led2["calls"] - v2_rep
    s3 = ledger.summary()
    return {
        "v1_gate (protected 400 + expert 43, one fixed set)": {
            "independent_final_program": {"E1 final + validation-selected (2 per run)": 2 * e1, "E3 reuse": e3},
            "repeated_candidate_evaluation": {"E5 four selection policies per run, all on the same protected set": e5},
            "repeated_candidate_selection": {"E6 runner cycles: failed-check names fed the next cycle's paradigm "
                                             "choice; VERIFIED programs seeded the library": e6},
            "total_recorded": 2 * e1 + e3 + e5 + e6,
            "not_recorded": "gate calls during v1 development and tests were not logged"},
        "v2_fresh_gate": {
            "independent_final_program": v2_ind, "report_only_prediction_target": v2_rep,
            "discarded_before_fix": {"E13 calls before the candidate-loading fix": 6},
            "gate_development": {"baseline evaluations while building the gate (one-sided order check found)": 12},
            "total": led2["calls"] + 18,
            "note": "E13 candidates had been selected by gate v1 on the v1 protected set; their v2 evaluation is "
                    "independent of that selection. v2 fresh data was inspected while v2 was analysed and is now "
                    "development data."},
        "v3_fresh_gate": {**s3, "gate_development": DEVELOPMENT_ACCESSES_V3,
                          "tests": "tests/test_autolab_v3.py reads the gate file for pin/tamper checks and evaluates "
                                   "one fixed heuristic (no selection)"}}


# ------------------------------------------------------------------------------------------- replay
def replay(res: dict, picks: list[tuple[str, str, int]]) -> list[dict]:
    """Re-run chosen E18 rows from the stored cost model, policy and overhead, without any gate: are the final
    programs the same? (CPU is measured anew and differs; programs depend only on the case-evaluation budgets.)"""
    k = {n: {"fixed_s": v["fixed_s"], "per_eval_s": v.get("per_eval_s", v["per_eval_us"] * 1e-6)}
         for n, v in res["cost_model"]["per_config"].items()}
    budget, best, over = res["cpu_budget_per_run_s"], res["E17"]["best"], res["E17"]["mean_policy_overhead_cpu_s"]
    data = {t: coevo.data(t) for t in {t for _, t, _ in picks}}
    prior = metalearn.learn_prior(META_TRAIN, {t: data.get(t) or coevo.data(t) for t in META_TRAIN}, seeds=(0, 1),
                                  units=3000) if any(c in ("adaptive_policy", "conditioned_coevolution_efficient")
                                                     for c, _, _ in picks) else {"conditioned": {}}
    stored = {(r["config"], r["task"], r["seed"]): r for r in res["E18"]["rows"]}
    out = []
    for c, t, sd in picks:
        spec = CONFIGS[c]
        if spec is None:
            _, prog, _ = E.screen(E.Visible(t, data[t]))
        elif spec == "policy":
            prog = E.run_policy(best, t, sd, costmodel.case_evals_for(budget - over, k[ENGINE_COST_KEY[best["engine"]]]),
                                data[t], prior["conditioned"])["program"]
        else:
            mech, eff = spec
            pr = copy.deepcopy(prior["conditioned"]) if mech["challenger"] == "conditioned" else None
            prog = coevo.research(t, mech, seed=sd, d=data[t], efficiency=eff, prior=pr,
                                  budget_case_evals=costmodel.case_evals_for(budget, k[c]))["program"]
        out.append({"config": c, "task": t, "seed": sd, "same_program": prog == stored[(c, t, sd)]["program"]})
    return out


# ------------------------------------------------------------------------------------------- driver
def run_all(out_dir: Path, quick: bool = False, ledger: gate_v3.LedgerV3 | None = None) -> dict:
    t0, c0 = time.time(), time.process_time()
    docs = Path(__file__).resolve().parents[3] / "docs" / "autolab"
    ledger = ledger or gate_v3.LedgerV3()
    data = {t: coevo.data(t) for t in TASKS}
    budget = 0.6 if quick else CPU_BUDGET_S
    res = {"schema": "autolab-v3", "zero_token": True, "gate_version": 3, "cpu_budget_per_run_s": budget,
           "environment": {"python": platform.python_version(), "machine": platform.machine()}}
    res["E14"] = e14_cost(data) if not quick else {}
    res["E15"] = e15_equivalence(data, quick)
    cal = {name: spec for name, spec in CONFIGS.items() if isinstance(spec, tuple)}
    cal["cegis_efficient"] = ({"inventor": "cegis", "challenger": "none"}, E.EFFICIENT)
    k = costmodel.calibrate(cal, META_TRAIN, budgets=(10, 30) if quick else (30, 120), data_by_task=data)
    res["cost_model"] = {"per_config": {n: {"fixed_s": v["fixed_s"], "per_eval_us": round(v["per_eval_s"] * 1e6, 3),
                                            "per_eval_s": v["per_eval_s"]} for n, v in k.items()},
                         "calibrated_on": META_TRAIN,
                         "model": "cpu_s = fixed_s + per_eval_us * 1e-6 * case_evals"}
    prior = metalearn.learn_prior(META_TRAIN, data, seeds=(0,) if quick else (0, 1), units=800 if quick else 3000)
    res["E16_prior"] = {"probes": prior["probes"], "structures": sorted(prior["conditioned"]),
                        "conditioned": prior["conditioned"]}
    runs = collect_traces(data, prior, k, budget, quick)
    res["E17"] = e17_synthesis(runs)
    best = res["E17"]["best"]
    res["E18"] = e18_equal_cpu(ledger, data, prior, k, best, res["E17"]["mean_policy_overhead_cpu_s"], budget,
                               seeds=(0,) if quick else SEEDS, tasks=(["fee", "interview"] if quick else TASKS))
    res["E16"] = e16_transfer(prior, data, res["E18"]["rows"], quick=quick)
    res["E19"] = e19_v2_meta_diagnosis(docs)
    probe = {}
    for t in ([] if ledger._eval is not gate_v3.evaluate else ("deadline", "decision", "start")):
        _, hp, _ = E.screen(_vis_cache(t, data))
        probe[t] = gate_v3.real_source_probe(t, hp, "R1", dict(E.base_lex().groups))
    res["real_source_probe"] = {"report_only": True, "results": probe}
    res["E20"] = e20_audit(docs, ledger)
    for r in res["E18"]["rows"]:
        r.pop("groups", None)
    res["compute"] = {"wall_s": round(time.time() - t0, 1), "cpu_s": round(time.process_time() - c0, 1)}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "RESULTS_V3.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n")
    (out_dir / "RESULTS_V3.md").write_text(markdown(res))
    return res


def markdown(res: dict) -> str:
    L = ["# AutoLab v3 results (generated by `apex-one lab autolab-v3-experiments`)", "",
         f"CPU budget per research run: {res['cpu_budget_per_run_s']} s. Gate v3 (pinned fresh v3 file). "
         "Zero tokens: no hosted or local model inference.", ""]
    if res.get("E14"):
        L += ["## E14 Where the CPU goes", "", "| task | mechanism | switches | CPU s | inventor µs/eval | challenger µs/eval | featurize share | render share |",
              "|---|---|---|---|---|---|---|---|"]
        for p in res["E14"]["profiles"]:
            L.append(f"| {p['task']} | {p['mechanism'].get('challenger')} | {'efficient' if p['efficiency'] else 'v2'} | "
                     f"{p['cpu_s']} | {p['cpu_per_case_eval_us']['inventor_phase']} | {p['cpu_per_case_eval_us']['challenger_phase']} | "
                     f"{p['share']['featurize']} | {p['share']['render']} |")
        L += ["", "| task | renders | repeated | featurisations (memo paths) | repeated | pool featurisations | unique pool cases |",
              "|---|---|---|---|---|---|---|"]
        for r in res["E14"]["redundancy"]:
            L.append(f"| {r['task']} | {r['render_calls']} | {r['render_repeats']} | {r['featurize_calls_memoised_paths']} | "
                     f"{r['featurize_repeats']} | {r['pool_featurisations']} | {r['pool_unique_cases']} |")
    e15 = res["E15"]
    L += ["", "## E15 Efficiency switches", "", f"All outputs identical to v2 code path: **{e15['all_identical']}** "
          f"({len(e15['rows'])} runs). CPU totals: {e15['cpu_total_by_switches']}", ""]
    L += ["## Cost model (affine fit on meta-train tasks)", "",
          ", ".join(f"{k}: {v['fixed_s']} s + {v['per_eval_us']} µs/eval" for k, v in res["cost_model"]["per_config"].items()), ""]
    s = res["E17"]
    L += ["## E17 Research-policy synthesis (visible data, meta-train)", "",
          f"{s['n_structures']} structures; tasks with visible signal: {s['signal_tasks']} (spread {s['visible_spread']}).",
          f"Chosen: `{json.dumps(s['best'])}` objective {s['objective']}; references {s['reference']}.", ""]
    for split in ("all_tasks", "unseen", "meta_train"):
        L += [f"## E18 Equal CPU ({split})", "",
              "| config | fresh acc | wrong | gain vs incumbent | gain vs simple | mean max flip | material | VERIFIED | USEFUL | CPU s mean / max | gain/CPU-h | useful/CPU-h |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for name, m in res["E18"]["summary"][split].items():
            L.append(f"| {name} | {m['fresh_acc']} | {m['wrong_rate']} | {m['gain_over_incumbent']} | {m['gain_over_simple_heuristic']} | "
                     f"{m['mean_max_flip']} | {m['mean_material_weaknesses']} | {m['verified_v3']}/{m['runs']} | "
                     f"{m['useful_discoveries_v3']} | {m['cpu_s_mean']} / {m['cpu_s_max']} | "
                     f"{m['gain_over_incumbent_per_cpu_hour']} | {m['useful_discoveries_per_cpu_hour']} |")
        L.append("")
    ad = res["E18"]["summary"]["all_tasks"].get("adaptive_policy", {})
    L += [f"Adaptive policy decisions: {ad.get('decisions')}", ""]
    L += ["## E16 Learning from failure: transfer", "", "| split | policy | programs | genuine | CPU s | genuine/CPU-s | precision | recall |",
          "|---|---|---|---|---|---|---|---|"]
    for split, rs in res["E16"].items():
        for pol, m in rs.items():
            L.append(f"| {split} | {pol} | {m['programs']} | {m['genuine_weaknesses']} | {m['cpu_s']} | {m['genuine_per_cpu_s']} | "
                     f"{m['fresh_material_precision']} | {m['fresh_material_recall']} |")
    L += ["", "## E19 Why v2 meta-learning did not transfer (v2 aggregates)", "",
          "| task | role | runs | fresh spread | visible spread | ρ(visible, fresh) | ρ(dev, fresh) | ρ(−size, fresh) |", "|---|---|---|---|---|---|---|---|"]
    for t, m in res["E19"].items():
        L.append(f"| {t} | {m['meta_role']} | {m['runs']} | {m['fresh_spread']} | {m['visible_spread']} | {m['spearman_visible_vs_fresh']} | "
                 f"{m['spearman_dev_vs_fresh']} | {m['spearman_neg_size_vs_fresh']} |")
    L += ["", "## Real-source probe (report only; labels not confirmed by a person)", ""]
    for t, p in res["real_source_probe"]["results"].items():
        L.append(f"- {t}: label {p['label']}, date candidates parsed {p['candidates_parsed']}, gold among candidates "
                 f"{p['gold_among_candidates']}, answer {p['answer']}")
    L += ["", "## E20 Gate-access audit", "", "```json", json.dumps(res["E20"], indent=1), "```", "",
          f"Compute: {res['compute']}", ""]
    return "\n".join(L) + "\n"
