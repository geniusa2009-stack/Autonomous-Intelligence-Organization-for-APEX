"""Editorial QA as release evidence: operating modes, the machine-readable report bound to one candidate, the human
summary derived from it, evidence verification (stale / missing) and the release-side guard.

Modes (config/editorial_qa_profile.yaml `operating_mode`):
- OFF: QA is not executed; no evidence is required.
- REPORT_ONLY (the default): QA runs completely and its findings are recorded with their real result (a FAIL stays a
  FAIL), but findings never prevent candidate generation, approval or export.
- BLOCKING: findings of a `blocking_severities` severity block the release. Not enabled. A rule whose own
  `operating_mode` is REPORT_ONLY (renderer_compatibility) never blocks, not even then.

Evidence integrity is separate from findings: in every mode except OFF, a candidate whose QA report is missing or no
longer matches its bytes, content, profile or mode has no QA evidence, and that is a release problem."""

from __future__ import annotations

import hashlib
import json
import re
from enum import Enum
from pathlib import Path
from typing import Any

SCHEMA = "apex.editorial_qa_report"
SCHEMA_VERSION = 2                    # 2: `renderer_compatibility` section and its evidence file
REPORT_NAME = "editorial_qa_report.json"
SUMMARY_NAME = "editorial_qa_summary.md"
CANDIDATE_NAME = "candidate.json"
CANDIDATE_KIND = "apex.editorial_candidate"
COMPOSITION_DIR = "composition"            # decision records of an automatically composed candidate
COMPAT_NAME = "renderer_compatibility.json"      # full cross-renderer report, in the candidate's qa/ folder
SEVERITIES = ("critical", "major", "minor", "informational")
RESULT_OF = {"critical": "FAIL", "major": "FAIL", "minor": "WARN", "informational": "INFO"}
EVALUATED_RULES = ("colors", "gradients", "corner_radius", "box_shadow", "body_text", "card_density",
                   "page_integrity", "fonts", "text_integrity", "renderer_compatibility")
# declared in the profile but not measured by evaluate(): reported as such, never silently counted as passing
NOT_EVALUATED = {"raster": "declared; no measurement in evaluate() (the renderer prints vector HTML; not enforced)",
                 "contrast": "candidate rule only: NOT ENFORCED (needs alpha compositing, the rendered background, "
                             "gradient text, a decorative-text exemption and running-text enforcement)"}
# fields that identify one rendered file and so differ between two renders of the same content (Chromium writes a
# creation date into the PDF): everything else in the report is deterministic
PER_RENDER_FIELDS = (("candidate", "pdf_sha256"), ("binding", "digest"))


class QAMode(str, Enum):
    OFF = "OFF"
    REPORT_ONLY = "REPORT_ONLY"
    BLOCKING = "BLOCKING"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str | None:
    return sha256_bytes(p.read_bytes()) if p.exists() else None


def profile_path(path: Path | str | None = None) -> Path:
    if path:
        return Path(path)
    from apex_one.settings import get_settings

    return get_settings().config_dir / "editorial_qa_profile.yaml"


def load_profile_file(path: Path | str | None = None) -> tuple[dict[str, Any], str]:
    """The profile and the sha256 of its exact bytes (any change to rules, severities or mode changes the hash)."""
    import yaml

    p = profile_path(path)
    raw = p.read_bytes()
    prof = yaml.safe_load(raw)
    if prof.get("schema_version") != 1 or "rules" not in prof:
        raise ValueError("editorial_qa_profile.yaml: schema_version 1 with rules required")
    return prof, sha256_bytes(raw)


def configured_mode(path: Path | str | None = None) -> QAMode:
    prof, _ = load_profile_file(path)
    return QAMode(prof.get("operating_mode", "REPORT_ONLY"))


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(report: dict[str, Any]) -> str:
    return sha256_bytes(_canonical({k: v for k, v in report.items() if k != "binding"}))


def chromium_revision() -> str:
    from apex_one.compute.hardware import find_chromium

    for seg in (find_chromium() or "").split("/"):           # never the path itself (it names the user's home)
        m = re.search(r"chrom\w*?[-_](\d+)$", seg)
        if m:
            return m.group(1)
    return "unknown"


