"""`DocPage` documents (Opportunity Spotlight, React-source variant): structured pages → one deterministic HTML file.

The approved TGS / FLEX PDFs were printed from the design system's React `DocPage` (components/document/DocPage.jsx):
the same chrome the approved Directory uses (watermark, cover logo or running header, page label, PeakFooter + robot),
which `components.editorial_page` already reproduces pixel-exactly. This module adds what the Spotlights need on top:
RTL pages (the page font becomes the Arabic stack), the `NN / NN` page label, and the design-system custom properties
the inline styles refer to. No React, Babel, runtime script or network resource is involved: the output is static
HTML + CSS printed by Chromium.

Content lives in content/<name>.yaml (written by scripts/migrate_react_reference.py), blocks in docpage_blocks.py."""

from __future__ import annotations

from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any

import yaml

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.components import PageAssets, editorial_css, editorial_page
from apex_one.document.editorial.docpage_blocks import render_block
from apex_one.document.editorial.modes import RenderMode, html_marker
from apex_one.document.editorial.pdf_safe import pdf_safe_silver
from apex_one.document.editorial.text_layout import TextLayout, text_layout_for
from apex_one.document.editorial.tokens import EditorialTokens
from apex_one.document.page_profiles import PageProfile

CONTENT_DIR = Path(__file__).parent / "content"
DOCPAGE_FONT_KEYS = ("latin-400", "latin-700", "arabic")
VARIANTS = ("first", "continuation")
SIGNATURES = ("dome", "none")

# Design-system custom properties the approved inline styles use (pinned tokens/colors.css), never re-valued here.
DS_PROPERTIES = {
    "--apex-accent-silver-on-navy": "#dfe2e6",
    "--apex-grad-silver-text": "linear-gradient(100deg,#c4c6ca 0%,#f4f6fa 38%,#b9bfc9 64%,#e4e6ea 100%)",
}


@lru_cache(maxsize=4)
def load_docpage(name: str) -> dict[str, Any]:
    doc = yaml.safe_load((CONTENT_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    validate_docpage(doc)
    return doc


def validate_docpage(doc: dict[str, Any]) -> None:
    if doc.get("schema_version") != 1 or doc.get("kind") != "docpage" or not doc.get("pages"):
        raise ValueError("DocPage content: schema_version 1, kind docpage and at least one page required")
    meta = doc["document"]
    for key in ("id", "title", "program_name", "brand"):
        if not meta.get(key):
            raise ValueError(f"DocPage content: document.{key} required")
    if meta.get("signature", "dome") not in SIGNATURES:
        raise ValueError(f"unknown signature {meta.get('signature')!r}")
    for i, p in enumerate(doc["pages"], 1):
        if p.get("variant") not in VARIANTS:
            raise ValueError(f"page {i}: unknown variant {p.get('variant')!r}")
        if p.get("dir", "ltr") not in ("ltr", "rtl"):
            raise ValueError(f"page {i}: dir must be ltr or rtl")
        if not p.get("blocks"):
            raise ValueError(f"page {i}: no blocks")
    if doc["pages"][0]["variant"] != "first" or any(p["variant"] == "first" for p in doc["pages"][1:]):
        raise ValueError("DocPage content: exactly the first page uses the `first` variant")


def docpage_font_faces(font_dir: str = "fonts") -> str:
    """Reference typography with unique family names (no installed font can stand in) and no generic fallback: a
    missing face fails the font gate instead of substituting. Same stacks as the design system's
    --font-doc / --font-doc-latin / --font-doc-arabic, minus the never-rendered Sora and generic families."""
    faces = []
    for key in DOCPAGE_FONT_KEYS:
        rf = ra.REFERENCE_FONTS[key]
        faces.append(f"@font-face{{font-family:'{rf.family}';font-weight:{rf.weight};font-style:normal;"
                     f"font-display:block;src:url('{font_dir}/{rf.filename}') format('truetype')}}")
    lat, ar = ra.REFERENCE_FONTS["latin-400"].family, ra.REFERENCE_FONTS["arabic"].family
    ds = "".join(f"{k}:{v};" for k, v in DS_PROPERTIES.items())
    return ("\n".join(faces) +
            f"\n:root{{--ed-font-doc:'{lat}','{ar}';--ed-font-latin:'{lat}';--ed-font-doc-arabic:'{ar}','{lat}';"
            f"--font-doc-latin:'{lat}';{ds}}}")


def docpage_css(tokens: EditorialTokens, profile: PageProfile, font_faces: str) -> str:
    # DocPage: an RTL page takes the Arabic stack (fontFamily: dir === "rtl" ? --font-doc-arabic : --font-doc).
    # Page frame of the approved print: the dc-runtime's FULL_PAGE_CSS (html,body{height:100%}) and the source's print
    # rule (html,body{background:#fff}). The body box paints one extra, invisible full-page white fill on page 1;
    # it is reproduced so the PDF structure (vector paths per page) matches the reference too.
    return (editorial_css(tokens, profile, "zoom", font_faces) +
            '.ed-page[dir="rtl"]{font-family:var(--ed-font-doc-arabic)}\n'
            "html,body{height:100%}body{background:#fff}\n")


def compose_docpage(doc: dict[str, Any], tokens: EditorialTokens, profile: PageProfile, assets: PageAssets, *,
                    mode: RenderMode, font_faces: str | None = None, text_layout: TextLayout | None = None) -> str:
    meta = doc["document"]
    total = len(doc["pages"])
    sections = []
    for i, p in enumerate(doc["pages"], 1):
        body = "".join(render_block(b) for b in p["blocks"])
        sections.append(editorial_page(index=i, variant=p["variant"], body=body, tokens=tokens, assets=assets,
                                       running_header=meta["program_name"], brand=meta["brand"],
                                       page_number=(i, total) if meta.get("page_numbers", True) else None,
                                       dir_=p.get("dir", "ltr"), watermark=p.get("watermark", True),
                                       signature=p.get("signature", meta.get("signature", "dome"))))
    css = docpage_css(tokens, profile, font_faces if font_faces is not None else docpage_font_faces())
    lang = f' lang="{escape(meta["lang"])}"' if meta.get("lang") else ""   # the approved TGS source sets none
    html = (f'<!DOCTYPE html><html{lang}><head><meta charset="utf-8">{html_marker(mode)}'
            f'<meta name="apex-page-profile" content="{profile.id}"><meta name="apex-scaling" content="zoom">'
            f'<title>{escape(meta["title"])}</title><style>{css}</style></head>'
            f'<body>{"".join(sections)}</body></html>')
    # DocPage content isolates its own runs, so COHERENT changes only the silver text here (pdf_safe.py)
    return pdf_safe_silver(html) if (text_layout or text_layout_for(doc)) == TextLayout.COHERENT else html
