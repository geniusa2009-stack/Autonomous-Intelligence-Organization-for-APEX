"""Template-engine guides (Skills Guide F2 now; Opportunity Spotlight F1 next): structured pages → one HTML document.

Pipeline (all at compile time, deterministic): blocks → page bodies → data-field binding → engine chrome (watermark, cover logo / running
header, page number, footer + robot) → RTL bidi isolation → stylesheet for the requested page profile.
Pages are fixed: one `section.page` per printed sheet, never re-flowed by the browser."""

from __future__ import annotations

from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any

import yaml
from bs4 import BeautifulSoup

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.bidi import TextLayout, isolate_rtl_bodies, row_container_selectors
from apex_one.document.editorial.engine_chrome import EngineChromeConfig, apply_engine_chrome
from apex_one.document.editorial.fields import bind_fields
from apex_one.document.editorial.guide_blocks import render_block
from apex_one.document.editorial.modes import RenderMode, html_marker
from apex_one.document.editorial.pdf_safe import pdf_safe_silver
from apex_one.document.editorial.text_layout import text_layout_for
from apex_one.document.editorial.tokens import EditorialTokens
from apex_one.document.page_profiles import PageProfile

PKG = Path(__file__).parent
CONTENT_DIR = PKG / "content"
STYLES_DIR = PKG / "styles"
PAGE_VARIANTS = ("cover-page", "content-page", "full-visual-page")
# The approved design project every reference reproduction was migrated from (content YAML `source.archive`).
# Reference typography for template-engine guides: the engine's own family names, loaded from the pinned files.
GUIDE_FONT_FACES = (("DejaVu Sans", "400", "latin-400"), ("DejaVu Sans", "700", "latin-700"),
                    ("Noto Naskh Arabic", "400 700", "arabic"))
# Added to new (COHERENT) documents only. A box with `overflow:hidden` has no automatic minimum height in the flex column
# of a page body, so an overfull page squeezed it and hid its last lines. Unsqueezed, the page overflows and QA sees it.
COHERENT_CSS = "\n/* page blocks keep their full height */\n.page-body>*{flex-shrink:0}\n"


@lru_cache(maxsize=4)
def load_guide(name: str) -> dict[str, Any]:
    doc = yaml.safe_load((CONTENT_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    validate_guide(doc)
    return doc


def validate_guide(doc: dict[str, Any]) -> None:
    if doc.get("schema_version") != 1 or not doc.get("pages"):
        raise ValueError("guide content: schema_version 1 and at least one page required")
    for i, p in enumerate(doc["pages"], 1):
        if p.get("variant") not in PAGE_VARIANTS:
            raise ValueError(f"page {i}: unknown variant {p.get('variant')!r}")
        if not p.get("blocks"):
            raise ValueError(f"page {i}: no blocks")


def guide_font_faces(font_dir: str = "fonts") -> str:
    return "\n".join(
        f"@font-face{{font-family:\"{fam}\";src:url(\"{font_dir}/{ra.REFERENCE_FONTS[key].filename}\") "
        f"format(\"truetype\");font-weight:{w};font-style:normal;font-display:block}}"
        for fam, w, key in GUIDE_FONT_FACES)


def profile_css(profile: PageProfile) -> str:
    """The engine is designed on the 816 x 1056 Letter canvas. Other profiles change the canvas height and print it
    at the profile scale (CSS zoom, chosen by the page-profile spike); Letter needs no override."""
    if profile.id == "LETTER":
        return ""
    w, h = profile.design_canvas_px
    return (f"\n/* page profile {profile.id}: {w}x{h} design canvas printed at {profile.render_scale:g} */\n"
            f":root{{--page-w:{w}px;--page-h:{h}px}}\n.page{{zoom:{profile.render_scale:g}}}\n"
            f"@page{{size:{profile.css_page_size};margin:0}}\n@media print{{@page{{size:{profile.css_page_size};margin:0}}}}\n")


def compose_guide(doc: dict[str, Any], tokens: EditorialTokens, profile: PageProfile, *, mode: RenderMode,
                  logo_src: str, text_layout: TextLayout | None = None) -> str:
    meta = doc["document"]
    layout = text_layout or text_layout_for(doc)
    sections = []
    for p in doc["pages"]:
        body = "".join(render_block(b) for b in p["blocks"])
        extra = "".join(f' {attr}="{escape(p[key])}"' for key, attr in (("dir", "dir"), ("signature", "data-signature"),
                                                                       ("watermark", "data-watermark")) if p.get(key))
        # an unlabelled source page stays unlabelled here; the chrome then labels it "Page N", as the engine does
        label = f' data-label="{escape(p["label"])}"' if p.get("label") else ""
        sections.append(f'<section class="page {p["variant"]}"{label}{extra}>'
                        f'<div class="page-body" data-ed-body>{body}</div></section>')
    # the document's own stylesheet is optional (null when the source uses the engine stylesheet only)
    own_css = (STYLES_DIR / meta["stylesheet"]).read_text(encoding="utf-8") if meta.get("stylesheet") else ""
    css = (guide_font_faces() + "\n" + (STYLES_DIR / "engine.css").read_text(encoding="utf-8") + "\n" +
           own_css + profile_css(profile) + (COHERENT_CSS if layout == TextLayout.COHERENT else ""))
    html = (f'<!DOCTYPE html><html lang="{escape(meta.get("lang", "ar"))}"><head><meta charset="utf-8">'
            f'{html_marker(mode)}<meta name="apex-page-profile" content="{profile.id}">'
            f'<meta name="apex-scaling" content="zoom"><title>{escape(meta["title"])}</title>'
            f'<style>{css}</style></head><body><main class="apex-doc">{"".join(sections)}</main></body></html>')
    soup = BeautifulSoup(html, "html.parser")
    bind_fields(soup, meta.get("fields") or {})          # engine order: bindFields, then chrome, then autoIsolate
    cfg = EngineChromeConfig(program_name=meta["program_name"], running_header=meta.get("running_header", ""),
                             logo_src=logo_src, default_dir=meta.get("dir", "rtl"))
    apply_engine_chrome(soup, cfg, tokens, ra.robot_svg if mode == RenderMode.REFERENCE else _no_robot)
    rows = row_container_selectors(css) if layout == TextLayout.COHERENT else ()
    html, _ = isolate_rtl_bodies(str(soup), layout=layout, row_selectors=rows)
    # gradient-filled text prints as boxes in Apple's PDFKit: new documents use solid silver (pdf_safe.py)
    return pdf_safe_silver(html) if layout == TextLayout.COHERENT else html


def _no_robot(uid: str) -> str:
    raise RuntimeError("production robot asset unavailable")
