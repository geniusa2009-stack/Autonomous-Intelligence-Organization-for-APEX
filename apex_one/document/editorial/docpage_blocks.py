"""Content blocks for `DocPage` documents (the React / inline-style Opportunity Spotlight sources: TGS, then FLEX).

These references style every element inline, so a component here is a function that emits the approved element tree
with the approved declarations, filled from data. A block is plain data:
`{"type": ..., <content fields>, "layout": {<name>: <value>}}`. Content fields carry the approved words (inline HTML
such as `<bdi>` or `<strong style=…>`, kept exactly); `layout` carries the measured per-instance values the pages vary
(spacing before/after a block, a title size, a panel's padding).

Shared Opportunity Spotlight components are promoted only with evidence of reuse: each one below recurs, with the same
declarations, in both approved React Spotlights (TGS and FLEX) — kicker, page title, body paragraph, section bar,
APEX TAKE panel, silver-rule callout, numbered trait card, closing panel. `checklist` renders the TGS `sc-for` list
from data. Everything else stays a verbatim `markup` block until a second reference proves reuse.

The migration (scripts/migrate_react_reference.py) accepts a typed block only when its rendering is *exactly* the
source fragment, so typing a block can never move a pixel. `coverage()` counts both kinds."""

from __future__ import annotations

import re
from collections.abc import Callable
from html import escape
from typing import Any

Block = dict[str, Any]
Node = dict[str, Any]

# ------------------------------------------------------------------ approved declarations (pinned TGS / FLEX sources)
SILVER_TEXT = ("color:var(--apex-accent-silver-on-navy);background-image:var(--apex-grad-silver-text);"
               "-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent")
GRAD_SILVER_TEXT = "linear-gradient(100deg,#c4c6ca 0%,#f4f6fa 38%,#b9bfc9 64%,#e4e6ea 100%)"
GRAD_DEEP = "linear-gradient(135deg,#142a5c 0%,#0b1838 55%,#070f26 100%)"
GRAD_BAR = "linear-gradient(90deg,#12264d 0%,#1c3766 100%)"
GRAD_RULE_SHORT = "linear-gradient(90deg,#7b7e84,#f2f3f5)"
GRAD_SILVER_EDGE = "linear-gradient(180deg,#e9ecf1 0%,#8b929d 42%,#f2f3f5 58%,#7b7e84 100%)"
CLIP_TEXT = "-webkit-background-clip:text;background-clip:text;color:transparent"
LATIN = "font-family:var(--font-doc-latin)"

KICKER = f"{LATIN};font-size:11px;font-weight:700;letter-spacing:.32em;color:#7d8593;text-align:right"
TITLE = "font-size:{size}px;line-height:1.5;font-weight:700;color:#12264d"
PARAGRAPH = {"body": "font-size:15px;line-height:1.9;color:#3a3f47",
             "compact": "font-size:14.5px;line-height:1.85;color:#3a3f47",
             # FLEX only (3 uses): compact size in the muted grey, for asides under a figure or list
             "muted": "font-size:14.5px;line-height:1.85;color:#7d8593"}
STATEMENT = "font-size:{size}px;line-height:1.6;font-weight:700;color:#12264d"
APEX_TAKE = "padding:{padding};border-radius:4px;background:" + GRAD_DEEP + ";color:#eef3ff"
APEX_TAKE_LABEL = (f'<div dir="ltr" style="display:flex;align-items:center;justify-content:flex-end;gap:10px;'
                   f'margin-bottom:{{gap}}px"><span style="width:34px;height:2px;background:{GRAD_RULE_SHORT}"></span>'
                   f'<span style="{LATIN};font-size:11px;font-weight:700;letter-spacing:.34em;background-image:'
                   f'{GRAD_SILVER_TEXT};{CLIP_TEXT}">{{label}}</span></div>')
CALLOUT = ("position:relative;padding:{padding};padding-inline-start:25px;background:#f3f5f8;border:1px solid #e4e6ea;"
           "border-radius:4px;overflow:hidden")
CALLOUT_RULE = (f'<span style="position:absolute;top:0;bottom:0;right:0;width:3px;background-image:'
                f'{GRAD_SILVER_EDGE}"></span>')
