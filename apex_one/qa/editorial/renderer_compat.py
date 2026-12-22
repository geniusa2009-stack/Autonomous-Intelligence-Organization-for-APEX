"""Renderer compatibility: does the PDF show the same page in another PDF engine as the source does in Chromium?

Baseline: Chromium's own raster of the compiled HTML (the page as designed). Compared with it: the PDF drawn by
Apple's PDFKit (Preview's engine, called programmatically, never through a GUI) and, as a control, by MuPDF. The
control tells a renderer-specific defect (only one engine shows it) from a defect of the PDF itself (both do).

A raw pixel difference is not a defect: engines anti-alias, position and interpolate differently. Two region-aware
tests replace it, both on 144-dpi grey rasters:

1. Text. Chromium reports the box of every drawn text fragment. Each box is cut into windows about one line height
   wide. A glyph pixel of the baseline must still stand out from the background within 2 px, and a background pixel
   beside the glyphs must still be background within 2 px. The second half is what catches a box whose colour is
   close to the text's own colour. A window is damaged when it loses 35 % of either. Because the measure is relative
   to the fragment's own ink, one covered word is found on a page whose total difference is negligible.
2. Everything else. A pixel is explained when its value lies within the range of the other raster's 5 x 5
   neighbourhood, +/- 40 grey levels, in both directions. Unexplained pixels are counted in 12 px cells; cells at
   least half unexplained are joined into regions. Hairlines, edges and anti-aliasing never fill a cell.

The report holds no timestamp, path or file hash: two renders of one document give the same digest."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

SCHEMA = "apex.renderer_compatibility"
SCHEMA_VERSION = 1
PDFKIT_JS = Path(__file__).with_name("pdfkit_raster.js")
OSASCRIPT = Path("/usr/bin/osascript")

DPI = 144                    # 2 px per pt, 1.5 px per CSS px
RADIUS = 2                   # px a glyph edge may move
GREY_TOLERANCE = 40          # grey levels (0-255) between two engines' fills
MIN_CONTRAST = 24            # text fainter than this against its background cannot be judged
WINDOW_LOSS = 0.35           # share of a text window's ink or background that must be lost
WINDOW_MIN_INK = 30          # px of ink a window needs to count (a lone dot or comma does not)
CELL = 12                    # px
CELL_FILL = 0.5
REGION_MIN_CELLS = 6         # about 20 x 20 CSS px
MISSING_LINE = 0.85          # ink lost over the whole fragment: missing rather than clipped

SEVERITY = {"text_obscured": "critical", "text_missing": "critical", "text_clipped": "critical",
            "missing_graphic": "critical", "unexpected_fill": "major", "divergence": "major"}
TOLERANCES = {"dpi": DPI, "radius_px": RADIUS, "grey_tolerance": GREY_TOLERANCE, "min_text_contrast": MIN_CONTRAST,
              "text_window_loss": WINDOW_LOSS, "text_window_min_ink_px": WINDOW_MIN_INK, "cell_px": CELL,
              "cell_fill": CELL_FILL, "region_min_cells": REGION_MIN_CELLS, "missing_line_ink": MISSING_LINE}


class RendererUnavailable(RuntimeError):
    """This renderer cannot run here; the reason carries no path."""


# ------------------------------------------------------------------------------------------------------- rasters
TEXT_BOXES_JS = """() => [...document.querySelectorAll('[data-ed-sheet]')].map(host => {
  const sheet = host.matches('.page') ? host : (host.querySelector('.ed-page') || host);     // as geometry.js
  const o = sheet.getBoundingClientRect(), out = [];
  const walk = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.nodeValue.trim() || !n.parentElement || n.parentElement.closest('style,script')) continue;
    const r = document.createRange();
    r.selectNodeContents(n);
    for (const b of r.getClientRects())
      if (b.width >= 2 && b.height >= 4)
        out.push({x: b.x - o.x, y: b.y - o.y, w: b.width, h: b.height, text: n.nodeValue.trim().replace(/\\s+/g, ' ').slice(0, 60)});
  }
  return {x: o.x + scrollX, y: o.y + scrollY, w: o.width, h: o.height, texts: out};
})"""


def chromium_baseline(html_path: Path, viewport: tuple[int, int]) -> list[dict[str, Any]]:
    """Chromium's raster of every sheet of the compiled HTML (print media, offline) and its text boxes. A session of
    its own: capturing the baseline can never influence the printed PDF."""
    import base64
    import io

    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    exe = find_chromium()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.emulate_media(media="print")
            page.evaluate("async () => { await Promise.all([...document.fonts].map(f => f.load().catch(() => null)));"
                          " await document.fonts.ready; }")
            sheets = page.evaluate(TEXT_BOXES_JS)
            cdp = page.context.new_cdp_session(page)
            for s in sheets:
                shot = cdp.send("Page.captureScreenshot", {
                    "format": "png", "optimizeForSpeed": True, "captureBeyondViewport": True,
                    "clip": {"x": s["x"], "y": s["y"], "width": s["w"], "height": s["h"], "scale": DPI / 96}})
                s["raster"] = _grey(Image.open(io.BytesIO(base64.b64decode(shot["data"]))))
            return sheets
        finally:
            browser.close()


def _grey(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("L"), dtype=np.uint8)


def pdfkit_rasters(pdf_path: Path) -> tuple[list[np.ndarray], dict[str, str]]:
    if sys.platform != "darwin" or not OSASCRIPT.exists():
        raise RendererUnavailable("PDFKit needs macOS")
    with tempfile.TemporaryDirectory(prefix="apex-pdfkit-") as t:
        try:
            r = subprocess.run([str(OSASCRIPT), "-l", "JavaScript", str(PDFKIT_JS), str(pdf_path.resolve()),
                                f"{t}/p", str(DPI / 72)], capture_output=True, text=True, timeout=180)
            meta = json.loads(r.stdout)
            pages = [_grey(Image.open(f"{t}/p{i}.bmp")) for i in range(1, meta["pages"] + 1)]
        except (subprocess.TimeoutExpired, ValueError, OSError) as e:
            raise RendererUnavailable(f"PDFKit did not render the PDF ({type(e).__name__})") from e
    return pages, {"name": "pdfkit", "version": meta["version"], "platform": f"macOS {platform.mac_ver()[0]}"}


def mupdf_rasters(pdf_path: Path) -> tuple[list[np.ndarray], dict[str, str]]:
    import pymupdf

    with pymupdf.open(str(pdf_path)) as doc:
        pages = [np.frombuffer(q.samples, np.uint8).reshape(q.height, q.width).copy()
                 for q in (p.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, alpha=False) for p in doc)]
    return pages, {"name": "mupdf", "version": pymupdf.VersionFitz}


RENDERERS = {"pdfkit": pdfkit_rasters, "mupdf": mupdf_rasters}


# ---------------------------------------------------------------------------------------------------- comparison
def _spread(a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Minimum and maximum of every pixel's neighbourhood."""
    def reach(op) -> np.ndarray:
        out = a
        for axis in (0, 1):
            src = np.pad(out, [(RADIUS, RADIUS) if ax == axis else (0, 0) for ax in (0, 1)], mode="edge")
            n = a.shape[axis]
            parts = [src[i:i + n] if axis == 0 else src[:, i:i + n] for i in range(2 * RADIUS + 1)]
            out = parts[0].copy()
            for q in parts[1:]:
                op(out, q, out=out)
        return out.astype(np.int16)

    return reach(np.minimum), reach(np.maximum)


