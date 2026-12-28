"""AutoLab v2 experiments (the authorized evaluation workflow: the ONLY module that calls gate_v2).

E7  reproducibility: fast path vs rebuild-every-step lockstep, replay determinism, resume equivalence, CPU
E8  weakness discovery: Challenger policies at equal budget; validity; novelty; prediction of fresh failures
E9  co-evolution at equal budget: existing AutoLab (CEGIS), random search, conventional GA, fixed adversarial
    augmentation, evolving challengers (random / evolved / learned); visible and fresh results; compute
E10 four configurations on unseen task families + capability transfer + a mechanism used by both engines
E11 recursive: meta-search over research mechanisms (visible data, meta-train tasks) vs fixed / adaptive
E12 limit-crossing cycles on every task, fresh confirmation of any visible crossing
All fresh-gate calls go through one ledger that is written into the results.
"""

from __future__ import annotations

import json
import shutil
import statistics as st
import time
from pathlib import Path

from apex_one.lab.autolab import coevo, dsl, gate_v2, limitcycle, meta, replay
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab.capgraph import CapabilityGraph
from apex_one.lab.autolab.challenger import Challenger, Meter

META_TRAIN = ["deadline", "decision", "fee"]
UNSEEN = ["deposit", "start", "interview"]
ALL = META_TRAIN + UNSEEN
BASELINES = {"first_candidate": {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"],
                                 "abstain": ["require", "$TARGET"]},
             "nearest_to_target_cue": {"seg": "none", "bind": "nearest", "filters": [],
                                       "select": ["nearest", "$TARGET"], "abstain": ["require", "$TARGET"]}}
CONFIGS = {
    "existing_autolab_cegis": {"inventor": "cegis", "challenger": "none"},
    "random_search": {"inventor": "random", "challenger": "none"},
    "conventional_ga": {"inventor": "ga", "challenger": "none"},
    "fixed_adversarial_tests": {"inventor": "cegis", "challenger": "fixed"},
    "evolving_challenger_random": {"inventor": "cegis", "challenger": "random"},
    "evolving_challenger_evolved": {"inventor": "cegis", "challenger": "evolved"},
    "evolving_challenger_learned": {"inventor": "cegis", "challenger": "learned"},
}


def _base_lex():
    lex = dsl.Lexicon()
    SC.extend_lexicon(lex)
    return lex


def _fresh(ledger, task, program, rep, groups, purpose):
    r = ledger.evaluate(task, program, rep, groups, purpose)
    return {"verdict": r["verdict"], "acc": r["fresh"]["acc"], "wrong": r["fresh"]["wrong_rate"],
            "incumbent_acc": r["fresh_incumbent"]["acc"], "shuffle_drop": r["twins"]["shuffle"]["drop"],
            "reorder_drop": r["twins"]["reorder"]["drop"], "shuffle_flip": r["twins"]["shuffle"]["flip_rate"],
            "reorder_flip": r["twins"]["reorder"]["flip_rate"], "absent_fp": r["absent"]["false_positive_rate"],
            "failed_checks": sorted(k for k, v in r["checks"].items() if not v)}


def e7_reproducibility(work: Path) -> dict:
    out = {}
    t0 = time.process_time()
    ls = replay.lockstep(work / "ls_a", work / "ls_b", cycles=4, budget_evals=60, n_train=150, n_dev=80)
    out["lockstep_small"] = {k: ls.get(k) for k in ("equivalent", "steps_compared", "cycles", "cpu_fast_s",
                                                       "cpu_rebuild_s", "first_divergent_step")}
    a = coevo.research("interview", {"challenger": "evolved"}, seed=3, budget_evals=80)
    b = coevo.research("interview", {"challenger": "evolved"}, seed=3, budget_evals=80)
    strip = lambda r: json.dumps({k: v for k, v in r.items() if k != "cpu_s"}, sort_keys=True, default=str)
    out["research_replay_identical"] = strip(a) == strip(b)
    out["cpu_s"] = round(time.process_time() - t0, 2)
    return out