CARD = "border:1px solid #e4e6ea;border-radius:4px;overflow:hidden"
TRAIT_HEAD = (f'<div style="display:flex;align-items:center;gap:14px;padding:12px 18px;background:{GRAD_BAR}">'
              f'<span style="{LATIN};font-size:22px;font-weight:700;background-image:{GRAD_SILVER_TEXT};{CLIP_TEXT}">'
              f'{{number}}</span><span dir="ltr" style="{LATIN};font-size:17px;font-weight:700;color:#fff">{{title}}'
              f'</span>{{note}}</div>')
TRAIT_NOTE = '<span style="margin-inline-start:auto;font-size:13px;color:#cfd6e4">{note}</span>'
CHECK_ROW = ('<div style="display:grid;grid-template-columns:28px 22px minmax(0,1fr);gap:14px;align-items:center;'
             'padding:19px 22px;border-bottom:1px solid #e4e6ea;background:#fff"><span dir="ltr" style="'
             f'{LATIN};font-size:11px;font-weight:700;letter-spacing:.1em;color:#a7adb6">{{n}}</span>'
             '<span style="width:22px;height:22px;border:1.5px solid #12264d;border-radius:4px;box-sizing:border-box">'
             '</span><span style="font-size:16px;line-height:1.6;font-weight:700;color:#12264d">{t}</span></div>')
CLOSING = (f"flex:1;border-radius:4px;background:{GRAD_DEEP};display:flex;flex-direction:column;"
           "justify-content:center;padding:0 56px;position:relative;overflow:hidden")
CLOSING_INNER = (
    '<div style="position:absolute;inset:0;background-image:linear-gradient(rgba(150,180,255,.05) 1px,transparent 1px),'
    'linear-gradient(90deg,rgba(150,180,255,.05) 1px,transparent 1px);background-size:16px 16px"></div>'
    '<div style="position:relative"><div dir="ltr" style="' + LATIN + ';font-size:11px;font-weight:700;'
    'letter-spacing:.34em;color:#a7adb6;text-align:right">{eyebrow}</div>'
    '<div style="margin-top:40px;font-size:{line1_size}px;line-height:1.6;font-weight:700;color:#fff">{line1}</div>'
    f'<div style="margin:22px 0;width:120px;height:3px;background:{GRAD_RULE_SHORT}"></div>'
    '<div style="font-size:{line2_size}px;line-height:{line2_leading};font-weight:700;background-image:'
    f'{GRAD_SILVER_TEXT};{CLIP_TEXT}">'
    '{line2}</div><div style="margin-top:56px;display:flex;justify-content:space-between;align-items:center;gap:16px;'
    'font-size:12.5px;color:#9aa8c4"><span>{foot}</span><span dir="ltr" style="' + LATIN + ';font-size:10px;'
    'letter-spacing:.42em;font-weight:700;color:#c4c6ca">{mark}</span></div></div>')

# Type scale of the two closing lines. TGS uses these defaults; FLEX stores its own (44 px, then 36 px at 1.65).
CLOSING_SCALE = {"line1_size": 40, "line2_size": 44, "line2_leading": 1.6}


def _a(**attrs: str | None) -> str:
    return "".join(f' {k.rstrip("_").replace("_", "-")}="{escape(v)}"' for k, v in attrs.items() if v is not None)


def _t(s: str) -> str:
    return escape(s, quote=False)


def _style(b: Block, core: str) -> str:
    """Per-instance spacing around the approved declarations: `before` (leading margin declarations) and `after`."""
    lay = b.get("layout") or {}
    return ";".join(x for x in (lay.get("before"), core, lay.get("after")) if x)


def _layout(before: str, after: str, **more: Any) -> dict[str, Any] | None:
    d = {k: v for k, v in (("before", before), ("after", after), *more.items()) if v not in (None, "")}
    return d or None


# ------------------------------------------------------------------ DS components (x-import ports)

