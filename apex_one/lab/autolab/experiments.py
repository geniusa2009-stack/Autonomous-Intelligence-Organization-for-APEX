"""Reproducible Autolab experiments (zero-token). `run_all()` writes docs/autolab/RESULTS.json and RESULTS.md.

E1  equal-budget comparison: incumbent (fixed policy), R0 random, R0 hill-climb (conventional), R1 random,
    R1 genetic programming, R1 CEGIS, adaptive (R0 -> limit detection -> R1), several seeds, three tasks;
E2  plateau escape inside the adaptive runs;
E3  reuse: CEGIS on later tasks, cold vs warm-started from an earlier task's library (cue groups,
    programs as seeds, edit statistics);
E4  diagnostics meta-evaluation on tasks they were not built on (downstream outcome only);
E5  selection policies on the same archives (train / occam / validation / conservative), gate-scored;
E6  research cycles: detector policy learning (evaluations spent before the paradigm switch);
E7  resources.
The protected gate scores every final program, but no result of it feeds back into any search here.
"""

from __future__ import annotations

import json
import os
import platform
import random
import resource
import statistics
import time
import tracemalloc
from pathlib import Path

from apex_one.lab.autolab import diagnostics as D
from apex_one.lab.autolab import dsl, gate, limits
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.runner import Runner, select_program
from apex_one.lab.autolab.tasks import TASKS, generate

METHODS = ("incumbent", "r0_random", "r0_hillclimb", "r1_random", "r1_genetic", "r1_cegis", "adaptive")


def _data(n_train=600, n_dev=300, seed=0):
    return generate("train", n_train, seed), generate("dev", n_dev, seed)


def run_method(method: str, task, train, dev, budget_evals: int, seed: int, diagnostic=None, lex=None,
               seeds_programs=None, mine=True) -> dict:
    lex = lex or dsl.Lexicon()
    feats = [dsl.featurize(c, task, lex) for c in train]
    ev = S.Evaluator(feats, task, budget_evals * len(feats))
    rng = random.Random(f"{method}:{task.name}:{seed}")
    tracemalloc.start()
    t0, c0 = time.perf_counter(), time.process_time()
    extra = {}
    if method == "incumbent":
        ev.fitness(dsl.r0_incumbent(task), "R0")
    elif method == "r0_random":
        S.r0_random_search(ev, rng)
    elif method == "r0_hillclimb":
        S.r0_hill_climb(ev, rng)
    elif method == "r1_random":
        S.r1_random_search(ev, lex, rng)
    elif method == "r1_genetic":
        S.r1_genetic(ev, lex, rng)
    elif method == "r1_cegis":
        st = S.cegis(ev, lex, rng, diagnostic or D.D2Confusion(), mine=D.mine_groups if mine else None,
                     seeds=seeds_programs)
        extra["edit_log"] = [list(x) for x in st.edit_log]
    elif method == "adaptive":
        switched = {}

        def watch(e):
            pl = limits.plateau(e.trace, e.used, len(e.feats), 40)
            if pl.detected:
                switched["plateau"] = pl.evidence
                return True
            return False
        S.r0_hill_climb(ev, rng, on_eval=watch)
        r0_best = ev.acc(ev.best)
        extra["switched"] = False
        try:
            if not switched:              # R0 reached its target or used the whole budget: nothing to switch for
                raise S.BudgetExhausted
            ceil, _ = S.r0_ceiling_charged(ev)
            multi = [f for f in feats if len(f.cands) >= 2]
            ceil_m, _ = S.r0_ceiling_charged(ev, multi)
            extra["switch_at_evals"] = round(ev.used / len(feats), 1)
            extra["r0_plateau_acc"] = round(r0_best, 4)
            extra["r0_ceiling"] = round(min(ceil, ceil_m), 4)
            if min(ceil, ceil_m) < S.TARGET_ACC:
                extra["switched"] = True
                st = S.cegis(ev, lex, rng, diagnostic or D.D2Confusion(), mine=D.mine_groups, seeds=seeds_programs)
                extra["edit_log"] = [list(x) for x in st.edit_log]
            else:
                S.r0_hill_climb(ev, rng)
        except S.BudgetExhausted:
            pass
        extra["final_train_acc"] = round(ev.acc(ev.best), 4)
    cpu, wall = time.process_time() - c0, time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    dev_feats = [dsl.featurize(c, task, lex) for c in dev]
    prog, rep = select_program(ev, dev_feats, task, "validation")
    return {"method": method, "task": task.name, "seed": seed, "train": S.acc_on(ev.best_prog, ev.best_rep, feats, task),
            "dev": S.acc_on(ev.best_prog, ev.best_rep, dev_feats, task), "program": ev.best_prog, "rep": ev.best_rep,
            "validation_selected": {"program": prog, "rep": rep, "dev": S.acc_on(prog, rep, dev_feats, task)},
            "case_evals": ev.used, "budget_case_evals": ev.budget, "full_evaluations": ev.proposals,
            "improvements": len(ev.trace), "trace": ev.trace, "cpu_s": round(cpu, 3), "wall_s": round(wall, 3),
            "peak_traced_mb": round(peak / 2 ** 20, 2), "lexicon": dict(lex.groups), "mined": dict(lex.mined_terms),
            "archive_top": sorted(ev.archive, key=lambda a: a[0], reverse=True)[:60], **extra}


