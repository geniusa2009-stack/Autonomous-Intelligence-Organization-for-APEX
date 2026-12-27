"""The editorial release-candidate flow: content → release evidence → release decision, in one fixed order.

    content validation → field binding → compile → render → geometry / font / chrome analysis → editorial QA
    → release evidence → release decision

A candidate is a workspace directory laid out like a governor job's release artifacts (final.html, final.pdf,
render_mode.json) plus `content.yaml` (the exact content bytes), `candidate.json` (identity and stage record),
`editorial_qa_report.json` + `editorial_qa_summary.md` (QA evidence bound to those bytes) and `release_check.json`
(the decision). The release-side guards of `apex_one.release` (`render_mode_problems`, `editorial_qa_problems`,
`approval_binding_problems`) read the same workspace, so a reference candidate stays unreleasable and stale QA
evidence is caught wherever the candidate is evaluated.

The renderers are called exactly as the reference reproductions call them: candidate generation never changes the
compiled HTML or PDF of any document."""

from __future__ import annotations

import json
import platform
import shutil
from importlib.metadata import version as pkg_version
from pathlib import Path
from typing import Any

import yaml

from apex_one.document.editorial.modes import ProductionBrandUnavailable, RenderMode, render_mode_problems
from apex_one.document.editorial.text_layout import TextLayout
from apex_one.document.page_profiles import get_profile
from apex_one.qa.editorial import report as R

STAGES = ("content_validation", "field_binding", "compile", "render", "analysis", "editorial_qa", "release_evidence",
          "release_decision")
PRODUCTION_GATES = {"BRAND_ASSETS_VALIDATED": "brand assets", "AUTHORIZED_APPROVER_CONFIGURED": "authorized approver",
                    "REAL_OPPORTUNITY_VALIDATED": "real opportunity"}


class CandidateError(RuntimeError):
    def __init__(self, stage: str, message: str):
        super().__init__(f"{stage}: {message}")
        self.stage = stage


def _family(doc: dict[str, Any]) -> str:
    if doc.get("kind") in ("docpage", "composition"):
        return doc["kind"]
    if isinstance(doc.get("document"), dict) and "stylesheet" in doc["document"]:
        return "guide"
    raise CandidateError("content_validation", "content is neither a template-engine guide (document.stylesheet) "
                                               "nor a DocPage (kind: docpage) nor structured content (kind: composition)")


def _document_id(doc: dict[str, Any], family: str) -> str:
    return str(doc["document"]["id"] if family == "docpage" else doc.get("id") or "")


def load_content(path: Path) -> tuple[bytes, dict[str, Any], str]:
    """Stage 1: the content must parse and pass its family's schema validation before anything is compiled."""
    from apex_one.document.editorial.docpage_document import validate_docpage
    from apex_one.document.editorial.guide_document import validate_guide

    def validate_composition(d: dict[str, Any]) -> None:
        from apex_one.document.composition.model import load_source

        load_source(d)

    raw = path.read_bytes()
    try:
        doc = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        raise CandidateError("content_validation", f"not YAML: {e}") from e
    if not isinstance(doc, dict):
        raise CandidateError("content_validation", "content must be a mapping")
    family = _family(doc)
    try:
        {"docpage": validate_docpage, "guide": validate_guide, "composition": validate_composition}[family](doc)
    except ValueError as e:
        raise CandidateError("content_validation", str(e)) from e
    if not _document_id(doc, family):
        raise CandidateError("content_validation", "document id required")
    return raw, doc, family


def _allowed_fonts(family: str) -> set[str]:
    from apex_one.document.editorial import reference_assets as ra
    from apex_one.document.editorial.docpage_document import DOCPAGE_FONT_KEYS
    from apex_one.document.editorial.render import GUIDE_FONT_KEYS

    keys = DOCPAGE_FONT_KEYS if family == "docpage" else GUIDE_FONT_KEYS
    # Chromium's rendered-font audit reports the font file's own (platform) family, flagged custom when it came from
    # the declared @font-face: "APEX Ref DejaVu Sans" renders as "DejaVu Sans" (the set every reproduction test uses)
    return {ra.REFERENCE_FONTS[k].family.removeprefix("APEX Ref ") for k in keys}