def e8_discovery(ledger, data) -> dict:
    lex = _base_lex()
    targets = []
    for t in ALL:
        r = coevo.research(t, meta.FIXED_EVOLUTION, seed=0, budget_evals=150, d=data[t])
        targets.append((t, "autolab_program", r["program"], r["rep"], r["lexicon"]))
        targets.append((t, "first_candidate", BASELINES["first_candidate"], "R1", dict(lex.groups)))
    fresh = {(t, n): ledger.evaluate(t, p, rep, g, "E8 prediction target") for t, n, p, rep, g in targets}
    policies, prior = {}, {}
    for pol in ("fixed", "random", "evolved", "learned", "learned_transfer"):
        agg = {"categories": 0, "genuine": 0, "novel_genuine": 0, "valid": 0, "tests": 0, "case_evals": 0, "cpu_s": 0.0,
               "pred": {"tp": 0, "fp": 0, "fn": 0, "tn": 0}, "genuine_list": []}
        for t, n, p, rep, groups in targets:
            task = SC.ALL_TASKS[t]
            lx = dsl.Lexicon(groups)
            c0 = time.process_time()
            ch = Challenger("learned" if pol.startswith("learned") else pol, 0,
                            prior=prior if pol == "learned_transfer" else {})
            m = Meter(5000)
            ch.probe(p, rep, task, lx, data[t]["train"][0], m, n_generators=10 ** 6)
            rm = Meter(3000)
            for k in sorted(ch.categories):
                ch.replicate(k, p, rep, task, lx, data[t]["dev"][0], rm)
            agg["cpu_s"] += time.process_time() - c0
            gen = [k for k, v in ch.categories.items() if v["replication"]["genuine"]]
            agg["categories"] += len(ch.categories)
            agg["genuine"] += len(gen)
            agg["novel_genuine"] += sum(not ch.categories[k]["known_before"] for k in gen)
            agg["valid"] += ch.stats["valid"]
            agg["tests"] += ch.stats["tests"]
            agg["case_evals"] += m.used + rm.used
            agg["genuine_list"] += [f"{t}/{n}: {k}" for k in sorted(gen)]
            # predictions of fresh-gate twin failures (unfamiliar wording, unseen task variants)
            ops = {o for k in gen for o in ch.categories[k]["ops"]}
            errs = {(o, ch.categories[k]["error"]) for k in gen for o in ch.categories[k]["ops"]}
            fr = fresh[(t, n)]["checks"]
            for pred, actual in ((bool(ops & {"shuffle_values", "reverse_values"}), not fr["value_permutation_invariant"]),
                                 ("reorder_events" in ops, not fr["clause_order_invariant"]),
                                 (("drop_target", "FALSE_POSITIVE") in errs, not fr["abstains_when_answer_absent"])):
                agg["pred"]["tp" if pred and actual else "fp" if pred else "fn" if actual else "tn"] += 1
        agg["validity_rate"] = round(agg["valid"] / max(1, agg["tests"]), 3)
        agg["genuine_per_10k_evals"] = round(1e4 * agg["genuine"] / max(1, agg["case_evals"]), 2)
        agg["cpu_s"] = round(agg["cpu_s"], 2)
        policies[pol] = agg
    return {"targets": [[t, n] for t, n, *_ in targets], "policies": policies,
            "note": "learned_transfer carries the operator prior from target to target (meta-learned detection)"}


def e9_coevolution(ledger, data, seeds=(0, 1, 2), budget=150) -> dict:
    rows = []
    for name, mech in CONFIGS.items():
        for t in ALL:
            for s in seeds:
                r = coevo.research(t, mech, seed=s, budget_evals=budget, d=data[t])
                gen = [k for k, v in r["categories"].items() if v.get("replication", {}).get("genuine")]
                rows.append({"config": name, "task": t, "seed": s, "program": r["program"],
                             "dev": r["dev_acc"], "suite": r["dev_suite_acc"], "case_evals": r["case_evals"]["total"],
                             "cpu_s": r["cpu_s"], "genuine": gen, "retired": r["retired"],
                             "validity": (round(r["challenger_stats"]["valid"] / max(1, r["challenger_stats"]["tests"]), 3)
                                          if r["challenger_stats"] else None),
                             "fresh": _fresh(ledger, t, r["program"], r["rep"], r["lexicon"], f"E9 {name}")})
    for bname, p in BASELINES.items():
        for t in ALL:
            rows.append({"config": "baseline_" + bname, "task": t, "seed": None, "program": p, "case_evals": 0,
                         "cpu_s": 0.0, "fresh": _fresh(ledger, t, p, "R1", dict(_base_lex().groups), f"E9 baseline {bname}")})
    return {"rows": rows, "summary": summarise(rows)}


