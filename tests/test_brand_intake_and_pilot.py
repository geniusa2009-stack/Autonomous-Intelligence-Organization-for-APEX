"""Brand-intake preparation (doctor, checksums, the docs/brand-intake workspace), acceptance evidence that survives
a container rebuild, and an end-to-end preflight of REAL_OPPORTUNITY_PILOT.md — test fixtures only, never real
APEX assets or real opportunity evidence."""

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from apex_one.settings import REPO_ROOT, reset_settings_cache
from tests.conftest import requires_browser
from tests.test_ultra import _brand_pkg

WORKSPACE = REPO_ROOT / "docs" / "brand-intake"


@pytest.fixture
def brand_home(tmp_path, monkeypatch):
    from apex_one.release import assets as A

    home = tmp_path / "home"
    for d in ("config", "voice", "apex_one/assets"):
        shutil.copytree(REPO_ROOT / d, home / d)
    (home / "assets" / "apex").mkdir(parents=True)
    monkeypatch.setenv("APEX_HOME", str(home))
    reset_settings_cache()
    A._CACHE.clear()
    return home


def _cli(*args):
    from apex_one.apps.cli.main import app

    return CliRunner().invoke(app, list(args))


def _strip_checksums(pkg: Path) -> None:
    text = (pkg / "manifest.yaml").read_text()
    (pkg / "manifest.yaml").write_text(text[:text.index("checksums:")])


# ---------------------------------------------------------------- Phase 6: checksum workflow

def test_checksum_workflow_generate_paste_dry_run_then_byte_change_and_unlisted_file_fail(brand_home, tmp_path):
    from apex_one.release import assets as A

    pkg = _brand_pkg(tmp_path / "pkg")
    _strip_checksums(pkg)
    first, second = _cli("brand", "checksums", str(pkg)), _cli("brand", "checksums", str(pkg))
    assert first.exit_code == 0 and first.stdout == second.stdout          # deterministic
    block = yaml.safe_load(first.stdout)["checksums"]
    assert set(block) == {"logo", "logo_on_dark", "robot", "font:Readex Pro", "licence:Readex Pro", "usage_rules"}
    assert block["robot"] == hashlib.sha256((pkg / "mascot" / "robot.svg").read_bytes()).hexdigest()
    (pkg / "manifest.yaml").write_text((pkg / "manifest.yaml").read_text() + first.stdout)   # 2. pasted
    assert _cli("brand", "doctor", str(pkg)).stdout.startswith("READY_FOR_IMPORT")
    dry = A.import_brand(pkg, dry_run=True)                                  # 3. dry run succeeds
    assert dry["problems"] == [] and not (brand_home / "assets" / "apex" / "logo.svg").exists()
    robot = pkg / "mascot" / "robot.svg"                                     # 4. one byte changed
    good = robot.read_bytes()
    robot.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
    res = _cli("brand", "doctor", str(pkg))
    assert res.exit_code == 1 and "NOT_READY_FOR_IMPORT" in res.stdout and "checksum mismatch for robot" in res.stdout
    assert any("checksum mismatch for robot" in p for p in A.import_brand(pkg, dry_run=True)["problems"])
    robot.write_bytes(good)
    (pkg / "logo" / "logo-v2-draft.svg").write_text(robot.read_text())     # 5. an unlisted file
    res = _cli("brand", "doctor", str(pkg))
    assert res.exit_code == 1 and "unlisted file logo/logo-v2-draft.svg" in res.stdout


# ---------------------------------------------------------------- Phase 5: doctor = importer's rules, non-mutating

@pytest.mark.parametrize("breakage, expect", [
    ("duplicate_key", "duplicate key"), ("version", "schema_version"), ("marker", "REPLACE_WITH_VERIFIED_VALUE"),
    ("same_file_two_roles", "several roles"), ("png", "unsupported file type"), ("background", "not in palette"),
    ("wrong_brand", "brand must be 'APEX'"), ("template_rules", "still the template"), ("bad_colour", "#RRGGBB"),
    ("not_yaml", "not valid YAML")])
