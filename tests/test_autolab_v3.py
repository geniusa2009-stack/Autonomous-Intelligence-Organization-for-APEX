"""AutoLab v3: efficiency switches change CPU only, staged stopping is a prefix, gate v3 is pinned and separate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from apex_one.lab.autolab import coevo, costmodel, gate_v3
from apex_one.lab.autolab import efficiency as E
from apex_one.lab.autolab.challenger import Challenger, Meter, program_key

ROOT = Path(__file__).resolve().parents[1]
AUTONOMOUS = ["efficiency.py", "metalearn.py", "costmodel.py", "memo.py", "coevo.py", "challenger.py",
              "metamorphic.py", "scenario.py"]


def _fp(r):
    return hashlib.sha256(json.dumps({k: v for k, v in r.items() if k != "cpu_s"}, sort_keys=True,
                                     default=str).encode()).hexdigest()


def test_autonomous_modules_never_touch_a_gate():
    for name in AUTONOMOUS:
        src = (ROOT / "apex_one/lab/autolab" / name).read_text()
        for g in ("gate_v3", "gate_v2", "import gate", "gate.evaluate", "protected/"):
            assert g not in src, f"{name} mentions {g}"


def test_gate_v3_pin_and_tamper_refusal(tmp_path, monkeypatch):
    raw = (gate_v3.PROTECTED_DIR / gate_v3.FRESH_FILE).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == gate_v3.PINNED_SHA256[gate_v3.FRESH_FILE]
    bad = tmp_path / gate_v3.FRESH_FILE
    bad.write_bytes(raw.replace(b'"version": 3', b'"version": 4', 1))
    monkeypatch.setattr(gate_v3, "PROTECTED_DIR", tmp_path)
    with pytest.raises(gate_v3.GateTampered):
        gate_v3.evaluate("fee", E.HEURISTICS["nearest_target"], "R1", dict(E.base_lex().groups))


def test_fresh_v3_build_reproduces_the_pin():
    import importlib.util
    spec = importlib.util.spec_from_file_location("b3", ROOT / "scripts/autolab_build_fresh_v3.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = json.dumps(mod.build(), ensure_ascii=False, indent=0) + "\n"
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == gate_v3.PINNED_SHA256[gate_v3.FRESH_FILE]


def test_fresh_v3_wording_appears_nowhere_else():
    """No template fragment of 7+ characters occurs in train/dev, the v1 protected or expert sets, or fresh v2."""
    import importlib.util
    import re
    spec = importlib.util.spec_from_file_location("b3", ROOT / "scripts/autolab_build_fresh_v3.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    files = ("apex_one/lab/autolab/tasks.py", "apex_one/lab/autolab/scenario.py", "scripts/autolab_build_fresh_v2.py",
             "scripts/autolab_build_protected.py", "apex_one/lab/autolab/protected/cases.json",
             "apex_one/lab/autolab/protected/expert_cases.yaml", "apex_one/lab/autolab/protected/fresh_v2.json")
    others = "".join((ROOT / p).read_text(errors="ignore") for p in files).lower()
    for by_lang in mod.TEMPLATES.values():
        for tpls in by_lang.values():
            for tpl in tpls:
                for piece in re.split(r"\{D0?\}|\{M\}", tpl):
                    piece = piece.strip().lower()
                    assert len(piece) < 7 or piece not in others, (tpl, piece)


def test_gate_v3_output_is_aggregate_only():
    r = gate_v3.evaluate("interview", E.HEURISTICS["nearest_target"], "R1", dict(E.base_lex().groups))
    text = json.dumps(r)
    assert r["verdict"] in ("REJECTED", "VERIFIED_V3", "USEFUL_DISCOVERY_V3")
    assert "text" not in text and "cases" not in text
    assert set(r["checks"]) >= {"no_new_material_weakness", "fresh_gain"}


def test_efficiency_switches_reproduce_v2_outputs():
    for task, mech in (("interview", {"challenger": "evolved"}), ("fee", {"challenger": "learned", "selection": "robust"}),
                       ("deposit", {"challenger": "fixed"})):
        d = coevo.data(task, n_train=120, n_dev=60)
        ref = _fp(coevo.research(task, mech, seed=1, budget_evals=25, d=d))
        for eff in ({"memo": True}, {"reuse_pool_features": True}, E.EFFICIENT):
            assert _fp(coevo.research(task, mech, seed=1, budget_evals=25, d=d, efficiency=eff)) == ref, (task, eff)


def test_staged_stopping_is_a_prefix_of_the_full_run():
    d = coevo.data("interview", n_train=120, n_dev=60)
    full = coevo.research("interview", {"challenger": "evolved"}, seed=2, budget_evals=25, d=d, trace=True,
                          efficiency=E.EFFICIENT)
    stop = coevo.research("interview", {"challenger": "evolved"}, seed=2, budget_evals=25, d=d, trace=True,
                          efficiency=E.EFFICIENT, on_round=lambda r, *a: r == 1)
    assert len(stop["rounds"]) == 2
    assert stop["program"] == full["rounds"][1]["program"]
    for a, b in zip(stop["rounds"], full["rounds"]):
        assert {k: v for k, v in a.items() if k != "cpu_s"} == {k: v for k, v in b.items() if k != "cpu_s"}


def test_ledger_single_use_and_duplicates_are_not_new_accesses():
    calls = []
    led = gate_v3.LedgerV3(lambda *a: calls.append(a) or {"verdict": "REJECTED"})
    p = E.HEURISTICS["first"]
    led.evaluate("a", "fee", p, "R1", {"X": "y"}, "test")
    led.evaluate("b", "fee", p, "R1", {"X": "y"}, "test")
    with pytest.raises(RuntimeError):
        led.evaluate("a", "fee", p, "R1", {"X": "y"}, "test")
    s = led.summary()
    assert len(calls) == 1 and s["accesses"] == 1 and s["duplicates_served_from_record"] == 1


def test_conditioned_challenger_keys_by_structure_and_falls_back_to_pooled_row():
    assert program_key(E.HEURISTICS["first"]) == "select=first|abstain=require|seg=none|filters=no"
    assert program_key(E.HEURISTICS["first_bound_target"]).endswith("seg=clause|filters=yes")
    prior = {"*": {"reorder_events": [50, 50]}}
    ch = Challenger("conditioned", 0, prior=prior)
    ch._key = "select=first|abstain=never|seg=none|filters=no"
    picks = [ch.propose() for _ in range(30)]
    assert sum("reorder_events" in p for p in picks) >= 25
    assert ch._key in prior and prior[ch._key]["reorder_events"] == [50, 50]


def test_policy_stops_when_the_heuristic_is_sufficient(monkeypatch):
    d = coevo.data("start", n_train=120, n_dev=60)
    monkeypatch.setattr(E, "weaknesses", lambda *a, **k: [])
    monkeypatch.setattr(coevo, "research", lambda *a, **k: pytest.fail("must not evolve"))
    st = {"engine": "coevo_evolved", "sufficiency": True, "staged_eps": 0.0, "simplify": True, "value_delta": 0.0}
    r = E.run_policy(st, "start", 0, 5000, d, prior=None)
    assert r["decision"].startswith("stopped") and r["program"] in E.HEURISTICS.values()


def test_value_check_returns_the_heuristic_when_research_adds_weaknesses(monkeypatch):
    d = coevo.data("start", n_train=120, n_dev=60)
    calls = iter([["a|WRONG"], ["a|WRONG", "b|WRONG"]])
    monkeypatch.setattr(E, "weaknesses", lambda *a, **k: next(calls))
    st = {"engine": "cegis", "sufficiency": False, "staged_eps": None, "simplify": False, "value_delta": -1.0}
    r = E.run_policy(st, "start", 0, 5000, d, prior=None)
    assert r["decision"].startswith("kept heuristic")


def test_structure_space_and_cost_model():
    assert len(E.structures()) == 84
    k = {"fixed_s": 0.5, "per_eval_s": 1e-5}
    assert costmodel.case_evals_for(3.0, k) == 250000
    assert costmodel.case_evals_for(0.1, k) == 1000


def test_memo_counts_repeats_without_changing_results():
    from apex_one.lab.autolab.memo import Memo
    d = coevo.data("interview", n_train=60, n_dev=30)
    vis = E.Visible("interview", d)
    lex = E.base_lex()
    m = Memo()
    ch = Challenger("fixed", 0, memo=m)
    found = ch.probe(E.HEURISTICS["first"], "R1", vis.task, lex, d["train"][0], Meter(400), n_generators=10 ** 6)
    ch2 = Challenger("fixed", 0)
    found2 = ch2.probe(E.HEURISTICS["first"], "R1", vis.task, lex, d["train"][0], Meter(400), n_generators=10 ** 6)
    assert [x["category"] for x in found] == [x["category"] for x in found2]
    assert m.stats["render_hits"] > 0


def test_v3_results_doc_is_consistent_if_present():
    p = ROOT / "docs/autolab/RESULTS_V3.json"
    if not p.exists():
        pytest.skip("results not generated")
    r = json.loads(p.read_text())
    assert r["zero_token"] is True and r["gate_version"] == 3
    assert r["E15"]["all_identical"] is True
    led = r["E20"]["v3_fresh_gate"]
    assert led["requests"] == len(r["E18"]["rows"])
    assert all(row["config"] in __import__("apex_one.lab.autolab.experiments_v3", fromlist=["CONFIGS"]).CONFIGS
               for row in r["E18"]["rows"])


def test_protected_v3_file_is_only_read_by_gate_v3():
    hits = []
    for p in (ROOT / "apex_one").rglob("*.py"):
        if "fresh_v3" in p.read_text(errors="ignore") and p.name != "gate_v3.py":
            hits.append(p.name)
    assert hits == []
