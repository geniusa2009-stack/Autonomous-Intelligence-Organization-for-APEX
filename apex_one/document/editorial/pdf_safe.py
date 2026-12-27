"""PDF-safe silver for new (COHERENT) documents: text, and gradient fills laid over a background colour.

The approved engine paints silver text with `background-clip:text`: a gradient shown through transparent glyphs.
Chromium's PDF backend (Skia) has no such operator, so it prints every such element as a transparency-group form that
paints the full gradient rectangle twice:

    /G16 gs  /X11 Do      through an alpha soft mask that is an opaque rectangle, INVERTED (/TR {1 exch sub}): nothing
    /G18 gs  /X11 Do      through an alpha soft mask that contains the glyphs: the visible text

plus the real, selectable glyphs at zero alpha. Apple's PDFKit / CoreGraphics evaluates a soft mask only over the
page's own width x height counted in the MASK's units. Chromium prints under a 0.24 scale (300 dpi units), so on
Letter the mask ends 612 x 0.24 = 147 pt right of (and 792 x 0.24 = 190 pt below) the element's corner. Past that
edge the mask is 0: the inverted pass paints a solid gradient box, and the glyph pass paints nothing. Removing the
inverted pass would therefore only turn the box into missing text. (Measured 2026-12-22 on PDFKit 1451.5.3, operator
by operator and with minimal PDFs; docs/design-system/EDITORIAL_QA_RELEASE.md.)

The fix keeps text out of soft masks: a declaration block that clips a gradient to text gets one solid palette silver
instead, so Chromium prints ordinary painted glyphs. The two silvers are existing palette values, the closest to the
mean colour of the gradient each one replaces.

Gradients on bars, panels, chips and rules are plain shadings and stay. One combination is unsafe: a gradient image
over a background colour with rounded corners (`.card.card--silver`: white card, metallic fill). Chromium paints the two
layers in a form group, and PDFKit misplaces a shading pattern inside a form, so the metallic band disappears. An
opaque gradient hides the colour under it completely, so the colour is dropped: same picture, one plain shading.

Reproductions of approved references never pass through here: they keep the approved gradient, byte for byte."""

from __future__ import annotations

import re
from html import escape, unescape

SILVER_ON_NAVY = "#dfe2e6"      # engine --text-on-navy-soft; the gradient's mean is #d9dce1
SILVER_ON_WHITE = "#8b929d"     # engine --apex-silver-mid;   the gradient's mean is #878d95

_STYLE_BLOCK = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.S)
_STYLE_ATTR = re.compile(r"""(\sstyle=)("([^"]*)"|'([^']*)')""")
_RULE_BODY = re.compile(r"\{([^{}]*)\}")
_CLIP = re.compile(r"(?:-webkit-)?background(?:-clip)?\s*:[^;]*\btext\b(?!-)", re.I)
# the two gradients that exist only to fill text (a modifier class may swap one for the other without repeating the clip)
_TEXT_GRADIENT = re.compile(r"var\(\s*--(?:[a-z]+-)*grad-silver-(text|ink)\s*\)", re.I)
_OPAQUE_FILL = re.compile(r"background-image\s*:\s*(?:var\(\s*--(?:[a-z]+-)*grad-(?:navy|silver)-[a-z]+\s*\)|"
                          r"linear-gradient\((?:[^()#]|#[0-9a-f]{6}\b)*\))\s*(?:;|$)", re.I)
_HEX = re.compile(r"#([0-9a-f]{6})\b", re.I)
_INVISIBLE = {"color:transparent", "-webkit-text-fill-color:transparent"}
_REPLACED = {"background", "background-image", "background-clip", "-webkit-background-clip", "color",
             "-webkit-text-fill-color"}


def _declarations(block: str) -> list[tuple[str, str]]:
    """(property, whole declaration) pairs; semicolons inside parentheses or quotes do not split."""
    parts = re.findall(r"""(?:[^;("']|\((?:[^()]|\([^()]*\))*\)|"[^"]*"|'[^']*')+""", block)
    return [(p.split(":", 1)[0].strip().lower(), p.strip()) for p in parts if p.strip()]


def _solid(block: str) -> str | None:
    """The palette silver that stands in for the block's gradient; None when the block names no gradient."""
    m = _TEXT_GRADIENT.search(block)
    if m:
        return SILVER_ON_NAVY if m.group(1).lower() == "text" else SILVER_ON_WHITE
    stops = [int(h[i:i + 2], 16) for h in _HEX.findall("".join(re.findall(r"gradient\((.*)\)", block))) for i in (0, 2, 4)]
    if not stops:
        return None
    return SILVER_ON_NAVY if sum(stops) / len(stops) > 176 else SILVER_ON_WHITE


def _safe_block(block: str) -> str:
    clips = bool(_CLIP.search(re.sub(r"\([^()]*(?:\([^()]*\)[^()]*)*\)", "()", block)))
    if not clips and not _TEXT_GRADIENT.search(block):
        fill = _OPAQUE_FILL.search(block)
        if fill and "rgb" not in fill[0] and "transparent" not in fill[0] and "background-color" not in block:
            return block.rstrip("; ") + ";background-color:transparent"
        return block
    solid = _solid(block)
    kept = [d for prop, d in _declarations(block) if prop not in _REPLACED]
    # `none` outranks a gradient set elsewhere on the same element: with the clip gone it would show as a box
    return ";".join([*kept, "background-image:none!important", *([f"color:{solid}"] if solid else [])])


def pdf_safe_silver(html: str) -> str:
    """Compiled HTML with every gradient-filled text rule (stylesheets and inline styles) set in solid silver, and no
    background colour left under an opaque gradient fill."""
    def style(m: re.Match) -> str:
        return m[1] + _RULE_BODY.sub(lambda r: "{" + _safe_block(r[1]) + "}", m[2]) + m[3]

    def attr(m: re.Match) -> str:
        raw = unescape(m[3] if m[3] is not None else m[4])
        safe = _safe_block(raw)
        parts = _declarations(raw)
        shown = [d for _, d in parts if d.replace(" ", "").lower() not in _INVISIBLE]
        if safe == raw and len(shown) < len(parts) and not any(prop.startswith("background") for prop, _ in parts):
            # transparent letters only show a clipped gradient, which the element's class no longer has: they would vanish
            safe = ";".join(shown)
        return m[0] if safe == raw else f'{m[1]}"{escape(safe)}"'

    return _STYLE_ATTR.sub(attr, _STYLE_BLOCK.sub(style, html))