def test_doctor_reports_and_import_rejects(brand_home, tmp_path, breakage, expect):
    from apex_one.release import assets as A

    pkg = _brand_pkg(tmp_path / "pkg")
    man = pkg / "manifest.yaml"
    text = man.read_text()
    if breakage == "duplicate_key":
        text += "approved_by: Someone Else\n"
    elif breakage == "version":
        text = text.replace("schema_version: 1", "schema_version: 2")
    elif breakage == "marker":
        text = text.replace("approved_by: Director", "approved_by: REPLACE_WITH_VERIFIED_VALUE")
    elif breakage == "same_file_two_roles":
        text += "files: {logo: logo/logo.svg, logo_on_dark: logo/logo.svg}\n"
    elif breakage == "png":
        (pkg / "logo" / "logo.png").write_bytes(b"\x89PNG\r\n")
    elif breakage == "background":
        text = text.replace("allowed_backgrounds: [white, navy_900]", "allowed_backgrounds: [white, purple]")
    elif breakage == "wrong_brand":
        text += "brand: Not APEX\n"
    elif breakage == "template_rules":
        (pkg / "usage_rules.md").write_text((WORKSPACE / "usage_rules.example.md").read_text())
    elif breakage == "bad_colour":
        text = text.replace("white: '#FFFFFF'", "white: white")
    elif breakage == "not_yaml":
        text = "palette: [unclosed\n"
    man.write_text(text)
    before = sorted((brand_home / "assets" / "apex").rglob("*"))
    res = _cli("brand", "doctor", str(pkg))
    assert res.exit_code == 1 and res.stdout.startswith("NOT_READY_FOR_IMPORT") and expect in res.stdout, res.stdout
    assert sorted((brand_home / "assets" / "apex").rglob("*")) == before          # doctor installs nothing
    rep = A.import_brand(pkg)                                                       # the importer agrees
    assert not rep["installed"] and any(expect in p for p in rep["problems"])


def test_doctor_is_never_weaker_than_import(brand_home, tmp_path):
    from apex_one.release import assets as A

    good = _brand_pkg(tmp_path / "good")
    assert A.doctor(good)["status"] == "READY_FOR_IMPORT" and A.import_brand(good, dry_run=True)["problems"] == []
    for bad in (_brand_pkg(tmp_path / "ph", placeholder_logo=True), _brand_pkg(tmp_path / "nr", missing_robot=True)):
        assert A.doctor(bad)["status"] == "NOT_READY_FOR_IMPORT" and A.import_brand(bad, dry_run=True)["problems"]
    link = _brand_pkg(tmp_path / "link")
    (link / "mascot" / "robot.svg").unlink()
    os.symlink(link / "logo" / "logo.svg", link / "mascot" / "robot.svg")
    assert "unsafe paths" in A.doctor(link)["groups"]


# ---------------------------------------------------------------- Phase 2: the workspace can never be imported

def test_intake_workspace_holds_no_importable_asset_and_never_validates(tmp_path):
    from apex_one.release import assets as A

    assert not [p for p in WORKSPACE.rglob("*") if p.suffix.lower() in (".svg", ".woff2", ".woff", ".ttf", ".otf")]
    assert not (WORKSPACE / "manifest.yaml").exists() and not (WORKSPACE / "brand.yaml").exists()
    assert A.doctor(WORKSPACE)["status"] == "NOT_READY_FOR_IMPORT"
    careless = tmp_path / "careless"                       # someone copies the templates in as they are
    careless.mkdir()
    shutil.copy(WORKSPACE / "manifest.example.yaml", careless / "manifest.yaml")
    shutil.copy(WORKSPACE / "usage_rules.example.md", careless / "usage_rules.md")
    probs = [p for g in A.doctor(careless)["groups"].values() for p in g]
    assert any("REPLACE_WITH_VERIFIED_VALUE" in p for p in probs) and any("still the template" in p for p in probs)


