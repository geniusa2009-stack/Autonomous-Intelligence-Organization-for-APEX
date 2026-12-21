"""Render modes: reference fidelity and production brand validation are separate concerns (DECISIONS.md).

- REFERENCE: may use the unchanged resources of a registered approved reference (its PNG logo, robot, fonts) to
  reproduce that design for visual comparison. Output is stamped and can never be approved, finalised or exported,
  and never touches the brand asset directory, so it cannot satisfy BRAND_ASSETS_VALIDATED.
- PRODUCTION: may use only production-approved brand assets (the imported, VALID brand package) and an approved
  brand typography profile."""

from __future__ import annotations

import json
import re
from enum import Enum
from pathlib import Path

MODE_META = "apex-render-mode"
PDF_KEYWORD_PREFIX = "apex-render-mode="
# any attribute order: HTML that passed through BeautifulSoup (the template-engine path) is written with `content`
# before `name`; the earlier name-first pattern missed it (found 2026-12-21, Berea Brief phase)
_META_TAG = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR = re.compile(r'([a-z-]+)\s*=\s*"([^"]*)"', re.I)


class RenderMode(str, Enum):
    REFERENCE = "reference"
    PRODUCTION = "production"


class ProductionBrandUnavailable(RuntimeError):
    """Production editorial rendering needs VALID brand assets and an approved brand typography profile."""


def html_marker(mode: RenderMode) -> str:
    return f'<meta name="{MODE_META}" content="{mode.value}">'


def html_mode(html_text: str) -> str | None:
    for tag in _META_TAG.findall(html_text):
        attrs = {k.lower(): v for k, v in _ATTR.findall(tag)}
        if attrs.get("name", "").lower() == MODE_META and attrs.get("content"):
            return attrs["content"].lower()
    return None


def pdf_mode(pdf_path: Path) -> str | None:
    import pymupdf

    with pymupdf.open(str(pdf_path)) as doc:
        kw = (doc.metadata or {}).get("keywords") or ""
    for part in kw.split(";"):
        part = part.strip()
        if part.startswith(PDF_KEYWORD_PREFIX):
            return part[len(PDF_KEYWORD_PREFIX):]
    return None


def stamp_pdf(pdf_path: Path, mode: RenderMode) -> None:
    """Record the render mode in the PDF metadata (keywords) so the artifact itself carries it."""
    import pymupdf

    with pymupdf.open(str(pdf_path)) as doc:
        meta = dict(doc.metadata or {})
        meta["keywords"] = f"{PDF_KEYWORD_PREFIX}{mode.value}"
        doc.set_metadata(meta)
        doc.saveIncr() if doc.can_save_incrementally() else doc.save(str(pdf_path) + ".tmp")
    tmp = Path(str(pdf_path) + ".tmp")
    if tmp.exists():
        tmp.replace(pdf_path)


def render_mode_problems(job_dir: Path) -> list[str]:
    """Release-side guard: any job artifact rendered in REFERENCE mode can never be a release candidate, be
    approved, become FINAL or be exported."""
    probs: list[str] = []
    html = job_dir / "final.html"
    if html.exists() and html_mode(html.read_text(encoding="utf-8", errors="ignore")) == RenderMode.REFERENCE.value:
        probs.append("final.html was rendered in REFERENCE mode (approved-reference assets): never releasable")
    pdf = job_dir / "final.pdf"
    if pdf.exists():
        try:
            mode = pdf_mode(pdf)
        except Exception:   # an unreadable PDF is caught by print QA; this guard only looks for the stamp
            mode = None
        if mode == RenderMode.REFERENCE.value:
            probs.append("final.pdf was rendered in REFERENCE mode (approved-reference assets): never releasable")
    side = job_dir / "render_mode.json"
    if side.exists():
        try:
            if json.loads(side.read_text(encoding="utf-8")).get("mode") == RenderMode.REFERENCE.value:
                probs.append("render_mode.json records REFERENCE mode: never releasable")
        except ValueError:
            probs.append("render_mode.json is unreadable")
    return probs
