"""Versioned Capability Knowledge Graph.

A capability is a ROLE-ABSTRACT program: task-specific cue groups are replaced by $TARGET / $VETO, so the same
capability can be tried on any task that defines those roles. Nodes record where a capability came from
(task, mechanism), what it needs (primitives, non-role groups: a capability that needs a group mined for
one task does not transfer), what it was measured on (per task, visible and — when the experiment script adds
it — fresh scores), which weaknesses the Challenger found in it, and when it entered the graph.

Opportunities are derived automatically: (capability, task) pairs never measured, and compositions of two
capabilities (search._merge relative to the plain program) that are not yet nodes.
Every mutation bumps `version` and appends to `history`; the graph is plain JSON.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab.search import _merge

PLAIN = {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"], "abstain": ["never"]}


def abstract(program: dict, task_name: str) -> dict:
    t = SC.ALL_TASKS[task_name]
    sub = {t.target: "$TARGET", t.veto: "$VETO"}
    p = copy.deepcopy(program)
    p["filters"] = [[k, sub.get(g, g)] for k, g in p["filters"]]
    if p["select"][0] == "nearest":
        p["select"] = ["nearest", sub.get(p["select"][1], p["select"][1])]
    if p["abstain"][0] == "require":
        p["abstain"] = ["require", sub.get(p["abstain"][1], p["abstain"][1])]
    return p


def groups_of(p: dict) -> list[str]:
    gs = [g for _, g in p["filters"]]
    gs += [p["select"][1]] if p["select"][0] == "nearest" else []
    gs += [p["abstain"][1]] if p["abstain"][0] == "require" else []
    return sorted({g for g in gs if not g.startswith("$")})


def cap_id(p: dict) -> str:
    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:10]


class CapabilityGraph:
    def __init__(self, data: dict | None = None):
        self.data = data or {"schema": "autolab.capgraph.v1", "version": 0, "capabilities": {}, "history": []}

    def _bump(self, what: str):
        self.data["version"] += 1
        self.data["history"].append({"version": self.data["version"], "event": what})

    def add(self, program: dict, task: str, mechanism: dict, origin: str, groups: dict) -> str:
        p = abstract(program, task)
        cid = cap_id(p)
        caps = self.data["capabilities"]
        if cid not in caps:
            needs = groups_of(p)
            caps[cid] = {"program": p, "origin": {"task": task, "mechanism": mechanism, "how": origin},
                         "requires": {"primitives": [p["seg"], p["bind"], p["select"][0], p["abstain"][0]]
                                      + [k for k, _ in p["filters"]],
                                      "groups": {g: groups.get(g) for g in needs}},
                         "transferable": not any(g.startswith(("MINED_", "STEM_MINED_")) for g in needs),
                         "results": {}, "limitations": [], "added_in": self.data["version"] + 1,
                         "composed_from": None}
            self._bump(f"add {cid} from {task}/{origin}")
        return cid

    def record(self, cid: str, task: str, scores: dict, limitations: list[str] | None = None):
        c = self.data["capabilities"][cid]
        c["results"].setdefault(task, {}).update(scores)
        for k in limitations or []:
            if k not in c["limitations"]:
                c["limitations"].append(k)
        self._bump(f"measure {cid} on {task}")

    def compose(self, a: str, b: str) -> str | None:
        caps = self.data["capabilities"]
        m = _merge(caps[a]["program"], caps[b]["program"], PLAIN)
        if m is None:
            return None
        cid = cap_id(m)
        if cid not in caps:
            caps[cid] = {"program": m, "origin": {"task": None, "mechanism": None, "how": "composition"},
                         "requires": {"primitives": [], "groups": {}},
                         "transferable": caps[a]["transferable"] and caps[b]["transferable"],
                         "results": {}, "limitations": [], "added_in": self.data["version"] + 1,
                         "composed_from": [a, b]}
            caps[cid]["requires"]["groups"] = {**caps[a]["requires"]["groups"], **caps[b]["requires"]["groups"]}
            self._bump(f"compose {a}+{b} -> {cid}")
        return cid

    def opportunities(self, tasks: list[str]) -> list[dict]:
        caps = self.data["capabilities"]
        out = [{"kind": "untested_transfer", "capability": cid, "task": t}
               for cid, c in sorted(caps.items()) if c["transferable"] for t in tasks if t not in c["results"]]
        ids = sorted(cid for cid, c in caps.items() if c["transferable"] and c["composed_from"] is None)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                m = _merge(caps[a]["program"], caps[b]["program"], PLAIN)
                if m is not None and cap_id(m) not in caps:
                    out.append({"kind": "untested_composition", "capabilities": [a, b]})
        return out

    def save(self, path: Path):
        path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