def summarise(rows: list[dict]) -> dict:
    out = {}
    for c in sorted({r["config"] for r in rows}):
        rs = [r for r in rows if r["config"] == c]
        inc = [r["fresh"]["incumbent_acc"] for r in rs]
        acc = [r["fresh"]["acc"] for r in rs]
        ce = sum(r["case_evals"] for r in rs)
        out[c] = {"runs": len(rs), "fresh_acc_mean": round(st.mean(acc), 4),
                  "fresh_gain_mean": round(st.mean(a - i for a, i in zip(acc, inc)), 4),
                  "verified_v2": sum(r["fresh"]["verdict"] == "VERIFIED_V2" for r in rs),
                  "wrong_mean": round(st.mean(r["fresh"]["wrong"] for r in rs), 4),
                  "reorder_drop_mean": round(st.mean(r["fresh"]["reorder_drop"] for r in rs), 4),
                  "shuffle_drop_mean": round(st.mean(r["fresh"]["shuffle_drop"] for r in rs), 4),
                  "reorder_flip_mean": round(st.mean(r["fresh"]["reorder_flip"] for r in rs), 4),
                  "shuffle_flip_mean": round(st.mean(r["fresh"]["shuffle_flip"] for r in rs), 4),
                  "absent_fp_mean": round(st.mean(r["fresh"]["absent_fp"] for r in rs), 4),
                  "visible_mean": (round(st.mean(min(r["dev"], r["suite"]) for r in rs), 4) if "dev" in rs[0] else None),
                  "genuine_weaknesses": sum(len(r.get("genuine") or []) for r in rs),
                  "case_evals": ce, "cpu_s": round(sum(r["cpu_s"] for r in rs), 2),
                  "gain_per_million_evals": round(1e6 * st.mean(a - i for a, i in zip(acc, inc)) / (ce / len(rs)), 4) if ce else None,
                  "by_task": {t: round(st.mean(r["fresh"]["acc"] for r in rs if r["task"] == t), 4)
                              for t in sorted({r["task"] for r in rs})}}
    return out


def e10_four_configs(ledger, data, graph: CapabilityGraph, seeds=(0, 1, 2), budget=150) -> dict:
    # capability library from meta-train tasks (visible selection only)
    lib = {"programs": [], "groups": {}}
    prior: dict = {}
    for t in META_TRAIN:
        r = coevo.research(t, {"challenger": "learned", "selection": "robust"}, seed=0, budget_evals=budget,
                           d=data[t], prior=prior)
        cid = graph.add(r["program"], t, r["mechanism"], "E10 meta-train", r["lexicon"])
        graph.record(cid, t, {"dev": r["dev_acc"], "suite": r["dev_suite_acc"]},
                     [k for k, v in r["categories"].items() if v.get("replication", {}).get("genuine")])
        cap = graph.data["capabilities"][cid]
        if cap["transferable"]:
            lib["programs"].append(cap["program"])
            lib["groups"].update({g: p for g, p in cap["requires"]["groups"].items() if p})
    configs = {
        "1_existing": ({"challenger": "none"}, False, False),
        "2_independent_inventor_and_challenger": ({"challenger": "none"}, False, False),
        "3_joint_evolution": ({"challenger": "evolved"}, False, False),
        "4_joint_plus_capabilities_and_learned_prior": ({"challenger": "learned", "reuse": True}, True, True),
    }
    rows = []
    for name, (mech, reuse, use_prior) in configs.items():
        for t in UNSEEN:
            for s in seeds:
                pr = json.loads(json.dumps(prior)) if use_prior else None
                r = coevo.research(t, mech, seed=s, budget_evals=budget, d=data[t], library=lib if reuse else None, prior=pr)
                extra_evals, det = 0, []
                if name.startswith("2_"):        # challenger evolves separately: reports, never feeds back
                    ch = Challenger("evolved", s)
                    m, rm = Meter(5000), Meter(3000)
                    ch.probe(r["program"], r["rep"], SC.ALL_TASKS[t], dsl.Lexicon(r["lexicon"]), data[t]["train"][0], m, 10 ** 6)
                    for k in sorted(ch.categories):
                        ch.replicate(k, r["program"], r["rep"], SC.ALL_TASKS[t], dsl.Lexicon(r["lexicon"]), data[t]["dev"][0], rm)
                    det = sorted(k for k, v in ch.categories.items() if v["replication"]["genuine"])
                    extra_evals = m.used + rm.used
                gen = det or [k for k, v in r["categories"].items() if v.get("replication", {}).get("genuine")]
                rows.append({"config": name, "task": t, "seed": s, "program": r["program"], "dev": r["dev_acc"],
                             "suite": r["dev_suite_acc"], "case_evals": r["case_evals"]["total"] + extra_evals,
                             "cpu_s": r["cpu_s"], "genuine": gen,
                             "fresh": _fresh(ledger, t, r["program"], r["rep"], r["lexicon"], f"E10 {name}")})
    # transfer: every transferable meta-train capability applied with NO search to every unseen task
    transfer = []
    for cid, cap in sorted(graph.data["capabilities"].items()):
        if not cap["transferable"]:
            continue
        for t in UNSEEN:
            groups = {**dict(_base_lex().groups), **{g: p for g, p in cap["requires"]["groups"].items() if p}}
            try:
                f = _fresh(ledger, t, cap["program"], "R1", groups, "E10 zero-shot transfer")
            except ValueError as e:              # a group the target lexicon lacks
                f = {"error": str(e)}
            graph.record(cid, t, {"fresh": f})
            transfer.append({"capability": cid, "origin": cap["origin"]["task"], "program": cap["program"], "task": t, "fresh": f})
    # a mechanism used by both engines: the learned operator prior (detection) and its counterexamples (invention)
    shared = {}
    for t in UNSEEN:
        task, lx = SC.ALL_TASKS[t], _base_lex()
        p = BASELINES["first_candidate"]
        res = {}
        for label, pr in (("fresh_prior", {}), ("meta_learned_prior", json.loads(json.dumps(prior)))):
            ch = Challenger("learned", 0, prior=pr)
            m, rm = Meter(3000), Meter(2000)
            ch.probe(p, "R1", task, lx, data[t]["train"][0], m, 10 ** 6)
            for k in sorted(ch.categories):
                ch.replicate(k, p, "R1", task, lx, data[t]["dev"][0], rm)
            res[label] = {"genuine": sorted(k for k, v in ch.categories.items() if v["replication"]["genuine"]),
                          "case_evals": m.used + rm.used}
        shared[t] = res
    return {"library": lib, "prior": prior, "rows": rows, "summary": summarise(rows), "transfer": transfer,
            "shared_mechanism_detection": shared,
            "opportunities_after": graph.opportunities(ALL)[:40]}