def build_report(*, mode: QAMode, profile: dict[str, Any], profile_sha256: str, candidate: dict[str, Any],
                 style_audit: list[dict[str, Any]], geometry: dict[str, Any], rendered_fonts: dict[str, Any],
                 allowed_fonts: set[str], blocked_requests: list[str], renderer: dict[str, Any],
                 text_integrity: list[dict[str, Any]] | None = None,
                 renderer_compatibility: dict[str, Any] | None = None) -> dict[str, Any]:
    from apex_one.qa.editorial import findings as rule_findings

    blocking_sev = set(profile.get("blocking_severities", ["critical"]))
    found = rule_findings(style_audit, geometry, rendered_fonts, allowed_fonts, profile=profile,
                          text_integrity=text_integrity, renderer_compatibility=renderer_compatibility)
    report_only = {r for r, v in profile["rules"].items() if v.get("operating_mode") == QAMode.REPORT_ONLY.value}
    compat = _compat_section(renderer_compatibility)
    # a rule is reported as evaluated only when its measurement exists (never silently counted as passing)
    measured = {"text_integrity": text_integrity is not None and "text_integrity" in profile["rules"],
                "renderer_compatibility": bool(compat and compat["pdfkit_checked"]) and
                "renderer_compatibility" in profile["rules"]}
    evaluated = [r for r in EVALUATED_RULES if measured.get(r, True)]
    not_evaluated = dict(NOT_EVALUATED)
    if "text_integrity" not in evaluated:
        not_evaluated["text_integrity"] = "not measured for this candidate (no text_integrity.js audit)"
    if "renderer_compatibility" not in evaluated:
        not_evaluated["renderer_compatibility"] = (
            "not measured for this candidate" if not compat else "PDFKit was not available: "
            + "; ".join(c["reason"] for c in compat["comparisons"] if c["status"] != "CHECKED"))
    found.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["page"] or "", f["rule"], json.dumps(f["measured"],
                                                                                                         sort_keys=True)))
    for i, f in enumerate(found, 1):
        f["id"] = f"F{i:03d}"
        f["result"] = RESULT_OF[f["severity"]]
        f["would_block_in_blocking_mode"] = f["severity"] in blocking_sev and f["rule"] not in report_only
    counts = {s: sum(1 for f in found if f["severity"] == s) for s in SEVERITIES}
    result = "FAIL" if any(f["result"] == "FAIL" for f in found) else "WARN" if found else "PASS"
    blocking_findings = [f["id"] for f in found if f["would_block_in_blocking_mode"]]
    if mode == QAMode.BLOCKING:
        blocks = bool(blocking_findings)
        effect = (f"BLOCKING — {len(blocking_findings)} finding(s) of a blocking severity" if blocks
                  else "BLOCKING mode — no blocking finding")
    else:
        blocks, effect = False, "NON-BLOCKING — REPORT ONLY"
    sheets = geometry.get("sheets", [])
    pages = []
    for pg, sh in zip(style_audit, sheets or [{}] * len(style_audit)):
        pages.append({"page": pg["index"], "semantic_density": pg.get("semantic"), "density": pg.get("density"),
                      "legacy_density": {"class_cards": pg["cards"], "geometry_boxes": pg.get("boxes", 0)},
                      "small_running_text": len(pg["smallBody"]), "footers": len(sh.get("footers", [])),
                      "robots": len(sh.get("robots", [])), "overflowing": bool(sh.get("overflowing"))})
    report: dict[str, Any] = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION,
        "qa": {"mode": mode.value,
               "profile": {"path": "config/editorial_qa_profile.yaml", "sha256": profile_sha256,
                           "schema_version": profile["schema_version"], "status": profile.get("status")},
               "severity_model": profile.get("severity_model", {}), "blocking_severities": sorted(blocking_sev),
               "rules_evaluated": [{"rule": r, "severity": (profile["rules"]["page_integrity"]["severity"]
                                                            if r == "fonts" else profile["rules"][r]["severity"]),
                                    "threshold": _threshold(profile, r),
                                    **({"operating_mode": "REPORT_ONLY"} if r in report_only else {})}
                                   for r in evaluated],
               "rules_not_evaluated": not_evaluated,
               "contrast": {"status": "candidate_only", "enforced": False}},
        "candidate": candidate,
        "renderer": renderer,
        "measurements": {
            "page_count": len(style_audit),
            "pages": pages,
            "semantic_density_max": max((p["semantic_density"] or 0 for p in pages), default=0),
            "fonts_observed": {k: rendered_fonts[k] for k in sorted(rendered_fonts)},
            "fonts_allowed": sorted(allowed_fonts),
            "geometry": {"overflow_pages": [p["page"] for p in pages if p["overflowing"]],
                         "hidden_text_pages": [sh["index"] for sh in sheets if sh.get("hiddenText")],
                         "chrome_ok_pages": sum(1 for p in pages if p["footers"] == 1 and p["robots"] == 1)},
            "network": {"blocked_requests": len(blocked_requests), "offline": True,
                        "requests": sorted(set(blocked_requests))[:20]},
            "text_integrity": (None if text_integrity is None else
                               {"characters_measured": sum(p["chars"] for p in text_integrity),
                                "semantic_tokens_measured": sum(p.get("tokens", 0) for p in text_integrity),
                                "issues_by_signal": {sig: sum(1 for p in text_integrity for i in p["issues"]
                                                              if i["signal"] == sig)
                                                     for sig in ("word_order", "run_order", "token_order",
                                                                 "detached_punctuation", "bracket_pair", "split_row")}})},
        "renderer_compatibility": compat,
        "findings": found,
        "summary": {"counts": counts, "result": result},
        "disposition": {"mode": mode.value, "qa_result": result, "blocks_release": blocks, "release_effect": effect,
                        "blocking_findings": blocking_findings if mode == QAMode.BLOCKING else []},
    }
    report["binding"] = {"algorithm": "sha256 over the canonical JSON of the report without this field",
                         "digest": _digest(report)}
    return report


