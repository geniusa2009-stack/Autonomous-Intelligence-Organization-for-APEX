"""Design memory: what this machine has measured about APEX documents, and the small models learned from it.

Local SQLite, no network, no language model. Five kinds of knowledge are kept apart and never mixed: `approved` (references),
`observed` (composed documents that passed every check), `rejected`, `experimental` (synthetic fixtures) and human feedback,
which is only ever written by an explicit command. Learned output is limited to three things, each interpretable:

- *component success*: per item type and variant, how often a use with similar features needed no repair and had no
  defect. A kernel-weighted success rate, shrunk towards the overall rate, turned into a score change of at most ±0.25;
- *height*: ridge regression per variant. A forecast used for explanations and page estimates; a real layout decides;
- *repair*: how often an action helped a kind of finding; it orders the attempts, the limit of three stays.

A trained state is `shadow` until `promote` has compared it with the rules on documents it was not trained on. It
becomes `active` only if it is better on at least one measure and worse on none, and `rollback` returns to the state before."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

from apex_one.document.composition.planner import MAX_LEARNED, VARIANTS

FEATURES = ("n", "chars", "main_max", "main_mean", "side_max", "word_max", "columns")
KINDS = ("approved", "observed", "rejected", "experimental")
MIN_DOCUMENTS = 3            # different documents that must support an adjustment
MIN_WEIGHT = 2.0             # effective number of similar uses
PRIOR = 4.0                  # strength of the pull towards the overall success rate
BANDWIDTH = 0.6
SCHEMA = """
create table if not exists documents (fingerprint text primary key, name text, family text, kind text, split text, profile text,
  source text, sha256 text, engine text, status text, pages integer, lost integer, defects integer, penalty real, repairs integer,
  seconds real, created text);
create table if not exists uses (id integer primary key, fingerprint text, item text, type text, variant text, features text,
  height real, outcome real, reason text, override text, created text, unique(fingerprint, item, variant));
create table if not exists findings (id integer primary key, fingerprint text, kind text, page integer, block text, detail text);
create table if not exists repairs (id integer primary key, fingerprint text, finding text, action text, accepted integer,
  before text, after text);