def r_section_bar(b: Block) -> str:
    """`SectionBar` (components/document/SectionBar.jsx): level 1 = 16 px white text on the navy bar; level 2 = 14 px
    metallic-silver text; optional Latin `accent` after the title."""
    l2 = b.get("level", 1) == 2
    style = (f"margin:{'14px 0 10px' if l2 else '26px 0 14px'};padding:{'8px 18px' if l2 else '11px 18px'};"
             f"min-height:{38 if l2 else 46}px;box-sizing:border-box;display:block;border-radius:4px;"
             f"background:{GRAD_BAR};color:#fff;font-size:{14 if l2 else 16}px;"
             f"font-weight:700;line-height:1.4;break-inside:avoid;break-after:avoid")
    inner = f'<span{_a(style=SILVER_TEXT if l2 else "color:#fff")}>{b["html"]}</span>'
    if b.get("accent"):
        inner += (f'<span{_a(style=SILVER_TEXT + ";font-family:var(--font-doc-latin);font-size:0.92em;margin-inline-start:8px")}>'
                  f'{_t(b["accent"])}</span>')
    return f"<h2{_a(style=style)}>{inner}</h2>"


# ------------------------------------------------------------------ Opportunity Spotlight components

def r_kicker(b: Block) -> str:
    return f'<div dir="ltr"{_a(style=_style(b, KICKER))}>{_t(b["text"])}</div>'


def r_page_title(b: Block) -> str:
    return f'<div{_a(style=_style(b, TITLE.format(size=_size(b, 26))))}>{b["html"]}</div>'


def r_paragraph(b: Block) -> str:
    core = PARAGRAPH[b.get("variant", "body")] + (";font-weight:700" if b.get("emphasis") else "")
    return f'<p{_a(style=_style(b, core))}>{b["html"]}</p>'


def r_statement(b: Block) -> str:
    return f'<div{_a(style=_style(b, STATEMENT.format(size=_size(b, 21))))}>{b["html"]}</div>'


def r_apex_take(b: Block) -> str:
    lay = b.get("layout") or {}
    head = APEX_TAKE_LABEL.format(gap=lay.get("label_gap", 8), label=_t(b.get("label", "APEX TAKE")))
    return f'<div{_a(style=_style(b, APEX_TAKE.format(padding=lay.get("padding", "18px 22px"))))}>{head}{b["html"]}</div>'


def r_callout(b: Block) -> str:
    pad = (b.get("layout") or {}).get("padding", "18px 22px")
    return f'<div{_a(style=_style(b, CALLOUT.format(padding=pad)))}>{CALLOUT_RULE}{b["html"]}</div>'


def r_trait_card(b: Block) -> str:
    note = TRAIT_NOTE.format(note=b["note"]) if b.get("note") else ""
    head = TRAIT_HEAD.format(number=_t(b["number"]), title=_t(b["title"]), note=note)
    return f'<div{_a(style=_style(b, CARD))}>{head}{b["html"]}</div>'


def r_checklist(b: Block) -> str:
    rows = "".join(CHECK_ROW.format(n=f"{i:02d}", t=_t(t)) for i, t in enumerate(b["items"], 1))
    return f'<div{_a(style=_style(b, CARD))}>{rows}</div>'


def r_closing_panel(b: Block) -> str:
    scale = {**CLOSING_SCALE, **(b.get("scale") or {})}
    inner = CLOSING_INNER.format(eyebrow=_t(b["eyebrow"]), line1=b["line1"], line2=b["line2"], foot=b["foot"],
                                 mark=_t(b.get("mark", "APEX")), **scale)
    return f'<div{_a(style=_style(b, CLOSING))}>{inner}</div>'


# ------------------------------------------------------------------ FLEX-only list components
# Each is one `sc-for` of the FLEX source over a logic array: the container and the row template are the source's
# own declarations; the items are the array's strings (numbers are computed, as the logic does). TGS has none of
# them; its own checklist (`checklist`) is a different structure and is unchanged.

_GRID2 = "display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:{gap}px"
STORY_ROW = ('<div style="border:1px solid #e4e6ea;border-radius:4px;padding:14px 14px 16px;min-height:192px;'
             'display:flex;flex-direction:column;background:#fff"><div dir="ltr" style="display:flex;'
             'justify-content:space-between;align-items:center"><span style="' + LATIN + ';font-size:10px;'
             'letter-spacing:.2em;font-weight:700;color:#7d8593">{tag}</span><span style="' + LATIN + ';font-size:11px;'
             'font-weight:700;color:#a7adb6">{n}</span></div><div style="margin-top:14px;font-size:15px;line-height:1.65;'
             'font-weight:700;color:#12264d">{t}</div><div style="margin-top:auto;padding-top:12px;display:flex;'
             'flex-direction:column;gap:7px"><span style="height:1px;background:#e4e6ea"></span><span style="height:1px;'
             'background:#e4e6ea"></span></div></div>')