def _compat_section(rep: dict[str, Any] | None) -> dict[str, Any] | None:
    """The renderer-compatibility result inside the QA report: a summary per comparison renderer, and the digest of
    the full per-page report (qa/renderer_compatibility.json) that the evidence check recomputes."""
    if rep is None:
        return None
    rows = []
    for c in rep["comparisons"]:
        if c["status"] != "CHECKED":
            rows.append({k: c[k] for k in ("renderer", "status", "reason")})
            continue
        rows.append({"renderer": c["renderer"], "status": c["status"], "pages_checked": c["pages_checked"],
                     "differing_pages": c["differing_pages"], "serious_findings": len(c["serious_findings"]),
                     "tolerated_differences": {
                         "pages": len(c["tolerated_pages"]),
                         "small_regions": sum(p.get("small_regions_tolerated", 0) for p in c["pages"]),
                         "max_pixels_differing_pct": max((p.get("pixels_differing_pct", 0) for p in c["pages"]),
                                                         default=0)}})
    return {"baseline_renderer": rep["baseline"], "comparisons": rows, "pdf_soft_masks": rep["pdf_soft_masks"],
            "pdfkit_checked": any(c["renderer"]["name"] == "pdfkit" and c["status"] == "CHECKED"
                                  for c in rep["comparisons"]),
            "report": f"qa/{COMPAT_NAME}", "report_digest": rep["digest"]}


def _threshold(profile: dict[str, Any], rule: str) -> Any:
    r = profile["rules"]
    return {"colors": {"forbidden": r["colors"]["forbidden"], "families": "navy / blue-grey / silver / white"},
            "gradients": "every stop in the editorial families",
            "corner_radius": {"max_px": r["corner_radius"]["max_px"],
                              "circles_allowed": r["corner_radius"]["circles_allowed"]},
            "box_shadow": {"max_per_page": r["box_shadow"]["max_per_page"]},
            "body_text": {"min_px": r["body_text"]["min_px"]},
            "card_density": {"max_per_page": r["card_density"]["max_cards_per_page"],
                             "count": r["card_density"].get("count", "class_or_geometry")},
            "page_integrity": {"footers": 1, "robots": 1, "overflow": 0, "hidden_text": 0},
            "fonts": "declared faces only, custom (no system fallback)",
            "text_integrity": {"signals": r["text_integrity"]["signals"] if "text_integrity" in r else None},
            "renderer_compatibility": {"tolerances": r.get("renderer_compatibility", {}).get("tolerances")}}[rule]


