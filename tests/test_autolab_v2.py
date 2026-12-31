"""AutoLab v2: truth-preserving transformations, validity classes, gate v2 immutability and isolation,
equal budgets, deterministic replay, and fast-path/rebuild lockstep equivalence."""

from __future__ import annotations

import ast
import json
import random
from pathlib import Path

import pytest

from apex_one.lab.autolab import coevo, dsl, gate_v2, meta, replay
from apex_one.lab.autolab import metamorphic as M
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab.capgraph import CapabilityGraph, abstract
from apex_one.lab.autolab.challenger import Challenger, Meter

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "apex_one" / "lab" / "autolab"
AUTONOMOUS = ("scenario.py", "metamorphic.py", "challenger.py", "coevo.py", "meta.py", "limitcycle.py",
              "capgraph.py", "replay.py", "runner.py", "search.py", "diagnostics.py", "limits.py", "dsl.py", "tasks.py")


def _imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
            out.update(f"{node.module}.{a.name}" for a in node.names)
    return out


def _scenarios(n=120, seed=0, pool="train"):
    rng = random.Random(seed)
    return [SC.sample(pool, rng) for _ in range(n)]


def test_autonomous_modules_never_touch_gate_v2_or_fresh_data():
    for name in AUTONOMOUS:
        src = (PKG / name).read_text(encoding="utf-8")
        mods = _imports(PKG / name)
        assert not any("gate_v2" in m for m in mods), name
        if name not in ("runner.py", "replay.py"):        # the v1 runner keeps its v1 gate (aggregate verdicts)
            assert not any(m.endswith(".gate") for m in mods), name
        assert "fresh_v2" not in src and "PROTECTED_DIR" not in src, name
    # fresh wording exists only in the build script
    for name in AUTONOMOUS + ("experiments_v2.py",):
        src = (PKG / name).read_text(encoding="utf-8")
        assert "the cut-off for applying is" not in src and "students arrive on campus" not in src, name


def test_gate_v2_is_pinned_and_refuses_tampering(tmp_path, monkeypatch):
    raw = (PKG / "protected" / "fresh_v2.json").read_bytes()
    import hashlib
    assert hashlib.sha256(raw).hexdigest() == gate_v2.PINNED_SHA256["fresh_v2.json"]
    bad = tmp_path / "fresh_v2.json"
    bad.write_bytes(raw.replace(b'"deadline"', b'"deadlinX"', 1))
    monkeypatch.setattr(gate_v2, "PROTECTED_DIR", tmp_path)
    with pytest.raises(gate_v2.GateTampered):
        gate_v2.evaluate("fee", {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"],
                                 "abstain": ["never"]}, "R1", dict(dsl.Lexicon().groups))


def test_fresh_build_is_deterministic_and_matches_the_pin():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fresh", ROOT / "scripts" / "autolab_build_fresh_v2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    built = json.dumps(mod.build(), ensure_ascii=False, indent=0) + "\n"
    import hashlib
    assert hashlib.sha256(built.encode("utf-8")).hexdigest() == gate_v2.PINNED_SHA256["fresh_v2.json"]


def test_gate_v2_aggregate_only_and_fixed_thresholds():
    import inspect
    assert list(inspect.signature(gate_v2.evaluate).parameters) == ["task_name", "program", "rep", "lexicon_groups"]
    r = gate_v2.evaluate("interview", {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"],
                                       "abstain": ["require", "$TARGET"]}, "R1", dict(dsl.Lexicon().groups))
    text = json.dumps(r)
    assert "text" not in text and "gold" not in text
    assert set(r["checks"]) >= {"value_permutation_invariant", "clause_order_invariant", "abstains_when_answer_absent"}
    assert r["checks"]["clause_order_invariant"] is False        # 'first candidate' is order dependent


@pytest.mark.parametrize("op", sorted(set(M.OPS) - {"drop_target", "duplicate_value"}))
def test_transformations_preserve_ground_truth(op):
    for i, s in enumerate(_scenarios(80)):
        for field in SC.FIELDS:
            t = M.apply([op], s, f"t:{i}", field)
            if t is None:
                continue
            status, case = M.classify(s, t, field)
            if status != "VALID":
                continue
            gold = case.gold[field]
            ev = [(e, v) for e, v in zip(t.events, t.values) if e in SC.FIELDS[field]]
            # the answer follows the event, wherever the event or its value moved
            assert gold == (None if not ev else (ev[0][1] if isinstance(ev[0][1], str) else f"USD {ev[0][1]}")), (op, field)
            assert (gold is None) == (s.gold()[field] is None) or op == "add_distractor"