QUESTION_ROW = ('<div style="display:flex;gap:12px;align-items:center;padding:11px 14px;border:1px solid #e4e6ea;'
                'border-radius:4px"><span dir="ltr" style="flex:none;' + LATIN + ';font-size:12px;font-weight:700;'
                'color:#a7adb6">{n}</span><span style="font-size:14.5px;line-height:1.6;font-weight:700;color:#12264d">'
                '{t}</span></div>')
PLAN_ROW = ('<div style="display:flex;gap:14px;padding:20px 18px;border:1px solid #e4e6ea;border-radius:4px;'
            'background:#fff"><div style="flex:none;text-align:center"><div dir="ltr" style="' + LATIN + ';'
            'font-size:9.5px;letter-spacing:.2em;font-weight:700;color:#7d8593">STEP</div><div dir="ltr" style="'
            + LATIN + ';font-size:28px;line-height:1.1;font-weight:700;color:#12264d">{n}</div></div>'
            '<div style="min-width:0"><div style="font-size:15.5px;font-weight:700;color:#12264d">{t}</div>'
            '<div style="margin-top:4px;font-size:14.5px;line-height:1.8;color:#3a3f47">{d}</div></div></div>')
CHECK_ROW_FLEX = ('<div style="display:flex;align-items:center;gap:14px;padding:10px 18px;border-bottom:1px solid #e4e6ea">'
                  '<span dir="ltr" style="flex:none;width:20px;' + LATIN + ';font-size:11px;font-weight:700;'
                  'color:#a7adb6">{n}</span><span style="flex:none;width:20px;height:20px;border:1.5px solid #12264d;'
                  'border-radius:4px;box-sizing:border-box"></span><span style="font-size:14.5px;line-height:1.6;'
                  'font-weight:700;color:#12264d">{t}</span></div>')

# type -> (container declarations, row template, text fields in DOM order (None = literal), numbering)
LISTS: dict[str, tuple[str, str, tuple[str | None, ...], str]] = {
    "story_bank": ("display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px", STORY_ROW,
                   ("tag", "n", "t"), "pad"),
    "question_list": (_GRID2.format(gap=8), QUESTION_ROW, ("n", "t"), "pad"),
    "plan_steps": (_GRID2.format(gap=14), PLAN_ROW, (None, "n", "t", "d"), "int"),
    "checklist_rows": (CARD, CHECK_ROW_FLEX, ("n", "t"), "pad"),
}
FLEX_VARIANTS = ("story_bank", "question_list", "plan_steps", "checklist_rows")


def _number(i: int, style: str) -> str:
    return f"{i:02d}" if style == "pad" else str(i)


def r_list(b: Block) -> str:
    container, row, fields, numbering = LISTS[b["type"]]
    rows = "".join(row.format(n=_number(i, numbering), **{k: _t(v) for k, v in it.items()})
                   for i, it in enumerate(b["items"], 1))
    return f'<div{_a(style=_style(b, container))}>{rows}</div>'


def _texts(n: Node) -> list[str]:
    out: list[str] = []
    for c in n.get("c", []):
        out.extend([c["x"]] if "x" in c else _texts(c))
    return out


def _rec_list(kind: str) -> Callable[[Node], Block | None]:
    container, _row, fields, numbering = LISTS[kind]

    def rec(n: Node) -> Block | None:
        if not (_only(n, "div", "style") and n["c"]):
            return None
        sp = _split(_attrs(n)["style"], container)
        if not sp or any("t" not in r for r in n["c"]):
            return None
        items = []
        for i, r in enumerate(n["c"], 1):
            texts = _texts(r)
            if len(texts) != len(fields):
                return None
            it = dict(zip(fields, texts))
            if it.pop("n") != _number(i, numbering):
                return None
            it.pop(None, None)
            items.append(it)
        return {"type": kind, "items": items, "layout": _layout(*sp)}
    rec.__name__ = f"rec_{kind}"
    return rec


def _size(b: Block, default: int) -> int | float:
    return (b.get("layout") or {}).get("size", default)


# ------------------------------------------------------------------ verbatim

def r_markup(b: Block) -> str:
    return b["html"]


