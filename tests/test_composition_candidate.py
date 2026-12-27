"""Composed documents in the candidate workflow: evidence, binding, release boundary, other papers and directions."""

from __future__ import annotations

import json
import shutil

import pytest
import yaml

from apex_one.document.editorial.candidate import build_candidate
from apex_one.qa.editorial import report as R
from tests import composition_corpus as corpus
from tests.conftest import requires_browser

pytestmark = [requires_browser, pytest.mark.browser]
RECORDS = {"composition_plan", "component_decisions", "pagination_decisions", "content_completeness", "visual_balance",
           "visual_integrity", "repair_attempts", "resource_consumption"}


@pytest.fixture(scope="module")
def candidate(tmp_path_factory):
    d = tmp_path_factory.mktemp("composed")
    mp = pytest.MonkeyPatch()
    mp.setenv("APEX_LAYOUT_CACHE", str(d / "cache.sqlite"))
    src = d / "doc.yaml"
    src.write_text(yaml.safe_dump(corpus.finance(1), allow_unicode=True, sort_keys=False), encoding="utf-8")
    dec = build_candidate(src, d / "out", profile_id="A4")
    mp.undo()
    return d / "out", dec


def test_a_composed_candidate_is_complete_and_carries_bound_evidence(candidate):
    out, dec = candidate
    cand = json.loads((out / "candidate.json").read_text())
    assert cand["family"] == "composition" and cand["composition"]["completeness"] == "COMPLETE", cand["composition"]
    recs = {p.stem: json.loads(p.read_text()) for p in (out / "composition").glob("*.json")}
    assert set(recs) == RECORDS
    for r in recs.values():
        assert r["schema_version"] == 1 and r["binding"]["pdf_sha256"] == cand["pdf_sha256"] == R.sha256_file(out / "final.pdf")
    c = recs["content_completeness"]
    assert c["expected"]["atoms"] == c["observed"]["atoms"] == len(c["locations"]) and not c["unverified"]
    assert all(v["pages"] for v in c["locations"].values())
    assert dec["editorial_qa"]["evidence"] == "VALID" and dec["editorial_qa"]["mode"] == "REPORT_ONLY"


def test_composition_opens_no_release_gate(candidate):
    _, dec = candidate
    assert dec["overall"] == "BLOCKED" and any("REFERENCE" in p.upper() for p in dec["candidate"]["problems"])


@pytest.mark.parametrize("how", ["edit", "remove", "add"])
def test_touched_composition_evidence_is_stale(candidate, tmp_path, how):
    out = tmp_path / "copy"
    shutil.copytree(candidate[0], out)
    f = out / "composition" / "content_completeness.json"
    if how == "edit":
        f.write_text(f.read_text().replace("COMPLETE", "INCOMPLETE", 1))
    elif how == "remove":
        f.unlink()
    else:
        (out / "composition" / "extra.json").write_text("{}")
    ev = R.verify_evidence(out)
    assert ev["status"] == "STALE" and any("composition evidence" in r for r in ev["reasons"])


def test_invalid_structured_content_stops_before_anything_is_rendered(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("schema_version: 1\nkind: composition\nid: x\ndocument: {title: t, program_name: t}\nsections:\n- content: [{type: table, columns: [a, b], rows: [[1]]}]\n")
    dec = build_candidate(p, tmp_path / "out")
    assert dec["candidate"]["failed_stage"] == "content_validation" and not (tmp_path / "out" / "final.pdf").exists()