def _gate(r: dict, which: str = "final") -> dict:
    if r["method"] == "incumbent":          # the production extractor itself, not its R0 emulation
        sc = gate.incumbent_scores(TASKS[r["task"]])
        return {"verdict": "INCUMBENT", "protected_acc": sc["protected"]["acc"],
                "protected_wrong": sc["protected"]["wrong_rate"], "expert_acc": sc["expert"]["acc"],
                "expert_wrong": sc["expert"]["wrong_rate"], "lb": 0.0, "failed_checks": []}
    prog, rep = (r["program"], r["rep"]) if which == "final" else (r["validation_selected"]["program"],
                                                                  r["validation_selected"]["rep"])
    v = gate.evaluate(TASKS[r["task"]], prog, rep, r["lexicon"])
    return {"verdict": v["verdict"], "protected_acc": v["protected"]["acc"], "protected_wrong": v["protected"]["wrong_rate"],
            "expert_acc": v["expert"]["acc"], "expert_wrong": v["expert"]["wrong_rate"], "lb": v["protected_gain_ci95_lower"],
            "failed_checks": [k for k, ok in v["checks"].items() if not ok]}


def _stats(xs: list[float]) -> dict:
    return {"mean": round(statistics.fmean(xs), 4), "sd": round(statistics.pstdev(xs), 4) if len(xs) > 1 else 0.0,
            "min": round(min(xs), 4), "max": round(max(xs), 4), "n": len(xs)}


def auc(trace: list, budget: int) -> float:
    """Area under the best-so-far training accuracy curve, budget normalised to 1."""
    if not trace:
        return 0.0
    area, prev_u, prev_a = 0.0, 0, trace[0][1]
    for u, a in trace:
        area += (u - prev_u) * prev_a
        prev_u, prev_a = u, a
    area += (budget - prev_u) * prev_a
    return area / budget


def e1_equal_budget(seeds=(0, 1, 2, 3, 4), budget=300) -> dict:
    train, dev = _data()
    out = {}
    for tname, task in TASKS.items():
        rows = []
        for m in METHODS:
            for sd in (seeds if m != "incumbent" else (0,)):
                r = run_method(m, task, train, dev, budget, sd)
                r["gate"] = _gate(r)
                r["gate_validation_selected"] = _gate(r, "validation")
                rows.append(r)
        out[tname] = rows
    return out


