"""Autolab: zero-token guarantees, protected gate, exactness of the limit detector, resumable cycles."""

from __future__ import annotations

import ast
import json
import random
import shutil
import socket
from pathlib import Path

import pytest

from apex_one.lab.autolab import diagnostics as D
from apex_one.lab.autolab import dsl, gate, limits
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.runner import Runner
from apex_one.lab.autolab.tasks import TASKS, generate, incumbent_predict

PKG = Path(__file__).resolve().parents[1] / "apex_one" / "lab" / "autolab"
FORBIDDEN = ("apex_one.compute", "apex_one.vision", "apex_one.design", "httpx", "requests", "urllib.request", "socket",
             "openai", "anthropic", "google", "llama_cpp", "transformers", "torch", "subprocess")


def _imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
    return out


def test_zero_token_no_model_network_or_process_imports():
    for py in PKG.glob("*.py"):
        for mod in _imports(py):
            assert not any(mod == f or mod.startswith(f + ".") for f in FORBIDDEN), f"{py.name} imports {mod}"


def test_no_dynamic_code_execution():
    for py in PKG.glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert not calls & {"eval", "exec", "compile", "__import__"}, py.name


def test_only_the_gate_reads_protected_data():
    for py in PKG.glob("*.py"):
        if py.name not in ("gate.py", "gate_v2.py", "gate_v3.py", "gate_v4.py"):
            assert "protected/" not in py.read_text(encoding="utf-8") and "PROTECTED_DIR" not in py.read_text(encoding="utf-8")
    # the protected templates live only in the build script, not in the package
    src = (PKG / "tasks.py").read_text(encoding="utf-8")
    assert "we accept applications until" not in src and "closing date for applications" not in src


def test_r0_incumbent_point_is_the_production_extractor():
    cases = generate("train", 200, 3) + generate("dev", 100, 3)
    lex = dsl.Lexicon()
    for name in ("deadline", "decision"):
        t = TASKS[name]
        p = dsl.r0_incumbent(t)
        for c in cases:
            f = dsl.featurize(c, t, lex)
            k = dsl.run_r0(p, f)
            assert (f.cands[k].canonical if k is not None else None) == incumbent_predict(c.text, t), c.text


def test_r0_ceiling_is_exact_against_brute_force():
    t = TASKS["deadline"]
    lex = dsl.Lexicon()
    feats = [dsl.featurize(c, t, lex) for c in generate("train", 80, 5)]
    ceil, prog, points = dsl.r0_ceiling(feats, t)
    best = 0
    for cfg in dsl.r0_configs(t):
        for mask in range(1 << len(t.r0_atoms)):
            p = {**cfg, "atoms": mask}
            best = max(best, sum(dsl.run_r0(p, f) == f.gold_idx for f in feats))
    assert ceil == best / len(feats)
    assert sum(dsl.run_r0(prog, f) == f.gold_idx for f in feats) == best
    assert points == sum(1 for _ in dsl.r0_configs(t)) * (1 << len(t.r0_atoms))


def test_every_search_respects_the_equal_budget():
    t = TASKS["deadline"]
    train = generate("train", 120, 1)
    for method in ("r0_random", "r0_hill", "r1_random", "r1_ga", "cegis"):
        lex = dsl.Lexicon()
        ev = S.Evaluator([dsl.featurize(c, t, lex) for c in train], t, 30 * len(train))
        rng = random.Random(0)
        {"r0_random": lambda: S.r0_random_search(ev, rng), "r0_hill": lambda: S.r0_hill_climb(ev, rng),
         "r1_random": lambda: S.r1_random_search(ev, lex, rng), "r1_ga": lambda: S.r1_genetic(ev, lex, rng),
         "cegis": lambda: S.cegis(ev, lex, rng, D.D2Confusion(), mine=D.mine_groups)}[method]()
        assert 0 < ev.used <= ev.budget, method


def test_interpreter_rejects_unknown_primitives():
    t, lex = TASKS["deadline"], dsl.Lexicon()
    bad = {**dsl.simplest_program(), "filters": [["os.system", "$TARGET"]]}
    with pytest.raises(ValueError):
        dsl.validate_program(bad, lex, t)
    with pytest.raises(ValueError):
        gate.evaluate(t, {**dsl.simplest_program(), "select": ["nearest", "NO_SUCH_GROUP"]}, "R1", lex.groups)