def _unexplained(a: np.ndarray, b: np.ndarray, sa, sb) -> np.ndarray:
    def outside(v, lo_hi):
        return (v < lo_hi[0] - GREY_TOLERANCE) | (v > lo_hi[1] + GREY_TOLERANCE)

    return outside(a.astype(np.int16), sb) | outside(b.astype(np.int16), sa)


def _text_damage(base: np.ndarray, spread_b, box: dict[str, Any]) -> dict[str, Any] | None:
    """Ink and background lost by one text fragment, window by window. None: too faint or too small to judge."""
    k = DPI / 96
    H, W = base.shape
    x0, y0 = max(0, int(box["x"] * k)), max(0, int(box["y"] * k))
    x1, y1 = min(W, int(np.ceil((box["x"] + box["w"]) * k))), min(H, int(np.ceil((box["y"] + box["h"]) * k)))
    if x1 - x0 < 3 or y1 - y0 < 3:
        return None
    v = base[y0:y1, x0:x1].astype(np.int16)
    bg = int(np.median(v))
    d = v - bg
    marks = np.abs(d)[np.abs(d) >= MIN_CONTRAST]
    if marks.size < WINDOW_MIN_INK:
        return None
    contrast = float(np.percentile(marks, 90))                   # not the maximum: a neighbour's descender may enter
    sign = 1 if (d >= MIN_CONTRAST).sum() >= (d <= -MIN_CONTRAST).sum() else -1        # light on dark, or dark on light
    ink = d * sign >= 0.5 * contrast
    lo, hi = spread_b[0][y0:y1, x0:x1], spread_b[1][y0:y1, x0:x1]
    reach = (hi - bg) if sign > 0 else (bg - lo)                 # the strongest ink near each pixel in the other raster
    ink_lost = ink & (reach < 0.3 * contrast)
    plain = np.abs(d) <= 0.15 * contrast
    slack = max(0.5 * contrast, GREY_TOLERANCE)
    bg_lost = plain & ((lo > bg + slack) | (hi < bg - slack))
    if contrast < 2 * GREY_TOLERANCE:                            # faint text: a box of its own colour is < slack away
        bg_lost = plain & ((lo > bg + 0.5 * contrast) | (hi < bg - 0.5 * contrast))
    step, windows, hit = max(8, y1 - y0), 0, []
    n = max(1, round((x1 - x0) / step))
    edges = np.linspace(0, x1 - x0, n + 1).astype(int)
    worst = 0.0
    for a, b in zip(edges[:-1], edges[1:]):
        ni, nb = int(ink[:, a:b].sum()), int(plain[:, a:b].sum())
        if ni < WINDOW_MIN_INK:
            continue
        windows += 1
        li, lb = float(ink_lost[:, a:b].sum()) / ni, float(bg_lost[:, a:b].sum()) / nb if nb else 0.0
        worst = max(worst, li, lb)
        if max(li, lb) >= WINDOW_LOSS:
            hit.append((a, b, li, lb))
    if not windows:
        return None
    out = {"windows": windows, "worst": worst, "hit": len(hit)}
    if hit:
        kind = ("text_obscured" if max(h[3] for h in hit) >= WINDOW_LOSS else
                "text_missing" if ink_lost.sum() >= MISSING_LINE * ink.sum() else "text_clipped")
        out |= {"kind": kind, "box": (x0 + hit[0][0], y0, x0 + hit[-1][1], y1),
                "ink_lost": float(ink_lost.sum()) / float(ink.sum()),
                "background_lost": float(bg_lost.sum()) / max(1.0, float(plain.sum()))}
    return out