def summarise_e1(e1: dict) -> dict:
    s = {}
    for tname, rows in e1.items():
        s[tname] = {}
        for m in METHODS:
            rs = [r for r in rows if r["method"] == m]
            s[tname][m] = {
                "train_acc": _stats([r["train"]["acc"] for r in rs]),
                "dev_acc": _stats([r["dev"]["acc"] for r in rs]),
                "dev_wrong": _stats([r["dev"]["wrong_rate"] for r in rs]),
                "protected_acc": _stats([r["gate"]["protected_acc"] for r in rs]),
                "expert_acc": _stats([r["gate"]["expert_acc"] for r in rs]),
                "protected_acc_validation_selected": _stats([r["gate_validation_selected"]["protected_acc"] for r in rs]),
                "gate_pass": sum(r["gate"]["verdict"] == "VERIFIED_CANDIDATE" for r in rs),
                "gate_pass_validation_selected": sum(r["gate_validation_selected"]["verdict"] == "VERIFIED_CANDIDATE" for r in rs),
                "cpu_s": _stats([r["cpu_s"] for r in rs]), "case_evals": _stats([r["case_evals"] for r in rs]),
                "peak_traced_mb": _stats([r["peak_traced_mb"] for r in rs]),
                "auc": _stats([auc(r["trace"], r["budget_case_evals"]) for r in rs]),
            }
            if m == "adaptive":
                sw = [r for r in rs if r.get("switched")]
                s[tname][m]["switched_runs"] = len(sw)
                if sw:
                    s[tname][m]["switch_at_evals"] = _stats([r["switch_at_evals"] for r in sw])
                    s[tname][m]["r0_plateau_acc"] = _stats([r["r0_plateau_acc"] for r in sw])
                    s[tname][m]["r0_ceiling"] = _stats([r["r0_ceiling"] for r in sw])
    return s


def e3_reuse(e1: dict, seeds=(0, 1, 2, 3, 4), budget=300) -> dict:
    """Warm start on decision / fee from the deadline CEGIS runs of E1 (same seed): mined cue groups enter
    the lexicon, the deadline program is a seed, and the deadline edit log is the D3 prior."""
    train, dev = _data()
    out = {}
    for tname in ("decision", "fee"):
        task = TASKS[tname]
        rows = []
        for sd in seeds:
            src = next(r for r in e1["deadline"] if r["method"] == "r1_cegis" and r["seed"] == sd)
            cold = run_method("r1_cegis", task, train, dev, budget, sd, diagnostic=D.D2Confusion())
            lex = dsl.Lexicon()
            for g, pat in src["lexicon"].items():
                if g not in lex.groups:
                    lex.add(g, pat)
            prior = D.prior_from_logs(src.get("edit_log", []))
            warm = run_method("r1_cegis", task, train, dev, budget, sd, diagnostic=D.D3Learned(prior), lex=lex,
                              seeds_programs=[src["program"]] if src["rep"] == "R1" else None)
            for name, r in (("cold", cold), ("warm", warm)):
                target = cold["train"]["acc"]
                reach = next((u for u, a in r["trace"] if a >= target - 1e-9), None)
                rows.append({"condition": name, "seed": sd, "train_acc": r["train"]["acc"], "dev_acc": r["dev"]["acc"],
                             "evals_to_cold_final": None if reach is None else round(reach / len(train), 2),
                             "auc": round(auc(r["trace"], r["budget_case_evals"]), 4), "gate": _gate(r),
                             "program": r["program"]})
        out[tname] = rows
    return out


