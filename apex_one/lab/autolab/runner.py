"""Idle research cycles with a persistent capability library and resumable checkpoints.

One cycle: discover problems (measure the incumbent on every registered task) -> generate an objective
(the largest measured error mass not yet solved) -> synthesise (R0 conventional search, limit detectors,
paradigm switch to R1 counterexample-guided synthesis seeded from the library) -> select (validation on the
visible dev split, decided before any gate result was seen) -> validate (protected gate, once per attempt)
-> update the library (program, mined cue groups, edit statistics, detector outcomes, policy).

Runs independently of document generation; touches nothing outside `state_dir`. State is written atomically
after every step, so a killed run resumes exactly where it stopped (same result as an uninterrupted run).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import time
from pathlib import Path

from apex_one.lab.autolab import diagnostics as D
from apex_one.lab.autolab import dsl, gate, limits
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.tasks import TASKS, generate, incumbent_predict

N_TRAIN, N_DEV, DATA_SEED = 600, 300, 0
BUDGET_EVALS = 300                  # full-training-set evaluation units per objective
PLATEAU_WINDOW = 40
MAX_ATTEMPTS = 3
CHECKPOINT_EVERY = 25
ARCHIVE_SIZE = 200               # steps; plus every phase change. Replay after a crash is deterministic.


def default_state_dir() -> Path:
    from apex_one.settings import get_settings

    return get_settings().home / "var" / "autolab"


def empty_library() -> dict:
    return {"schema": 1, "programs": [], "groups": {}, "edit_log": [], "detector_stats": [], "cycles": [],
            "policy": {"ceiling_first": False, "diagnostic": "D2_confusion", "selection": "validation"}}


class Runner:
    def __init__(self, state_dir: Path | str | None = None, budget_evals: int = BUDGET_EVALS, seed: int = 0,
                 n_train: int = N_TRAIN, n_dev: int = N_DEV, rebuild_each_step: bool = False):
        self.n_train, self.n_dev = n_train, n_dev
        # rebuild_each_step=True re-creates every live object from the JSON state after each step (the
        # pre-refactor execution model; equivalent to resuming after every step). Used to test that the fast
        # path and a resume at any step give the same research (`replay.lockstep`).
        self.rebuild_each_step = rebuild_each_step
        self._feat_cache: tuple = (None, None)
        self.dir = Path(state_dir) if state_dir else default_state_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.budget_evals, self.seed = budget_evals, seed
        self.lib = self._load("library.json") or empty_library()
        self.state = self._load("state.json")
        self._data = {}
        self._live = None

    # persistence ----------------------------------------------------------------------------------
    def _path(self, name: str) -> Path:
        p = (self.dir / name).resolve()
        if self.dir.resolve() not in p.parents:
            raise PermissionError(f"autolab may write only inside {self.dir}")
        return p

    def _load(self, name: str):
        p = self._path(name)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def _save(self, name: str, obj) -> None:
        p = self._path(name)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
        os.replace(tmp, p)

    def checkpoint(self) -> None:
        self._sync()
        self._save("state.json", self.state)
        self._save("library.json", self.lib)

    # data -----------------------------------------------------------------------------------------
    def cases(self, paradigm: str = "structural"):
        """(search cases, probe cases). structural: train / unfamiliar dev families. augmented (chosen after a
        rejected attempt that measured unfamiliar-family failure or a shortcut): the visible dev families
        and counterfactual copies of both are absorbed into the search set; the probe becomes fresh
        in-distribution cases (no unfamiliar probe is left, so only the gate measures transfer)."""
        if paradigm not in self._data:
            train, dev = generate("train", self.n_train, DATA_SEED), generate("dev", self.n_dev, DATA_SEED)
            if paradigm == "structural":
                self._data[paradigm] = (train, dev)
            else:
                search = train + dev + generate("train", self.n_train, DATA_SEED, counterfactual=True) + \
                    generate("dev", self.n_dev, DATA_SEED, counterfactual=True)
                probe = generate("train", self.n_dev, DATA_SEED + 1) + generate("dev", self.n_dev, DATA_SEED + 1)
                self._data[paradigm] = (search, probe)
        return self._data[paradigm]

    def shortcut_probe(self):
        if "shortcut" not in self._data:
            self._data["shortcut"] = (generate("dev", self.n_dev, DATA_SEED + 2),
                                      generate("dev", self.n_dev, DATA_SEED + 2, counterfactual=True))
        return self._data["shortcut"]

    # objectives -----------------------------------------------------------------------------------
    def discover(self) -> list[dict]:
        train, dev = self.cases("structural")
        problems = []
        for t in TASKS.values():
            wrong = sum(incumbent_predict(c.text, t) != c.gold[t.field] for c in train + dev)
            acc = 1 - wrong / (len(train) + len(dev))
            attempts = sum(1 for c in self.lib["cycles"] if c["task"] == t.name)
            solved = any(p["task"] == t.name and p["status"] == "VERIFIED_CANDIDATE" for p in self.lib["programs"])
            problems.append({"task": t.name, "incumbent_acc": round(acc, 4), "error_mass": wrong,
                             "below_target": acc < S.TARGET_ACC, "solved": solved, "attempts": attempts})
        return problems

    def next_objective(self) -> dict | None:
        open_ = [p for p in self.discover() if p["below_target"] and not p["solved"] and p["attempts"] < MAX_ATTEMPTS]
        if not open_:
            return None
        return max(open_, key=lambda p: (p["error_mass"], p["task"]))

    # one research cycle as a resumable state machine ------------------------------------------------
    def run(self, cycles: int = 1, max_steps: int | None = None) -> dict:
        steps, done_cycles = 0, 0
        while done_cycles < cycles:
            if self.state is None:
                obj = self.next_objective()
                if obj is None:
                    break
                self.state = self._new_state(obj)
                self.checkpoint()
            while self.state["phase"] != "done":
                if max_steps is not None and steps >= max_steps:
                    self.checkpoint()
                    return {"interrupted": True, "steps": steps, "state": self.state["phase"]}
                phase = self.state["phase"]
                self.advance()
                steps += 1
                if self.state["phase"] != phase or steps % CHECKPOINT_EVERY == 0:
                    self.checkpoint()
            self.state, self._live = None, None
            self.checkpoint()
            done_cycles += 1
        return {"interrupted": False, "steps": steps, "cycles": done_cycles}

    def advance(self) -> bool:
        """One research step without persistence; opens the next objective when no cycle is active.
        Returns False when there is nothing left to research."""
        if self.state is None:
            obj = self.next_objective()
            if obj is None:
                return False
            self.state = self._new_state(obj)
            return True
        if self.state["phase"] == "done":
            self.state, self._live = None, None
            return True
        self._step()
        if self.rebuild_each_step and self.state["phase"] != "done":
            self._sync()
            lv = self._live
            self._feat_cache = (json.dumps([lv["task"].name, self.state["paradigm"], lv["lex"].groups],
                                           sort_keys=True), lv["feats"])
            self.state = json.loads(json.dumps(self.state))     # exactly what a resume would read
            self._live = None
        return True

    def _paradigm(self, task_name: str) -> tuple[str, str | None]:
        """(data paradigm, selection override) for the next attempt, from the previous attempt's MEASURED
        findings and the names of the gate checks it failed (aggregate feedback only: one bit per check)."""
        prev = [c for c in self.lib["cycles"] if c["task"] == task_name]
        if not prev or prev[-1]["verdict"] == "VERIFIED_CANDIDATE":
            return "structural", None
        last = prev[-1]
        kinds = {f["kind"] for f in last["findings"] if f["detected"]}
        failed = {k for k, ok in last.get("gate_checks", {}).items() if not ok}
        data = "augmented" if (kinds & {"unfamiliar_family_failure", "shortcut_reliance"}
                               or last.get("paradigm") == "augmented") else "structural"
        selection = "conservative" if "no_more_confident_wrong_answers" in failed or \
            "expert_no_regression" in failed and last.get("paradigm") == "augmented" else None
        return data, selection

    def _new_state(self, obj: dict) -> dict:
        task = TASKS[obj["task"]]
        paradigm, selection = self._paradigm(task.name)
        lex = dsl.Lexicon()
        for name, g in self.lib["groups"].items():     # reuse: every cue group discovered in earlier cycles
            lex.add(name, g["pattern"])
        if paradigm == "augmented":
            search_cases, _ = self.cases(paradigm)
            dsl.add_stem_groups(lex, [c.text for c in search_cases],
                                [task.target, task.veto] + [g for g in lex.names() if g.startswith("MINED")])
        rng = random.Random(f"{self.seed}:{len(self.lib['cycles'])}:{task.name}")
        return {"cycle": len(self.lib["cycles"]) + 1, "task": task.name, "objective": obj, "phase": "r0",
                "paradigm": paradigm, "selection_override": selection,
                "lexicon": lex.groups, "mined_terms": {}, "ev": {"used": 0, "best": None, "best_prog": None,
                "best_rep": None, "trace": [], "proposals": 0, "archive": []},
                "r0": {"cur": dsl.r0_incumbent(task), "cur_fit": None, "nbrs": [], "rng": S.rng_state(rng)},
                "cegis": None, "switch": None, "findings": [], "cpu_s": 0.0, "started": time.time()}

    # live objects: rebuilt from state.json on resume, serialised only at checkpoints ---------------------
    def _ensure_live(self) -> dict:
        st = self.state
        if self._live is not None and self._live["cycle"] == st["cycle"]:
            return self._live
        task = TASKS[st["task"]]
        lex = dsl.Lexicon(st["lexicon"])
        lex.mined_terms = dict(st["mined_terms"])
        train, _ = self.cases(st["paradigm"])
        key = json.dumps([task.name, st["paradigm"], lex.groups], sort_keys=True)
        if self._feat_cache[0] == key:
            feats = self._feat_cache[1]
        else:
            feats = [dsl.featurize(c, task, lex) for c in train]
        e = st["ev"]
        ev = S.Evaluator(feats, task, self.budget_evals * len(feats))
        ev.used, ev.trace, ev.proposals = e["used"], [tuple(x) for x in e["trace"]], e["proposals"]
        ev.best = tuple(e["best"]) if e["best"] else None
        ev.best_prog, ev.best_rep = e["best_prog"], e["best_rep"]
        ev.archive = [(tuple(a[0]), a[1], a[2]) for a in e["archive"]]
        ev._lex = lex  # type: ignore[attr-defined]
        cs = S.CegisState.from_json(st["cegis"]) if st["cegis"] else None
        self._live = {"cycle": st["cycle"], "task": task, "lex": lex, "feats": feats, "ev": ev, "cs": cs,
                      "diag": self._diagnostic()}
        return self._live

    def _sync(self) -> None:
        if self._live is None or self.state is None or self._live["cycle"] != self.state["cycle"]:
            return
        lv, st = self._live, self.state
        ev = lv["ev"]
        st["lexicon"], st["mined_terms"] = dict(lv["lex"].groups), dict(lv["lex"].mined_terms)
        st["ev"] = {"used": ev.used, "best": list(ev.best) if ev.best else None, "best_prog": ev.best_prog,
                    "best_rep": ev.best_rep, "trace": [list(x) for x in ev.trace], "proposals": ev.proposals,
                    "archive": [[list(a[0]), a[1], a[2]] for a in ev.archive]}
        st["cegis"] = lv["cs"].to_json() if lv["cs"] is not None else None

    def _step(self) -> None:
        st = self.state
        lv = self._ensure_live()
        task, lex, feats, ev = lv["task"], lv["lex"], lv["feats"], lv["ev"]
        _, dev = self.cases(st["paradigm"])
        t0 = time.process_time()
        try:
            if st["phase"] == "r0":
                self._r0_step(st, ev, task)
            elif st["phase"] == "r1":
                self._r1_step(st, ev, task, lex)
            elif st["phase"] == "select":
                self._select(st, ev, task, lex, dev)
            elif st["phase"] == "gate":
                self._gate(st, task, lex, feats, dev)
        except S.BudgetExhausted:
            st["phase"] = "select"
        # the selection pool: the top ARCHIVE_SIZE programs, re-sorted after every step (stable sort: ties keep
        # discovery order). Selection among equally fit programs depends on this order; see AUTOLAB_REPORT.md.
        ev.archive = sorted(ev.archive, key=lambda a: a[0], reverse=True)[:ARCHIVE_SIZE]
        st["cpu_s"] += time.process_time() - t0

    def _r0_step(self, st, ev, task) -> None:
        r0 = st["r0"]
        rng = S.rng_from(r0["rng"])
        if self.lib["policy"]["ceiling_first"] and st["switch"] is None and not r0.get("ceiling_checked"):
            self._ceiling_check(st, ev, task, trigger="policy:ceiling_first")
            r0["ceiling_checked"] = True
            r0["rng"] = S.rng_state(rng)
            return
        if r0["cur_fit"] is None:
            r0["cur_fit"] = list(ev.fitness(r0["cur"], "R0"))
            nb = S.r0_neighbours(r0["cur"], task)
            rng.shuffle(nb)
            r0["nbrs"] = nb
        elif not r0["nbrs"]:
            r0["cur"] = S.r0_random_point(task, rng)
            r0["cur_fit"] = list(ev.fitness(r0["cur"], "R0"))
            nb = S.r0_neighbours(r0["cur"], task)
            rng.shuffle(nb)
            r0["nbrs"] = nb
        else:
            cand = r0["nbrs"].pop(0)
            fit = ev.fitness(cand, "R0")
            if fit > tuple(r0["cur_fit"]):
                r0["cur"], r0["cur_fit"] = cand, list(fit)
                nb = S.r0_neighbours(cand, task)
                rng.shuffle(nb)
                r0["nbrs"] = nb
        r0["rng"] = S.rng_state(rng)
        pl = limits.plateau(ev.trace, ev.used, len(ev.feats), PLATEAU_WINDOW)
        if pl.detected and not r0.get("ceiling_checked"):
            r0["ceiling_checked"] = True
            st["findings"].append(pl.to_json())
            self._ceiling_check(st, ev, task, trigger="plateau")

    def _ceiling_check(self, st, ev, task, trigger: str) -> None:
        used_before = ev.used
        ceil_all, prog = S.r0_ceiling_charged(ev)
        multi = [f for f in ev.feats if len(f.cands) >= 2]
        ceil_multi, prog_multi = S.r0_ceiling_charged(ev, multi)      # aggregate accuracy can hide this subgroup
        ceil = min(ceil_all, ceil_multi)
        groups = self._live["lex"].groups
        mined = [n for n in groups if n.startswith("MINED_POS")]
        mined_ceiling = None
        if mined:
            import dataclasses
            t2 = dataclasses.replace(task, r0_atoms=task.r0_atoms + tuple(groups[n] for n in mined[:1]))
            mined_ceiling, _, _ = dsl.r0_ceiling([dsl.featurize(c, t2, dsl.Lexicon(groups))
                                                  for c in self.cases(st["paradigm"])[0]], t2)
        f = limits.representational_ceiling(ceil, prog, sum(1 for _ in dsl.r0_configs(task)) * (1 << len(task.r0_atoms)),
                                             mined_ceiling)
        f.evidence.update({"r0_ceiling_all_cases": round(ceil_all, 4), "r0_ceiling_multi_candidate": round(ceil_multi, 4),
                           "multi_candidate_cases": len(multi)})
        f.extra = {"trigger": trigger, "evals_before_switch": round(used_before / len(ev.feats), 1),
                   "ceiling_cost_evals": round((ev.used - used_before) / len(ev.feats), 2)}
        st["findings"].append(f.to_json())
        if f.detected:
            st["switch"] = {"at_evals": round(ev.used / len(ev.feats), 1), "trigger": trigger,
                            "r0_best_train_acc": ev.acc(ev.best) if ev.best else None}
            st["phase"] = "r1"
        else:
            # the parametric family CAN reach the target: keep optimising it (no paradigm switch)
            st["r0"]["ceiling_target_reachable"] = prog
            st["r0"]["cur"], st["r0"]["cur_fit"], st["r0"]["nbrs"] = prog, None, []

    def _seeds(self, task) -> list[dict]:
        """VERIFIED programs of OTHER tasks, as role-abstracted starting points ($TARGET/$VETO re-bind to this task);
        only evaluated on this task's training cases. Seeding with every R1 program was tried and measured slower
        on training data (E3: warm 141 vs cold 46 evaluations on decision), so unverified programs are not seeds."""
        return [copy.deepcopy(p["program"]) for p in self.lib["programs"]
                if p["rep"] == "R1" and p["task"] != task.name and p["status"] == "VERIFIED_CANDIDATE"]

    def _diagnostic(self):
        name = self.lib["policy"]["diagnostic"]
        prior = D.prior_from_logs([tuple(x) for x in self.lib["edit_log"]])
        if name == "D3_learned" and not prior:
            name = "D2_confusion"
        return D.DIAGNOSTICS[name](prior)

    def _r1_step(self, st, ev, task, lex) -> None:
        lv = self._live
        if lv["cs"] is None:
            rng = S.rng_from(st["r0"]["rng"])
            lv["cs"] = S.cegis_init(ev, rng, self._seeds(task))
            return
        cs = lv["cs"]
        if cs.done:
            r = S.rng_from(cs.rng)
            start = copy.deepcopy(ev.best_prog if ev.best_rep == "R1" else cs.cur)
            for _ in range(2):
                start = r.choice(S.r1_edits(start, task, lex))[1]
            fit = ev.fitness(start, "R1")
            cs = S.CegisState(cur=start, cur_fit=list(fit), rng=S.rng_state(r), edit_log=cs.edit_log,
                              mined_rounds=cs.mined_rounds)
        else:
            cs = S.cegis_step(cs, ev, lex, lv["diag"], D.mine_groups)
        lv["cs"] = cs

    def _select(self, st, ev, task, lex, dev) -> None:
        dev_feats = [dsl.featurize(c, task, lex) for c in dev]
        policy = st.get("selection_override") or (self.lib["policy"]["selection"] if st["paradigm"] == "structural"
                                                  else "occam")
        prog, rep = select_program(ev, dev_feats, task, policy)
        st["selected"] = {"program": prog, "rep": rep, "policy": policy, "paradigm": st["paradigm"],
                          "train": S.acc_on(prog, rep, ev.feats, task), "dev": S.acc_on(prog, rep, dev_feats, task)}
        st["findings"].append(limits.conflicting_decisions(ev.archive, dev_feats, task, len(ev.feats)).to_json())
        if st["paradigm"] == "structural":
            st["findings"].append(limits.unfamiliar_families(prog, rep, ev.feats, list(zip(dev_feats, dev)), task).to_json())
        orig, cf = self.shortcut_probe()
        st["findings"].append(limits.shortcut_reliance(prog, rep, [dsl.featurize(c, task, lex) for c in orig],
                                                       [dsl.featurize(c, task, lex) for c in cf], task).to_json())
        st["findings"].append(limits.diminishing_returns(ev.trace, ev.used).to_json())
        if self._live["cs"] is not None:
            st["findings"].append(limits.repeated_failure(self._live["cs"].edit_log).to_json())
        st["phase"] = "gate"

    def _gate(self, st, task, lex, feats, dev) -> None:
        sel = st["selected"]
        used = {g: lex.groups[g] for g in lex.groups}
        verdict = gate.evaluate(task, sel["program"], sel["rep"], used)
        pid = hashlib.sha256(json.dumps([task.name, sel], sort_keys=True, default=list).encode()).hexdigest()[:12]
        self.lib["programs"].append({"id": f"P-{pid}", "task": task.name, "rep": sel["rep"], "program": sel["program"],
                                     "train": sel["train"], "dev": sel["dev"], "gate": verdict,
                                     "status": verdict["verdict"], "cycle": st["cycle"]})
        for name in lex.groups:
            if name.startswith("MINED") and name not in self.lib["groups"]:
                self.lib["groups"][name] = {"pattern": lex.groups[name], "terms": lex.mined_terms.get(name, []),
                                            "task": task.name, "cycle": st["cycle"]}
        if self._live["cs"] is not None:
            self.lib["edit_log"] = (self.lib["edit_log"] + [list(x) for x in self._live["cs"].edit_log])[-20000:]
        ceil_findings = [f for f in st["findings"] if f["kind"] == "representational_bottleneck"]
        for f in ceil_findings:
            self.lib["detector_stats"].append({"task": task.name, "cycle": st["cycle"], "trigger": f["extra"]["trigger"],
                                               "decisive": f["detected"], **f["extra"]})
        # policy learning from this cycle's own measurements (never from protected cases):
        if any(f["detected"] and f["extra"]["trigger"] == "plateau" for f in ceil_findings):
            self.lib["policy"]["ceiling_first"] = True      # the exact check is cheap and was decisive
        if self.lib["edit_log"]:
            self.lib["policy"]["diagnostic"] = "D3_learned"
        self.lib["cycles"].append({"cycle": st["cycle"], "task": task.name, "objective": st["objective"],
                                   "paradigm": st["paradigm"], "gate_checks": verdict["checks"],
                                   "switch": st["switch"], "selected": sel, "verdict": verdict["verdict"],
                                   "findings": st["findings"], "budget_used_evals": round(self._live["ev"].used / len(feats), 1),
                                   "cpu_s": round(st["cpu_s"], 3), "llm_calls": 0, "network_calls": 0})
        st["phase"] = "done"


def select_program(ev: S.Evaluator, dev_feats, task, policy: str) -> tuple[dict, str]:
    """train: the search's best; occam: smallest program within 1 point of the best on train;
    validation: among programs within 2 points of the best on train, the best on the visible probe split;
    conservative: among those, the one that answers least often when the target cue is absent."""
    if policy == "train" or not ev.archive:
        return ev.best_prog, ev.best_rep
    n = len(ev.feats)
    best = max(a[0][0] for a in ev.archive)
    tol = 0.01 if policy == "occam" else 0.02
    pool, seen = [], set()
    for fit, rep, p in ev.archive:
        key = (rep, json.dumps(p, sort_keys=True))
        if fit[0] >= best - tol * n and key not in seen:
            seen.add(key)
            pool.append((fit, rep, p))
    if policy == "occam":
        fit, rep, p = min(pool, key=lambda a: (-a[0][1], (dsl.program_size(a[2]) if a[1] == "R1" else 99), -a[0][0]))
        return p, rep
    if policy == "conservative":
        # answering when the sentence has no target cue is the risky behaviour: minimise it on the probe,
        # then maximise probe accuracy
        def cons(a):
            r = S.acc_on(a[2], a[1], dev_feats, task)
            no_cue = [f for f in dev_feats if task.target not in f.present]
            answered = sum(1 for f in no_cue if (dsl.run_r0(a[2], f) if a[1] == "R0" else dsl.run_r1(a[2], f, task))
                           is not None) / max(len(no_cue), 1)
            return (-answered, r["acc"], -r["wrong_rate"], a[0])
        fit, rep, p = max(pool, key=cons)
        return p, rep
    def score(a):
        r = S.acc_on(a[2], a[1], dev_feats, task)
        return (r["acc"], -r["wrong_rate"], a[0])
    fit, rep, p = max(pool, key=score)
    return p, rep
