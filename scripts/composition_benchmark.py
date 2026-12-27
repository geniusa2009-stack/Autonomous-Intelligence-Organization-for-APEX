"""A/B/C benchmark of the composition engine, and the only place where a learned state can be promoted.

    python scripts/composition_benchmark.py train      observe the training documents (rules, plus every other valid component)
    python scripts/composition_benchmark.py gate       train a shadow state; compare it with the rules on the validation documents
    python scripts/composition_benchmark.py holdout    A, B and C on the held-out families; report only, nothing is tuned here
    python scripts/composition_benchmark.py scaling    cost against length, cold and with the layout cache

A: one fixed component per content type, greedy pages, no repair: what the existing deterministic path gives when nobody
arranges the pages by hand. B: planner, optimal pagination, repair, no learning. C: B plus the learned state (even
if the gate rejected it: the report must show what it would have done). Each step resumes where it stopped."""

from __future__ import annotations

import json
import statistics
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apex_one.compute.local.host import Meter, host_state  # noqa: E402
from apex_one.document.composition import engine  # noqa: E402
from apex_one.document.composition.measure import Session  # noqa: E402
from apex_one.document.composition.memory import DesignMemory  # noqa: E402
from apex_one.document.composition.model import lift_guide, load_source  # noqa: E402
from apex_one.document.composition.paginate import paginate  # noqa: E402
from apex_one.document.composition.planner import plan  # noqa: E402
from tests import composition_corpus as corpus  # noqa: E402

OUT = Path("artifacts/composition/benchmark")
MEMORY = OUT / "design_memory.sqlite"
FIXED = {"events": "timeline", "tasks": "checklist", "steps": "numbered_steps", "contrast": "comparison", "facts": "facts_grid_3",
         "figures": "stat_tiles", "table": "table", "restriction": "important", "points": "cards"}
REAL = ("culver-batten-2027-2028", "afs-global-stem-2027", "phillips-exeter-2027-2028")


def greedy(flow: list[Any], capacity: float, first_capacity: float | None = None, **kw: Any) -> Any:
    """Every section on a new page, blocks placed whole until one does not fit: expressed as pages of whole blocks."""
    for f in flow:
        f.units = []
        f.break_before = f.break_before or f.starts_section
    return paginate(flow, capacity, first_capacity, cost={"slack": 0.0, "slack_section_end": 0.0, "inside_section": 0.0, "tiny_tail": 0.0,
                                                          "before_note": 0.0, "sparse": 0.0, "page": 1.0}, **kw)


@contextmanager
def fixed_mode():
    keep = engine.paginate, engine.air
    engine.paginate, engine.air = greedy, lambda *a: 0
    try:
        yield
    finally:
        engine.paginate, engine.air = keep


def row(c: Any) -> dict[str, Any]:
    f, z = c.first, c.final
    return {"document": c.source.id, "status": c.status, "first_pass": not (f.lost or f.layout.oversize or f.integrity["findings"]),
            "lost": z.lost, "defects": len(z.integrity["findings"]) + len(z.layout.oversize), "first_defects": len(f.integrity["findings"]) + len(f.layout.oversize),
            "penalty": z.balance["penalty"], "balance_score": z.balance["score"], "mean_fill": z.balance["mean_fill"], "repairs": len(c.repairs),
            "kept": sum(r["accepted"] for r in c.repairs), "passes": z.passes, "pages": len(z.layout.pages), "seconds": c.timing["total_s"],
            "learned_choices": sum(1 for d in z.decisions.values() if d.learned), "components": {i: d.variant for i, d in z.decisions.items()}}


def run(doc: dict[str, Any], s: Session, how: str, model: Any = None) -> dict[str, Any]:
    if how == "A":
        ids = {i.id: FIXED[i.type] for i in load_source(doc).items if i.type in FIXED}
        keep = engine.State
        with fixed_mode():
            engine.State = lambda **kw: keep(**{"forced": ids, **kw})
            try:
                return row(engine.compose(doc, session=s, max_repairs=0))
            finally:
                engine.State = keep
    if how == "B" and model is not None:
        model = None                                                     # B never sees the learned state
    r = row(engine.compose(doc, session=s, memory=model))
    assert how == "C" or not r["learned_choices"], "a learned state reached a run that must not have one"
    return r


def total(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    return {"documents": n, "first_pass_rate": round(sum(r["first_pass"] for r in rows) / n, 3),
            "complete_rate": round(sum(not r["lost"] for r in rows) / n, 3), **{k: round(sum(r[k] for r in rows), 2) for k in
                                                                              ("lost", "defects", "first_defects", "penalty", "repairs", "kept", "pages", "learned_choices")},
            "mean_balance": round(statistics.fmean(r["balance_score"] for r in rows), 1), "mean_fill": round(statistics.fmean(r["mean_fill"] for r in rows if r["mean_fill"]), 3),
            "median_s": round(statistics.median(r["seconds"] for r in rows), 2), "worst_s": max(r["seconds"] for r in rows)}


def save(name: str, obj: Any) -> None:
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1))


