"""AutoLab v3: where research CPU goes, and equal-CPU budgets.

v2 compared mechanisms at equal case-evaluation counts, and co-evolution then used 3.9x the CPU. `profile`
attributes a run's CPU to phases (cProfile cumulative time of the phase functions) and measures redundant work
(a memoised re-run counts repeated renders and featurisations). `calibrate` measures CPU per case-evaluation of
each configuration on meta-train tasks; `case_evals_for` turns a CPU budget into a deterministic case-evaluation
budget, so that equal-CPU runs are reproducible from the stored constants (measured CPU is reported beside it).
"""

from __future__ import annotations

import cProfile
import pstats
import time

from apex_one.lab.autolab import coevo

PHASES = {   # phase -> (file suffix, function name); cumulative times overlap where phases nest
    "research_total": ("coevo.py", "research"),
    "inventor_cegis": ("search.py", "cegis"),
    "inventor_ga": ("search.py", "r1_genetic"),
    "challenger_probe": ("challenger.py", "probe"),
    "challenger_minimise": ("challenger.py", "minimise"),
    "challenger_replicate": ("challenger.py", "replicate"),
    "featurize": ("dsl.py", "featurize"),
    "render": ("scenario.py", "render"),
    "metamorphic_apply": ("metamorphic.py", "apply"),
    "metamorphic_classify": ("metamorphic.py", "classify"),
    "dev_suite_build": ("coevo.py", "dev_suite"),
    "production_parsers": ("normalize.py", "find_dates"),
}


def profile(task: str, mech: dict, seed: int = 0, budget_evals: int = 150, d=None, efficiency=None) -> dict:
    d = d or coevo.data(task)
    pr = cProfile.Profile()
    pr.enable()
    r = coevo.research(task, mech, seed=seed, budget_evals=budget_evals, d=d, efficiency=efficiency)
    pr.disable()
    st = pstats.Stats(pr).stats
    cum = {}
    for name, (suffix, fn) in PHASES.items():
        cum[name] = round(sum(v[3] for (f, _l, n), v in st.items() if n == fn and f.endswith(suffix)), 3)
    calls = {name: sum(v[1] for (f, _l, n), v in st.items() if n == fn and f.endswith(suffix))
             for name, (suffix, fn) in PHASES.items() if name in ("featurize", "render")}
    tot = cum["research_total"] or 1.0
    ce = r["case_evals"]
    return {"task": task, "mechanism": mech, "efficiency": efficiency or {}, "cpu_s": r["cpu_s"],
            "case_evals": ce, "profiled_cpu_s": tot,
            "share": {k: round(v / tot, 3) for k, v in cum.items() if k != "research_total"},
            "calls": calls,
            "cpu_per_case_eval_us": {"inventor_phase": round(1e6 * (cum["inventor_cegis"] + cum["inventor_ga"]) / max(1, ce["inventor"]), 2),
                                     "challenger_phase": round(1e6 * (cum["challenger_probe"] + cum["challenger_replicate"]) / max(1, ce["challenger"]), 2)
                                     if ce["challenger"] else None}}


def redundancy(task: str, mech: dict, seed: int = 0, budget_evals: int = 150, d=None) -> dict:
    """Repeated work in one run: a memoised run reports how many render/featurise calls were repeats, and the
    pool is re-featurised from scratch every round (the inventor's case-evals reuse cached features)."""
    from apex_one.lab.autolab import memo as M
    d = d or coevo.data(task)
    seen = []
    orig = M.Memo.__init__

    def init(self):
        orig(self)
        seen.append(self)

    M.Memo.__init__ = init
    try:
        r = coevo.research(task, mech, seed=seed, budget_evals=budget_evals, d=d, efficiency={"memo": True})
    finally:
        M.Memo.__init__ = orig
    st = seen[0].stats if seen else {}
    pools = [x["pool"] for x in r["rounds"]]
    return {"task": task, "mechanism": mech,
            "render_calls": st.get("render_calls", 0), "render_repeats": st.get("render_hits", 0),
            "featurize_calls_memoised_paths": st.get("feat_calls", 0), "featurize_repeats": st.get("feat_hits", 0),
            "pool_featurisations": sum(pools), "pool_unique_cases": pools[-1] if pools else 0,
            "pool_refeaturisation_share": round(1 - (pools[-1] / sum(pools)), 3) if pools else 0.0}


def calibrate(configs: dict, tasks: list[str], seed: int = 50, budgets=(30, 120), data_by_task=None) -> dict:
    """Affine CPU model per config, cpu_s = fixed + per_eval * case_evals (least squares over two budgets and the
    meta-train tasks): every run pays a fixed cost (dev suite, pool features) beside its per-evaluation cost."""
    out = {}
    for name, (mech, eff) in configs.items():
        pts = []
        for t in tasks:
            d = (data_by_task or {}).get(t) or coevo.data(t)
            for b in budgets:
                c0 = time.process_time()
                r = coevo.research(t, mech, seed=seed, budget_evals=b, d=d, efficiency=eff,
                                   prior=None if mech.get("challenger") != "conditioned" else {})
                pts.append((r["case_evals"]["total"], time.process_time() - c0))
        n = len(pts)
        mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
        b_ = sum((x - mx) * (y - my) for x, y in pts) / max(1e-12, sum((x - mx) ** 2 for x, _ in pts))
        out[name] = {"fixed_s": round(max(0.0, my - b_ * mx), 4), "per_eval_s": max(1e-7, b_)}
    return out


def case_evals_for(cpu_s: float, k: dict) -> int:
    return max(1000, round((cpu_s - k["fixed_s"]) / k["per_eval_s"]))
