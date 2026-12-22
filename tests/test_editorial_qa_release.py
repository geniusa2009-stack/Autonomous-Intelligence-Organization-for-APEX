"""Editorial QA in the release pipeline, REPORT_ONLY (docs/design-system/EDITORIAL_QA_RELEASE.md).

QA runs on every editorial candidate and writes evidence bound to the candidate's exact bytes; findings never block
in REPORT_ONLY; stale or missing evidence is caught by the release-side guards; reference candidates stay
unreleasable; the three production gates stay separate and authoritative."""

import ast
import json
import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from apex_one.document.editorial.candidate import build_candidate, format_decision, production_gates, release_decision
from apex_one.document.editorial.modes import RenderMode
from apex_one.qa.editorial import report as R
from apex_one.settings import REPO_ROOT

CONTENT = REPO_ROOT / "apex_one" / "document" / "editorial" / "content"
DEMO = CONTENT / "engine_demo.yaml"      # the _new_document fixture swaps in a NEW document with this content
DEMO_HTML_SHA = "70fe03d6c8863ca09f1fb486950a3eae67e242187080f7fcfa873b85d1bec7e4"   # the Engine Demo build (50edf25)
DEMO_SEMANTIC = [4, 2, 5, 3, 2, 2, 5, 3, 2, 1]
GATES_NO = {g: "NO" for g in ("BRAND_ASSETS_VALIDATED", "AUTHORIZED_APPROVER_CONFIGURED", "REAL_OPPORTUNITY_VALIDATED")}
GATES_YES = {g: "YES" for g in GATES_NO}
LONG = "Synthetic running text that is far longer than seventy characters and set below the body minimum."


def _report(d: Path) -> dict:
    return json.loads((d / R.REPORT_NAME).read_text(encoding="utf-8"))


def _critical_content(tmp: Path) -> Path:
    doc = yaml.safe_load(DEMO.read_text(encoding="utf-8"))
    doc["pages"][1]["blocks"].append({"type": "markup", "html": f'<div class="body" style="font-size:11px">{LONG}</div>'})
    p = tmp / "critical.yaml"
    p.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