RENDERERS: dict[str, Callable[[Block], str]] = {
    "markup": r_markup,
    "section_bar": r_section_bar,
    "kicker": r_kicker,
    "page_title": r_page_title,
    "paragraph": r_paragraph,
    "statement": r_statement,
    "apex_take": r_apex_take,
    "callout": r_callout,
    "trait_card": r_trait_card,
    "checklist": r_checklist,
    "closing_panel": r_closing_panel,
    **{k: r_list for k in LISTS},
}
SHARED_SPOTLIGHT = ("section_bar", "kicker", "page_title", "paragraph", "apex_take", "callout", "trait_card",
                    "closing_panel")


def render_block(b: Block) -> str:
    try:
        fn = RENDERERS[b["type"]]
    except KeyError:
        raise ValueError(f"unknown DocPage block type {b.get('type')!r}") from None
    return fn(b)


# ------------------------------------------------------------------ recognizers (source node -> block | None)
# Each returns a candidate; the migration keeps it only when render_block(candidate) equals the source exactly.

def _attrs(n: Node) -> dict[str, str]:
    return dict(n.get("a", []))


def _ser(nodes: list[Node]) -> str:
    from apex_one.document.editorial.dc_source import serialize

    return serialize(nodes)


def _split(style: str, core: str) -> tuple[str, str] | None:
    """(before, after) when `style` is margin declarations + `core` + margin declarations, else None."""
    ds = [d.strip() for d in style.split(";") if d.strip()]
    cs = [d.strip() for d in core.split(";") if d.strip()]
    for i in range(len(ds) - len(cs) + 1):
        if ds[i:i + len(cs)] == cs:
            lead, trail = ds[:i], ds[i + len(cs):]
            if all(d.split(":", 1)[0].strip().startswith("margin") for d in lead + trail):
                return ";".join(lead), ";".join(trail)
    return None


def _only(n: Node, tag: str, *names: str) -> bool:
    return n.get("t") == tag and sorted(_attrs(n)) == sorted(names)


def _text_only(n: Node) -> str | None:
    return n["c"][0]["x"] if len(n["c"]) == 1 and "x" in n["c"][0] else None


def rec_kicker(n: Node) -> Block | None:
    if _only(n, "div", "dir", "style") and _attrs(n)["dir"] == "ltr" and _text_only(n) is not None:
        sp = _split(_attrs(n)["style"], KICKER)
        if sp:
            return {"type": "kicker", "text": _text_only(n), "layout": _layout(*sp)}


def rec_page_title(n: Node) -> Block | None:
    if _only(n, "div", "style"):
        m = re.search(r"font-size:(\d+(?:\.\d+)?)px;line-height:1\.5;font-weight:700;color:#12264d", _attrs(n)["style"])
        if m:
            size = float(m.group(1)) if "." in m.group(1) else int(m.group(1))
            sp = _split(_attrs(n)["style"], TITLE.format(size=m.group(1)))
            if sp:
                return {"type": "page_title", "html": _ser(n["c"]),
                        "layout": _layout(*sp, size=None if size == 26 else size)}


def rec_paragraph(n: Node) -> Block | None:
    if _only(n, "p", "style"):
        for variant, core in PARAGRAPH.items():
            for emph in (False, True):
                sp = _split(_attrs(n)["style"], core + (";font-weight:700" if emph else ""))
                if sp:
                    b = {"type": "paragraph", "html": _ser(n["c"])}
                    if variant != "body":
                        b["variant"] = variant
                    if emph:
                        b["emphasis"] = True
                    b["layout"] = _layout(*sp)
                    return b


def rec_statement(n: Node) -> Block | None:
    if _only(n, "div", "style"):
        m = re.search(r"font-size:(\d+)px;line-height:1\.6;font-weight:700;color:#12264d", _attrs(n)["style"])
        if m:
            sp = _split(_attrs(n)["style"], STATEMENT.format(size=m.group(1)))
            if sp:
                size = int(m.group(1))
                return {"type": "statement", "html": _ser(n["c"]),
                        "layout": _layout(*sp, size=None if size == 21 else size)}