def e11_recursive(ledger, data, seeds=(0, 1, 2), budget=150) -> dict:
    ms = meta.meta_search(META_TRAIN, [0], budget_evals=100, generations=4, data_cache=data)
    best = ms["best"]
    rows = []
    for name, mech in (("fixed_evolution", meta.FIXED_EVOLUTION), ("adaptive_coevolution", {"challenger": "evolved"}),
                       ("recursive_meta_selected", best)):
        for t in UNSEEN:
            for s in seeds:
                r = coevo.research(t, mech, seed=s, budget_evals=budget, d=data[t])
                rows.append({"config": name, "task": t, "seed": s, "program": r["program"], "dev": r["dev_acc"],
                             "suite": r["dev_suite_acc"], "case_evals": r["case_evals"]["total"], "cpu_s": r["cpu_s"],
                             "genuine": [k for k, v in r["categories"].items() if v.get("replication", {}).get("genuine")],
                             "fresh": _fresh(ledger, t, r["program"], r["rep"], r["lexicon"], f"E11 {name}")})
    return {"meta_search": {k: ms[k] for k in ("best", "best_score", "status", "history", "archive", "evaluated", "cost")},
            "lineage": ms["lineage"], "rows": rows, "summary": summarise(rows)}


def e12_limits(ledger) -> dict:
    out = []
    for t in ALL:
        c0 = time.process_time()
        log = limitcycle.limit_cycle(t)
        log["cpu_s"] = round(time.process_time() - c0, 2)
        if log["verdict"] == "CROSSED_VISIBLE":
            before = log["baseline"]["program"]
            res = log["crossing"]["result"]
            fb = _fresh(ledger, t, before, "R1", res["lexicon"], "E12 before crossing")
            fa = _fresh(ledger, t, res["program"], res["rep"], res["lexicon"], "E12 after crossing")
            log["fresh_confirmation"] = {"before": fb, "after": fa,
                                         "crossed_on_fresh": fa["acc"] > fb["acc"] and fa["reorder_flip"] <= fb["reorder_flip"]
                                         and fa["shuffle_flip"] <= fb["shuffle_flip"] and fa["wrong"] <= fb["wrong"]}
        out.append(log)
    return {"cycles": out}