def e4_diagnostics(e1: dict, seeds=(0, 1, 2, 3, 4), budget=150) -> dict:
    """D0..D3 on decision and fee. D3's prior comes from the deadline CEGIS runs only."""
    train, dev = _data()
    logs = []
    for r in e1["deadline"]:
        logs.extend(r.get("edit_log", []))
    prior = D.prior_from_logs(logs)
    out = {}
    for tname in ("decision", "fee"):
        task = TASKS[tname]
        rows = []
        for name, cls in D.DIAGNOSTICS.items():
            for sd in seeds:
                r = run_method("r1_cegis", task, train, dev, budget, sd,
                               diagnostic=cls(prior) if name == "D3_learned" else cls())
                reach = next((u for u, a in r["trace"] if a >= S.TARGET_ACC - 1e-9), None)
                rows.append({"diagnostic": name, "seed": sd, "train_acc": r["train"]["acc"], "dev_acc": r["dev"]["acc"],
                             "auc": round(auc(r["trace"], r["budget_case_evals"]), 4),
                             "evals_to_target": None if reach is None else round(reach / len(train), 2)})
        out[tname] = rows
    return out


def e5_selection(e1: dict) -> dict:
    """Same archives, four selection policies, gate-scored (reporting only)."""
    train, dev = _data()
    out = {}
    for tname in ("deadline", "decision", "fee"):
        task = TASKS[tname]
        rows = []
        for r in e1[tname]:
            if r["method"] not in ("r1_cegis", "adaptive"):
                continue
            lex = dsl.Lexicon(r["lexicon"])
            feats = [dsl.featurize(c, task, lex) for c in train]
            dev_feats = [dsl.featurize(c, task, lex) for c in dev]
            ev = S.Evaluator(feats, task, 1)
            ev.archive = [(tuple(a[0]), a[1], a[2]) for a in r["archive_top"]]
            ev.best = max(a[0] for a in ev.archive)
            top = max(ev.archive, key=lambda a: a[0])
            ev.best_prog, ev.best_rep = top[2], top[1]
            for pol in ("train", "occam", "validation", "conservative"):
                p, rep = select_program(ev, dev_feats, task, pol)
                g = gate.evaluate(task, p, rep, r["lexicon"])
                rows.append({"method": r["method"], "seed": r["seed"], "policy": pol, "verdict": g["verdict"],
                             "protected_acc": g["protected"]["acc"], "expert_acc": g["expert"]["acc"],
                             "protected_wrong": g["protected"]["wrong_rate"], "expert_wrong": g["expert"]["wrong_rate"]})
        out[tname] = rows
    return out


def e6_cycles(state_dir: Path, cycles: int = 12) -> dict:
    r = Runner(state_dir)
    t0, c0 = time.perf_counter(), time.process_time()
    out = r.run(cycles=cycles)
    rows = []
    for c in r.lib["cycles"]:
        p = next(x for x in r.lib["programs"] if x["cycle"] == c["cycle"])
        g = p["gate"]
        rows.append({"cycle": c["cycle"], "task": c["task"], "paradigm": c["paradigm"], "selection": c["selected"]["policy"],
                     "switch": c["switch"], "train": c["selected"]["train"]["acc"], "dev": c["selected"]["dev"]["acc"],
                     "protected": g["protected"]["acc"], "protected_incumbent": g["protected_incumbent"]["acc"],
                     "expert": g["expert"]["acc"], "expert_incumbent": g["expert_incumbent"]["acc"],
                     "failed": [k for k, ok in g["checks"].items() if not ok], "verdict": c["verdict"],
                     "program": p["program"], "rep": p["rep"], "cpu_s": c["cpu_s"],
                     "detected_limits": [f["kind"] for f in c["findings"] if f["detected"]]})
    return {"run": out, "wall_s": round(time.perf_counter() - t0, 1), "cpu_s": round(time.process_time() - c0, 1),
            "cycles": rows, "policy": r.lib["policy"], "detector_stats": r.lib["detector_stats"], "library": r.lib}


