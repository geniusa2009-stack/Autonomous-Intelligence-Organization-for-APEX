"""Render editorial documents to vector PDF through Chromium (the same engine as legacy APEX ONE).

The renderer is offline (every non-file request is aborted), waits for every declared font face and image before
measuring or printing, refuses to print if a face failed to load, records real DOM geometry for QA, and stamps the
render mode into the PDF."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from apex_one.compute.hardware import find_chromium
from apex_one.document.page_profiles import PageProfile, get_profile
from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.components import SCALING_METHODS, PageAssets
from apex_one.document.editorial.directory import DirectoryContent, compose_directory, load_directory
from apex_one.document.editorial.modes import ProductionBrandUnavailable, RenderMode, stamp_pdf
from apex_one.document.editorial.semantic_tokens import js_token_source
from apex_one.document.editorial.tokens import load_tokens

GEOMETRY_JS = (Path(__file__).parent / "geometry.js").read_text(encoding="utf-8")
STYLE_AUDIT_JS = (Path(__file__).parent / "style_audit.js").read_text(encoding="utf-8")
TEXT_INTEGRITY_JS = (Path(__file__).parent / "text_integrity.js").read_text(encoding="utf-8")
DIRECTORY_FONT_KEYS = ("latin-400", "latin-700")    # the Directory is English only: no Arabic face is loaded


class FontLoadError(RuntimeError):
    """A declared font face did not load: printing would silently fall back to another font."""


@dataclass
class EditorialRender:
    html_path: Path
    pdf_path: Path
    profile: PageProfile
    method: str
    mode: RenderMode
    geometry: dict[str, Any] = field(default_factory=dict)
    fonts_loaded: list[str] = field(default_factory=list)
    blocked_requests: list[str] = field(default_factory=list)
    # every font that actually rendered glyphs, from Chromium itself: {family: {"custom": bool, "glyphs": int}}
    rendered_fonts: dict[str, dict[str, Any]] = field(default_factory=dict)
    style_audit: list[dict[str, Any]] = field(default_factory=list)   # computed styles per page (editorial QA draft)
    # logical vs rendered text per page (text_integrity.js; read-only, never changes the DOM or the PDF)
    text_integrity: list[dict[str, Any]] = field(default_factory=list)


def reference_font_faces(dir_name: str = "fonts") -> str:
    faces = []
    for f in DIRECTORY_FONT_KEYS:
        rf = ra.REFERENCE_FONTS[f]
        faces.append(f"@font-face{{font-family:'{rf.family}';font-weight:{rf.weight};font-style:normal;"
                     f"font-display:block;src:url('{dir_name}/{rf.filename}') format('truetype')}}")
    fam = ra.REFERENCE_FONTS["latin-400"].family
    # no generic fallback on purpose: a missing face must fail loudly (FontLoadError), never substitute
    return "\n".join(faces) + f"\n:root{{--ed-font-doc:'{fam}';--ed-font-latin:'{fam}'}}"


def _reference_assets(out_dir: Path) -> PageAssets:
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)
    (out_dir / "assets" / "reference-logo.png").write_bytes(ra.logo_png())
    ra.install_fonts(out_dir / "fonts", DIRECTORY_FONT_KEYS)
    return PageAssets(logo_src="assets/reference-logo.png", robot_svg_for=ra.robot_svg)


def _production_assets() -> PageAssets:
    """Production editorial output may use only the imported, VALID brand package and an approved brand typography
    profile. Neither exists yet, so production editorial rendering is refused (never a silent fallback to the
    reference PNG, robot or fonts)."""
    from apex_one.release.assets import brand_status

    st = brand_status()
    if st["status"] != "VALID":
        raise ProductionBrandUnavailable(f"brand package is {st['status']}: BRAND_ASSETS_VALIDATED = NO "
                                         f"({'; '.join(st['reasons'])[:300]})")
    raise ProductionBrandUnavailable("no approved brand typography profile exists yet (DECISIONS.md: reference "
                                     "typography is not brand typography)")


def build_directory_html(out_dir: Path, *, profile: PageProfile, method: str, mode: RenderMode,
                         content: DirectoryContent | None = None) -> Path:
    if method not in SCALING_METHODS:
        raise ValueError(f"unknown scaling method {method!r}")
    out_dir.mkdir(parents=True, exist_ok=True)
    assets = _reference_assets(out_dir) if mode == RenderMode.REFERENCE else _production_assets()
    html = compose_directory(content or load_directory(), load_tokens(), profile, assets, mode=mode, method=method,
                             font_faces=reference_font_faces())
    path = out_dir / "directory.html"
    path.write_text(html, encoding="utf-8")
    return path


def render_html_to_pdf(html_path: Path, pdf_path: Path, profile: PageProfile, *, method: str,
                       mode: RenderMode) -> EditorialRender:
    from playwright.sync_api import sync_playwright

    res = EditorialRender(html_path=html_path, pdf_path=pdf_path, profile=profile, method=method, mode=mode)
    exe = find_chromium()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": profile.viewport_px[0], "height": profile.viewport_px[1]})

            def route(r):
                if r.request.url.startswith("file:"):
                    return r.continue_()
                res.blocked_requests.append(r.request.url)
                return r.abort()

            page.route("**/*", route)
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.emulate_media(media="print")
            faces = page.evaluate("""async () => {
                const all = [...document.fonts];
                await Promise.all(all.map(f => f.load().catch(() => null)));
                await document.fonts.ready;
                const imgs = [...document.images];
                await Promise.all(imgs.map(i => i.complete ? null : new Promise(r => { i.onload = i.onerror = r; })));
                return {faces: all.map(f => ({family: f.family.replace(/"/g, ''), weight: f.weight, status: f.status})),
                        badImages: imgs.filter(i => !i.naturalWidth).map(i => i.getAttribute('src'))};
            }""")
            failed = [f for f in faces["faces"] if f["status"] != "loaded"]
            if failed or not faces["faces"]:
                raise FontLoadError(f"font faces not loaded: {failed or 'none declared'}")
            if faces["badImages"]:
                raise FontLoadError(f"images failed to load: {faces['badImages']}")
            res.fonts_loaded = [f"{f['family']}:{f['weight']}" for f in faces["faces"]]
            res.geometry = page.evaluate(GEOMETRY_JS)
            res.rendered_fonts = _rendered_fonts(page)
            res.style_audit = page.evaluate(STYLE_AUDIT_JS)
            res.text_integrity = page.evaluate(TEXT_INTEGRITY_JS, js_token_source())
            page.pdf(path=str(pdf_path), format=profile.playwright_format, print_background=True,
                     prefer_css_page_size=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
                     tagged=True)   # the approved reference PDFs are tagged (StructTreeRoot): same structure
        finally:
            browser.close()
    stamp_pdf(pdf_path, mode)
    return res


def _rendered_fonts(page) -> dict[str, dict[str, Any]]:
    """Ask Chromium which platform fonts drew the glyphs of every element on the pages (CSS.getPlatformFontsForNode).
    A system fallback face would appear here even when the declared faces all loaded."""
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        root = cdp.send("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
        ids = cdp.send("DOM.querySelectorAll", {"nodeId": root, "selector": ".page, .page *"})["nodeIds"]
        out: dict[str, dict[str, Any]] = {}
        for nid in ids:
            for f in cdp.send("CSS.getPlatformFontsForNode", {"nodeId": nid}).get("fonts", []):
                rec = out.setdefault(f["familyName"], {"custom": f.get("isCustomFont", False), "glyphs": 0})
                rec["glyphs"] += f.get("glyphCount", 0)
                rec["custom"] = rec["custom"] and f.get("isCustomFont", False)
        return out
    finally:
        cdp.detach()


def render_reference_directory(out_dir: Path, *, profile_id: str = "A4", method: str = "zoom") -> EditorialRender:
    """Reproduce the approved Directory reference (REFERENCE mode: never releasable)."""
    profile = get_profile(profile_id)
    html = build_directory_html(out_dir, profile=profile, method=method, mode=RenderMode.REFERENCE)
    res = render_html_to_pdf(html, out_dir / "directory.pdf", profile, method=method, mode=RenderMode.REFERENCE)
    (out_dir / "render_mode.json").write_text(json.dumps({"mode": res.mode.value, "profile": profile.id,
                                                          "method": method}), encoding="utf-8")
    (out_dir / "geometry.json").write_text(json.dumps(res.geometry, indent=1), encoding="utf-8")
    return res


GUIDE_FONT_KEYS = ("latin-400", "latin-700", "arabic")   # template-engine guides: DejaVu Sans + Noto Naskh Arabic


def build_guide_html(name: str, out_dir: Path, *, profile: PageProfile, mode: RenderMode,
                     doc: dict[str, Any] | None = None, text_layout: Any = None) -> Path:
    from apex_one.document.editorial.guide_document import compose_guide, load_guide

    out_dir.mkdir(parents=True, exist_ok=True)
    if mode != RenderMode.REFERENCE:
        _production_assets()                     # raises: no production brand assets / typography yet
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)
    (out_dir / "assets" / "reference-logo.png").write_bytes(ra.logo_png())
    ra.install_fonts(out_dir / "fonts", GUIDE_FONT_KEYS)
    html = compose_guide(doc or load_guide(name), load_tokens(), profile, mode=mode, logo_src="assets/reference-logo.png",
                         text_layout=text_layout)
    path = out_dir / f"{name}.html"
    path.write_text(html, encoding="utf-8")
    return path


def render_reference_guide(name: str, out_dir: Path, *, profile_id: str = "LETTER") -> EditorialRender:
    """Reproduce an approved template-engine guide (REFERENCE mode: never releasable)."""
    profile = get_profile(profile_id)
    html = build_guide_html(name, out_dir, profile=profile, mode=RenderMode.REFERENCE)
    res = render_html_to_pdf(html, out_dir / f"{name}.pdf", profile, method="zoom", mode=RenderMode.REFERENCE)
    (out_dir / "render_mode.json").write_text(json.dumps({"mode": res.mode.value, "profile": profile.id,
                                                          "method": "zoom", "document": name}), encoding="utf-8")
    (out_dir / "geometry.json").write_text(json.dumps(res.geometry, indent=1), encoding="utf-8")
    return res


def build_docpage_html(name: str, out_dir: Path, *, profile: PageProfile, mode: RenderMode,
                       doc: dict[str, Any] | None = None, text_layout: Any = None) -> Path:
    """A `DocPage` (React-source) document as static offline HTML: no React, Babel, runtime script or network."""
    from apex_one.document.editorial.docpage_document import DOCPAGE_FONT_KEYS, compose_docpage, load_docpage

    out_dir.mkdir(parents=True, exist_ok=True)
    if mode != RenderMode.REFERENCE:
        _production_assets()                     # raises: no production brand assets / typography yet
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)
    (out_dir / "assets" / "reference-logo.png").write_bytes(ra.logo_png())
    ra.install_fonts(out_dir / "fonts", DOCPAGE_FONT_KEYS)
    assets = PageAssets(logo_src="assets/reference-logo.png", robot_svg_for=ra.robot_svg)
    html = compose_docpage(doc or load_docpage(name), load_tokens(), profile, assets, mode=mode,
                           text_layout=text_layout)
    path = out_dir / f"{name}.html"
    path.write_text(html, encoding="utf-8")
    return path


def render_reference_docpage(name: str, out_dir: Path, *, profile_id: str = "LETTER",
                             doc: dict[str, Any] | None = None) -> EditorialRender:
    """Reproduce an approved DocPage reference (REFERENCE mode: never releasable)."""
    profile = get_profile(profile_id)
    html = build_docpage_html(name, out_dir, profile=profile, mode=RenderMode.REFERENCE, doc=doc)
    res = render_html_to_pdf(html, out_dir / f"{name}.pdf", profile, method="zoom", mode=RenderMode.REFERENCE)
    (out_dir / "render_mode.json").write_text(json.dumps({"mode": res.mode.value, "profile": profile.id,
                                                          "method": "zoom", "document": name}), encoding="utf-8")
    (out_dir / "geometry.json").write_text(json.dumps(res.geometry, indent=1), encoding="utf-8")
    return res
