"""Visual and structural comparison of a rendered PDF against an approved reference PDF.

Both PDFs are rasterised by the same engine (PyMuPDF) at the same DPI and compared page by page. Text positions,
line wraps, fonts, images and page geometry are compared from the PDF structure. Nothing here ever writes a
baseline: the reference is the registered, immutable PDF."""

from __future__ import annotations

import io
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

PT_TO_PX = 96 / 72


@dataclass
class PageDiff:
    page: int
    changed_pct_any: float        # pixels that differ at all (0-255 grey)
    changed_pct_t8: float         # differ by more than 8/255
    changed_pct_t32: float        # differ by more than 32/255 (the audit threshold)
    mean_abs: float               # mean absolute grey difference (0-255)
    max_abs: int


@dataclass
class TextDiff:
    words_ref: int
    words_cand: int
    text_equal: bool              # extracted text identical, in order
    matched: int                  # words matched by text and order
    max_shift_px: float           # largest word-box displacement (CSS px)
    mean_shift_px: float
    lines_ref: int
    lines_cand: int
    line_breaks_equal: bool       # the same words end each line


@dataclass
class ComparisonReport:
    reference: str
    candidate: str
    dpi: int
    pages_ref: int
    pages_cand: int
    size_ref_pt: list[float]
    size_cand_pt: list[float]
    pages: list[PageDiff] = field(default_factory=list)
    text: list[TextDiff] = field(default_factory=list)
    fonts_ref: list[str] = field(default_factory=list)
    fonts_cand: list[str] = field(default_factory=list)
    images_ref: list[list[Any]] = field(default_factory=list)
    images_cand: list[list[Any]] = field(default_factory=list)
    vector_paths_ref: list[int] = field(default_factory=list)
    vector_paths_cand: list[int] = field(default_factory=list)

    @property
    def max_changed_pct_t32(self) -> float:
        return max((p.changed_pct_t32 for p in self.pages), default=100.0)

    def to_json(self) -> str:
        d = asdict(self)
        d["max_changed_pct_t32"] = self.max_changed_pct_t32
        return json.dumps(d, indent=1)


def _raster(doc, i: int, dpi: int) -> np.ndarray:
    from PIL import Image

    pix = doc[i].get_pixmap(dpi=dpi)
    return np.asarray(Image.open(io.BytesIO(pix.tobytes("png"))).convert("L"), dtype=np.int16)


def _fonts(doc) -> list[str]:
    return sorted({f[3].split("+")[-1] + f"[{f[2]}]" for p in doc for f in p.get_fonts(full=True)})


def _images(doc) -> list[list[Any]]:
    out = []
    for i, p in enumerate(doc):
        for info in p.get_image_info():
            b = info["bbox"]
            out.append([i + 1, info["width"], info["height"], [round(v * PT_TO_PX, 1) for v in b]])
    return out


def _words(page) -> list[tuple[str, float, float, int, int]]:
    # (text, x0 px, y0 px, block, line) in reading order as PyMuPDF extracts it
    return [(w[4], w[0] * PT_TO_PX, w[1] * PT_TO_PX, w[5], w[6]) for w in page.get_text("words", sort=True)]


def _text_diff(pa, pb) -> TextDiff:
    wa, wb = _words(pa), _words(pb)
    shifts = [((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5 for a, b in zip(wa, wb) if a[0] == b[0]]
    matched = len(shifts)

    def line_ends(ws):
        ends, prev = [], None
        for w in ws:
            key = (w[3], w[4])
            if prev is not None and key != prev[0]:
                ends.append(prev[1])
            prev = (key, w[0])
        if prev:
            ends.append(prev[1])
        return ends

    la, lb = line_ends(wa), line_ends(wb)
    return TextDiff(words_ref=len(wa), words_cand=len(wb), text_equal=pa.get_text() == pb.get_text(), matched=matched,
                    max_shift_px=round(max(shifts, default=0.0), 3),
                    mean_shift_px=round(sum(shifts) / matched, 3) if matched else 0.0,
                    lines_ref=len(la), lines_cand=len(lb), line_breaks_equal=la == lb)


def compare_pdfs(reference: Path, candidate: Path, *, dpi: int = 150, diff_dir: Path | None = None) -> ComparisonReport:
    import pymupdf
    from PIL import Image

    A, B = pymupdf.open(str(reference)), pymupdf.open(str(candidate))
    try:
        rep = ComparisonReport(reference=str(reference), candidate=str(candidate), dpi=dpi, pages_ref=A.page_count,
                               pages_cand=B.page_count,
                               size_ref_pt=[round(A[0].rect.width, 2), round(A[0].rect.height, 2)],
                               size_cand_pt=[round(B[0].rect.width, 2), round(B[0].rect.height, 2)],
                               fonts_ref=_fonts(A), fonts_cand=_fonts(B), images_ref=_images(A), images_cand=_images(B),
                               vector_paths_ref=[len(p.get_drawings()) for p in A],
                               vector_paths_cand=[len(p.get_drawings()) for p in B])
        if diff_dir:
            diff_dir.mkdir(parents=True, exist_ok=True)
        for i in range(min(A.page_count, B.page_count)):
            a, b = _raster(A, i, dpi), _raster(B, i, dpi)
            if a.shape != b.shape:   # different paper: compare on the reference grid, the difference stays visible
                b = np.asarray(Image.fromarray(b.astype(np.uint8)).resize(a.shape[::-1]), dtype=np.int16)
            d = np.abs(a - b)
            n = d.size
            rep.pages.append(PageDiff(page=i + 1, changed_pct_any=round(100 * float((d > 0).sum()) / n, 4),
                                      changed_pct_t8=round(100 * float((d > 8).sum()) / n, 4),
                                      changed_pct_t32=round(100 * float((d > 32).sum()) / n, 4),
                                      mean_abs=round(float(d.mean()), 4), max_abs=int(d.max())))
            rep.text.append(_text_diff(A[i], B[i]))
            if diff_dir:
                Image.fromarray(a.astype(np.uint8)).save(diff_dir / f"p{i + 1:02d}-reference.png")
                Image.fromarray(b.astype(np.uint8)).save(diff_dir / f"p{i + 1:02d}-candidate.png")
                vis = np.where(d > 32, 0, np.where(d > 0, 160, 255)).astype(np.uint8)   # black = >32, grey = any
                Image.fromarray(vis).save(diff_dir / f"p{i + 1:02d}-diff.png")
        return rep
    finally:
        A.close()
        B.close()
