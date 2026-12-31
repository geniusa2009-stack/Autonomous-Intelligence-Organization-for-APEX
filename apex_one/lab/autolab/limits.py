"""Cognitive-limit detectors. Each returns a Finding that separates what was MEASURED from what is only an
explanation. An explanation is TESTED only when a detector ran a check that could have refuted it;
otherwise it is reported as SPECULATIVE and the check that would settle it is named.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import asdict, dataclass, field

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.search import TARGET_ACC, acc_on


@dataclass
class Finding:
    kind: str
    detected: bool
    evidence: dict
    explanation: str | None = None
    explanation_status: str = "NONE"          # TESTED | SPECULATIVE | NONE
    test: str | None = None                   # how the explanation was / would be checked
    extra: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return asdict(self)


def plateau(trace: list, used: int, n_cases: int, window_evals: int = 40, eps: float = 0.0025) -> Finding:
    """No improvement of the best training accuracy over the last `window_evals` full-evaluation units."""
    last_gain_at = max((u for u, _ in trace), default=0)
    stalled = (used - last_gain_at) / n_cases
    best = trace[-1][1] if trace else 0.0
    return Finding("plateau", stalled >= window_evals and best < TARGET_ACC,
                   {"best_train_acc": round(best, 4), "evals_since_last_gain": round(stalled, 1),
                    "window": window_evals, "target": TARGET_ACC})


def diminishing_returns(trace: list, used: int) -> Finding:
    if not trace:
        return Finding("diminishing_returns", False, {"reason": "no trace"})
    half = used / 2
    first = max((a for u, a in trace if u <= half), default=trace[0][1]) - trace[0][1]
    second = trace[-1][1] - max((a for u, a in trace if u <= half), default=trace[0][1])
    return Finding("diminishing_returns", second <= 0.1 * max(first, 1e-9),
                   {"gain_first_half": round(first, 4), "gain_second_half": round(second, 4)})


def representational_ceiling(ceiling: float, program: dict, points: int, mined_ceiling: float | None = None) -> Finding:
    """Exact: no point of the parametric family reaches the target. With `mined_ceiling` (the same
    family given the mined cue words as extra atoms) the lexical-vs-structural explanation is TESTED."""
    f = Finding("representational_bottleneck", ceiling < TARGET_ACC,
                {"r0_ceiling_train_acc": round(ceiling, 4), "points_covered": points, "best_point": program,
                 "target": TARGET_ACC})
    if mined_ceiling is not None:
        f.evidence["r0_ceiling_with_mined_atoms"] = round(mined_ceiling, 4)
        structural = mined_ceiling < TARGET_ACC
        f.explanation = ("structural: even with the discovered cue words the parametric family cannot select "
                         "the right candidate (it can only pick first/last/min/max)") if structural else \
                        "lexical: the family reaches the target once the discovered cue words are added"
        f.explanation_status = "TESTED"
        f.test = "exact R0 ceiling recomputed with mined cue words as extra atoms"
    else:
        f.explanation = "the parametric family cannot choose a candidate by its relation to a cue"
        f.explanation_status = "SPECULATIVE"
        f.test = "recompute the exact ceiling with more cue atoms; if it stays below target the limit is structural"
    return f


def unfamiliar_families(program: dict, rep: str, train, dev, task, min_acc: float = 0.8) -> Finding:
    by_fam: dict[str, list] = {}
    for f, c in dev:
        by_fam.setdefault(c.family + "/" + c.lang, []).append(f)
    tr = acc_on(program, rep, train, task)["acc"]
    dv = acc_on(program, rep, [f for f, _ in dev], task)["acc"]
    weak = {k: round(acc_on(program, rep, fs, task)["acc"], 3) for k, fs in sorted(by_fam.items())
            if acc_on(program, rep, fs, task)["acc"] < min_acc}
    return Finding("unfamiliar_family_failure", bool(weak) or tr - dv > 0.1,
                   {"train_acc": round(tr, 4), "dev_acc": round(dv, 4), "gap": round(tr - dv, 4),
                    "weak_dev_families": weak})


def conflicting_decisions(archive: list, dev_feats, task, n_train: int, tol: float = 0.01) -> Finding:
    """Programs that are (nearly) tied on training data but disagree on unseen wording: the training data
    does not determine the answer."""
    if not archive:
        return Finding("conflicting_decisions", False, {"reason": "empty archive"})
    best = max(a[0][0] for a in archive)
    tied, seen = [], set()
    for fit, rep, p in sorted(archive, key=lambda a: a[0], reverse=True):
        key = (rep, repr(p))
        if fit[0] >= best - tol * n_train and key not in seen:
            seen.add(key)
            tied.append((rep, p))
        if len(tied) >= 25:
            break
    preds = [[(dsl.run_r0(p, f) if rep == "R0" else dsl.run_r1(p, f, task)) for f in dev_feats] for rep, p in tied]
    disagree = sum(1 for j in range(len(dev_feats)) if len({pr[j] for pr in preds}) > 1) / max(len(dev_feats), 1)
    accs = [acc_on(p, rep, dev_feats, task)["acc"] for rep, p in tied]
    return Finding("conflicting_decisions", len(tied) > 1 and disagree > 0.05,
                   {"tied_programs": len(tied), "dev_disagreement_rate": round(disagree, 4),
                    "dev_acc_range": [round(min(accs), 4), round(max(accs), 4)]},
                   explanation="the training families do not determine how to treat unseen wording",
                   explanation_status="TESTED" if len(tied) > 1 else "NONE",
                   test="tied programs scored on the dev split they never saw")


def search_effectiveness(proposals: int, accepted_improvements: int, used: int, n_cases: int) -> Finding:
    rate = accepted_improvements / max(proposals, 1)
    return Finding("ineffective_search", rate < 0.01 and proposals > 50,
                   {"full_evaluations": proposals, "improvements": accepted_improvements,
                    "improvement_rate": round(rate, 4), "budget_used_evals": round(used / n_cases, 1)})


def complexity(cpu_s: float, used: int, best_size: int, size_limit: int = 7) -> Finding:
    per_case_us = 1e6 * cpu_s / max(used, 1)
    return Finding("excessive_complexity", best_size > size_limit,
                   {"cpu_us_per_case_eval": round(per_case_us, 2), "best_program_size": best_size,
                    "size_limit": size_limit})


def repeated_failure(edit_log: list, min_tries: int = 25) -> Finding:
    """A confusion signature that keeps being targeted without any accepted edit."""
    tried, ok = {}, {}
    for sig, _, accepted in edit_log:
        tried[sig] = tried.get(sig, 0) + 1
        ok[sig] = ok.get(sig, 0) + int(bool(accepted))
    stuck = {s: n for s, n in tried.items() if n >= min_tries and ok[s] == 0}
    return Finding("repeated_reasoning_failure", bool(stuck), {"resistant_signatures": dict(sorted(stuck.items())[:8])})


def unexplained_variance(values: list[float], factors: dict[str, list] | None = None, threshold: float = 0.02,
                         seed: int = 0) -> Finding:
    """Seed-to-seed spread of a method's result. A recorded factor counts as an explanation only if a
    permutation test says it separates the seeds (p < 0.05); otherwise the variance stays unexplained."""
    sd = statistics.pstdev(values) if len(values) > 1 else 0.0
    f = Finding("unexplained_performance_difference", False, {"values": [round(v, 4) for v in values],
                                                              "sd": round(sd, 4), "threshold": threshold})
    if sd <= threshold:
        return f
    best_p, best_name = 1.0, None
    rng = random.Random(seed)
    for name, levels in (factors or {}).items():
        if len(set(map(repr, levels))) < 2:
            continue
        p = _perm_p(values, [repr(x) for x in levels], rng)
        f.evidence.setdefault("factor_p_values", {})[name] = round(p, 4)
        if p < best_p:
            best_p, best_name = p, name
    if best_name is not None and best_p < 0.05:
        f.explanation, f.explanation_status = f"explained by {best_name}", "TESTED"
        f.test = "permutation test on the seed results"
    else:
        f.detected = True
        f.explanation, f.explanation_status = "no recorded factor separates the seeds", "SPECULATIVE"
        f.test = "record more per-seed factors (start program, mined groups, restart count) and retest"
    return f


def _perm_p(values: list[float], labels: list[str], rng: random.Random, n: int = 2000) -> float:
    def stat(lab):
        groups: dict[str, list[float]] = {}
        for v, g in zip(values, lab):
            groups.setdefault(g, []).append(v)
        means = [statistics.fmean(v) for v in groups.values()]
        return max(means) - min(means)
    obs = stat(labels)
    lab = list(labels)
    hits = 0
    for _ in range(n):
        rng.shuffle(lab)
        hits += stat(lab) >= obs - 1e-12
    return (hits + 1) / (n + 1)


def shortcut_reliance(program: dict, rep: str, orig_feats, cf_feats, task, max_drop: float = 0.05) -> Finding:
    """Causal test by intervention: the same wording with dates/prices reassigned at random. A program that
    answers by chronology or price order (min/max) instead of by the text loses accuracy on the
    counterfactual copy; one that reads the text does not."""
    orig_feats = [f for f in orig_feats if len(f.cands) >= 2]     # the intervention only matters here
    cf_feats = [f for f in cf_feats if len(f.cands) >= 2]
    a = acc_on(program, rep, orig_feats, task)["acc"]
    b = acc_on(program, rep, cf_feats, task)["acc"]
    uses_order = (rep == "R0" and program.get("pick") in ("min", "max")) or \
                 (rep == "R1" and program.get("select", [""])[0] in ("min", "max"))
    return Finding("shortcut_reliance", a - b > max_drop,
                   {"multi_candidate_cases": [len(orig_feats), len(cf_feats)], "acc_original": round(a, 4), "acc_counterfactual": round(b, 4), "drop": round(a - b, 4),
                    "selector_uses_value_order": uses_order},
                   explanation="the program answers by value order, not by the text" if a - b > max_drop else None,
                   explanation_status="TESTED" if a - b > max_drop else "NONE",
                   test="intervention: identical templates with values reassigned at random")