def _write_json(p: Path, obj: Any) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")   # stage order kept


def candidate_text_layout(raw: bytes, doc: dict[str, Any]) -> TextLayout:
    """COHERENT for every new document. Only the committed content of an approved reference, byte for byte, keeps the
    approved engine's layout: a new document started from a copy of one still carries its `source` block, so the
    block alone proves nothing here."""
    from apex_one.document.editorial.guide_document import CONTENT_DIR
    from apex_one.document.editorial.text_layout import text_layout_for

    committed = any(raw == p.read_bytes() for p in CONTENT_DIR.glob("*.yaml"))
    return text_layout_for(doc) if committed else TextLayout.COHERENT


def build_candidate(content: Path, out_dir: Path, *, profile_id: str = "LETTER",
                    render_mode: RenderMode = RenderMode.REFERENCE, qa_mode: R.QAMode | None = None,
                    qa_profile: Path | str | None = None, design_memory: Path | None = None,
                    learn: bool = False) -> dict[str, Any]:
    """Run the whole candidate flow and return the release decision (also written to release_check.json).
    A failing stage stops the flow: nothing after it runs (QA never sees partially compiled content), the failure
    is recorded in candidate.json and the decision is BLOCKED. REPORT_ONLY QA findings never stop it.

    Structured content (`kind: composition`) is planned, paginated, checked and repaired first
    (`apex_one.document.composition`), then takes the same stages as a guide; its decision records are written to
    `composition/` and bound into the QA report. `design_memory`: database whose *active* learned state may order valid
    components; `learn`: also store this composition as an observation."""
    from apex_one.document.editorial.fields import FieldBindingError, validate_fields
    from apex_one.document.editorial.render import build_docpage_html, build_guide_html, render_html_to_pdf
    from apex_one.qa.editorial.renderer_compat import build_compat_report

    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in (R.REPORT_NAME, R.SUMMARY_NAME, "final.html", "final.pdf", "release_check.json"):
        (out_dir / stale).unlink(missing_ok=True)              # a rerun never leaves evidence of an earlier run
    for stale in (out_dir / R.COMPOSITION_DIR).glob("*.json"):
        stale.unlink()
    prof, prof_sha = R.load_profile_file(qa_profile)
    mode = qa_mode or R.QAMode(prof.get("operating_mode", "REPORT_ONLY"))
    profile = get_profile(profile_id)
    cand: dict[str, Any] = {"kind": R.CANDIDATE_KIND, "schema_version": 1, "render_mode": render_mode.value,
                            "page_profile": profile.id, "qa_mode": mode.value, "stages": {}}
    done = cand["stages"]

    def fail(stage: str, msg: str) -> dict[str, Any]:
        cand.update(failed_stage=stage, error=msg)
        _write_json(out_dir / R.CANDIDATE_NAME, cand)
        return release_decision(out_dir, qa_profile=qa_profile, mode=mode)

    try:
        raw, doc, family = load_content(content)
    except CandidateError as e:
        return fail(e.stage, str(e))
    (out_dir / "content.yaml").write_bytes(raw)
    doc_id = _document_id(doc, family)
    cand.update(document_id=doc_id, family=family, content_sha256=R.sha256_bytes(raw),
                revision=str(doc.get("revision") or R.sha256_bytes(raw)[:16]))
    done["content_validation"] = "ok"
    if family == "guide":
        try:
            validate_fields(doc["document"].get("fields") or {})
        except FieldBindingError as e:
            return fail("field_binding", str(e))
        done["field_binding"] = f"{len(doc['document'].get('fields') or {})} fields declared"
    else:
        done["field_binding"] = "not applicable (DocPage content has no data-fields)"
    composed = session = None
    if family == "composition":
        from apex_one.document.composition.workflow import compose_for_candidate

        try:
            composed, session, note = compose_for_candidate(doc, profile.id, out_dir, design_memory)
        except (ValueError, RuntimeError, OSError) as e:
            return fail("composition", f"{type(e).__name__}: {e}")
        doc = composed.doc
        done["composition"] = f"{composed.status}: {len(composed.final.layout.pages)} pages, {len(composed.repairs)} repair attempts{note}"
    try:
        layout = candidate_text_layout(raw, doc)
        cand["silver_text"] = "solid (PDF-safe)" if layout == TextLayout.COHERENT else "approved gradient"
        if family == "docpage":
            html_tmp = build_docpage_html(doc_id, out_dir, profile=profile, mode=render_mode, doc=doc,
                                          text_layout=layout)
            cand["text_layout"] = "not applicable (DocPage content isolates its own runs)"
        else:
            html_tmp = build_guide_html(doc_id, out_dir, profile=profile, mode=render_mode, doc=doc,
                                        text_layout=layout)
            cand["text_layout"] = layout.value
    except FieldBindingError as e:
        return fail("field_binding", str(e))
    except ProductionBrandUnavailable as e:
        return fail("compile", f"production rendering refused: {e}")
    html = out_dir / "final.html"
    shutil.move(html_tmp, html)
    cand["compiled_html_sha256"] = R.sha256_file(html)
    done["compile"] = "ok"
    try:
        res = render_html_to_pdf(html, out_dir / "final.pdf", profile, method="zoom", mode=render_mode)
    except Exception as e:                                       # font / image load failures refuse to print
        return fail("render", f"{type(e).__name__}: {e}")
    _write_json(out_dir / "render_mode.json", {"mode": render_mode.value, "profile": profile.id, "method": "zoom",
                                               "document": doc_id})
    cand["pdf_sha256"] = R.sha256_file(out_dir / "final.pdf")
    cand["page_count"] = len(res.style_audit)
    done["render"] = "ok"
    (out_dir / "qa").mkdir(exist_ok=True)
    (out_dir / "qa" / R.COMPAT_NAME).unlink(missing_ok=True)
    _write_json(out_dir / "qa" / "geometry.json", res.geometry)
    _write_json(out_dir / "qa" / "style_audit.json", res.style_audit)
    _write_json(out_dir / "qa" / "rendered_fonts.json", res.rendered_fonts)
    _write_json(out_dir / "qa" / "text_integrity.json", res.text_integrity)
    done["analysis"] = "ok"
    # the finished PDF in other PDF engines (PDFKit, MuPDF) against Chromium's own picture of the same HTML
    compat = None if mode == R.QAMode.OFF else build_compat_report(html, out_dir / "final.pdf", profile.viewport_px)
    if composed is not None:
        from apex_one.document.composition.workflow import write_evidence

        cand["composition"] = write_evidence(composed, session, out_dir, {k: cand[k] for k in (
            "content_sha256", "compiled_html_sha256", "pdf_sha256")}, prof_sha, compat, design_memory if learn else None)
    if mode == R.QAMode.OFF:
        done["editorial_qa"] = "not executed (mode OFF)"
    else:
        identity = {k: cand[k] for k in ("document_id", "family", "revision", "render_mode", "page_profile",
                                         "page_count", "content_sha256", "compiled_html_sha256", "pdf_sha256")}
        if composed is not None:
            identity["composition_evidence_sha256"] = R.composition_digest(out_dir)
        renderer = {"engine": "chromium", "chromium_revision": R.chromium_revision(),
                    "playwright": pkg_version("playwright"), "python": platform.python_version(), "method": "zoom"}
        _write_json(out_dir / "qa" / R.COMPAT_NAME, compat)
        rep = R.build_report(mode=mode, profile=prof, profile_sha256=prof_sha, candidate=identity,
                             style_audit=res.style_audit, geometry=res.geometry, rendered_fonts=res.rendered_fonts,
                             allowed_fonts=_allowed_fonts(family), blocked_requests=res.blocked_requests,
                             renderer=renderer, text_integrity=res.text_integrity, renderer_compatibility=compat)
        R.write_report(rep, out_dir)
        cand["qa_report_sha256"] = R.sha256_file(out_dir / R.REPORT_NAME)
        done["editorial_qa"] = f"{rep['summary']['result']} ({rep['disposition']['release_effect']})"
    done["release_evidence"] = "ok"
    _write_json(out_dir / R.CANDIDATE_NAME, cand)
    return release_decision(out_dir, qa_profile=qa_profile, mode=mode)