def run_all(out_dir: Path, state_dir: Path, seeds=(0, 1, 2, 3, 4), cycles: int = 12) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    t0, c0 = time.perf_counter(), time.process_time()
    e1 = e1_equal_budget(seeds)
    e3 = e3_reuse(e1, seeds)
    e4 = e4_diagnostics(e1, seeds)
    e5 = e5_selection(e1)
    e6 = e6_cycles(state_dir, cycles)
    res = {"schema": 1, "zero_token": {"hosted_llm_calls": 0, "local_llm_inference": 0, "generated_code_executed": 0,
                                       "training_runs": 0, "network_calls": 0},
           "environment": {"python": platform.python_version(), "machine": platform.machine(), "cpus": os.cpu_count()},
           "e1_summary": summarise_e1(e1), "e3_reuse": e3, "e4_diagnostics": e4, "e5_selection": e5,
           "e6_cycles": {k: v for k, v in e6.items() if k != "library"},
           "e1_runs": {t: [{k: v for k, v in r.items() if k not in ("trace", "archive_top", "lexicon", "edit_log")}
                           for r in rows]
                       for t, rows in e1.items()},
           "total": {"wall_s": round(time.perf_counter() - t0, 1), "cpu_s": round(time.process_time() - c0, 1),
                     "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}}
    (out_dir / "RESULTS.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=list) + "\n", encoding="utf-8")
    lib = dict(e6["library"])
    log = lib.pop("edit_log")                  # 20k raw entries: keep the learned prior, not the log itself
    lib["edit_log_entries"] = len(log)
    lib["edit_prior"] = {f"{k[0]}|{k[1]}": v for k, v in sorted(D.prior_from_logs([tuple(x) for x in log]).items())}
    (out_dir / "library_snapshot.json").write_text(json.dumps(lib, ensure_ascii=False, indent=1, default=list) + "\n",
                                                   encoding="utf-8")
    (out_dir / "RESULTS.md").write_text(render(res), encoding="utf-8")
    return res


def render(res: dict) -> str:
    L = ["# Autolab results (generated by `apex-one lab autolab-experiments`; do not edit)", ""]
    L.append(f"Zero-token: {res['zero_token']}. Environment: {res['environment']}. Total: {res['total']}.")
    L.append("")
    L.append("## E1 Equal-budget comparison (300 full-training evaluations per run; mean ± sd over seeds)")
    for t, ms in res["e1_summary"].items():
        L += ["", f"### {t}", "", "| method | train | dev (unfamiliar) | dev wrong | protected | expert | gate pass (final / validation-selected) | CPU s |",
              "|---|---|---|---|---|---|---|---|"]
        for m, s in ms.items():
            f = lambda k: f"{s[k]['mean']:.3f} ± {s[k]['sd']:.3f}"
            L.append(f"| {m} | {f('train_acc')} | {f('dev_acc')} | {f('dev_wrong')} | {f('protected_acc')} | {f('expert_acc')} | "
                     f"{s['gate_pass']}/{s['train_acc']['n']} · {s['gate_pass_validation_selected']}/{s['train_acc']['n']} | {s['cpu_s']['mean']:.2f} |")
        a = ms.get("adaptive", {})
        if a and a.get("switched_runs"):
            L.append("")
            L.append(f"Adaptive: switched to R1 in {a['switched_runs']}/{a['train_acc']['n']} runs; R0 plateau at "
                     f"{a['r0_plateau_acc']['mean']:.3f} train accuracy, exact R0 ceiling (min of all cases and the "
                     f"multi-candidate subset) {a['r0_ceiling']['mean']:.3f}, switch after "
                     f"{a['switch_at_evals']['mean']:.1f} evaluations, final train {a['train_acc']['mean']:.3f}.")
        elif a:
            L += ["", f"Adaptive: no switch in any run (R0 reached the target; the parametric family suffices)."]
    L += ["", "## E3 Reuse (cold vs warm-started from the deadline runs)", ""]
    for t, rows in res["e3_reuse"].items():
        for cond in ("cold", "warm"):
            rs = [r for r in rows if r["condition"] == cond]
            reach = [r["evals_to_cold_final"] for r in rs if r["evals_to_cold_final"] is not None]
            L.append(f"- {t} {cond}: train {statistics.fmean(r['train_acc'] for r in rs):.3f}, dev "
                     f"{statistics.fmean(r['dev_acc'] for r in rs):.3f}, AUC {statistics.fmean(r['auc'] for r in rs):.3f}, "
                     f"evaluations to reach the cold final: {statistics.fmean(reach):.1f} ({len(reach)}/{len(rs)} reached), "
                     f"protected {statistics.fmean(r['gate']['protected_acc'] for r in rs):.3f}, gate passes "
                     f"{sum(r['gate']['verdict'] == 'VERIFIED_CANDIDATE' for r in rs)}/{len(rs)}")
    L += ["", "## E4 Diagnostics (downstream outcome on tasks they were not built on; 150 evaluations)", ""]
    for t, rows in res["e4_diagnostics"].items():
        L += [f"### {t}", "", f"| diagnostic | train | dev | AUC | evaluations to train ≥ {S.TARGET_ACC} (runs reaching it) |",
              "|---|---|---|---|---|"]
        for d in D.DIAGNOSTICS:
            rs = [r for r in rows if r["diagnostic"] == d]
            reach = [r["evals_to_target"] for r in rs if r["evals_to_target"] is not None]
            L.append(f"| {d} | {statistics.fmean(r['train_acc'] for r in rs):.3f} | {statistics.fmean(r['dev_acc'] for r in rs):.3f} | "
                     f"{statistics.fmean(r['auc'] for r in rs):.3f} ± {statistics.pstdev([r['auc'] for r in rs]):.3f} | "
                     f"{statistics.fmean(reach) if reach else float('nan'):.1f} ({len(reach)}/{len(rs)}) |")
        L.append("")
    L += ["## E5 Selection policy (same archives; gate-scored for reporting only)", ""]
    for t, rows in res["e5_selection"].items():
        L += [f"### {t}", "", "| policy | protected | expert | protected wrong | expert wrong | gate passes |", "|---|---|---|---|---|---|"]
        for pol in ("train", "occam", "validation", "conservative"):
            rs = [r for r in rows if r["policy"] == pol]
            L.append(f"| {pol} | {statistics.fmean(r['protected_acc'] for r in rs):.3f} | {statistics.fmean(r['expert_acc'] for r in rs):.3f} | "
                     f"{statistics.fmean(r['protected_wrong'] for r in rs):.3f} | {statistics.fmean(r['expert_wrong'] for r in rs):.3f} | "
                     f"{sum(r['verdict'] == 'VERIFIED_CANDIDATE' for r in rs)}/{len(rs)} |")
        L.append("")
    L += ["## E6 Research cycles (`Runner`, 600 train / 300 dev cases, 300 evaluations per cycle)", ""]
    L.append(f"Run: {res['e6_cycles']['run']}, wall {res['e6_cycles']['wall_s']} s, CPU {res['e6_cycles']['cpu_s']} s. "
             "Per-cycle detail: docs/autolab/library_snapshot.json.")
    L += ["", "| cycle | task | paradigm | selection | switch (trigger @ evaluations) | train | dev | protected (incumbent) | "
          "expert (incumbent) | failed gate checks | verdict | CPU s |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in res["e6_cycles"]["cycles"]:
        sw = c["switch"]
        L.append(f"| {c['cycle']} | {c['task']} | {c['paradigm']} | {c['selection']} | "
                 f"{'none' if not sw else sw['trigger'] + ' @ ' + str(sw['at_evals'])} | {c['train']:.3f} | {c['dev']:.3f} | "
                 f"{c['protected']:.3f} ({c['protected_incumbent']:.3f}) | {c['expert']:.3f} ({c['expert_incumbent']:.3f}) | "
                 f"{', '.join(c['failed']) or '—'} | {c['verdict']} | {c['cpu_s']:.1f} |")
    L.append("")
    L.append(f"Final policy: {res['e6_cycles']['policy']}.")
    return "\n".join(L) + "\n"
