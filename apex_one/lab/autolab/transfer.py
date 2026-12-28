"""AutoLab v4 cross-family transfer: capabilities, transfer mechanisms, transfer policies.

A CAPABILITY is a role-abstract R1 program (task cue groups replaced by $TARGET / $VETO) learned on one family.
Its preconditions are checked before use: every non-role group it needs must exist in the target's lexicon, so a
program built on cue n-grams mined for one family (a domain-specific shortcut) never enters another.

Mechanisms (all measured at an exact, shared CPU cap, `budget.Clock`):
  scratch         the family's own learner from nothing (CEGIS for span families; for the relational family,
                  a GA scored only by the relation an extraction program induces): independent learning.
  seed            structural analogy / reusable subprograms: the learner starts from library capabilities.
  direct          no search: the library capability with the best TRAINING score on the target.
  general select  a generalisation prior: among programs within `eps` of the best training score, prefer the one
                  with the best mean visible score on OTHER families (proven generality); programs that need
                  target-specific mined groups have no cross-family record and are skipped by this rule.
  hedge           failed-transfer detection: half the CPU to a scratch arm; the transfer is rejected when its
                  training score is below the scratch arm's.
Source families are ranked by similarity of their visible-data signatures (graph-based relationship discovery);
the candidate representation of an unfamiliar family is chosen by `families.discover_adapter`.

Nothing here reads protected data. Target-family dev data is never used by a policy: only to measure it.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import random
import time

from apex_one.lab.autolab import coevo, dsl
from apex_one.lab.autolab import families as F
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.budget import Clock
from apex_one.lab.autolab.scenario import ALL_TASKS, extend_lexicon

OLD = ["deadline", "decision", "fee", "deposit", "start", "interview"]
HELDOUT = ["cycle_year", "fee_conflict"]
EFF = {"memo": True, "reuse_pool_features": True}
SCRATCH_MECH = {"inventor": "cegis", "challenger": "none", "reuse": True}
ARCHIVE_K = 20


# ----------------------------------------------------------------------------------------------- families
class Family:
    def __init__(self, name: str):
        self.name = name
        self.relational = name == "fee_conflict"
        if name == "cycle_year":
            self.task, self.data, self.extra = F.CYCLE_TASK, F.cycle_data(), dict(F.CYCLE_GROUPS)
        elif self.relational:
            self.task, self.data, self.extra = F.FEE_TASK, F.conflict_data(), {}
        else:
            self.task, self.data, self.extra = ALL_TASKS[name], coevo.data(name), {}
        self._feats: dict = {}
        self.featurize_cost_s: dict[str, float] = {}   # one featurisation of a split, charged to `direct` reuse

    def lex(self, groups: dict | None = None) -> dsl.Lexicon:
        lex = dsl.Lexicon(dict(groups) if groups else None)
        extend_lexicon(lex)
        for g, p in self.extra.items():
            if g not in lex.groups:
                lex.add(g, p)
        return lex

    def split(self, name: str):
        return self.data[name] if self.relational else self.data[name][1]

    def feats(self, split: str, groups: dict | None = None):
        lex = self.lex(groups)
        key = (split, json.dumps(sorted(lex.groups.items())))
        if key not in self._feats:
            xs = self.split(split)
            c0 = time.process_time()
            self._feats[key] = (F.pair_feats(xs, lex) if self.relational
                                else [dsl.featurize(c, self.task, lex) for c in xs])
            self.featurize_cost_s.setdefault(split, time.process_time() - c0)
        return self._feats[key]

    def score(self, prog: dict, split: str = "dev", groups: dict | None = None) -> float:
        fs = self.feats(split, groups)
        if self.relational:
            return F.rel_acc(prog, fs)
        return sum(dsl.run_r1(prog, f, self.task) == f.gold_idx for f in fs) / max(1, len(fs))

    def signature(self) -> list[float]:
        """Visible-data description used to relate families (no labels beyond 'answer present')."""
        cases = [a for a, _, _ in self.split("train")] if self.relational else self.split("train")
        fs = [dsl.featurize(c, self.task, self.lex()) for c in cases[:200]]
        kind = [float(self.task.kind == k) for k in F.KINDS]
        ncand = sum(len(f.cands) for f in fs) / max(1, len(fs))
        absent = sum(c.gold[self.task.field] is None for c in cases[:200]) / max(1, min(200, len(cases)))
        cue = sum(self.task.target in f.present for f in fs) / max(1, len(fs))
        ar = sum(c.lang == "ar" for c in cases[:200]) / max(1, min(200, len(cases)))
        from apex_one.lab.autolab.ceiling import token_ties
        return kind + [math.log1p(ncand), absent, cue, ar, token_ties(fs), float(self.relational)]


def distance(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# -------------------------------------------------------------------------------------------- capabilities
def abstract(program: dict, task) -> dict:
    sub = {task.target: "$TARGET", task.veto: "$VETO"}
    p = copy.deepcopy(program)
    p["filters"] = [[k, sub.get(g, g)] for k, g in p["filters"]]
    for key in ("select", "abstain"):
        if p[key][0] in ("nearest", "require"):
            p[key] = [p[key][0], sub.get(p[key][1], p[key][1])]
    return p


def needed_groups(p: dict) -> list[str]:
    gs = [g for _, g in p["filters"]] + [p[k][1] for k in ("select", "abstain") if len(p[k]) > 1]
    return sorted({g for g in gs if not g.startswith("$")})


def is_shortcut(p: dict) -> bool:
    return any(g.startswith(("MINED_", "STEM_MINED_")) for g in needed_groups(p))


def precondition_ok(p: dict, fam: Family, groups: dict | None = None) -> bool:
    try:
        dsl.validate_program(p, fam.lex(groups), fam.task)
        return True
    except (ValueError, KeyError, IndexError):
        return False


# --------------------------------------------------------------------------------------------- learners
def learn(fam: Family, cap_s: float, seed: int, seeds: list | None = None, mech: dict | None = None) -> dict:
    """The family's own learner under an exact CPU cap, optionally seeded. Returns the final program, its lexicon
    and the best distinct programs of the run with their training scores."""
    c0 = time.process_time()
    valid = [p for p in (seeds or []) if precondition_ok(p, fam)]
    rejected = len(seeds or []) - len(valid)
    if fam.relational:
        lex = fam.lex()
        tr = fam.feats("train")
        ev = F.RelEvaluator(tr, fam.task, 10 ** 12)
        ev.clock = Clock(cap_s)
        S.r1_genetic(ev, lex, random.Random(f"rel:{seed}"), seeds=valid)
        n = len(tr)
        seen, arch = set(), []
        for fit, _rep, p in sorted(ev.archive, key=lambda a: a[0], reverse=True):
            k = json.dumps(p, sort_keys=True)
            if k not in seen:
                seen.add(k)
                arch.append({"train": fit[0] / n, "program": p})
            if len(arch) >= ARCHIVE_K:
                break
        prog, groups = ev.best_prog or dsl.simplest_program(), dict(lex.groups)
        clock = ev.clock.to_json()
    else:
        r = coevo.research(fam.name, mech or SCRATCH_MECH, seed=seed, d=fam.data, efficiency=EFF,
                           budget_case_evals=10 ** 12, cpu_cap_s=cap_s, task_obj=fam.task, extra_groups=fam.extra,
                           library={"programs": valid, "groups": {}} if valid else None, keep_archive=ARCHIVE_K)
        n = r["rounds"][-1]["pool"]
        arch = [{"train": a["fit"][0] / n, "program": a["program"]} for a in r.get("archive", [])]
        prog, groups, clock = r["program"], r["lexicon"], r["clock"]
    return {"program": prog, "groups": groups, "archive": arch, "rejected_seeds": rejected,
            "cpu_s": round(time.process_time() - c0, 4), "clock": clock}


# ------------------------------------------------------------------------------------------------ library
def build_library(fams: dict[str, Family], cap_s: float, seed: int = 0, per_family: int = 5) -> dict:
    """Scratch runs on each family; the final program and the best distinct archive programs become capabilities.
    Cross-family visible scores (dev data of every family) are recorded for the transferable ones."""
    caps, runs, c0 = {}, {}, time.process_time()
    for name, fam in fams.items():
        run = learn(fam, cap_s, seed)
        runs[name] = {"program": run["program"], "dev": round(fam.score(run["program"], "dev", run["groups"]), 4),
                      "cpu_s": run["cpu_s"]}
        progs = [run["program"]] + [a["program"] for a in run["archive"]]
        k = 0
        for p in progs:
            a = abstract(p, fam.task)
            cid = json.dumps(a, sort_keys=True)
            if cid in caps:
                caps[cid]["origins"].append(name)
                continue
            caps[cid] = {"program": a, "origin": name, "origins": [name], "shortcut": is_shortcut(a),
                         "groups": {g: run["groups"][g] for g in needed_groups(a)}}
            k += 1
            if k >= per_family:
                break
    for cap in caps.values():
        cap["visible"] = ({n: round(f.score(cap["program"]), 4) for n, f in fams.items()
                           if precondition_ok(cap["program"], f)} if not cap["shortcut"] else {})
    return {"capabilities": caps, "runs": runs, "cpu_s": round(time.process_time() - c0, 3)}


def generality(p: dict, lib: dict, exclude: str, fams: dict[str, Family]) -> float | None:
    """Mean visible (dev) score on the families other than `exclude`; None for shortcuts or no applicable family."""
    if is_shortcut(p):
        return None
    key = json.dumps(p, sort_keys=True)
    rec = lib["capabilities"][key]["visible"] if key in lib["capabilities"] else lib.setdefault("_gen", {}).get(key)
    if rec is None:
        rec = lib["_gen"][key] = {n: round(f.score(p), 4) for n, f in fams.items() if precondition_ok(p, f)}
    xs = [v for n, v in rec.items() if n != exclude and n in fams]
    return sum(xs) / len(xs) if xs else None


# ----------------------------------------------------------------------------------------------- policies
SOURCES = ("none", "nearest1", "nearest3", "all")
POLICY_SPACE = [{"sources": s, "use": u, "select": sel, "hedge": h}
                for s, u, sel, h in itertools.product(SOURCES, ("seed", "direct"), ("train", "general03", "general07"),
                                                      (0.0, 0.5))
                if not (s == "none" and (u == "direct" or h))]
FIXED = {"seed_all": {"sources": "all", "use": "seed", "select": "train", "hedge": 0.0},
         "direct_nearest": {"sources": "nearest1", "use": "direct", "select": "train", "hedge": 0.0},
         "seed_nearest3_general": {"sources": "nearest3", "use": "seed", "select": "general03", "hedge": 0.0}}
SCRATCH = {"sources": "none", "use": "seed", "select": "train", "hedge": 0.0}


def policy_name(p: dict) -> str:
    return f"{p['sources']}/{p['use']}/{p['select']}/h{p['hedge']}"


def source_caps(target: str, lib: dict, sigs: dict, how: str, allowed: list[str]) -> list[dict]:
    if how == "none":
        return []
    order = sorted((n for n in allowed if n != target), key=lambda n: distance(sigs[n], sigs[target]))
    pick = order[:1] if how == "nearest1" else order[:3] if how == "nearest3" else order
    return [c for c in lib["capabilities"].values() if c.get("origin") in pick and not c["shortcut"]]


def _select(cands: list[dict], how: str, lib: dict, target: str, fams: dict[str, Family]) -> tuple[dict, str]:
    """cands: [{"train", "program"}]. Returns (program, reason)."""
    best = max(cands, key=lambda c: (c["train"], -dsl.program_size(c["program"])))
    if how == "train":
        return best["program"], "train"
    eps = 0.03 if how == "general03" else 0.07
    window = [c for c in cands if c["train"] >= best["train"] - eps]
    scored = [(generality(c["program"], lib, target, fams), c) for c in window]
    scored = [(g, c) for g, c in scored if g is not None]
    if not scored:
        return best["program"], "train (no general candidate)"
    g, c = max(scored, key=lambda x: (x[0], x[1]["train"], -dsl.program_size(x[1]["program"])))
    return c["program"], f"general (cross-family {g:.3f})"


def run_policy(pol: dict, fam: Family, lib: dict, sigs: dict, cap_s: float, seed: int, allowed: list[str],
               fams: dict[str, Family], memo: dict | None = None) -> dict:
    """`allowed`: families whose capabilities may be used; `fams`: families whose visible data may inform the
    generality prior (never the target: it is excluded by name). `memo` shares the search arms between policies
    that differ only in their selection rule (the policy search); its CPU is charged to every policy using it."""
    key = (fam.name, pol["sources"], pol["use"], pol["hedge"], cap_s, seed, tuple(allowed))
    if memo is not None and key in memo:
        arms, info, seeds, arms_cpu = memo[key]
        c0 = time.process_time() - arms_cpu
    else:
        c0 = time.process_time()
        arms, info, seeds = _arms(pol, fam, lib, sigs, cap_s, seed, allowed)
        if memo is not None:
            memo[key] = (arms, info, seeds, time.process_time() - c0)
    return _finish(pol, fam, lib, fams, arms, dict(info), seeds, c0)


def _arms(pol, fam, lib, sigs, cap_s, seed, allowed):
    caps = source_caps(fam.name, lib, sigs, pol["sources"], allowed)
    seeds = [c["program"] for c in caps]
    info = {"policy": policy_name(pol), "n_source_caps": len(seeds)}
    arms = {}
    budget = cap_s * (1 - pol["hedge"])
    if pol["use"] == "direct" and seeds:
        ok = [p for p in seeds if precondition_ok(p, fam)]
        info["rejected_seeds"] = len(seeds) - len(ok)
        cands = [{"train": fam.score(p, "train"), "program": p} for p in ok]
        arms["transfer"] = {"cands": cands, "groups": dict(fam.lex().groups)}
    else:
        run = learn(fam, budget, seed, seeds=seeds)
        info["rejected_seeds"] = run["rejected_seeds"]
        cands = run["archive"] or [{"train": 0.0, "program": run["program"]}]
        if not any(json.dumps(c["program"], sort_keys=True) == json.dumps(run["program"], sort_keys=True) for c in cands):
            cands = [{"train": max(c["train"] for c in cands), "program": run["program"]}] + cands
        arms["transfer"] = {"cands": cands, "groups": run["groups"]}
    if pol["hedge"]:
        run = learn(fam, cap_s * pol["hedge"], seed)
        arms["scratch"] = {"cands": run["archive"] or [{"train": 0.0, "program": run["program"]}], "groups": run["groups"]}
    return arms, info, seeds


def _finish(pol, fam, lib, fams, arms, info, seeds, c0):
    info["policy"] = policy_name(pol)
    chosen = "transfer"
    if "scratch" in arms:
        bt = max(c["train"] for c in arms["transfer"]["cands"]) if arms["transfer"]["cands"] else -1
        bs = max(c["train"] for c in arms["scratch"]["cands"])
        if bt < bs:
            chosen = "scratch"
    info["transfer_rejected_by_hedge"] = chosen == "scratch"
    arm = arms[chosen]
    if not arm["cands"]:
        arm = {"cands": [{"train": 0.0, "program": dsl.simplest_program()}], "groups": dict(fam.lex().groups)}
    prog, why = _select(arm["cands"], pol["select"], lib, fam.name, {n: f for n, f in fams.items() if n != fam.name})
    cpu = time.process_time() - c0
    if pol["use"] == "direct" and seeds:          # charge the featurisation a cold start would pay
        cpu += fam.featurize_cost_s.get("train", 0.0)
    return {**info, "program": prog, "groups": arm["groups"], "selected_by": why,
            "from_library": any(json.dumps(prog, sort_keys=True) == json.dumps(s, sort_keys=True) for s in seeds),
            "cpu_s": round(cpu, 4)}