def test_gate_refuses_tampered_protected_files(tmp_path, monkeypatch):
    copy = tmp_path / "protected"
    shutil.copytree(gate.PROTECTED_DIR, copy)
    (copy / "expert_cases.yaml").write_text((copy / "expert_cases.yaml").read_text(encoding="utf-8") + "\n# x\n",
                                            encoding="utf-8")
    monkeypatch.setattr(gate, "PROTECTED_DIR", copy)
    with pytest.raises(gate.GateTampered):
        gate.evaluate(TASKS["fee"], dsl.simplest_program(), "R1", dsl.Lexicon().groups)


def test_gate_returns_aggregates_only_and_thresholds_are_fixed():
    v = gate.evaluate(TASKS["deadline"], dsl.r0_incumbent(TASKS["deadline"]), "R0", dsl.Lexicon().groups)
    blob = json.dumps(v, ensure_ascii=False)
    for row in json.loads((gate.PROTECTED_DIR / "cases.json").read_text(encoding="utf-8"))[:50]:
        assert row["text"] not in blob
    # R0's incumbent point lacks the incumbent's scholarship / financial-document vetoes (exact on train and
    # dev, not on protected wording), so it is close to, but not identical with, the incumbent there
    assert v["verdict"] == "REJECTED"
    assert v["protected"]["acc"] - v["protected_incumbent"]["acc"] < gate.MIN_PROTECTED_GAIN
    import inspect
    assert list(inspect.signature(gate.evaluate).parameters) == ["task", "program", "rep", "lexicon_groups"]


def test_shortcut_detector_separates_value_order_from_reading():
    t, lex = TASKS["fee"], dsl.Lexicon()
    orig = [dsl.featurize(c, t, lex) for c in generate("dev", 300, 2)]
    cf = [dsl.featurize(c, t, lex) for c in generate("dev", 300, 2, counterfactual=True)]
    by_value = {"atoms": 0, "veto": "off", "pick": "min", "range": False, "require": False, "kind": False}
    by_text = {"seg": "none", "bind": "nearest", "filters": [["keep_bound", "$TARGET"]], "select": ["first"],
               "abstain": ["require", "$TARGET"]}
    assert limits.shortcut_reliance(by_value, "R0", orig, cf, t).detected
    assert not limits.shortcut_reliance(by_text, "R1", orig, cf, t).detected


def test_mining_uses_training_cases_only_and_is_deterministic():
    t = TASKS["decision"]
    outs = []
    for _ in range(2):
        lex = dsl.Lexicon()
        ev = S.Evaluator([dsl.featurize(c, t, lex) for c in generate("train", 300, 0)], t, 10 ** 9)
        st = S.CegisState(cur=dsl.simplest_program(), cur_fit=[0, 0, 0], rng=S.rng_state(random.Random(0)))
        D.mine_groups(ev, lex, st)
        outs.append(dict(lex.mined_terms))
    assert outs[0] == outs[1] and outs[0]
    assert any("النتائج" in terms for terms in outs[0].values())    # Arabic decision cue absent from the incumbent


def test_runner_confined_to_state_dir(tmp_path):
    r = Runner(tmp_path / "s", budget_evals=5, n_train=40, n_dev=20)
    with pytest.raises(PermissionError):
        r._path("../escape.json")


def test_cycle_is_resumable_and_identical_and_offline(tmp_path, monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket, "socket", no_network)
    kw = dict(budget_evals=40, n_train=120, n_dev=60)
    a = Runner(tmp_path / "a", **kw)
    a.run(cycles=2)
    interrupts = 0
    for _ in range(200):
        b = Runner(tmp_path / "b", **kw)
        if len(b.lib["cycles"]) >= 2 and b.state is None:
            break
        interrupts += b.run(cycles=2 - len(b.lib["cycles"]), max_steps=25)["interrupted"]
    assert interrupts >= 2
    key = lambda lib: json.dumps([(p["task"], p["program"], p["status"]) for p in lib["programs"]], sort_keys=True)
    assert key(a.lib) == key(b.lib) and a.lib["edit_log"] == b.lib["edit_log"]
    assert all(c["llm_calls"] == 0 and c["network_calls"] == 0 for c in a.lib["cycles"])
    assert {p.name for p in (tmp_path / "a").iterdir()} <= {"state.json", "library.json"}


def test_production_code_does_not_depend_on_the_lab():
    root = PKG.parents[1]
    for py in root.rglob("*.py"):
        if "lab" in py.relative_to(root).parts or py.name == "main.py":
            continue
        assert "autolab" not in py.read_text(encoding="utf-8"), py
