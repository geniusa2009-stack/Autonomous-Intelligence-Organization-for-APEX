"""AutoLab v4: exact CPU caps replay, the v4 families, gate v4 pinned and separate, transfer preconditions."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

from apex_one.lab.autolab import ceiling, coevo, gate_v3, gate_v4
from apex_one.lab.autolab import families as F
from apex_one.lab.autolab import transfer as X
from apex_one.lab.autolab.budget import Clock
from apex_one.lab.autolab.tasks import candidates

ROOT = Path(__file__).resolve().parents[1]
AUTONOMOUS_V4 = ["budget.py", "families.py", "transfer.py", "ceiling.py"]


def _builder():
    spec = importlib.util.spec_from_file_location("b4", ROOT / "scripts/autolab_build_fresh_v4.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_v4_research_modules_never_touch_a_gate():
    for name in AUTONOMOUS_V4:
        src = (ROOT / "apex_one/lab/autolab" / name).read_text()
        for g in ("gate_v4", "gate_v3", "gate_v2", "import gate", "protected/", "fresh_v4", "PROTECTED_DIR"):
            assert g not in src, f"{name} mentions {g}"


def test_protected_v4_file_is_only_read_by_gate_v4():
    hits = [p.name for p in (ROOT / "apex_one").rglob("*.py")
            if "fresh_v4" in p.read_text(errors="ignore") and p.name != "gate_v4.py"]
    assert hits == []


def test_cpu_cap_stops_near_the_budget_and_replays_exactly():
    d = coevo.data("fee", n_train=200, n_dev=100)
    mech = {"inventor": "cegis", "challenger": "none"}
    r = coevo.research("fee", mech, seed=0, d=d, budget_case_evals=10 ** 12, cpu_cap_s=0.4)
    c = r["clock"]
    assert c["tripped"] and c["reason"] == "cpu_cap" and c["search_cpu_s"] <= 0.45
    r2 = coevo.research("fee", mech, seed=0, d=d, budget_case_evals=10 ** 12, stop_at=c["stop_point"])
    assert r2["clock"]["reason"] == "stop_at" and r2["program"] == r["program"] and r2["dev_acc"] == r["dev_acc"]


def test_default_research_output_has_no_v4_keys():
    d = coevo.data("fee", n_train=60, n_dev=40)
    r = coevo.research("fee", {"inventor": "cegis", "challenger": "none"}, seed=0, budget_evals=5, d=d)
    assert "clock" not in r and "archive" not in r


def test_clock_counts_and_refuses():
    k = Clock(stop_at=10)
    assert k.ok(4) and k.ok(6) and not k.ok(1) and k.stop_point == 10 and not k.ok(0)


def test_year_candidates_and_adapter_discovery():
    cs = candidates("Fall ٢٠٢٧ intake; © 2026; for the 2027–2028 year", "year")
    assert [c.canonical for c in cs] == ["2027", "2026", "2027", "2028"]
    d = F.cycle_data(n_train=80, n_dev=20)
    assert F.discover_adapter(d["train"][1], F.with_kind(F.CYCLE_TASK, "date"))["chosen"] == "year"


def test_cycle_cases_have_a_unique_gold_candidate_and_some_absent():
    d = F.cycle_data(n_train=200, n_dev=50)
    golds = [c.gold["cycle_year"] for c in d["train"][1]]
    assert 0.1 < golds.count(None) / len(golds) < 0.35
    for c in d["train"][1]:
        if c.gold["cycle_year"]:
            assert [x.canonical for x in candidates(c.text, "year")].count(c.gold["cycle_year"]) == 1


def test_fresh_v4_wording_appears_nowhere_else():
    mod = _builder()
    files = ["apex_one/lab/autolab/families.py", "apex_one/lab/autolab/tasks.py", "apex_one/lab/autolab/scenario.py",
             "scripts/autolab_build_fresh_v3.py", "scripts/autolab_build_fresh_v2.py"]
    files += [str(p.relative_to(ROOT)) for p in (ROOT / "apex_one/research/fixtures/synthetic_berea_style").glob("*")]
    others = "".join((ROOT / p).read_text(errors="ignore") for p in files).lower()
    for by_lang in mod.CYCLE_TEMPLATES.values():
        for tpls in by_lang.values():
            for tpl in tpls:
                for piece in re.split(r"\{[A-Z0-9]+\}", tpl):
                    piece = piece.strip().lower()
                    assert len(piece) < 7 or piece not in others, (tpl, piece)


def test_fresh_v4_build_reproduces_the_pin():
    text = json.dumps(_builder().build(), ensure_ascii=False, indent=0) + "\n"
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == gate_v4.PINNED_SHA256[gate_v4.FRESH_FILE]


def test_gate_v4_pin_and_tamper_refusal(tmp_path, monkeypatch):
    raw = (gate_v4.PROTECTED_DIR / gate_v4.FRESH_FILE).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == gate_v4.PINNED_SHA256[gate_v4.FRESH_FILE]
    (tmp_path / gate_v4.FRESH_FILE).write_bytes(raw.replace(b'"version": 4', b'"version": 5', 1))
    monkeypatch.setattr(gate_v4, "PROTECTED_DIR", tmp_path)
    with pytest.raises(gate_v3.GateTampered):
        gate_v4.evaluate("cycle_year", gate_v3.SIMPLE_HEURISTIC, "R1", {})


def test_gate_v4_output_is_aggregate_only():
    for fam in gate_v4.FAMILIES:
        r = gate_v4.evaluate(fam, gate_v3.SIMPLE_HEURISTIC, "R1", {})
        assert r["verdict"] in ("REJECTED", "VERIFIED_V4", "USEFUL_DISCOVERY_V4")
        text = json.dumps(r)
        assert "text" not in text and "cases" not in text
    with pytest.raises(ValueError):
        gate_v4.evaluate("fee", gate_v3.SIMPLE_HEURISTIC, "R1", {})


def test_relation_labels_and_relational_learner_respects_the_cap():
    assert F.relation("USD 50", "USD 50") == "AGREE" and F.relation("USD 50", "USD 60") == "CONFLICT"
    assert F.relation(None, "USD 60") == "UNDETERMINED"
    fam = X.Family("fee_conflict")
    run = X.learn(fam, 0.3, 0)
    assert run["clock"]["tripped"] and run["clock"]["search_cpu_s"] <= 0.35
    assert fam.score(run["program"], "train") >= 0.5


def test_shortcut_capabilities_fail_preconditions_elsewhere_and_roles_abstract():
    fam = X.Family("interview")
    p = {"seg": "none", "bind": "nearest", "filters": [["keep_bound", "MINED_POS_fee_1"]], "select": ["first"],
         "abstain": ["never"]}
    assert X.is_shortcut(p) and not X.precondition_ok(p, fam)
    a = X.abstract({"seg": "none", "bind": "nearest", "filters": [["drop_bound", "DEPOSIT"]], "select": ["nearest", "FEE"],
                    "abstain": ["require", "FEE"]}, F.FEE_TASK)
    assert a["select"] == ["nearest", "$TARGET"] and a["filters"] == [["drop_bound", "$VETO"]]
    assert X.precondition_ok(a, X.Family("cycle_year"))


def test_policy_space_and_generality_excludes_the_target():
    assert len(X.POLICY_SPACE) == 39 and X.SCRATCH in X.POLICY_SPACE
    fams = {n: X.Family(n) for n in ("fee", "deposit")}
    lib = {"capabilities": {}}
    p = gate_v3.SIMPLE_HEURISTIC
    g = X.generality(p, lib, "fee", fams)
    assert g == pytest.approx(fams["deposit"].score(p))


def test_ceiling_error_classes_account_for_every_dev_error():
    fam = X.Family("cycle_year")
    lex = fam.lex()
    tr, dv = fam.split("train")[:60], fam.split("dev")[:60]
    out = ceiling.diagnose(fam.task, lex, tr, dv, gate_v3.SIMPLE_HEURISTIC, max_programs=300)
    assert abs(sum(out["errors"].values()) - (1 - out["found_dev"])) < 1e-3
    assert out["candidate_recall"] == 1.0 and 0 <= out["token_ties_dev"] <= 1


def test_v4_results_doc_is_consistent_if_present():
    p = ROOT / "docs/autolab/RESULTS_V4.json"
    if not p.exists():
        pytest.skip("results not generated")
    r = json.loads(p.read_text())
    assert r["zero_token"] is True and r["E30"]["research_reads_protected_data"] is False
    assert r["E21"]["checks"]["all_replays_identical"] is True
    n4 = sum(1 for x in r["E26"]["rows"] if x["family"] in gate_v4.FAMILIES)
    n4 += sum(1 for s in r["E27"]["strategies"].values() for run in s["runs"] if "cycle_year" in run["fresh_by_family"])
    n4 += 2 * ("cycle_year" in r["E22"]["by_family"])
    assert r["E30"]["v4_fresh_gate"]["requests"] == n4
    assert r["E25"]["evolved"] in X.POLICY_SPACE