def _regions(cells: np.ndarray) -> Iterable[list[tuple[int, int]]]:
    """Connected groups (8 neighbours) of marked cells, in reading order."""
    left = {(int(y), int(x)) for y, x in zip(*np.nonzero(cells))}
    for start in sorted(left):
        if start not in left:
            continue
        left.discard(start)
        group, todo = [], [start]
        while todo:
            y, x = todo.pop()
            group.append((y, x))
            for q in ((y + i, x + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if q in left:
                    left.discard(q)
                    todo.append(q)
        yield group


def _region_kind(base: np.ndarray, other: np.ndarray, box: tuple[int, int, int, int]) -> str:
    """A region that is plain page in one raster and something else in the other, judged against its surroundings."""
    x0, y0, x1, y1 = box
    m = CELL
    ys, xs = slice(max(0, y0 - m), y1 + m), slice(max(0, x0 - m), x1 + m)

    def stands_out(a: np.ndarray) -> bool:
        ring = a[ys, xs].astype(np.int16).copy()
        inner = np.zeros(ring.shape, bool)
        inner[y0 - ys.start:y1 - ys.start, x0 - xs.start:x1 - xs.start] = True
        around = float(np.median(ring[~inner])) if (~inner).any() else 255.0
        return float((np.abs(ring[inner] - around) > GREY_TOLERANCE).mean()) >= 0.25

    b, o = stands_out(base), stands_out(other)
    return "missing_graphic" if b and not o else "unexpected_fill" if o and not b else "divergence"


def _css(box) -> list[float]:
    k = DPI / 96
    x0, y0, x1, y1 = box
    return [round(float(v) / k, 1) for v in (x0, y0, x1 - x0, y1 - y0)]


def compare_page(base: np.ndarray, other: np.ndarray, texts: list[dict[str, Any]]) -> dict[str, Any]:
    """Serious findings and metrics of one page. Boxes are [x, y, width, height] in CSS px from the page corner."""
    if max(abs(base.shape[0] - other.shape[0]), abs(base.shape[1] - other.shape[1])) > 2:
        return {"findings": [{"kind": "divergence", "box": [0, 0, *_css((0, 0, base.shape[1], base.shape[0]))[2:]],
                              "detail": f"page raster {other.shape[1]}x{other.shape[0]}, expected "
                                        f"{base.shape[1]}x{base.shape[0]}"}],
                "metrics": {"size_mismatch": True}}
    h, w = min(base.shape[0], other.shape[0]), min(base.shape[1], other.shape[1])      # half-pixel page rounding (A4)
    base, other = base[:h, :w], other[:h, :w]
    sa, sb = _spread(base), _spread(other)
    raw = np.abs(base.astype(np.int16) - other.astype(np.int16))
    bad = _unexplained(base, other, sa, sb)
    found, judged, unjudged, worst, text_mask = [], 0, 0, 0.0, np.zeros(base.shape, bool)
    for t in texts:
        r = _text_damage(base, sb, t)
        if r is None:
            unjudged += 1
            continue
        judged += 1
        worst = max(worst, r["worst"])
        if r["hit"]:
            x0, y0, x1, y1 = r["box"]
            text_mask[y0:y1, x0:x1] = True
            found.append({"kind": r["kind"], "box": _css(r["box"]), "text": t["text"],
                          "ink_lost": round(r["ink_lost"], 2), "background_lost": round(r["background_lost"], 2)})
    ch, cw = h // CELL, w // CELL

    def share(mask):
        return mask[:ch * CELL, :cw * CELL].reshape(ch, CELL, cw, CELL).mean(axis=(1, 3))

    cells, in_text = share(bad) >= CELL_FILL, share(text_mask) > 0
    small = 0
    for g in _regions(cells):
        if len(g) < REGION_MIN_CELLS:
            small += 1
            continue
        if sum(in_text[c] for c in g) >= 0.5 * len(g):            # already reported as damaged text
            continue
        ys, xs = [c[0] for c in g], [c[1] for c in g]
        box = (min(xs) * CELL, min(ys) * CELL, (max(xs) + 1) * CELL, (max(ys) + 1) * CELL)
        found.append({"kind": _region_kind(base, other, box), "box": _css(box),
                      "area_css_px": round(len(g) * (CELL * 96 / DPI) ** 2)})
    return {"findings": found,
            "metrics": {"pixels_differing_pct": round(100 * float((raw > 8).mean()), 2),
                        "pixels_unexplained_pct": round(100 * float(bad.mean()), 3),
                        "mean_abs_difference": round(float(raw.mean()), 2),
                        "text_fragments_judged": judged, "text_fragments_not_judged": unjudged,
                        "worst_text_window_loss": round(worst, 2), "small_regions_tolerated": small}}


# -------------------------------------------------------------------------------------------------------- report
def soft_mask_count(pdf_path: Path) -> int:
    """Soft masks set through the graphics state, the feature PDFKit truncates (image transparency is separate and
    safe). Evidence of the known cause, not a finding by itself."""
    import pymupdf

    with pymupdf.open(str(pdf_path)) as doc:
        return sum(1 for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "SMask")[0] == "dict")


def digest(report: dict[str, Any]) -> str:
    body = {k: v for k, v in report.items() if k != "digest"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _compare_document(baseline: list[dict[str, Any]], pages: list[np.ndarray], meta: dict[str, str]) -> dict[str, Any]:
    per_page, serious = [], []
    for i, (b, o) in enumerate(zip(baseline, pages), 1):
        r = compare_page(b["raster"], o, b["texts"])
        cls = "serious" if r["findings"] else "tolerated" if r["metrics"]["pixels_differing_pct"] else "identical"
        per_page.append({"page": i, "classification": cls, **r["metrics"]})
        serious += [{"page": i, "severity": SEVERITY[f["kind"]], **f} for f in r["findings"]]
    if len(pages) != len(baseline):
        serious.append({"page": None, "severity": "critical", "kind": "missing_graphic", "box": None,
                        "detail": f"{len(pages)} PDF pages, {len(baseline)} designed pages"})
    return {"renderer": meta, "status": "CHECKED", "pages_checked": len(per_page),
            "differing_pages": sorted({s["page"] for s in serious if s["page"]}),
            "tolerated_pages": [p["page"] for p in per_page if p["classification"] == "tolerated"],
            "serious_findings": serious, "pages": per_page}


def build_compat_report(html_path: Path, pdf_path: Path, viewport: tuple[int, int], *,
                        renderers: Iterable[str] = ("pdfkit", "mupdf")) -> dict[str, Any]:
    from apex_one.qa.editorial.report import chromium_revision

    baseline = chromium_baseline(html_path, viewport)
    comparisons = []
    for name in renderers:
        try:
            pages, meta = RENDERERS[name](pdf_path)
        except RendererUnavailable as e:
            comparisons.append({"renderer": {"name": name}, "status": "UNAVAILABLE", "reason": str(e)})
            continue
        comparisons.append(_compare_document(baseline, pages, meta))
    rep = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION,
           "baseline": {"name": "chromium", "revision": chromium_revision(), "source": "compiled HTML, print media"},
           "tolerances": TOLERANCES, "pdf_soft_masks": soft_mask_count(pdf_path), "comparisons": comparisons}
    rep["digest"] = digest(rep)
    return rep


def _overlap(a, b) -> bool:
    if a is None or b is None:
        return a == b
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def merged_findings(report: dict[str, Any]) -> list[dict[str, Any]]:
    """One entry per defect: the same place on the same page seen in two engines is a defect of the PDF itself."""
    out: list[dict[str, Any]] = []
    checked = [c for c in report["comparisons"] if c["status"] == "CHECKED"]
    for c in checked:
        name = c["renderer"]["name"]
        for f in c["serious_findings"]:
            same = [o for o in out if name not in o["renderers"] and o["page"] == f["page"] and
                    o["kind"].split("_")[0] == f["kind"].split("_")[0] and _overlap(o["box"], f["box"])]
            if same:
                same[0]["renderers"].append(name)
            else:
                out.append({**f, "renderers": [name]})
    for f in out:
        f["scope"] = ("pdf_content" if len(f["renderers"]) == len(checked) > 1 else "renderer_specific"
                      if len(checked) > 1 else "unknown (one renderer)")
    return out