def run_all(out_dir: Path, work: Path, quick: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    t0, c0 = time.time(), time.process_time()
    ledger = gate_v2.EvaluationLedger()
    data = {t: coevo.data(t) for t in ALL}
    graph = CapabilityGraph()
    seeds = (0,) if quick else (0, 1, 2)
    res = {"schema": "autolab.results.v2", "gate_version": gate_v2.VERSION}
    timing = {}
    for name, fn in (("E7", lambda: e7_reproducibility(work)), ("E8", lambda: e8_discovery(ledger, data)),
                     ("E9", lambda: e9_coevolution(ledger, data, seeds)),
                     ("E10", lambda: e10_four_configs(ledger, data, graph, seeds)),
                     ("E11", lambda: e11_recursive(ledger, data, seeds)), ("E12", lambda: e12_limits(ledger)),
                     ("E13", lambda: e13_v1_candidates(ledger, out_dir))):
        a = time.process_time()
        res[name] = fn()
        timing[name] = round(time.process_time() - a, 2)
    res["fresh_gate_ledger"] = {"calls": len(ledger.calls),
                                "by_purpose": {p: sum(1 for _, q in ledger.calls if q == p) for p in sorted({q for _, q in ledger.calls})}}
    res["compute"] = {"cpu_s_by_experiment": timing, "cpu_s_total": round(time.process_time() - c0, 2),
                      "wall_s": round(time.time() - t0, 2)}
    graph.save(out_dir / "capability_graph.json")
    (out_dir / "RESULTS_V2.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    (out_dir / "RESULTS_V2.md").write_text(markdown(res), encoding="utf-8")
    shutil.rmtree(work / "ls_a", ignore_errors=True)
    shutil.rmtree(work / "ls_b", ignore_errors=True)
    return res


def _v1_candidates(results_v1: dict) -> list[dict]:
    found, seen = [], set()

    def walk(o, path):
        if isinstance(o, dict):
            for gk, prog, where in (("gate", o.get("program"), path),
                                    ("gate_validation_selected", (o.get("validation_selected") or {}).get("program"),
                                     path + " (validation-selected)")):
                g = o.get(gk)
                if isinstance(g, dict) and g.get("verdict") == "VERIFIED_CANDIDATE" and prog:
                    task = o.get("task") or path.split("/")[2].split("[")[0]
                    k = json.dumps([task, prog], sort_keys=True)
                    if k not in seen:
                        seen.add(k)
                        found.append({"task": task, "program": prog, "rep": o.get("rep", "R1"), "where": where,
                                      "mined": o.get("mined")})
            for k, v in o.items():
                walk(v, f"{path}/{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk(results_v1, "")
    return found


def e13_v1_candidates(ledger, docs: Path) -> dict:
    """Independent validation of every program that passed gate v1: fresh wording, twins, absent answers."""
    v1 = json.loads((docs / "RESULTS.json").read_text(encoding="utf-8"))
    import ast as _ast

    from apex_one.lab.autolab.diagnostics import _pattern
    rows = []
    for c in _v1_candidates(v1):
        base = _base_lex()
        groups = dict(base.groups)
        mined = c.pop("mined")
        mined = _ast.literal_eval(mined) if isinstance(mined, str) else (mined or {})
        t = SC.ALL_TASKS[c["task"]]
        for name, grams in mined.items():        # rebuild the run's own mined groups exactly as mine_groups does
            role = t.target if "_POS_" in name else t.veto
            groups[name] = f"(?:{base.groups[role]})|{_pattern(grams)}"
        rows.append({**c, "fresh": _fresh(ledger, c["task"], c["program"], c["rep"], groups, "E13 v1 candidates")})
    return {"candidates": rows}


def markdown(res: dict) -> str:
    """Tables for RESULTS_V2.md, generated from RESULTS_V2.json only."""
    L = []
    w = L.append
    w("# AutoLab v2 — results (generated from RESULTS_V2.json)\n")
    w(f"Fresh-gate calls: {res['fresh_gate_ledger']['calls']}. CPU total {res['compute']['cpu_s_total']} s. "
      "Fresh = gate v2 data (pinned; wording, patterns and connectors unseen by research).\n")
    e7 = res["E7"]
    w("## E7 reproducibility\n")
    w(f"- lockstep (small, 4 cycles): equivalent={e7['lockstep_small']['equivalent']}, steps={e7['lockstep_small']['steps_compared']}")
    w(f"- research replay identical: {e7['research_replay_identical']}")
    w("- full-size lockstep and the 12-cycle comparison: `REPRODUCIBILITY_V2.json`\n")
    w("## E8 weakness discovery (12 target programs, equal budget per target: 5000 probe + 3000 replication case-evals)\n")
    w("| policy | categories | genuine | novel genuine | validity | genuine / 10k evals | CPU s | fresh-failure prediction TP/FP/FN/TN |")
    w("|---|---|---|---|---|---|---|---|")
    for k, v in res["E8"]["policies"].items():
        p = v["pred"]
        w(f"| {k} | {v['categories']} | {v['genuine']} | {v['novel_genuine']} | {v['validity_rate']} | {v['genuine_per_10k_evals']} | {v['cpu_s']} | {p['tp']}/{p['fp']}/{p['fn']}/{p['tn']} |")
    for name, key in (("E9 co-evolution, all six tasks, 3 seeds, equal case-eval budget", "E9"),
                      ("E10 four configurations, unseen task families (deposit, start, interview)", "E10"),
                      ("E11 recursive mechanism search vs fixed and adaptive, unseen task families", "E11")):
        w(f"\n## {name}\n")
        w("| config | fresh acc | gain vs incumbent | VERIFIED_V2 | wrong | reorder flip | shuffle flip | absent FP | visible | genuine weaknesses | case-evals | CPU s |")
        w("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for c, v in res[key]["summary"].items():
            w(f"| {c} | {v['fresh_acc_mean']} | {v['fresh_gain_mean']} | {v['verified_v2']}/{v['runs']} | {v['wrong_mean']} | "
              f"{v['reorder_flip_mean']} | {v['shuffle_flip_mean']} | {v['absent_fp_mean']} | {v['visible_mean']} | "
              f"{v['genuine_weaknesses']} | {v['case_evals']} | {v['cpu_s']} |")
    w("\n### E10 zero-shot capability transfer\n")
    w("| capability | origin | program | task | fresh acc | verdict |")
    w("|---|---|---|---|---|---|")
    for t in res["E10"]["transfer"]:
        w(f"| {t['capability']} | {t['origin']} | `{json.dumps(t['program'])}` | {t['task']} | {t['fresh'].get('acc')} | {t['fresh'].get('verdict')} |")
    w("\n### E10 shared mechanism (meta-learned operator prior) — detection on unseen tasks\n")
    for t, v in res["E10"]["shared_mechanism_detection"].items():
        w(f"- {t}: fresh prior {v['fresh_prior']['genuine']}; meta-learned prior {v['meta_learned_prior']['genuine']}")
    m = res["E11"]["meta_search"]
    w(f"\n### E11 meta-search\n\nbest `{json.dumps(m['best'])}` score {m['best_score']}, status {m['status']}, "
      f"history {m['history']}, mechanisms evaluated {m['evaluated']}, cost {m['cost']}\n")
    w("## E12 limit-crossing cycles\n")
    w("| task | verdict | baseline visible | supported explanations | intervention | visible gain | fresh before → after | crossed on fresh |")
    w("|---|---|---|---|---|---|---|---|")
    for c in res["E12"]["cycles"]:
        ex = c.get("experiments", {}).get("explanations_supported", {})
        cr = c.get("crossing", {})
        fc = c.get("fresh_confirmation")
        w(f"| {c['task']} | {c['verdict']} | {c['baseline']['visible']} | {', '.join(k for k, v in ex.items() if v) or '-'} | "
          f"{json.dumps(cr.get('mechanism')) if cr else '-'} | {cr.get('gain', '-') if cr else '-'} | "
          f"{(str(fc['before']['acc']) + ' → ' + str(fc['after']['acc'])) if fc else '-'} | {fc['crossed_on_fresh'] if fc else '-'} |")
    w("\n## E13 v1 gate passes on fresh data\n")
    w("| task | where | program | fresh acc | incumbent | wrong | absent FP | reorder flip | verdict |")
    w("|---|---|---|---|---|---|---|---|---|")
    for c in res["E13"]["candidates"]:
        f = c["fresh"]
        w(f"| {c['task']} | {c['where']} | `{json.dumps(c['program'])}` | {f['acc']} | {f['incumbent_acc']} | {f['wrong']} | {f['absent_fp']} | {f['reorder_flip']} | {f['verdict']} |")
    w("")
    return "\n".join(L) + "\n"
