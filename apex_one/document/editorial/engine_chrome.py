"""Template-engine page chrome (the `apex-document` variant used by STAR, Berea and the Spotlights).

A compile-time port of `build()` in the approved `apex-document.js`: per page it adds the watermark, the cover logo
(cover page) or the running header (other pages), the page number `NN / NN` and the footer (peaks, chrome strip,
navy band, robot dome + robot). Every piece is a child of its own `section.page`, so nothing can flow to another page.
Geometry comes from config/editorial_tokens.yaml (identical to the engine's constants); the robot drawing comes
unchanged from the registered reference archive."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from html import escape

from bs4 import BeautifulSoup, Tag

from apex_one.document.editorial.components import _STOP
from apex_one.document.editorial.tokens import EditorialTokens


@dataclass(frozen=True)
class EngineChromeConfig:
    program_name: str
    running_header: str = ""
    brand: str = "APEX"
    logo_src: str = "assets/reference-logo.png"
    default_dir: str = "rtl"
    signature: str = "dome"
    watermark: bool = True


def engine_footer(tokens: EditorialTokens, robot_svg_for: Callable[[str], str], uid: int, signature: str) -> str:
    """Markup of the engine's `footer(sig)`: an 816x66 SVG plus the robot as a sibling SVG."""
    ft = tokens.chrome["footer"]
    fid, dome = f"apf{uid}", signature == "dome"
    strip, band = ft["strip_y"], ft["band_y"]
    c = tokens.colors
    peaks = "".join(
        f'<polygon points="{x:g},{strip:g} {x + w / 2:g},{strip - h:g} {x + w:g},{strip:g}" '
        f'fill="{c[col].lower()}" opacity="{op:g}"></polygon>'
        for x, w, h, col, op, centre in ft["peaks"] if not (dome and centre))
    strip_stops = "".join(f'<stop offset="{int(p) / 100:g}" stop-color="{col}"></stop>'
                          for col, p in _STOP.findall(tokens.gradients["chrome_strip"].lower()))
    dm = ft["dome"]
    d0, d1, d2 = (x.lower() for x in dm["stops"])
    rim = "".join(f'<stop offset="{o}" stop-color="{col.lower()}"></stop>'
                  for o, col in zip(("0", ".3", ".5", ".72", "1"), dm["rim_stops"]))
    glow = dm["glow"].lower()
    defs = (f'<defs><linearGradient id="{fid}s" x1="0" y1="0" x2="1" y2="0">{strip_stops}</linearGradient>'
            f'<radialGradient id="{fid}d" cx="50%" cy="20%" r="80%"><stop offset="0" stop-color="{d0}"></stop>'
            f'<stop offset=".55" stop-color="{d1}"></stop><stop offset="1" stop-color="{d2}"></stop></radialGradient>'
            f'<linearGradient id="{fid}r" x1="0" y1="0" x2="1" y2="0">{rim}</linearGradient>'
            f'<radialGradient id="{fid}g" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="{glow}" '
            f'stop-opacity=".55"></stop><stop offset="1" stop-color="{glow}" stop-opacity="0"></stop>'
            f'</radialGradient></defs>')
    dome_svg = ""
    if dome:
        dome_svg = (f'<circle cx="{dm["cx"]}" cy="{dm["cy"]}" r="{dm["r"]}" fill="url(#{fid}d)"></circle>'
                    f'<circle cx="{dm["cx"]}" cy="{dm["cy"]}" r="{dm["r"] - dm["rim_w"] / 2:g}" fill="none" '
                    f'stroke="url(#{fid}r)" stroke-width="{dm["rim_w"]:g}"></circle>'
                    f'<ellipse cx="{dm["cx"]}" cy="{strip + 6:g}" rx="26" ry="3.2" fill="url(#{fid}g)"></ellipse>')
    robot = robot_svg_for(f"apr{uid}") if dome else ""
    return (f'<div class="apex-footer" aria-hidden="true" data-ed-footer><svg viewBox="0 0 816 {ft["height"]:g}" '
            f'width="816" height="{ft["height"]:g}">{defs}{peaks}'
            f'<rect x="0" y="{strip:g}" width="816" height="{ft["strip_h"]:g}" fill="url(#{fid}s)"></rect>'
            f'<rect x="0" y="{band:g}" width="816" height="{ft["band_h"]:g}" fill="{c["navy"].lower()}"></rect>'
            f'{dome_svg}</svg>{robot}</div>')


def apply_engine_chrome(soup: BeautifulSoup, cfg: EngineChromeConfig, tokens: EditorialTokens,
                        robot_svg_for: Callable[[str], str]) -> int:
    """Add the engine chrome to every `.page` of a parsed document, in the engine's order. Returns the page count."""
    pages: list[Tag] = soup.select(".page")
    total = len(pages)
    for i, p in enumerate(pages):
        if not p.has_attr("dir"):
            p["dir"] = cfg.default_dir
        p["data-document-role"] = "page"
        if not p.has_attr("data-label"):
            p["data-label"] = f"Page {i + 1}"
        p["data-ed-sheet"] = str(i + 1)
        cover = "cover-page" in (p.get("class") or [])
        if cfg.watermark and p.get("data-watermark") != "off":
            p.insert(0, BeautifulSoup(f'<img class="apex-watermark" src="{escape(cfg.logo_src)}" alt="" '
                                      f'aria-hidden="true" data-ed-watermark>', "html.parser"))
        if cover:
            p.append(BeautifulSoup(f'<img class="apex-cover-logo" src="{escape(cfg.logo_src)}" alt="APEX" '
                                   f'data-ed-logo>', "html.parser"))
        else:
            p.append(BeautifulSoup(
                f'<div class="running-header" data-ed-header><span class="running-header__program">'
                f'{escape(cfg.running_header or cfg.program_name)}</span><span class="running-header__brand">'
                f'{escape(cfg.brand)}</span></div>', "html.parser"))
        p.append(BeautifulSoup(f'<div class="page-number" data-ed-page-number="{i + 1}">{i + 1:02d} / {total:02d}'
                               f'</div>', "html.parser"))
        p.append(BeautifulSoup(engine_footer(tokens, robot_svg_for, i + 1, p.get("data-signature") or cfg.signature),
                               "html.parser"))
    return total