def rec_apex_take(n: Node) -> Block | None:
    if _only(n, "div", "style") and n["c"] and "t" in n["c"][0]:
        m = re.search(r"padding:([^;]+);border-radius:4px;background:" + re.escape(GRAD_DEEP) + ";color:#eef3ff$",
                      _attrs(n)["style"])
        head = _ser([n["c"][0]])
        g = re.search(r"margin-bottom:(\d+)px", head)
        spans = [c for c in n["c"][0].get("c", []) if "t" in c]
        label = _text_only(spans[1]) if len(spans) == 2 else None
        if m and g and label:
            sp = _split(_attrs(n)["style"], APEX_TAKE.format(padding=m.group(1)))
            if sp and head == APEX_TAKE_LABEL.format(gap=g.group(1), label=_t(label)):
                b = {"type": "apex_take", "html": _ser(n["c"][1:])}
                if label != "APEX TAKE":
                    b["label"] = label
                b["layout"] = _layout(*sp, padding=m.group(1), label_gap=int(g.group(1)))
                return b


def rec_callout(n: Node) -> Block | None:
    if _only(n, "div", "style") and n["c"] and _ser([n["c"][0]]) == CALLOUT_RULE:
        m = re.search(r"position:relative;padding:([^;]+);", _attrs(n)["style"])
        if m:
            sp = _split(_attrs(n)["style"], CALLOUT.format(padding=m.group(1)))
            if sp:
                return {"type": "callout", "html": _ser(n["c"][1:]), "layout": _layout(*sp, padding=m.group(1))}


def rec_trait_card(n: Node) -> Block | None:
    if _only(n, "div", "style") and len(n["c"]) >= 2 and "t" in n["c"][0]:
        sp = _split(_attrs(n)["style"], CARD)
        spans = [c for c in n["c"][0]["c"] if "t" in c]
        if sp and len(spans) in (2, 3):
            number, title = _text_only(spans[0]), _text_only(spans[1])
            note = _ser(spans[2]["c"]) if len(spans) == 3 else None
            if number and title:
                return {"type": "trait_card", "number": number, "title": title, **({"note": note} if note else {}),
                        "html": _ser(n["c"][1:]), "layout": _layout(*sp)}


def rec_checklist(n: Node) -> Block | None:
    if _only(n, "div", "style") and n["c"]:
        sp = _split(_attrs(n)["style"], CARD)
        rows = n["c"]
        if sp and all("t" in r and len([c for c in r["c"] if "t" in c]) == 3 for r in rows):
            items = [_text_only([c for c in r["c"] if "t" in c][2]) for r in rows]
            if all(items):
                return {"type": "checklist", "items": items, "layout": _layout(*sp)}


def rec_closing_panel(n: Node) -> Block | None:
    if _only(n, "div", "style") and len(n["c"]) == 2:
        sp = _split(_attrs(n)["style"], CLOSING)
        inner = n["c"][1]
        if sp and len(inner.get("c", [])) == 5:
            eyebrow, line1, _rule, line2, foot = inner["c"]
            spans = [c for c in foot["c"] if "t" in c]
            m1 = re.search(r"font-size:(\d+)px", _attrs(line1).get("style", ""))
            m2 = re.search(r"font-size:(\d+)px;line-height:([\d.]+)", _attrs(line2).get("style", ""))
            scale = {"line1_size": int(m1.group(1)), "line2_size": int(m2.group(1)),
                     "line2_leading": float(m2.group(2)) if "." in m2.group(2) else int(m2.group(2))}
            b = {"type": "closing_panel", "eyebrow": _text_only(eyebrow), "line1": _ser(line1["c"]),
                 "line2": _ser(line2["c"]), "foot": _ser(spans[0]["c"]), "mark": _text_only(spans[1])}
            if scale != CLOSING_SCALE:
                b["scale"] = scale
            b["layout"] = _layout(*sp)
            return b


RECOGNIZERS: list[Callable[[Node], Block | None]] = [
    rec_kicker, rec_page_title, rec_paragraph, rec_statement, rec_apex_take, rec_callout, rec_checklist,
    rec_trait_card, rec_closing_panel, *(_rec_list(k) for k in LISTS),
]


def coverage(pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Top-level blocks per kind: typed components vs verbatim `markup` fragments."""
    kinds: dict[str, int] = {}
    for p in pages:
        for b in p["blocks"]:
            kinds[b["type"]] = kinds.get(b["type"], 0) + 1
    total = sum(kinds.values())
    verbatim = kinds.get("markup", 0)
    return {"total": total, "typed": total - verbatim, "verbatim": verbatim,
            "typed_pct": round(100 * (total - verbatim) / total, 1) if total else 0.0, "by_type": kinds}