def test_manifest_example_uses_exactly_the_fields_the_importer_reads():
    from apex_one.release.assets import load_manifest

    ex = load_manifest(WORKSPACE / "manifest.example.yaml")
    contract = yaml.safe_load((REPO_ROOT / "config" / "asset_contract.yaml").read_text())
    required = set(contract["required"]["brand_manifest"]["required_keys"])
    optional = {"schema_version", "brand", "package_version", "files"}
    assert required <= set(ex) and set(ex) <= required | optional
    assert set(ex["files"]) <= {"logo", "logo_on_dark", "robot", "watermark"}
    assert set(ex["usage"]) == {"min_logo_width_px", "clear_space_ratio", "allowed_backgrounds"}


# ---------------------------------------------------------------- acceptance evidence survives a rebuild

def test_load_acceptance_reads_committed_evidence_when_artifacts_are_gone(monkeypatch, tmp_path):
    from apex_one.lab import blockers as B

    ok, ev = B.probe_load_test_passed()            # the test artifacts dir is empty: the committed record decides
    assert ok and "docs/evidence/load_test_report.json" in ev and "transcribed" in ev
    rec = json.loads((REPO_ROOT / "docs" / "evidence" / "load_test_report.json").read_text())
    assert rec["provenance"]["kind"] == "transcribed" and len(rec["scenarios"]) == 10
    live = B._bench() / "load_test"
    live.mkdir(parents=True)
    (live / "report.json").write_text(json.dumps({"verdict": "FAIL", "real_model": True, "scenarios": []}))
    assert B.probe_load_test_passed()[0] is False   # a live artifact, when present, always wins


# ---------------------------------------------------------------- Phase 9: REAL_OPPORTUNITY_PILOT.md, end to end

@requires_browser
def test_pilot_workflow_end_to_end_with_test_fixtures(brand_home, tmp_path):
    """Pilot steps 2–12 with a TEST brand and a TEST evidence pack (reserved .invalid domains): reaches release
    candidate, authenticated approval bound to the artifact hash, FINAL, release verify and FINAL export — and still
    never counts as a real opportunity."""
    from apex_one.core.auth import create_approver
    from apex_one.core.governor.runner import JobRunner
    from apex_one.lab.blockers import probe_real_job_release_candidate
    from apex_one.release import assets as A
    from apex_one.research.evidence_pack import run
    from tests.test_evidence_pack import _test_pack

    assert A.import_brand(_brand_pkg(tmp_path / "brandpkg"))["installed"]
    A._CACHE.clear()
    assert _cli("brand", "validate").exit_code == 0
    rep = run(_test_pack(tmp_path / "pack"), quality="draft")
    assert rep["status"] == "RELEASE_CANDIDATE" and rep["stages"]["release_candidate"] is True
    assert rep["counts_as_real_opportunity"] is False
    r = JobRunner.load(rep["job_id"])
    sha = hashlib.sha256((r.ws.root / "final.pdf").read_bytes()).hexdigest()
    tok = create_approver("Pilot Approver")
    res = _cli("approve", rep["job_id"], "--token", tok, "--artifact-sha256", sha, "--notes", "pilot preflight")
    assert res.exit_code == 0, res.stdout
    assert JobRunner.load(rep["job_id"]).job.status.value == "FINAL"
    assert _cli("release", "verify", rep["job_id"]).exit_code == 0
    exp = _cli("release", "export", rep["job_id"], "--out", str(tmp_path / "rel.zip"))
    assert exp.exit_code == 0 and (tmp_path / "rel.zip.sha256").exists()
    assert probe_real_job_release_candidate()[0] is False        # a test pack never satisfies the real-pilot gate