def production_gates() -> dict[str, str]:
    """The three production gates, read from the live maturity probe (the same source as `apex-one release check`).
    Editorial QA cannot set any of them."""
    from apex_one.lab.blockers import maturity

    mat = maturity()
    return {g: mat[g]["status"] for g in PRODUCTION_GATES}


def release_decision(candidate_dir: Path, *, qa_profile: Path | str | None = None, mode: R.QAMode | None = None,
                     gates: dict[str, str] | None = None, write: bool = True) -> dict[str, Any]:
    """Stage 8. Candidate problems, editorial QA and the production gates are kept as separate reasons; any one of
    them blocks. REPORT_ONLY QA findings are never a reason."""
    from apex_one.release import secret_scan

    mode = mode or R.configured_mode(qa_profile)
    cp = candidate_dir / R.CANDIDATE_NAME
    cand = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    ev = R.verify_evidence(candidate_dir, mode=mode, profile=qa_profile) if not cand.get("failed_stage") else \
        {"status": "NOT_PRODUCED", "mode": mode.value, "reasons": [f"candidate failed at {cand['failed_stage']}"]}
    qa_probs = R.editorial_qa_problems(candidate_dir, mode=mode, profile=qa_profile)
    cand_probs = render_mode_problems(candidate_dir)
    if cand.get("failed_stage"):          # reported once, as a candidate problem: QA was never produced
        cand_probs.insert(0, next(p for p in qa_probs if p.startswith("editorial candidate incomplete")))
        qa_probs = [p for p in qa_probs if not p.startswith("editorial candidate incomplete")]
    if not cp.exists():
        cand_probs.append(f"no {R.CANDIDATE_NAME}: not an editorial candidate")
    cand_probs += [f"secret-like content in {p}" for p in secret_scan(candidate_dir)]
    gates = gates if gates is not None else production_gates()
    gate_probs = [f"{g}: {s}" for g, s in gates.items() if s != "YES"]
    dec = {"candidate": {"document_id": cand.get("document_id"), "render_mode": cand.get("render_mode"),
                         "failed_stage": cand.get("failed_stage"), "error": cand.get("error"),
                         "stages": cand.get("stages", {}), "problems": cand_probs},
           "editorial_qa": {"mode": mode.value, "evidence": ev["status"], "evidence_reasons": ev["reasons"],
                            "profile_sha256": ev.get("profile_sha256"), "counts": ev.get("counts"),
                            "result": ev.get("result"), "blocking": bool(qa_probs), "problems": qa_probs},
           "production_gates": gates,
           "overall": "BLOCKED" if (cand_probs or qa_probs or gate_probs) else "READY"}
    if write and cp.exists():
        cand = json.loads(cp.read_text(encoding="utf-8"))
        cand["stages"]["release_decision"] = dec["overall"]
        _write_json(cp, cand)
        dec["candidate"]["stages"] = cand["stages"]
        _write_json(candidate_dir / "release_check.json", dec)
    return dec


