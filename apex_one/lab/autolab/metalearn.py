"""AutoLab v3: learning from failure that has to transfer.

v2's learned prior counted, per operator, how often it induced *any* failure on the meta-train tasks, pooled
over programs. On unseen tasks it hid reorder weaknesses (KNOWN_ISSUES #54). v3 tests a different hypothesis:
which transformation breaks a program depends on the program's *structure* (how it selects, whether it
abstains, whether it segments, whether it filters), not on the task, and only *replicated* (genuine)
weaknesses count as success.

`learn_prior` probes structurally different programs on meta-train tasks with an exploring (random)
challenger and records, per structure key and operator, [genuine categories containing the operator, times
the operator was tried]. `flat` pools the same evidence over structures: the v2-style control, with the
same data, so a comparison isolates the conditioning. Evaluation is on unseen tasks only
(experiments_v3.e16_transfer).
"""

from __future__ import annotations

import copy
import time

from apex_one.lab.autolab import coevo
from apex_one.lab.autolab.challenger import Challenger, Meter, program_key
from apex_one.lab.autolab.efficiency import HEURISTICS, Visible, base_lex
from apex_one.lab.autolab.memo import Memo

GATE_RELATION = {"shuffle_values": "shuffle_values", "reverse_values": "shuffle_values",
                 "reorder_events": "reorder_events", "restyle_dates": "restyle_dates",
                 "restyle_money": "restyle_money", "change_case": "change_case",
                 "change_connectors": "change_connectors", "add_distractor": "add_distractor",
                 "drop_target": "absent"}


def probe_genuine(policy: str, prog, rep, lex, vis: Visible, prior: dict | None, seed: int, units: int) -> dict:
    t0 = time.process_time()
    ch = Challenger(policy, seed, prior=copy.deepcopy(prior) if prior is not None else {}, memo=Memo())
    found = ch.probe(prog, rep, vis.task, lex, vis.d["train"][0], Meter(units), n_generators=10 ** 6)
    rep_meter = Meter(units // 2)
    genuine = []
    for key in sorted({x["category"] for x in found}):
        ch.replicate(key, prog, rep, vis.task, lex, vis.d["dev"][0], rep_meter)
        if ch.categories[key]["replication"]["genuine"]:
            genuine.append(key)
    return {"genuine": genuine, "categories": len(ch.categories), "tried": dict(ch.prior) if policy == "random" else None,
            "cpu_s": round(time.process_time() - t0, 3)}


def learn_prior(tasks: list[str], data: dict, seeds=(0, 1), units: int = 3000, cegis_budget: int = 40) -> dict:
    """Conditioned table {structure: {op: [s, t]}} and its pooled row '*', from meta-train tasks only."""
    table: dict = {}
    n_programs = 0
    for t in tasks:
        vis = Visible(t, data[t])
        progs = [(p, "R1", base_lex()) for p in HEURISTICS.values()]
        for sd in seeds:
            r = coevo.research(t, {"challenger": "none"}, seed=1000 + sd, budget_evals=cegis_budget, d=data[t],
                               efficiency={"memo": True, "reuse_pool_features": True})
            progs.append((r["program"], r["rep"], base_lex(r["lexicon"])))
        for i, (p, rep, lex) in enumerate(progs):
            for sd in seeds:
                res = probe_genuine("random", p, rep, lex, vis, {}, seed=7000 + 10 * i + sd, units=units)
                n_programs += 1
                for op, (_s, tries) in res["tried"].items():
                    succ = sum(1 for k in res["genuine"] if op in k.split("|")[0].split("+"))
                    for key in (program_key(p, rep), "*"):
                        cell = table.setdefault(key, {}).setdefault(op, [0, 0])
                        cell[0] += min(succ, tries)
                        cell[1] += tries
    return {"conditioned": table, "flat": dict(table.get("*", {})), "probes": n_programs}


def predicted_relations(genuine: list[str]) -> set[str]:
    out = set()
    for k in genuine:
        for op in k.split("|")[0].split("+"):
            if op in GATE_RELATION:
                out.add(GATE_RELATION[op])
    return out