def main(step: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with Session(OUT / "work", OUT / "cache.sqlite") as s, DesignMemory(MEMORY) as m, Meter() as meter:
        if step == "train":
            docs = corpus.documents(corpus.TRAIN)
            docs += [lift_guide(yaml.safe_load(Path(f"artifacts/candidates/{n}.yaml").read_text(encoding="utf-8"))) for n in REAL]
            seen = {n for (n,) in m.db.execute("select distinct source from documents")}
            for d in docs:
                kind = "observed" if d["id"].endswith("-composed") else "experimental"
                base = plan(load_source(d))
                for k in range(3):                                   # 0: what the rules choose; 1, 2: the next valid components
                    tag = f"{d['id']}#{k}"
                    if tag in seen:
                        continue
                    e = json.loads(json.dumps(d))
                    if k:
                        swap = {i: [a["variant"] for a in x.alternatives if not a["blocked"]] for i, x in base.items()}
                        forced = {i: v[k - 1] for i, v in swap.items() if len(v) >= k}
                        if not forced:
                            continue
                        keep = engine.State
                        engine.State = lambda forced=forced, keep=keep, **kw: keep(**{"forced": forced, **kw})
                        e["document"]["title"] += f" {k}"            # another observation of the same document
                        try:
                            c = engine.compose(e, session=s, max_repairs=0)
                        finally:
                            engine.State = keep
                    else:
                        c = engine.compose(e, session=s)
                    m.observe(c, kind=kind, split="train", source=tag)
                    print(tag, c.status, c.first.score, c.final.score, c.timing["total_s"], flush=True)
            print(json.dumps(m.status(), indent=1))
        elif step == "gate":
            model = m.train()
            docs = corpus.documents(corpus.VALIDATION)
            rules, learned = [run(d, s, "B") for d in docs], [run(d, s, "C", model) for d in docs]
            gates = m.promote(model.version, rules, learned)
            save("gate.json", {"version": model.version, "parameters": model.parameters, "gates": gates, "rules": rules, "learned": learned,
                               "heights": {k: {"mae_px": v["mae"], "n": v["n"]} for k, v in model.data["height"].items()}})
            print(json.dumps({"version": model.version, "parameters": model.parameters, **gates}, indent=1))
        elif step == "holdout":
            version = m.db.execute("select version from states order by rowid desc limit 1").fetchone()[0]
            model = m.load(version)
            res: dict[str, list[dict[str, Any]]] = {"A": [], "B": [], "C": []}
            err = []
            for d in corpus.documents(corpus.HOLDOUT):
                for how in res:
                    res[how].append(run(d, s, how, model))
                    print(how, {k: v for k, v in res[how][-1].items() if k != "components"}, flush=True)
                c = engine.compose(d, session=s, max_repairs=0)
                for it, dec, h in engine.usage(c):
                    p = model.height(dec.variant, dec.features)
                    if p and h:
                        err.append((dec.variant, abs(p[0] - h) / h))
            same = sum(b["components"] == c["components"] for b, c in zip(res["B"], res["C"]))
            save("holdout.json", {"state": version, "totals": {k: total(v) for k, v in res.items()}, "identical_plans_b_c": same,
                                  "height_forecast": {"blocks": len(err), "median_error": round(statistics.median(e for _, e in err), 3) if err else None},
                                  "rows": res, "host": host_state().as_dict()})
            print(json.dumps({k: total(v) for k, v in res.items()}, indent=1), "same plans B/C:", same, "forecast", len(err))
        elif step == "scaling":
            rows = []
            for n in (1, 3, 8, 20):
                d = corpus.scaled(n)
                for cache in ("cold", "warm"):
                    if cache == "cold":
                        s.db.execute("delete from heights")
                    t = time.perf_counter()
                    before = dict(s.stats)
                    c = engine.compose(d, session=s)
                    rows.append({"sections": n, "items": len(c.source.items), "pages": len(c.final.layout.pages), "cache": cache,
                                 "seconds": round(time.perf_counter() - t, 2), "layouts": s.stats["layouts"] - before["layouts"],
                                 "status": c.status, "repairs": len(c.repairs), "timing": c.timing})
                    print(rows[-1], flush=True)
            save("scaling.json", {"rows": rows, "host": host_state().as_dict()})
    print("resources", meter.as_dict())
    save(f"resources-{step}.json", meter.as_dict())


if __name__ == "__main__":
    main(sys.argv[1])