def format_decision(dec: dict[str, Any]) -> list[str]:
    q, c = dec["editorial_qa"], dec["candidate"]
    n = q["counts"] or {}
    yn = {"YES": "YES", "NO": "NO", "PARTIAL": "PARTIAL"}
    out = ["Candidate:", f"* document: {c['document_id']}", f"* render mode: {c['render_mode']}"]
    if c["failed_stage"]:
        out.append(f"* failed stage: {c['failed_stage']} — {c['error']}")
    out += [f"* problem: {p}" for p in c["problems"]] or ["* problems: none"]
    out += ["", "Editorial QA:", f"* mode: {q['mode']}",
            f"* profile: {(q['profile_sha256'] or 'n/a')[:16]}",
            (f"* findings: {n.get('critical', 0)} critical / {n.get('major', 0)} major / {n.get('minor', 0)} minor"
             f" ({q['result']})" if q["counts"] is not None else "* findings: none recorded"),
            f"* candidate evidence: {q['evidence']}" + (f" ({'; '.join(q['evidence_reasons'])})"
                                                         if q["evidence_reasons"] else ""),
            f"* blocking: {'YES' if q['blocking'] else 'NO'}"]
    out += [f"* problem: {p}" for p in q["problems"]]
    out += ["", "Production gates:"] + [f"* {PRODUCTION_GATES[g]}: {yn.get(s, s)}" for g, s in
                                        dec["production_gates"].items()]
    out += ["", "Overall:", dec["overall"]]
    return out