def write_report(report: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    rp = out_dir / REPORT_NAME
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    sp = out_dir / SUMMARY_NAME
    sp.write_text(summary_markdown(report), encoding="utf-8")
    return rp, sp


def summary_markdown(report: dict[str, Any]) -> str:
    """A concise human summary derived only from the report (so the two cannot disagree)."""
    c, q, d, m = report["candidate"], report["qa"], report["disposition"], report["measurements"]
    n = report["summary"]["counts"]
    lines = [f"# Editorial QA: {c['document_id']}", "",
             f"- QA mode: **{q['mode']}**",
             f"- Release disposition: **{d['release_effect']}** (blocks release: {'YES' if d['blocks_release'] else 'NO'})",
             f"- QA result: **{report['summary']['result']}** ({n['critical']} critical / {n['major']} major / "
             f"{n['minor']} minor / {n['informational']} informational)",
             f"- Candidate: render mode {c['render_mode']}, {c['page_profile']}, {c['page_count']} pages",
             f"- content {c['content_sha256'][:16]} · html {c['compiled_html_sha256'][:16]} · pdf "
             f"{(c['pdf_sha256'] or 'none')[:16]} · profile {q['profile']['sha256'][:16]}",
             f"- Density (semantic units): max {m['semantic_density_max']} per page (limit "
             f"{next(r['threshold']['max_per_page'] for r in q['rules_evaluated'] if r['rule'] == 'card_density')})",
             f"- Fonts: {', '.join(m['fonts_observed']) or 'none'} · overflow pages: "
             f"{m['geometry']['overflow_pages'] or 'none'} · hidden text pages: "
             f"{m['geometry']['hidden_text_pages'] or 'none'} · network requests blocked: "
             f"{m['network']['blocked_requests']}",
             *_compat_lines(report.get("renderer_compatibility")), "",
             "## Findings", ""]
    if report["findings"]:
        lines += ["| id | result | severity | rule | page | measured | threshold | would block in BLOCKING |",
                  "|---|---|---|---|---|---|---|---|"]
        for f in report["findings"]:
            lines.append(f"| {f['id']} | {f['result']} | {f['severity']} | {f['rule']} | {f['page'] or 'document'} | "
                         f"{json.dumps(f['measured'], ensure_ascii=False)} | "
                         f"{json.dumps(f['threshold'], ensure_ascii=False)} | "
                         f"{'yes' if f['would_block_in_blocking_mode'] else 'no'} |")
    else:
        lines.append("None: every evaluated rule PASSES.")
    lines += ["", "## Not enforced", ""] + [f"- {k}: {v}" for k, v in sorted(q["rules_not_evaluated"].items())]
    return "\n".join(lines) + "\n"


def _compat_lines(c: dict[str, Any] | None) -> list[str]:
    if not c:
        return []
    out = []
    for r in c["comparisons"]:
        name = " ".join(r["renderer"][k] for k in ("name", "version", "platform") if k in r["renderer"])
        out.append(f"- PDF in {name}: " + (f"{r['serious_findings']} serious finding(s) on pages "
                                           f"{r['differing_pages'] or 'none'} of {r['pages_checked']}"
                                           if r["status"] == "CHECKED" else f"{r['status']} ({r['reason']})"))
    return out


def _compat_reasons(candidate_dir: Path, rep: dict[str, Any]) -> list[str]:
    """The full renderer-compatibility report is evidence too: missing, altered or replaced makes the QA stale."""
    from apex_one.qa.editorial.renderer_compat import digest

    want = rep.get("renderer_compatibility")
    p = candidate_dir / "qa" / COMPAT_NAME
    if not want:
        return ["no renderer_compatibility evidence in the report"]
    if not p.exists():
        return [f"qa/{COMPAT_NAME} is missing"]
    try:
        full = json.loads(p.read_text(encoding="utf-8"))
        now = digest(full)
    except (ValueError, AttributeError) as e:
        return [f"qa/{COMPAT_NAME} is malformed ({type(e).__name__})"]
    if now != want["report_digest"] or full.get("digest") != now:
        return [f"qa/{COMPAT_NAME} changed after QA ({want['report_digest'][:12]} -> {now[:12]})"]
    return []


def composition_digest(candidate_dir: Path) -> str | None:
    """One hash over the composition records of a candidate (names and bytes); None when there are none."""
    files = sorted((candidate_dir / COMPOSITION_DIR).glob("*.json"))
    return sha256_bytes("\n".join(f"{p.name}:{sha256_file(p)}" for p in files).encode()) if files else None


def verify_evidence(candidate_dir: Path, *, mode: QAMode | None = None,
                    profile: Path | str | None = None) -> dict[str, Any]:
    """Is the QA report evidence for exactly these candidate bytes, content, profile and mode?
    VALID | STALE (with reasons) | MISSING | NOT_REQUIRED (mode OFF)."""
    _, prof_sha = load_profile_file(profile)
    mode = mode or configured_mode(profile)
    if mode == QAMode.OFF:
        return {"status": "NOT_REQUIRED", "mode": mode.value, "reasons": []}
    rp = candidate_dir / REPORT_NAME
    if not rp.exists():
        return {"status": "MISSING", "mode": mode.value, "reasons": [f"no {REPORT_NAME}"]}
    try:
        rep = json.loads(rp.read_text(encoding="utf-8"))
        _required = (rep["qa"]["mode"], rep["qa"]["profile"]["sha256"], rep["candidate"]["content_sha256"],
                     rep["summary"]["counts"], rep["summary"]["result"], rep["disposition"]["blocks_release"])
    except (ValueError, KeyError, TypeError) as e:
        return {"status": "STALE", "mode": mode.value, "reasons": [f"malformed report ({type(e).__name__})"]}
    reasons = []
    if rep.get("schema") != SCHEMA or rep.get("schema_version") != SCHEMA_VERSION:
        reasons.append("unknown report schema")
    if rep.get("binding", {}).get("digest") != _digest(rep):
        reasons.append("report altered after it was written (binding digest mismatch)")
    if rep["qa"]["mode"] != mode.value:
        reasons.append(f"QA mode changed ({rep['qa']['mode']} -> {mode.value})")
    if rep["qa"]["profile"]["sha256"] != prof_sha:
        reasons.append(f"QA profile changed ({rep['qa']['profile']['sha256'][:12]} -> {prof_sha[:12]})")
    c = rep["candidate"]
    for name, key in (("content.yaml", "content_sha256"), ("final.html", "compiled_html_sha256"),
                      ("final.pdf", "pdf_sha256")):
        now = sha256_file(candidate_dir / name)
        if now != c.get(key):
            reasons.append(f"{name} changed after QA ({str(c.get(key))[:12]} -> {str(now)[:12]})")
    reasons += _compat_reasons(candidate_dir, rep)
    if composition_digest(candidate_dir) != c.get("composition_evidence_sha256"):
        reasons.append("composition evidence changed, added or removed after QA")
    return {"status": "STALE" if reasons else "VALID", "mode": mode.value, "reasons": reasons,
            "counts": rep["summary"]["counts"], "result": rep["summary"]["result"],
            "blocks_release": rep["disposition"]["blocks_release"], "profile_sha256": rep["qa"]["profile"]["sha256"]}


def editorial_qa_problems(job_dir: Path, *, mode: QAMode | None = None, profile: Path | str | None = None) -> list[str]:
    """Release-side guard (release candidate, approval, FINAL export). Only editorial candidates are concerned: a job
    without `candidate.json` of kind apex.editorial_candidate (every legacy job) returns []. Findings never block in
    REPORT_ONLY; missing or stale evidence always does (except OFF); BLOCKING adds blocking findings."""
    cp = job_dir / CANDIDATE_NAME
    if not cp.exists():
        return []
    cand = json.loads(cp.read_text(encoding="utf-8"))
    if cand.get("kind") != CANDIDATE_KIND:
        return []
    probs = []
    if cand.get("failed_stage"):
        probs.append(f"editorial candidate incomplete: failed at {cand['failed_stage']} ({cand.get('error', '')[:160]})")
    ev = verify_evidence(job_dir, mode=mode, profile=profile)
    if ev["status"] in ("MISSING", "STALE") and not cand.get("failed_stage"):
        probs.append(f"editorial QA evidence {ev['status']}: " + "; ".join(ev["reasons"]))
    elif ev["status"] == "VALID" and ev["blocks_release"]:
        probs.append("editorial QA (BLOCKING): " + ", ".join(f"{v} {k}" for k, v in ev["counts"].items() if v))
    return probs


def strip_per_render(report: dict[str, Any]) -> dict[str, Any]:
    """The report without the fields that identify one rendered file (for determinism comparisons)."""
    r = json.loads(json.dumps(report))
    for sec, key in PER_RENDER_FIELDS:
        r.get(sec, {}).pop(key, None)
    return r