create table if not exists feedback (id integer primary key, reviewer text, subject text, verdict text, note text, created text);
create table if not exists states (version text primary key, status text, parent text, model text, evidence text, gates text, created text);
create table if not exists events (id integer primary key, event text, detail text, created text);
"""


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def vector(f: dict[str, float]) -> list[float]:
    return [math.log1p(max(f.get(k, 0.0), 0.0)) for k in FEATURES]


class Model:
    """A trained state, ready to answer. `adjustment` is the only thing the planner asks."""

    def __init__(self, version: str, data: dict[str, Any]):
        self.version, self.data = version, data

    def adjustment(self, type_: str, name: str, f: dict[str, float]) -> tuple[float, list[str]]:
        t = self.data["success"].get(type_, {}).get(name)
        if not t:
            return 0.0, []
        x, scale = vector(f), self.data["scale"]
        w_ok = w = 0.0
        docs: dict[str, float] = defaultdict(float)
        for v, outcome, doc in t["uses"]:
            d2 = sum(((a - b) / s) ** 2 for a, b, s in zip(x, v, scale)) / len(scale)
            k = math.exp(-d2 / (2 * BANDWIDTH ** 2))
            if k < 0.05:
                continue
            w += k
            w_ok += k * outcome
            docs[doc] += k
        if w < MIN_WEIGHT or len(docs) < MIN_DOCUMENTS:
            return 0.0, []
        prior = self.data["prior"]
        rate = (w_ok + PRIOR * prior) / (w + PRIOR)
        delta = max(-MAX_LEARNED, min(MAX_LEARNED, rate - prior))
        near = sorted(docs, key=lambda d: -docs[d])[:3]
        return round(delta, 4), [f"{w:.1f} similar uses in {len(docs)} documents, {100 * w_ok / w:.0f}% without a defect "
                                 f"(all components: {100 * prior:.0f}%); nearest: {', '.join(near)}"]

    def height(self, name: str, f: dict[str, float]) -> tuple[float, float] | None:
        """(expected height, typical error) in px, or None without enough evidence."""
        m = self.data["height"].get(name)
        if not m:
            return None
        x = [1.0, *(f.get(k, 0.0) for k in FEATURES)]
        return max(0.0, sum(a * b for a, b in zip(m["w"], x))), m["mae"]

    def repair_rate(self, finding: str, action: str) -> float | None:
        r = self.data["repair"].get(f"{finding}|{action}")
        return (r["ok"] + 1) / (r["n"] + 2) if r and r["n"] >= 3 else None

    @property
    def parameters(self) -> int:
        return (sum(len(v["uses"]) for t in self.data["success"].values() for v in t.values()) +
                sum(len(m["w"]) for m in self.data["height"].values()) + 2 * len(self.data["repair"]) + len(self.data["scale"]) + 1)


class DesignMemory:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(str(path), timeout=30)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.commit()
        self.db.close()

    def __enter__(self) -> DesignMemory:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def _event(self, event: str, detail: Any) -> None:
        self.db.execute("insert into events (event, detail, created) values (?,?,?)", (event, json.dumps(detail, ensure_ascii=False), _now()))

    # ---------------------------------------------------------------- observations
    def observe(self, c: Any, *, kind: str = "observed", split: str = "train", family: str = "composition",
                source: str = "", status: str | None = None) -> str:
        """Store one composition. The first pass is what is scored, so that a repair does not hide a poor choice;
        a component that a kept repair replaced is stored as a failure, its replacement as a success."""
        from apex_one.document.composition.engine import ENGINE_VERSION, action_kind, finding_kind

        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        fp = hashlib.sha256(f"{c.source.sha256}|{c.profile.id}|{ENGINE_VERSION}".encode()).hexdigest()[:20]
        for t in ("uses", "findings", "repairs"):
            self.db.execute(f"delete from {t} where fingerprint=?", (fp,))
        self.db.execute("insert or replace into documents values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            fp, c.source.id, family, kind, split, c.profile.id, source, c.source.sha256, ENGINE_VERSION, status or c.status,
            len(c.final.layout.pages), c.final.lost, len(c.final.integrity["findings"]), c.final.balance["penalty"],
            len(c.repairs), c.timing["total_s"], _now()))
        for trial in {id(c.first): c.first, id(c.final): c.final}.values():
            bad = {f["block"]: f["kind"] for f in trial.integrity["findings"] if f["block"]}
            bad.update({o["block"]: "does_not_fit" for o in trial.layout.oversize})
            weak = {f["block"]: f["kind"] for f in trial.balance["findings"] if f["block"] and f["kind"] in ("uneven_columns", "monotony")}
            heights = {f.id: f.height for f in trial.flow}
            for item, d in trial.decisions.items():
                if len(VARIANTS[d.type]) < 2:
                    continue
                replaced = trial is c.first and c.final.decisions[item].variant != d.variant
                why = bad.get(item) or ("replaced by a repair" if replaced else weak.get(item))
                outcome = 0.0 if item in bad or replaced else 0.5 if item in weak else 1.0
                self.db.execute("insert or replace into uses (fingerprint, item, type, variant, features, height, outcome, reason, override, "
                                "created) values (?,?,?,?,?,?,?,?,?,?)", (fp, item, d.type, d.variant, json.dumps(d.features),
                                                                         heights.get(item), outcome, why, d.override, _now()))
        for f in c.first.integrity["findings"] + c.first.balance["findings"]:
            self.db.execute("insert into findings (fingerprint, kind, page, block, detail) values (?,?,?,?,?)",
                            (fp, f["kind"], f["page"], f["block"], f["detail"]))
        for r in c.repairs:
            self.db.execute("insert into repairs (fingerprint, finding, action, accepted, before, after) values (?,?,?,?,?,?)",
                            (fp, finding_kind(r["finding"]), action_kind(r["action"]), int(r["accepted"]),
                             json.dumps(r["before"]), json.dumps(r["after"])))
        self._event("observe", {"document": c.source.id, "kind": kind, "split": split})
        self.db.commit()
        return fp

    def feedback(self, reviewer: str, subject: str, verdict: str, note: str = "") -> None:
        """An explicit human judgement of a document or of `type:variant`. Nothing else in the system writes here."""
        if verdict not in ("approve", "reject"):
            raise ValueError("verdict must be approve or reject")
        if not reviewer.strip():
            raise ValueError("feedback needs a named reviewer")
        self.db.execute("insert into feedback (reviewer, subject, verdict, note, created) values (?,?,?,?,?)",
                        (reviewer.strip(), subject, verdict, note, _now()))
        self._event("feedback", {"subject": subject, "verdict": verdict})
        self.db.commit()

    # ---------------------------------------------------------------- learning
    def train(self) -> Model:
        """A new shadow state from every `train` document. The holdout split is never read here."""
        import numpy as np

        rejected = {s for (s,) in self.db.execute("select subject from feedback where verdict='reject'")}
        rows = self.db.execute("select u.type, u.variant, u.features, u.height, u.outcome, d.name, u.override from uses u join documents d using "
                               "(fingerprint) where d.split='train' and d.kind != 'rejected' order by d.name, u.item, u.variant").fetchall()
        rows = [r for r in rows if r[5] not in rejected]
        if not rows:
            raise ValueError("no training observations")
        x = np.array([vector(json.loads(r[2])) for r in rows])
        scale = [round(float(max(s, 0.25)), 4) for s in x.std(axis=0)]
        success: dict[str, dict[str, Any]] = {}
        for r, v in zip(rows, x.tolist()):
            if r[6] == "author":
                continue                                        # an author's choice says nothing about the rules
            success.setdefault(r[0], {}).setdefault(r[1], {"uses": []})["uses"].append([[round(a, 3) for a in v], r[4], r[5]])
        for subject, verdict in self.db.execute("select subject, verdict from feedback where subject like '%:%'"):
            t, name = subject.split(":", 1)
            for i in range(MIN_DOCUMENTS):                      # a named person's judgement counts as several uses
                for v in [u[0] for u in success.get(t, {}).get(name, {"uses": []})["uses"]][:10]:
                    success[t][name]["uses"].append([v, 1.0 if verdict == "approve" else 0.0, f"feedback-{i}"])
        prior = round(float(np.mean([r[4] for r in rows])), 4)
        height = {}
        for name in sorted({r[1] for r in rows}):
            sel = [r for r in rows if r[1] == name and r[3]]
            if len(sel) < 6:
                continue
            a = np.array([[1.0, *(json.loads(r[2]).get(k, 0.0) for k in FEATURES)] for r in sel])
            y = np.array([r[3] for r in sel])
            s = np.maximum(np.abs(a).max(axis=0), 1e-9)

            def fit(aa: Any, yy: Any) -> Any:
                return np.linalg.solve((aa / s).T @ (aa / s) + 0.05 * np.eye(aa.shape[1]), (aa / s).T @ yy) / s

            loo = [abs(float(a[i] @ fit(np.delete(a, i, 0), np.delete(y, i))) - y[i]) for i in range(len(y))]
            height[name] = {"w": [round(float(w), 5) for w in fit(a, y)], "mae": round(float(np.mean(loo)), 1), "n": len(sel)}
        repair: dict[str, dict[str, int]] = {}
        for finding, action, ok in self.db.execute("select r.finding, r.action, r.accepted from repairs r join documents d using (fingerprint) "
                                                   "where d.split='train'"):
            e = repair.setdefault(f"{finding}|{action}", {"n": 0, "ok": 0})
            e["n"] += 1
            e["ok"] += ok
        data = {"success": success, "scale": scale, "prior": prior, "height": height, "repair": repair}
        version = "dm-" + hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        docs = sorted({r[5] for r in rows})
        parent = self.active_version()
        self.db.execute("insert or ignore into states values (?,?,?,?,?,?,?)", (version, "shadow", parent, json.dumps(data, ensure_ascii=False),
                                                                             json.dumps({"documents": docs, "uses": len(rows)}), None, _now()))
        self._event("train", {"version": version, "documents": len(docs), "uses": len(rows)})
        self.db.commit()
        return Model(version, data)

    def load(self, version: str) -> Model:
        row = self.db.execute("select model from states where version=?", (version,)).fetchone()
        if not row:
            raise KeyError(f"unknown design-memory state {version}")
        return Model(version, json.loads(row[0]))

    def active_version(self) -> str | None:
        row = self.db.execute("select version from states where status='active'").fetchone()
        return row[0] if row else None

    def active(self) -> Model | None:
        """The state the planner may use. A shadow state is never returned."""
        v = self.active_version()
        return self.load(v) if v else None

    def promote(self, version: str, rules: list[dict[str, float]], learned: list[dict[str, float]]) -> dict[str, Any]:
        """Gate: the same held-out documents composed with the rules and with the shadow state. `lost`, `defects`,
        `repairs`, `penalty` and `pages` per document, lower is better. Any total worse, or none better: rejected."""
        if len(rules) < MIN_DOCUMENTS or len(rules) != len(learned):
            raise ValueError(f"promotion needs the same {MIN_DOCUMENTS} or more held-out documents on both sides")
        keys = ("lost", "defects", "repairs", "penalty", "pages")
        a, b = ({k: round(sum(r[k] for r in side), 3) for k in keys} for side in (rules, learned))
        worse, better = [k for k in keys if b[k] > a[k] + 1e-9], [k for k in keys if b[k] < a[k] - 1e-9]
        ok = bool(better) and not worse
        gates = {"documents": len(rules), "rules": a, "learned": b, "better": better, "worse": worse, "promoted": ok}
        if ok:
            self.db.execute("update states set status='retired' where status='active'")
        self.db.execute("update states set status=?, gates=? where version=?", ("active" if ok else "rejected", json.dumps(gates), version))
        self._event("promote", {"version": version, **gates})
        self.db.commit()
        return gates

    def rollback(self) -> str | None:
        """Retire the active state and return to its parent (or to the plain rules)."""
        row = self.db.execute("select version, parent from states where status='active'").fetchone()
        if not row:
            return None
        self.db.execute("update states set status='rolled_back' where version=?", (row[0],))
        if row[1]:
            self.db.execute("update states set status='active' where version=? and status='retired'", (row[1],))
        self._event("rollback", {"from": row[0], "to": row[1]})
        self.db.commit()
        return self.active_version()

    def status(self) -> dict[str, Any]:
        def count(q: str) -> Any:
            return self.db.execute(q).fetchone()[0]

        states = [{"version": v, "status": s, "created": c, "gates": json.loads(g) if g else None}
                  for v, s, c, g in self.db.execute("select version, status, created, gates from states order by created")]
        act = self.active()
        return {"documents": count("select count(*) from documents"),
                "by_kind": dict(self.db.execute("select kind, count(*) from documents group by kind")),
                "by_split": dict(self.db.execute("select split, count(*) from documents group by split")),
                "component_uses": count("select count(*) from uses"),
                "patterns": count("select count(*) from (select distinct type, variant from uses)"),
                "failures": count("select count(*) from uses where outcome < 1"), "findings": count("select count(*) from findings"),
                "repairs": count("select count(*) from repairs"), "repairs_kept": count("select count(*) from repairs where accepted=1"),
                "human_feedback": count("select count(*) from feedback"), "active": act.version if act else None,
                "active_parameters": act.parameters if act else 0, "states": states}
