"""Validated page profiles (config/page_profiles.yaml).

A profile is a physical paper size plus the editorial design canvas printed onto it. Every derived number is
recomputed from `paper_mm` and must match the configured value, so a typo can never silently change output.
A4 is the production default; legacy APEX ONE output always uses A4."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PX_PER_MM = 96 / 25.4
PT_PER_MM = 72 / 25.4
EDITORIAL_CANVAS_WIDTH = 816          # every editorial template is designed 816 px wide
SUPPORTED_IDS = ("A4", "LETTER")


class PageProfileError(ValueError):
    """The page-profile configuration or a requested profile is invalid."""


@dataclass(frozen=True)
class PageProfile:
    id: str
    paper_mm: tuple[float, float]
    css_px: tuple[float, float]
    viewport_px: tuple[int, int]
    pdf_size_pt: tuple[float, float]
    playwright_format: str
    css_page_size: str
    design_canvas_px: tuple[int, int]
    render_scale: float
    side_margin_px: float
    content_top_px: dict[str, float]
    content_bottom_px: float
    footer_height_px: float

    @property
    def aspect_ratio(self) -> float:
        return self.paper_mm[1] / self.paper_mm[0]

    @property
    def width_mm_css(self) -> str:
        return f"{self.paper_mm[0]:g}mm"

    @property
    def height_mm_css(self) -> str:
        return f"{self.paper_mm[1]:g}mm"

    def content_height_px(self, cover: bool = False) -> float:
        """Vertical budget for page content on the design canvas."""
        top = self.content_top_px["cover" if cover else "content"]
        return self.design_canvas_px[1] - top - self.content_bottom_px

    def matches_pdf_page(self, width_pt: float, height_pt: float, tol_pt: float = 2.0) -> bool:
        return abs(width_pt - self.pdf_size_pt[0]) <= tol_pt and abs(height_pt - self.pdf_size_pt[1]) <= tol_pt


def _pair(v: Any, name: str, pid: str) -> tuple[float, float]:
    if not (isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) and x > 0 for x in v)):
        raise PageProfileError(f"{pid}.{name} must be two positive numbers, got {v!r}")
    return float(v[0]), float(v[1])


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def _build(pid: str, raw: dict[str, Any]) -> PageProfile:
    if pid not in SUPPORTED_IDS:
        raise PageProfileError(f"unknown page profile {pid!r}; supported: {SUPPORTED_IDS}")
    paper = _pair(raw.get("paper_mm"), "paper_mm", pid)
    css = _pair(raw.get("css_px"), "css_px", pid)
    pt = _pair(raw.get("pdf_size_pt"), "pdf_size_pt", pid)
    view = _pair(raw.get("viewport_px"), "viewport_px", pid)
    canvas = _pair(raw.get("design_canvas_px"), "design_canvas_px", pid)
    scale = raw.get("render_scale")
    problems = []
    for i, axis in enumerate(("width", "height")):
        if not _close(css[i], paper[i] * PX_PER_MM, 0.01):
            problems.append(f"css_px {axis} {css[i]} != paper {paper[i] * PX_PER_MM:.4f}")
        if not _close(pt[i], paper[i] * PT_PER_MM, 0.01):
            problems.append(f"pdf_size_pt {axis} {pt[i]} != paper {paper[i] * PT_PER_MM:.4f}")
        if view[i] != round(css[i]):
            problems.append(f"viewport_px {axis} {view[i]} != round(css_px) {round(css[i])}")
    if canvas[0] != EDITORIAL_CANVAS_WIDTH:
        problems.append(f"design_canvas_px width must be {EDITORIAL_CANVAS_WIDTH}")
    if not isinstance(scale, (int, float)) or not 0.5 <= scale <= 2:
        problems.append(f"render_scale {scale!r} out of range")
    else:
        if not _close(scale, css[0] / canvas[0], 5e-5):
            problems.append(f"render_scale {scale} != css width / canvas width {css[0] / canvas[0]:.6f}")
        # the scaled canvas must fit the sheet (never spill) and fill it to within one CSS px
        printed_h = canvas[1] * scale
        if printed_h > css[1] + 0.05 or css[1] - printed_h > 1.0:
            problems.append(f"design canvas height {canvas[1]} prints {printed_h:.2f}px on a {css[1]:.2f}px sheet")
    if raw.get("playwright_format") not in ("A4", "Letter"):
        problems.append(f"playwright_format {raw.get('playwright_format')!r} unsupported")
    sg = raw.get("safe_geometry") or {}
    tops = sg.get("content_top_px") or {}
    if not ({"cover", "content"} <= set(tops)):
        problems.append("safe_geometry.content_top_px needs cover and content")
    for key in ("side_margin_px", "content_bottom_px", "footer_height_px"):
        if not isinstance(sg.get(key), (int, float)) or sg[key] < 0:
            problems.append(f"safe_geometry.{key} missing or negative")
    if problems:
        raise PageProfileError(f"page profile {pid} invalid: " + "; ".join(problems))
    return PageProfile(id=pid, paper_mm=paper, css_px=css, viewport_px=(int(view[0]), int(view[1])), pdf_size_pt=pt,
                       playwright_format=raw["playwright_format"], css_page_size=str(raw.get("css_page_size") or pid),
                       design_canvas_px=(int(canvas[0]), int(canvas[1])), render_scale=float(scale),
                       side_margin_px=float(sg["side_margin_px"]),
                       content_top_px={k: float(v) for k, v in tops.items()},
                       content_bottom_px=float(sg["content_bottom_px"]), footer_height_px=float(sg["footer_height_px"]))


def parse_profiles(doc: dict[str, Any]) -> tuple[dict[str, PageProfile], str, tuple[str, ...]]:
    if not isinstance(doc, dict) or doc.get("schema_version") != 1:
        raise PageProfileError("page_profiles.yaml: schema_version must be 1")
    raw = doc.get("profiles") or {}
    profiles = {pid: _build(pid, spec or {}) for pid, spec in raw.items()}
    missing = [p for p in SUPPORTED_IDS if p not in profiles]
    if missing:
        raise PageProfileError(f"page_profiles.yaml: missing profiles {missing}")
    default = doc.get("default_profile")
    if default != "A4":
        raise PageProfileError(f"default_profile must be A4 (production default), got {default!r}")
    approved = tuple(doc.get("approved_production_profiles") or ())
    if "A4" not in approved or any(p not in profiles for p in approved):
        raise PageProfileError(f"approved_production_profiles invalid: {approved}")
    return profiles, default, approved


def _config_path() -> Path:
    from apex_one.settings import get_settings

    return get_settings().config_dir / "page_profiles.yaml"


@lru_cache(maxsize=4)
def _load(path: str) -> tuple[dict[str, PageProfile], str, tuple[str, ...]]:
    return parse_profiles(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def load_profiles() -> dict[str, PageProfile]:
    return _load(str(_config_path()))[0]


def get_profile(profile_id: str | None = None) -> PageProfile:
    profiles, default, _ = _load(str(_config_path()))
    pid = (profile_id or default).upper()
    if pid not in profiles:
        raise PageProfileError(f"unknown page profile {profile_id!r}; supported: {sorted(profiles)}")
    return profiles[pid]


def production_profile(requested: str | None = None, *, approved_request: bool = False) -> PageProfile:
    """The profile a production document may use: A4 unless another approved profile was explicitly requested."""
    profiles, default, approved = _load(str(_config_path()))
    if requested is None or requested.upper() == default:
        return profiles[default]
    pid = requested.upper()
    if pid not in approved and not approved_request:
        raise PageProfileError(f"page profile {pid} is not approved for production (approved: {list(approved)}); "
                               "it needs an explicit, approved request")
    return get_profile(pid)


DEFAULT_PROFILE_ID = "A4"
