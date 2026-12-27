"""The composition engine inside the candidate workflow: compose, then write evidence bound to the printed files."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from apex_one.compute.local.host import host_state
from apex_one.document.composition.engine import Composition, compose, verify
from apex_one.document.composition.measure import Session, css_key
from apex_one.document.composition.memory import DesignMemory
from apex_one.qa.editorial import report as R

ROOT = Path(__file__).resolve().parents[3]


def default_memory() -> Path:
    return Path(os.environ.get("APEX_DESIGN_MEMORY") or ROOT / "var" / "design_memory.sqlite")


def default_cache() -> Path | None:
    """Measured heights by content, stylesheet and browser build; `APEX_LAYOUT_CACHE=off` disables it."""
    v = os.environ.get("APEX_LAYOUT_CACHE")
    return None if v == "off" else Path(v) if v else ROOT / "var" / "layout_cache.sqlite"


def compose_for_candidate(doc: dict[str, Any], profile_id: str, out_dir: Path, memory: Path | None) -> tuple[Composition, Session, str]:
    model, note = None, ""
    if memory and memory.exists():
        try:
            with DesignMemory(memory) as m:
                model = m.active()
        except (sqlite3.DatabaseError, ValueError, KeyError) as e:
            note = f" (design memory not used: {type(e).__name__})"        # a damaged memory never stops a document
    session = Session(out_dir / "work", default_cache())
    try:
        c = compose(doc, profile_id=profile_id, session=session, memory=model)
        session.release()                                                  # one browser at a time: the printer is next
    except BaseException:
        session.close()
        raise
    return c, session, note


def write_evidence(c: Composition, session: Session, out_dir: Path, identity: dict[str, str], qa_profile_sha: str,
                   compat: dict[str, Any] | None = None, learn_into: Path | None = None) -> dict[str, Any]:
    """Re-check the printed files and write the records. Every record names the bytes it describes."""
    before = dict(session.stats)
    try:
        rec = verify(c, out_dir / "final.html", out_dir / "final.pdf", session)
    finally:
        session.close()
    # PDFKit and MuPDF are judged by the renderer-compatibility check of the same files; say what it could look at
    rec["visual_integrity.json"]["engines"].update({
        x["renderer"]["name"].lower(): {"CHECKED": "EVALUATED"}.get(x["status"], "NOT_EVALUATED") for x in (compat or {}).get("comparisons", [])})
    rec["resource_consumption.json"] = {"schema": "apex.composition_resources", "schema_version": 1, "document": c.source.id,
                                        "timing": c.timing, "browser": before, "browser_after_verification": session.stats,
                                        "host": host_state().as_dict()}
    bound = {**identity, "qa_profile_sha256": qa_profile_sha, "chromium_revision": R.chromium_revision(), "stylesheet": css_key()}
    folder = out_dir / R.COMPOSITION_DIR
    folder.mkdir(exist_ok=True)
    for name, body in rec.items():
        (folder / name).write_text(json.dumps({**body, "binding": bound}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if learn_into:
        with DesignMemory(learn_into) as m:
            m.observe(c, source=str(out_dir.name))
    comp = rec["content_completeness.json"]
    return {"status": c.status, "completeness": comp["status"], "pages": len(c.final.layout.pages), "repairs": len(c.repairs),
            "design_memory": c.memory_version, "balance_score": c.final.balance["score"],
            "integrity_findings": len(c.final.integrity["findings"])}