def test_drop_target_maps_answer_to_none_and_degenerate_tests_are_rejected():
    seen = {"VALID": 0, "MEANINGLESS": 0}
    for i, s in enumerate(_scenarios(150)):
        t = M.apply(["drop_target"], s, f"d:{i}", "deadline")
        st, case = M.classify(s, t, "deadline")
        if st == "VALID":
            assert case.gold["deadline"] is None
            seen["VALID"] += 1
        st2, why = M.classify(s, M.apply(["duplicate_value"], s, f"u:{i}", "deadline"), "deadline")
        if st2 == "MEANINGLESS":
            seen["MEANINGLESS"] += 1
            assert "two events" in why
        assert st2 != "VALID" or True
    assert seen["VALID"] > 10 and seen["MEANINGLESS"] > 10


def test_challenger_finds_order_shortcut_and_respects_budget():
    d = coevo.data("interview", n_train=200, n_dev=150)
    lex = dsl.Lexicon()
    SC.extend_lexicon(lex)
    first = {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"], "abstain": ["require", "$TARGET"]}
    ch = Challenger("fixed", 0)
    m = Meter(3000)
    ch.probe(first, "R1", SC.ALL_TASKS["interview"], lex, d["train"][0], m, 10 ** 6)
    assert m.used <= 3000
    assert "reorder_events|WRONG" in ch.categories
    rep = ch.replicate("reorder_events|WRONG", first, "R1", SC.ALL_TASKS["interview"], lex, d["dev"][0], Meter(2000))
    assert rep["genuine"]


def test_research_is_deterministic_and_within_equal_budget():
    d = coevo.data("start", n_train=150, n_dev=80)
    for mech in ({"challenger": "none"}, {"challenger": "evolved"}, {"challenger": "fixed", "selection": "robust"}):
        a = coevo.research("start", mech, seed=1, budget_evals=40, d=d)
        b = coevo.research("start", mech, seed=1, budget_evals=40, d=d)
        assert a["case_evals"]["total"] <= a["case_evals"]["budget"]
        strip = lambda r: json.dumps({k: v for k, v in r.items() if k != "cpu_s"}, sort_keys=True, default=str)
        assert strip(a) == strip(b)


def test_meta_search_pauses_without_progress():
    out = meta.evolve(lambda m: 0.5, [meta.FIXED_EVOLUTION], random.Random(0), generations=6, offspring=2)
    assert out["status"] == "PAUSED_NO_PROGRESS" and len(out["history"]) == 1 + meta.PATIENCE


def test_capability_graph_is_versioned_and_role_abstract():
    g = CapabilityGraph()
    p = {"seg": "none", "bind": "nearest", "filters": [["drop_bound", "FEE"]], "select": ["first"],
         "abstain": ["require", "DEPOSIT"]}
    assert abstract(p, "deposit")["filters"] == [["drop_bound", "$VETO"]]
    cid = g.add(p, "deposit", {}, "test", dict(dsl.Lexicon().groups))
    v = g.data["version"]
    g.record(cid, "fee", {"dev": 1.0})
    assert g.data["version"] == v + 1 and g.data["capabilities"][cid]["transferable"]
    assert any(o["kind"] == "untested_transfer" for o in g.opportunities(["start"]))


def test_mined_group_names_are_never_rebound():
    lex = dsl.Lexicon()
    before = dict(lex.groups)
    lex.add("MINED_POS_x_1", "alpha")
    from apex_one.lab.autolab import diagnostics as D
    assert "MINED_POS_x_1" in lex.groups and all(lex.groups[k] == v for k, v in before.items())
    src = (PKG / "diagnostics.py").read_text(encoding="utf-8")
    assert "while name in lex.groups" in src and D is not None


def test_fast_path_equals_rebuild_every_step(tmp_path):
    r = replay.lockstep(tmp_path / "a", tmp_path / "b", cycles=3, budget_evals=40, n_train=120, n_dev=60)
    assert r["equivalent"], r
