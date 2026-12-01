"""Minimal editorial page primitives, only what the approved Directory reference proves is needed.

Every value comes from config/editorial_tokens.yaml (measured from the approved references). Each function returns
an HTML string; `editorial_css()` returns the matching stylesheet. Content is passed in; nothing here holds facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape

from apex_one.document.page_profiles import PageProfile
from apex_one.document.editorial.tokens import EditorialTokens

SCALING_METHODS = ("zoom", "transform")
_STOP = re.compile(r"(#[0-9a-f]{6}) (\d+)%")


@dataclass(frozen=True)
class PageAssets:
    """What the page chrome draws with. REFERENCE mode fills this from the registered reference archive."""
    logo_src: str                       # path of the logo image, relative to the HTML file
    robot_svg_for: object               # callable(uid: str) -> str: the robot drawing, unmodified


def _px(v: float) -> str:
    return f"{v:g}px"


def editorial_css(tokens: EditorialTokens, profile: PageProfile, method: str, font_faces: str) -> str:
    """Page system + Directory component styles. `method` decides how the 816-px design canvas reaches the paper."""
    if method not in SCALING_METHODS:
        raise ValueError(f"unknown scaling method {method!r}; use one of {SCALING_METHODS}")
    c, ch, d = tokens.colors, tokens.chrome, tokens.directory
    cw, chh = profile.design_canvas_px
    s = profile.render_scale
    sheet_w, sheet_h = profile.css_px
    if method == "zoom":
        scaling = (f".ed-sheet{{display:contents}}"
                   f".ed-page{{zoom:{s:g};break-after:page;page-break-after:always}}")
    else:   # transform: a physical-size sheet clips a scaled, unzoomed canvas
        scaling = (f".ed-sheet{{position:relative;width:{sheet_w:g}px;height:{sheet_h:g}px;overflow:hidden;"
                   f"break-after:page;page-break-after:always}}"
                   f".ed-page{{transform:scale({s:g});transform-origin:0 0}}")
    rh, ft, wm, cl = ch["running_header"], ch["footer"], ch["watermark"], ch["cover_logo"]
    pn = ch["page_number"]
    e = d["entry"]
    return f"""{font_faces}
{tokens.css_variables()}
@page{{size:{profile.css_page_size};margin:0}}
html{{background:#fff}}html,body{{margin:0;padding:0}}
*{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
{scaling}
.ed-page{{position:relative;width:{cw}px;height:{chh}px;overflow:hidden;background:var(--ed-white);
  font-family:var(--ed-font-doc);color:var(--ed-text-primary);box-sizing:border-box}}
.ed-watermark{{position:absolute;left:{_px(wm['left'])};top:{_px(wm['top'])};width:{_px(wm['width'])};
  height:{_px(wm['height'])};opacity:{wm['opacity']:g};pointer-events:none}}
.ed-cover-logo{{position:absolute;left:{_px(cl['left'])};top:{_px(cl['top'])};width:{_px(cl['width'])};
  height:{_px(cl['height'])}}}
.ed-running-header{{position:absolute;left:{_px(profile.side_margin_px)};right:{_px(profile.side_margin_px)};
  top:{_px(rh['top'])};height:{_px(rh['height'])};display:flex;align-items:flex-end;justify-content:space-between;
  gap:{_px(rh['gap'])}}}
.ed-rh-program{{font-family:var(--ed-font-doc);font-size:{_px(rh['program']['size'])};font-weight:{rh['program']['weight']};
  color:var(--ed-navy);letter-spacing:{rh['program']['tracking']};min-width:0;overflow:hidden;text-overflow:ellipsis;
  white-space:nowrap}}
.ed-rh-brand{{flex:none;font-family:var(--ed-font-latin);font-size:{_px(rh['brand']['size'])};
  font-weight:{rh['brand']['weight']};letter-spacing:{rh['brand']['tracking']};margin-inline-end:-{rh['brand']['tracking']};
  padding-bottom:{_px(rh['brand']['padding_bottom'])};color:var(--ed-silver-dark);background-image:var(--ed-grad-silver-ink);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}}
.ed-rh-rule{{position:absolute;left:0;right:0;bottom:-{_px(rh['rule_offset'])};height:1px;background:var(--ed-grad-silver-rule)}}
.ed-body{{position:absolute;left:{_px(profile.side_margin_px)};right:{_px(profile.side_margin_px)};
  top:{_px(profile.content_top_px['content'])};bottom:{_px(profile.content_bottom_px)};display:flex;flex-direction:column}}
.ed-page[data-variant="first"] .ed-body{{top:{_px(profile.content_top_px['cover'])}}}
.ed-page-number{{position:absolute;right:{_px(pn['right'])};bottom:{_px(pn['bottom'])};height:{_px(pn['height'])};display:flex;
  align-items:center;z-index:2;font-family:var(--ed-font-latin);font-size:{_px(pn['size'])};letter-spacing:{pn['tracking']};
  color:{pn['color']}}}
.ed-footer{{position:absolute;left:0;bottom:0;width:{cw}px;height:{_px(ft['height'])}}}
.ed-footer > svg.ed-footer-art{{display:block;overflow:visible}}
.ed-footer > .ed-robot{{position:absolute;left:{_px(ft['robot']['left'])};top:{_px(ft['robot']['top'])};
  width:{_px(ft['robot']['size'])};height:{_px(ft['robot']['size'])}}}
.ed-footer > .ed-robot > svg{{display:block;width:100%;height:100%;overflow:visible}}
.dir-heading{{text-align:center;margin-bottom:{_px(d['heading']['margin_bottom'])}}}
.dir-heading__kicker{{font-family:var(--ed-font-latin);font-size:{_px(d['heading']['kicker']['size'])};
  font-weight:{d['heading']['kicker']['weight']};letter-spacing:{d['heading']['kicker']['tracking']};text-transform:uppercase;
  color:var(--ed-text-secondary);margin-bottom:{_px(d['heading']['kicker']['margin_bottom'])}}}
.dir-heading__title{{margin:0;font-size:{_px(d['heading']['title']['size'])};line-height:{d['heading']['title']['line_height']};
  font-weight:{d['heading']['title']['weight']};color:var(--ed-navy);text-wrap:balance}}
.dir-heading__subtitle{{margin-top:{_px(d['heading']['subtitle']['margin_top'])};font-family:var(--ed-font-doc);
  font-size:{_px(d['heading']['subtitle']['size'])};font-weight:{d['heading']['subtitle']['weight']};color:var(--ed-navy)}}
.dir-range{{display:flex;justify-content:space-between;align-items:baseline;padding-bottom:{_px(d['range_bar']['padding_bottom'])};
  border-bottom:1px solid var(--ed-border);margin-bottom:{_px(d['range_bar']['margin_bottom'])}}}
.dir-range > div{{font-family:var(--ed-font-doc);font-weight:{d['range_bar']['weight']};font-size:{_px(d['range_bar']['size'])};
  letter-spacing:{d['range_bar']['tracking']};color:var(--ed-text-secondary)}}
.dir-range__total{{color:var(--ed-text-faint)}}
.dir-grid{{display:grid;grid-template-columns:repeat({d['grid']['columns']},minmax(0,1fr));
  column-gap:{_px(d['grid']['column_gap'])};row-gap:{_px(d['grid']['row_gap'])}}}
.dir-entry{{display:grid;grid-template-columns:{_px(e['number_column'])} minmax(0,1fr);column-gap:{_px(e['column_gap'])};
  align-content:start;break-inside:avoid}}
.dir-entry__marker{{display:flex;flex-direction:column;gap:{_px(e['marker']['gap'])};padding-top:{_px(e['marker']['padding_top'])}}}
.dir-entry__rule{{width:{_px(e['marker']['width'])};height:{_px(e['marker']['height'])};background:var(--ed-navy)}}
.dir-entry__number{{font-family:var(--ed-font-doc);font-weight:{e['number']['weight']};font-size:{_px(e['number']['size'])};
  line-height:{_px(e['number']['line_height'])};letter-spacing:{e['number']['tracking']};color:var(--ed-text-secondary)}}
.dir-entry__text{{min-width:0}}
.dir-entry__name{{font-family:var(--ed-font-doc);font-weight:700;color:var(--ed-navy);text-wrap:balance}}
.dir-entry__name--acronym{{font-size:{_px(e['name_acronym']['size'])};line-height:{_px(e['name_acronym']['line_height'])};
  letter-spacing:{e['name_acronym']['tracking']}}}
.dir-entry__name--full{{font-size:{_px(e['name_full']['size'])};line-height:{_px(e['name_full']['line_height'])};
  letter-spacing:{e['name_full']['tracking']}}}
.dir-entry__expansion{{font-family:var(--ed-font-doc);font-size:{_px(e['expansion']['size'])};
  line-height:{_px(e['expansion']['line_height'])};color:var(--ed-text-tertiary);margin-top:{_px(e['expansion']['margin_top'])};
  text-wrap:pretty}}
"""


def editorial_watermark(assets: PageAssets) -> str:
    return f'<img class="ed-watermark" data-ed-watermark src="{escape(assets.logo_src)}" alt="" aria-hidden="true">'


def editorial_cover_logo(assets: PageAssets) -> str:
    return f'<img class="ed-cover-logo" data-ed-logo src="{escape(assets.logo_src)}" alt="APEX">'


def editorial_running_header(program: str, brand: str) -> str:
    return (f'<div class="ed-running-header" dir="ltr" data-ed-header>'
            f'<span class="ed-rh-program" dir="auto">{escape(program)}</span>'
            f'<span class="ed-rh-brand">{escape(brand)}</span><span class="ed-rh-rule" aria-hidden="true"></span></div>')


def editorial_page_number(n: int, total: int) -> str:
    return f'<div class="ed-page-number" dir="ltr" data-ed-page-number>{n:02d} / {total:02d}</div>'


def editorial_footer(tokens: EditorialTokens, assets: PageAssets, uid: str, signature: str = "dome") -> str:
    """Five peaks on the chrome strip over the navy band; with the dome signature the centre peak becomes the
    robot dome. Geometry is the approved PeakFooter's, verbatim from the tokens."""
    ft, c = tokens.chrome["footer"], tokens.colors
    dome = signature == "dome"
    strip, band, h = ft["strip_y"], ft["band_y"], ft["height"]
    peaks = "".join(
        f'<polygon points="{x:g},{strip:g} {x + w / 2:g},{strip - ph:g} {x + w:g},{strip:g}" fill="{c[col].lower()}" '
        f'opacity="{op:g}"/>' for x, w, ph, col, op, centre in ft["peaks"] if not (dome and centre))
    strip_stops = "".join(f'<stop offset="{int(pct) / 100:g}" stop-color="{col}"/>'
                          for col, pct in _STOP.findall(tokens.gradients["chrome_strip"].lower()))
    dm = ft["dome"]
    dome_svg = ""
    if dome:
        d0, d1, d2 = (x.lower() for x in dm["stops"])
        rim = "".join(f'<stop offset="{o}" stop-color="{col.lower()}"/>'
                      for o, col in zip(("0", ".3", ".5", ".72", "1"), dm["rim_stops"]))
        dome_svg = (f'<linearGradient id="{uid}r" x1="0" y1="0" x2="1" y2="0">{rim}</linearGradient>'
                    f'<radialGradient id="{uid}d" cx="50%" cy="20%" r="80%"><stop offset="0" stop-color="{d0}"/>'
                    f'<stop offset=".55" stop-color="{d1}"/><stop offset="1" stop-color="{d2}"/></radialGradient>'
                    f'<radialGradient id="{uid}g" cx="50%" cy="50%" r="50%">'
                    f'<stop offset="0" stop-color="{dm["glow"].lower()}" stop-opacity=".55"/>'
                    f'<stop offset="1" stop-color="{dm["glow"].lower()}" stop-opacity="0"/></radialGradient>')
    dome_shapes = ""
    if dome:
        dome_shapes = (f'<g><circle cx="{dm["cx"]}" cy="{dm["cy"]}" r="{dm["r"]}" fill="url(#{uid}d)"/>'
                       f'<circle cx="{dm["cx"]}" cy="{dm["cy"]}" r="{dm["r"] - dm["rim_w"] / 2:g}" fill="none" '
                       f'stroke="url(#{uid}r)" stroke-width="{dm["rim_w"]:g}"/>'
                       f'<ellipse cx="{dm["cx"]}" cy="{strip + 6:g}" rx="26" ry="3.2" fill="url(#{uid}g)"/></g>')
    art = (f'<svg class="ed-footer-art" viewBox="0 0 816 {h:g}" width="816" height="{h:g}" aria-hidden="true">'
           f'<defs><linearGradient id="{uid}s" x1="0" y1="0" x2="1" y2="0">{strip_stops}</linearGradient>{dome_svg}</defs>'
           f'{peaks}<rect x="0" y="{strip:g}" width="816" height="{ft["strip_h"]:g}" fill="url(#{uid}s)"/>'
           f'<rect x="0" y="{band:g}" width="816" height="{ft["band_h"]:g}" fill="{c["navy"].lower()}"/>{dome_shapes}</svg>')
    robot = f'<div class="ed-robot" data-ed-robot>{assets.robot_svg_for(uid + "rb")}</div>' if dome else ""
    return f'<div class="ed-footer" data-ed-footer aria-hidden="true">{art}{robot}</div>'


def editorial_page(*, index: int, variant: str, body: str, tokens: EditorialTokens, assets: PageAssets,
                   running_header: str, brand: str = "APEX", page_number: tuple[int, int] | None = None,
                   dir_: str = "ltr", watermark: bool = True, signature: str = "dome") -> str:
    """One real page: a fixed design-canvas section with its own chrome. The footer and robot are children of the
    page, so they can never flow onto another page."""
    if variant not in ("first", "continuation"):
        raise ValueError(f"unknown page variant {variant!r}")
    parts = [editorial_watermark(assets)] if watermark else []
    if variant == "continuation":
        parts.append(editorial_running_header(running_header, brand))
    else:
        parts.append(editorial_cover_logo(assets))
    parts.append(f'<div class="ed-body" data-ed-body>{body}</div>')
    if page_number:
        parts.append(editorial_page_number(*page_number))
    parts.append(editorial_footer(tokens, assets, uid=f"edf{index}", signature=signature))
    return (f'<div class="ed-sheet" data-ed-sheet="{index}"><section class="page ed-page" data-ed-page="{index}" '
            f'data-variant="{variant}" dir="{dir_}">{"".join(parts)}</section></div>')