def _profile_variant(tmp: Path, edit) -> Path:
    prof = yaml.safe_load(R.profile_path().read_text(encoding="utf-8"))
    edit(prof)
    p = tmp / "profile.yaml"
    p.write_text(yaml.safe_dump(prof, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


@pytest.fixture(scope="module", autouse=True)
def _new_document(tmp_path_factory):
    """These tests are about new candidates. The committed reference file, byte for byte, would keep the approved
    engine's text layout; a copy with one more comment line is a new document (COHERENT)."""
    global DEMO
    committed = DEMO
    DEMO = tmp_path_factory.mktemp("content") / "new-document.yaml"
    DEMO.write_bytes(committed.read_bytes() + b"\n# a new document started from the engine demo\n")
    yield
    DEMO = committed


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    d = tmp_path_factory.mktemp("clean")
    dec = build_candidate(DEMO, d)
    return d, dec


@pytest.fixture(scope="module")
def critical(tmp_path_factory):
    t = tmp_path_factory.mktemp("critical")
    d = t / "cand"
    return d, build_candidate(_critical_content(t), d)


# ---------------------------------------------------------------- 1-3 operating modes

def test_qa_off_is_not_executed_and_needs_no_evidence(tmp_path):
    dec = build_candidate(DEMO, tmp_path, qa_mode=R.QAMode.OFF)
    assert not (tmp_path / R.REPORT_NAME).exists() and not (tmp_path / R.SUMMARY_NAME).exists()
    assert (tmp_path / "final.pdf").exists()
    assert dec["editorial_qa"]["mode"] == "OFF" and dec["editorial_qa"]["evidence"] == "NOT_REQUIRED"
    assert dec["candidate"]["stages"]["editorial_qa"] == "not executed (mode OFF)"
    assert dec["overall"] == "BLOCKED"                                  # OFF never makes anything releasable
    assert R.editorial_qa_problems(tmp_path, mode=R.QAMode.OFF) == []
    assert R.editorial_qa_problems(tmp_path, mode=R.QAMode.REPORT_ONLY)[0].startswith("editorial QA evidence MISSING")


def test_report_only_is_the_configured_default_and_never_blocks(clean, critical):
    prof, _ = R.load_profile_file()
    assert prof["operating_mode"] == "REPORT_ONLY" and R.configured_mode() == R.QAMode.REPORT_ONLY
    assert prof["active"] is False                                      # never blocking
    for d, dec in (clean, critical):
        rep = _report(d)
        assert rep["qa"]["mode"] == "REPORT_ONLY" == dec["editorial_qa"]["mode"]
        assert rep["disposition"]["blocks_release"] is False and dec["editorial_qa"]["blocking"] is False
        assert rep["disposition"]["release_effect"] == "NON-BLOCKING — REPORT ONLY"
        assert (d / "final.pdf").exists()                               # candidate generation was not prevented


def test_blocking_mode_blocks_critical_findings_but_is_not_the_default(tmp_path):
    d = tmp_path / "cand"
    dec = build_candidate(_critical_content(tmp_path), d, qa_mode=R.QAMode.BLOCKING)
    rep = _report(d)
    assert rep["qa"]["mode"] == "BLOCKING" and rep["disposition"]["blocks_release"] is True
    assert rep["disposition"]["blocking_findings"] and dec["editorial_qa"]["blocking"] is True
    assert any(p.startswith("editorial QA (BLOCKING)") for p in dec["editorial_qa"]["problems"])
    # evidence written in BLOCKING is not evidence for the configured REPORT_ONLY mode (and vice versa)
    assert R.verify_evidence(d)["status"] == "STALE"
    assert R.configured_mode() != R.QAMode.BLOCKING


# ---------------------------------------------------------------- 4-6 candidates

def test_clean_candidate_passes_with_valid_evidence_and_unchanged_bytes(clean):
    d, dec = clean
    rep = _report(d)
    assert rep["findings"] == [] and rep["summary"]["result"] == "PASS"
    assert rep["candidate"]["compiled_html_sha256"] == R.sha256_file(d / "final.html")
    assert rep["candidate"]["content_sha256"] == R.sha256_file(DEMO)
    assert dec["editorial_qa"]["evidence"] == "VALID" and dec["editorial_qa"]["problems"] == []
    assert list(dec["candidate"]["stages"]) == ["content_validation", "field_binding", "compile", "render",
                                                "analysis", "editorial_qa", "release_evidence", "release_decision"]


def test_committed_reference_candidate_is_the_approved_reproduction(tmp_path):
    """The approved content file itself still compiles to the approved bytes; QA reports the one value its source draws
    in reverse. The same content as a new document (every other test here) is COHERENT and has no finding."""
    build_candidate(CONTENT / "engine_demo.yaml", tmp_path)
    assert R.sha256_file(tmp_path / "final.html") == DEMO_HTML_SHA
    assert json.loads((tmp_path / R.CANDIDATE_NAME).read_text(encoding="utf-8"))["text_layout"] == "approved-engine"
    assert [(f["page"], f["measured"]["signal"], f["measured"]["text"]) for f in _report(tmp_path)["findings"]
            if f["rule"] == "text_integrity"] == [
        ("page-02", "token_order", "15px")]


def test_docpage_candidate_runs_the_same_flow(tmp_path):
    dec = build_candidate(CONTENT / "tgs_spotlight.yaml", tmp_path)
    rep = _report(tmp_path)
    assert rep["candidate"]["family"] == "docpage" and rep["candidate"]["page_count"] == 23
    # the approved TGS source has split rows and reversed values of its own; text_integrity reports exactly those
    # renderer_compatibility: the approved gradient text in Apple PDFKit (macOS only), a known finding of the source
    assert {f["rule"] for f in rep["findings"]} - {"renderer_compatibility"} == {"text_integrity"}
    own = [f["severity"] for f in rep["findings"] if f["rule"] == "text_integrity"]
    assert (own.count("major"), own.count("minor"), len(own)) == (11, 4, 15)
    assert dec["editorial_qa"]["evidence"] == "VALID" and dec["editorial_qa"]["blocking"] is False


def test_minor_violation_is_a_warning_that_never_blocks(tmp_path):
    prof = _profile_variant(tmp_path, lambda p: p["rules"]["card_density"].update(max_cards_per_page=2))
    d = tmp_path / "cand"
    dec = build_candidate(DEMO, d, qa_profile=prof)
    rep = _report(d)
    assert rep["findings"] and {f["severity"] for f in rep["findings"]} == {"minor"}
    assert {f["page"] for f in rep["findings"]} == {f"page-{i:02d}" for i, n in enumerate(DEMO_SEMANTIC, 1) if n > 2}
    assert all(f["result"] == "WARN" and f["would_block_in_blocking_mode"] is False for f in rep["findings"])
    f = rep["findings"][0]
    assert f["threshold"] == 2 and f["measured"] > 2 and f["rule"] == "card_density"
    assert rep["summary"]["result"] == "WARN" and dec["editorial_qa"]["blocking"] is False


def test_critical_synthetic_violation_stays_fail_and_is_not_relabelled(critical):
    d, dec = critical
    rep = _report(d)
    crit = [f for f in rep["findings"] if f["severity"] == "critical"]
    assert crit and all(f["rule"] == "body_text" and f["page"] == "page-02" for f in crit)
    assert all(f["result"] == "FAIL" and f["would_block_in_blocking_mode"] for f in crit)
    assert crit[0]["measured"] == "11px" and crit[0]["threshold"] == ">= 14px"
    assert rep["summary"]["result"] == "FAIL" and rep["disposition"]["qa_result"] == "FAIL"
    assert rep["disposition"]["release_effect"] == "NON-BLOCKING — REPORT ONLY"
    summary = (d / R.SUMMARY_NAME).read_text(encoding="utf-8")
    assert "QA result: **FAIL**" in summary and "WARN" not in summary
    assert dec["editorial_qa"]["result"] == "FAIL" and dec["editorial_qa"]["blocking"] is False


# ---------------------------------------------------------------- 7-8 identity binding

@pytest.mark.parametrize("target", ["final.pdf", "final.html", "content.yaml", R.REPORT_NAME])
def test_report_goes_stale_when_the_candidate_changes_after_qa(clean, tmp_path, target):
    d = tmp_path / "cand"
    shutil.copytree(clean[0], d)
    assert R.verify_evidence(d)["status"] == "VALID" and R.editorial_qa_problems(d) == []
    p = d / target
    if target == R.REPORT_NAME:                      # tampering with the evidence itself
        rep = _report(d)
        rep["summary"]["counts"]["critical"] = 0
        rep["findings"] = []
        rep["summary"]["result"] = "PASS"
        rep["candidate"]["page_count"] = 9
        p.write_text(json.dumps(rep), encoding="utf-8")
    else:
        p.write_bytes(p.read_bytes() + b"\n")
    ev = R.verify_evidence(d)
    assert ev["status"] == "STALE" and ev["reasons"]
    probs = R.editorial_qa_problems(d)
    assert probs and probs[0].startswith("editorial QA evidence STALE")
    from apex_one.release import approval_binding_problems

    assert any("editorial QA evidence STALE" in x for x in approval_binding_problems(d))
    assert release_decision(d, gates=GATES_YES, write=False)["overall"] == "BLOCKED"


def test_report_from_one_candidate_is_not_evidence_for_another(clean, critical, tmp_path):
    d = tmp_path / "cand"
    shutil.copytree(critical[0], d)
    shutil.copy(clean[0] / R.REPORT_NAME, d / R.REPORT_NAME)        # the clean PASS report on the critical bytes
    ev = R.verify_evidence(d)
    assert ev["status"] == "STALE" and {r.split(" ")[0] for r in ev["reasons"]} == {"content.yaml", "final.html",
                                                                                   "final.pdf", f"qa/{R.COMPAT_NAME}"}


def test_malformed_report_is_stale_not_a_crash(clean, tmp_path):
    d = tmp_path / "cand"
    shutil.copytree(clean[0], d)
    for text in ("{not json", json.dumps({"schema": R.SCHEMA})):
        (d / R.REPORT_NAME).write_text(text, encoding="utf-8")
        ev = R.verify_evidence(d)
        assert ev["status"] == "STALE" and ev["reasons"][0].startswith("malformed report")
        assert R.editorial_qa_problems(d)[0].startswith("editorial QA evidence STALE")


def test_missing_report_is_missing_evidence(clean, tmp_path):
    d = tmp_path / "cand"
    shutil.copytree(clean[0], d)
    (d / R.REPORT_NAME).unlink()
    assert R.verify_evidence(d)["status"] == "MISSING"
    assert R.editorial_qa_problems(d)[0].startswith("editorial QA evidence MISSING")


def test_profile_hash_change_invalidates_old_evidence(clean, tmp_path):
    d = clean[0]
    same = tmp_path / "same.yaml"
    same.write_bytes(R.profile_path().read_bytes())
    assert R.verify_evidence(d, profile=same)["status"] == "VALID"
    changed = tmp_path / "changed.yaml"
    changed.write_bytes(R.profile_path().read_bytes() + b"# reviewed\n")     # even a comment is a new profile
    ev = R.verify_evidence(d, profile=changed)
    assert ev["status"] == "STALE" and ev["reasons"] == [ev["reasons"][0]] and "QA profile changed" in ev["reasons"][0]
    assert _report(d)["qa"]["profile"]["sha256"] == R.sha256_file(R.profile_path())


# ---------------------------------------------------------------- 9-10 reference / production isolation, gates

def test_reference_candidate_cannot_release_even_with_clean_qa_and_every_gate_met(clean):
    d, _ = clean
    dec = release_decision(d, gates=GATES_YES, write=False)
    assert dec["editorial_qa"]["evidence"] == "VALID" and dec["editorial_qa"]["blocking"] is False
    assert dec["overall"] == "BLOCKED"
    assert any("REFERENCE mode" in p for p in dec["candidate"]["problems"])
    from apex_one.release import approval_binding_problems

    assert any("REFERENCE mode" in p for p in approval_binding_problems(d))


def test_qa_evidence_cannot_bypass_the_reference_lock(clean, tmp_path):
    d = tmp_path / "cand"
    shutil.copytree(clean[0], d)
    (d / "render_mode.json").write_text(json.dumps({"mode": "production"}), encoding="utf-8")
    cand = json.loads((d / R.CANDIDATE_NAME).read_text())
    cand["render_mode"] = "production"
    (d / R.CANDIDATE_NAME).write_text(json.dumps(cand))
    dec = release_decision(d, gates=GATES_YES, write=False)
    assert dec["overall"] == "BLOCKED"            # the HTML and PDF still carry the REFERENCE stamp
    assert sum("REFERENCE mode" in p for p in dec["candidate"]["problems"]) == 2


def test_production_candidate_is_refused_before_qa_and_gates_stay_authoritative(tmp_path):
    before = production_gates()
    dec = build_candidate(DEMO, tmp_path, render_mode=RenderMode.PRODUCTION)
    assert dec["candidate"]["failed_stage"] == "compile" and "BRAND_ASSETS_VALIDATED = NO" in dec["candidate"]["error"]
    assert not (tmp_path / "final.html").exists() and not (tmp_path / R.REPORT_NAME).exists()  # no QA on partial output
    assert dec["editorial_qa"]["evidence"] == "NOT_PRODUCED" and dec["overall"] == "BLOCKED"
    assert dec["production_gates"] == before == GATES_NO
    assert production_gates() == before                       # running QA never moves a gate


def test_gates_are_separate_reasons_from_qa(clean):
    d, _ = clean
    for missing in GATES_NO:
        gates = {**GATES_YES, missing: "NO"}
        dec = release_decision(d, gates=gates, write=False)
        assert dec["overall"] == "BLOCKED" and dec["production_gates"][missing] == "NO"
        assert dec["editorial_qa"]["problems"] == []
    text = format_decision(release_decision(d, gates=GATES_NO, write=False))
    qa, gates, overall = text.index("Editorial QA:"), text.index("Production gates:"), text.index("Overall:")
    assert qa < gates < overall and text[overall + 1] == "BLOCKED"
    assert text[gates + 1:gates + 4] == ["* brand assets: NO", "* authorized approver: NO", "* real opportunity: NO"]
    assert "* blocking: NO" in text[qa:gates] and "* candidate evidence: VALID" in text[qa:gates]


def test_release_pipeline_calls_the_editorial_guard_and_legacy_jobs_are_unaffected(tmp_path):
    for rel, fn in (("apex_one/core/governor/runner.py", "h_release_candidate"),
                    ("apex_one/release/__init__.py", "approval_binding_problems")):
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn)
        calls = {c.func.id for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
        assert {"editorial_qa_problems", "render_mode_problems"} <= calls, rel
    (tmp_path / "final.html").write_text("<html></html>")               # a legacy job: no candidate.json
    assert R.editorial_qa_problems(tmp_path) == []


def test_release_check_cli_reports_the_candidate_separately(clean):
    from apex_one.apps.cli.main import app

    res = CliRunner().invoke(app, ["release", "check", "--candidate", str(clean[0])])
    out = res.stdout.splitlines()
    assert res.exit_code == 1 and out[-1] == "BLOCKED" and out[-2] == "Overall:"
    assert "* mode: REPORT_ONLY" in out and "* candidate evidence: VALID" in out and "* blocking: NO" in out
    assert "* findings: 0 critical / 0 major / 0 minor (PASS)" in out
    plain = CliRunner().invoke(app, ["release", "check"])                # the global check is unchanged
    assert plain.stdout.splitlines()[0] == "BLOCKED" and "Editorial QA" not in plain.stdout


# ---------------------------------------------------------------- 11-15 report contents

def test_report_json_schema(clean):
    rep = _report(clean[0])
    assert rep["schema"] == R.SCHEMA and rep["schema_version"] == 2
    assert set(rep) == {"schema", "schema_version", "qa", "candidate", "renderer", "measurements", "findings",
                        "summary", "disposition", "binding", "renderer_compatibility"}
    assert set(rep["qa"]["profile"]) == {"path", "sha256", "schema_version", "status"}
    assert len(rep["qa"]["profile"]["sha256"]) == 64 and rep["qa"]["mode"] in {m.value for m in R.QAMode}
    assert set(rep["candidate"]) == {"document_id", "family", "revision", "render_mode", "page_profile", "page_count",
                                     "content_sha256", "compiled_html_sha256", "pdf_sha256"}
    assert rep["candidate"]["page_profile"] == "LETTER" and rep["candidate"]["page_count"] == 10
    assert rep["renderer"]["chromium_revision"].isdigit() and "/" not in json.dumps(rep["renderer"])
    pdfkit = rep["renderer_compatibility"]["pdfkit_checked"]                       # Apple PDFKit exists on macOS only
    rules = {r["rule"]: r for r in rep["qa"]["rules_evaluated"]}
    assert list(rules) == [r for r in R.EVALUATED_RULES if pdfkit or r != "renderer_compatibility"]
    assert pdfkit or "renderer_compatibility" in rep["qa"]["rules_not_evaluated"]
    if pdfkit:
        assert rules["renderer_compatibility"].pop("operating_mode") == "REPORT_ONLY"
    assert all({"rule", "severity", "threshold"} == set(r) for r in rules.values())
    m = rep["measurements"]
    assert set(m) == {"page_count", "pages", "semantic_density_max", "fonts_observed", "fonts_allowed", "geometry",
                      "network", "text_integrity"}
    assert m["text_integrity"]["characters_measured"] > 1000
    assert m["text_integrity"]["semantic_tokens_measured"] == 6
    assert m["text_integrity"]["issues_by_signal"] == {"word_order": 0, "run_order": 0, "token_order": 0,
                                                       "detached_punctuation": 0, "bracket_pair": 0, "split_row": 0}
    assert m["network"]["blocked_requests"] == 0 and m["geometry"]["overflow_pages"] == []
    assert set(rep["disposition"]) == {"mode", "qa_result", "blocks_release", "release_effect", "blocking_findings"}
    assert set(rep["summary"]["counts"]) == set(R.SEVERITIES)
    assert "timestamp" not in json.dumps(rep) and "/Users/" not in json.dumps(rep)


def test_finding_schema(critical):
    for f in _report(critical[0])["findings"]:
        assert set(f) == {"id", "rule", "check", "severity", "page", "measured", "threshold", "message", "result",
                          "would_block_in_blocking_mode"}
        assert f["severity"] in R.SEVERITIES and f["result"] == R.RESULT_OF[f["severity"]]


def test_report_content_is_deterministic(clean, tmp_path):
    build_candidate(DEMO, tmp_path)
    a, b = _report(clean[0]), _report(tmp_path)
    assert R.strip_per_render(a) == R.strip_per_render(b)
    # the only per-render field is the PDF's own hash (Chromium writes a creation date into the PDF)
    assert {k for k in a["candidate"] if a["candidate"][k] != b["candidate"][k]} <= {"pdf_sha256"}
    assert (clean[0] / R.SUMMARY_NAME).read_text().split("· pdf")[0] == (tmp_path / R.SUMMARY_NAME).read_text().split(
        "· pdf")[0]


def test_report_and_human_summary_agree(clean, critical):
    for d in (clean[0], critical[0]):
        rep = _report(d)
        text = (d / R.SUMMARY_NAME).read_text(encoding="utf-8")
        assert text == R.summary_markdown(rep)
        n = rep["summary"]["counts"]
        assert (f"QA result: **{rep['summary']['result']}** ({n['critical']} critical / {n['major']} major / "
                f"{n['minor']} minor / {n['informational']} informational)") in text
        assert f"QA mode: **{rep['qa']['mode']}**" in text and rep["disposition"]["release_effect"] in text
        for f in rep["findings"]:
            assert f"| {f['id']} | {f['result']} | {f['severity']} | {f['rule']} |" in text


def test_density_records_semantic_and_legacy_measurements(clean):
    rep = _report(clean[0])
    pages = rep["measurements"]["pages"]
    assert [p["semantic_density"] for p in pages] == DEMO_SEMANTIC
    assert rep["measurements"]["semantic_density_max"] == max(DEMO_SEMANTIC)
    for p in pages:
        assert set(p["legacy_density"]) == {"class_cards", "geometry_boxes"}
        assert set(p["density"]) >= {"heading", "banner", "chip", "container", "card", "repeated", "repeated_items"}
        assert p["semantic_density"] == sum(p["density"][k] for k in ("card", "container", "banner", "repeated"))
    cd = next(r for r in rep["qa"]["rules_evaluated"] if r["rule"] == "card_density")
    assert cd == {"rule": "card_density", "severity": "minor", "threshold": {"max_per_page": 16, "count": "semantic"}}


def test_contrast_is_explicitly_not_enforced(clean):
    rep = _report(clean[0])
    assert rep["qa"]["contrast"] == {"status": "candidate_only", "enforced": False}
    assert "NOT ENFORCED" in rep["qa"]["rules_not_evaluated"]["contrast"]
    assert "contrast" not in {r["rule"] for r in rep["qa"]["rules_evaluated"]}
    prof, _ = R.load_profile_file()
    assert "contrast" in prof["candidate_rules"] and "contrast" not in prof["rules"]
    assert "contrast: candidate rule only: NOT ENFORCED" in (clean[0] / R.SUMMARY_NAME).read_text()


def test_profile_rules_are_unchanged_by_the_integration():
    prof, _ = R.load_profile_file()
    assert prof["status"] == "draft" and prof["active"] is False and prof["operating_mode"] == "REPORT_ONLY"
    r = dict(prof["rules"])
    # added 2026-12-21 after the first independent run; every earlier rule keeps its severity and threshold
    assert r.pop("text_integrity")["signals"] == {
        "word_order": "critical", "run_order": "critical", "token_order": "major", "detached_punctuation": "major", "bracket_pair": "major",
        "split_row": {"columns": "major", "single_line": "minor"}}
    # added 2026-12-22: the finished PDF in other PDF engines; never blocking, whatever the profile's mode
    assert r.pop("renderer_compatibility")["operating_mode"] == "REPORT_ONLY"
    assert {k: v["severity"] for k, v in r.items()} == {
        "colors": "critical", "gradients": "critical", "corner_radius": "major", "box_shadow": "major",
        "body_text": "critical", "card_density": "minor", "page_integrity": "critical", "raster": "critical"}
    assert r["card_density"]["max_cards_per_page"] == 16 and r["card_density"]["count"] == "semantic"
    assert r["body_text"]["min_px"] == 14 and r["corner_radius"]["max_px"] == 4
    assert r["box_shadow"]["max_per_page"] == 0
    assert set(prof["severity_model"]) == set(R.SEVERITIES) and prof["blocking_severities"] == ["critical"]


def test_editorial_candidate_cli_writes_every_artifact(tmp_path):
    from apex_one.apps.cli.main import app

    res = CliRunner().invoke(app, ["editorial", "candidate", str(DEMO), "--out", str(tmp_path / "c")])
    assert res.exit_code == 1 and res.stdout.splitlines()[-1] == "BLOCKED"
    for name in ("final.html", "final.pdf", R.REPORT_NAME, R.SUMMARY_NAME, R.CANDIDATE_NAME, "release_check.json",
                 "content.yaml", "render_mode.json"):
        assert (tmp_path / "c" / name).exists(), name
    dec = json.loads((tmp_path / "c" / "release_check.json").read_text())
    assert dec["candidate"]["stages"]["release_decision"] == "BLOCKED"


def test_invalid_content_stops_at_content_validation(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema_version: 1\nkind: docpage\npages: []\n", encoding="utf-8")
    dec = build_candidate(bad, tmp_path / "c")
    assert dec["candidate"]["failed_stage"] == "content_validation" and dec["overall"] == "BLOCKED"
    assert not (tmp_path / "c" / "final.html").exists() and not (tmp_path / "c" / R.REPORT_NAME).exists()
