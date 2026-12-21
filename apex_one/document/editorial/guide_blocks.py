"""Guide content blocks for the template-engine families (Skills Guide F2 now; Opportunity Spotlight F1 next).

A block is plain data: `{"type": ..., <content fields>, "layout": {<part>: "<css overrides>"}}`. Content fields hold
the approved text (Arabic/English rich inline HTML such as <strong> or <span class="inline-en">). `layout` holds the
measured per-instance overrides the approved pages use (for example a title set at 30 px instead of 26 px), kept apart
from the words. Each renderer emits the engine's own markup, so the engine stylesheet applies unchanged.

`markup` blocks carry a verbatim fragment for one-off compositions that no second page repeats yet. They are listed
and counted (`coverage()`), and become typed components only when another template proves reuse."""

from __future__ import annotations

from collections.abc import Callable
from html import escape
from typing import Any

Block = dict[str, Any]


def _attrs(cls: str | list[str] | None = None, style: str | None = None, **extra: str | None) -> str:
    out = []
    if cls:
        out.append(f'class="{escape(cls if isinstance(cls, str) else " ".join(cls))}"')
    if style:
        out.append(f'style="{escape(style)}"')
    for k, v in extra.items():
        if v is not None:
            out.append(f'{k.replace("_", "-")}="{escape(v)}"')
    return (" " + " ".join(out)) if out else ""


def _L(b: Block, part: str = "root") -> str | None:
    return (b.get("layout") or {}).get(part)


# ------------------------------------------------------------------ text blocks

def r_kicker(b: Block) -> str:
    return f'<div{_attrs("kicker", _L(b))}>{escape(b["text"])}</div>'


def r_chapter_kicker(b: Block) -> str:
    """`NN · TITLE` kicker with an Arabic side note (workbook and chapter openers)."""
    return (f'<div{_attrs("row row--between", _L(b))}><div{_attrs("kicker", _L(b, "kicker"))}>{escape(b["text"])}</div>'
            f'<div{_attrs("micro ar", _L(b, "note"))}>{escape(b["note"])}</div></div>')


def r_title(b: Block) -> str:
    return f'<div{_attrs("page-title", _L(b))}>{b["html"]}</div>'


TEXT_CLASSES = {"body", "body-sm", "b-lead", "b-statement", "b-struck", "micro", "muted", "center", "ltr", "latin",
                "ar", "align-start", "quote-box", "mt-s", "mt-m", "mt-l", "b-en-quote", "strong", "label", "h3",
                "b-cell", "span-all", "silver-text", "silver-ink", "b-num", "b-num--navy", "b-num--light", "s-key",
                "cover-eyebrow", "cover-program", "cover-year", "b-rail__dot", "num", "cover-subtitle",
                "closing-panel__eyebrow", "closing-panel__line1", "closing-panel__line2", "closing-panel__foot",
                "b-statement--xl", "body-sm", "b-row__en"}


def r_text(b: Block) -> str:
    """Paragraph-like text with engine classes (body, lead, statement, quote, micro...). `field` names the engine
    config key the text came from (`data-field`), kept so the page stays bindable."""
    tag = b.get("tag", "p")
    return f"<{tag}{_attrs(b.get('classes'), _L(b), data_field=b.get('field'))}>{b['html']}</{tag}>"


def r_section_bar(b: Block) -> str:
    return f'<h2{_attrs("section-bar", _L(b))}>{b["html"]}</h2>'


def r_chips(b: Block) -> str:
    items = "".join(f'<span{_attrs(["chip", *i.get("classes", [])], i.get("style"))}>{i["html"]}</span>'
                    for i in b["items"])
    return f'<div{_attrs(["chips", *b.get("classes", [])], _L(b))}>{items}</div>'


# ------------------------------------------------------------------ structured blocks

def r_question_rows(b: Block) -> str:
    """Numbered question list (`b-rows`)."""
    rows = "".join(f'<div{_attrs("b-row", r.get("style") or _L(b, "row"))}><span class="b-row__n">{escape(r["n"])}</span>'
                   f'<span{_attrs("b-row__t", r.get("text_style") or _L(b, "text"))}>{r["html"]}</span></div>'
                   for r in b["rows"])
    return f'<div{_attrs(["b-rows", *b.get("classes", [])], _L(b))}>{rows}</div>'


def r_checklist(b: Block) -> str:
    items = "".join(f'<div{_attrs("checklist__item", i.get("style") or _L(b, "item"))}>'
                    f'<span class="checklist__n">{escape(i["n"])}</span>'
                    f'<span class="checklist__text">{i["html"]}</span></div>' for i in b["items"])
    return f'<div{_attrs(["checklist", *b.get("classes", [])], _L(b))}>{items}</div>'


def r_example(b: Block) -> str:
    """Weak / Stronger (and muted) example card: tag + gloss, the quoted answer, the why, optional chips."""
    parts = []
    for p in b["parts"]:
        k = p["part"]
        if k == "head":
            parts.append(f'<div class="s-ex__head"><span class="s-ex__tag">{escape(p["tag"])}</span>'
                         f'<span class="s-ex__gloss">{p["gloss"]}</span></div>')
        elif k == "tag":
            parts.append(f'<div{_attrs("s-ex__tag", p.get("style"))}>{escape(p["text"])}</div>')
        elif k == "say":
            parts.append(f'<p{_attrs(["s-say", *p.get("classes", [])], p.get("style"))}>{p["html"]}</p>')
        elif k == "why":
            parts.append(f'<div{_attrs("s-why", p.get("style"))}>{p["html"]}</div>')
        elif k == "chips":
            parts.append(r_chips(p))
        else:
            raise ValueError(f"unknown example part {k!r}")
    return f'<div{_attrs(["s-ex", *b["classes"]], _L(b))}>{"".join(parts)}</div>'


def r_keep_in_mind(b: Block) -> str:
    title = f'<div class="keep-in-mind__title">{b["title"]}</div>' if b.get("title") else ""
    paras = "".join(f'<p{_attrs(None, p.get("style"))}>{p["html"]}</p>' for p in b["paragraphs"])
    return f'<div{_attrs("keep-in-mind", _L(b))}>{title}{paras}</div>'


def r_apex_take(b: Block) -> str:
    """APEX's opinion only (never official requirements)."""
    body = "".join(f'<p{_attrs(p.get("classes"), p.get("style"))}>{p["html"]}</p>' for p in b.get("paragraphs", []))
    return (f'<div{_attrs("apex-take", _L(b))}><div class="apex-take__label"><span>{escape(b["label"])}</span></div>'
            f'<div{_attrs("apex-take__headline", _L(b, "headline"))}>{b["headline"]}</div>{body}</div>')


def r_comparison_strip(b: Block) -> str:
    """Two labelled statements separated by a silver rule (`b-split`), e.g. THE MYTH / THE REAL PROBLEM."""
    def side(s: Block) -> str:
        return (f'<div><div{_attrs(s.get("label_classes", "micro"), s.get("label_style"))}>{escape(s["label"])}</div>'
                f'<div{_attrs(s.get("classes"), s.get("style"))}>{s["html"]}</div></div>')
    return (f'<div{_attrs("b-split", _L(b))}>{side(b["start"])}<div class="b-vrule"></div>{side(b["end"])}</div>')


def r_worksheet(b: Block) -> str:
    """Ruled write-in worksheet: numbered prompts, each with ruled answer lines of a fixed height."""
    rows = "".join(f'<div class="s-wq"><span class="s-wq__n">{escape(p["n"])}</span><div>'
                   f'<div class="s-wq__t">{p["html"]}</div>'
                   f'<div{_attrs("s-lines", p.get("lines_style") or _L(b, "lines"))}></div></div></div>'
                   for p in b["prompts"])
    return f'<div{_attrs("stack", _L(b))}>{rows}</div>'


def r_story_bank(b: Block) -> str:
    """Write-in matrix: a navy header row (situation + S/T/A/R + Reflection) and one numbered row per prompt."""
    L = b["layout"]
    head = (f'<div style="{escape(L["head_row"])}"><div style="{escape(L["head_first"])}">{b["first_column"]}</div>' +
            "".join(f'<div{_attrs(c.get("classes"), c["style"])}>{escape(c["text"])}</div>' for c in b["columns"]) +
            "</div>")
    rows = "".join(
        f'<div style="{escape(L["row"])}"><div style="{escape(L["row_first"])}">'
        f'<span class="num" style="{escape(L["row_num"])}">{escape(r["n"])}</span>{r["html"]}</div>' +
        "".join(f'<div style="{escape(st)}"></div>' for st in L["row_cells"]) + "</div>"
        for r in b["rows"])
    return f'<div style="{escape(L["root"])}">{head}{rows}</div>'


LAYOUT_CLASSES = {"grid", "cols-2", "cols-3", "cols-4", "cols-5", "cols-6", "cols-7", "span-2", "span-3", "stack", "row",
                  "row--between", "center", "mt-s", "mt-m", "mt-l", "gap-lg", "ltr", "latin", "ar", "b-hair"}


def r_container(b: Block) -> str:
    """A layout container (group, grid, stack, row) holding child blocks."""
    inner = "".join(render_block(c) for c in b["blocks"])
    return f'<div{_attrs(b.get("classes"), _L(b))}>{inner}</div>'


def r_panel(b: Block) -> str:
    """Deep-navy framework panel with the blueprint grid (`b-panel`), holding child blocks."""
    inner = "".join(render_block(c) for c in b["blocks"])
    return f'<div{_attrs(["b-panel", *b.get("classes", [])], _L(b))}>{inner}</div>'


def r_important(b: Block) -> str:
    """IMPORTANT callout: a navy head (tracked label + statement) over a body of child blocks."""
    body = "".join(render_block(c) for c in b["blocks"])
    return (f'<div{_attrs("important", _L(b))}><div{_attrs("important__head", _L(b, "head"))}>'
            f'<div class="apex-take__label"><span>{escape(b["label"])}</span></div>'
            f'<div{_attrs("important__statement", _L(b, "statement"))}>{b["statement"]}</div></div>'
            f'<div{_attrs("important__body", _L(b, "body"))}>{body}</div></div>')


def r_star_tile(b: Block) -> str:
    """S / T / A / R letter tile (navy, silver letter) or the Reflection tile (`--r`: metallic, navy "+")."""
    mods = [f"s-tile--{m}" for m in b.get("modifiers", [])]
    return f'<div{_attrs(["s-tile", *mods], _L(b))}><span>{escape(b["letter"])}</span></div>'


def r_rule(b: Block) -> str:
    """Decorative silver rule: horizontal hairline (b-hair, silver-rule) or vertical divider (b-vrule)."""
    return f'<div{_attrs(b["kind"], _L(b))}></div>'


def r_question_row(b: Block) -> str:
    return (f'<div{_attrs("b-row", _L(b))}><span class="b-row__n">{escape(b["n"])}</span>'
            f'<span{_attrs("b-row__t", _L(b, "text"))}>{b["html"]}</span></div>')


def r_sequence(b: Block) -> str:
    """Result / reflection sequence (`b-rail`): numbered steps joined by a rail."""
    inner = "".join(render_block(c) for c in b["blocks"])
    return f'<div{_attrs("b-rail", _L(b))}>{inner}</div>'


# ------------------------------------------------------------------ Opportunity Spotlight (F1) components

def r_comparison(b: Block) -> str:
    """Not-this / this comparison (`compare`): sides with a label and a value; `--no` / `--yes` mark the sides."""
    sides = "".join(
        f'<div{_attrs(["compare__side", f"compare__side--{s_["kind"]}"] if s_.get("kind") else "compare__side", s_.get("style"))}>'
        f'<div{_attrs("compare__label", s_.get("label_style"))}>{s_["label"]}</div>'
        + (f'<div{_attrs("compare__value", s_.get("value_style"))}>{s_["value"]}</div>' if "value" in s_ else "")
        + "".join(render_block(c) for c in s_.get("blocks", [])) + "</div>"
        for s_ in b["sides"])
    return f'<div{_attrs(["compare", *b.get("classes", [])], _L(b))}>{sides}</div>'


def r_facts(b: Block) -> str:
    """Quick-facts grid: label / value tiles (`facts` / `fact`)."""
    items = "".join(
        f'<div{_attrs(["fact", *f.get("classes", [])], f.get("style"))}><div{_attrs("fact__label", f.get("label_style"))}>{f["label"]}</div>'
        f'<div{_attrs(["fact__value", *f.get("value_classes", [])], f.get("value_style"))}>{f["value"]}</div></div>'
        for f in b["items"])
    return f'<div{_attrs(["facts", *b.get("classes", [])], _L(b))}>{items}</div>'


def r_mistakes(b: Block) -> str:
    """Numbered mistake cards: navy numeral tab + title (+ optional text)."""
    items = "".join(
        f'<div class="mistake"><div class="mistake__n"><span>{escape(m["n"])}</span></div>'
        f'<div{_attrs("mistake__body", m.get("body_style"))}>'
        f'<div{_attrs("mistake__title", m.get("title_style"))}>{m["title"]}</div>'
        + (f'<div{_attrs("mistake__text", m.get("text_style"))}>{m["text"]}</div>' if m.get("text") else "")
        + "</div></div>" for m in b["items"])
    return f'<div{_attrs(["mistakes", *b.get("classes", [])], _L(b))}>{items}</div>'


def r_route(b: Block) -> str:
    """Route / sequence of stops separated by arrows (or another separator glyph)."""
    parts = []
    for i, st in enumerate(b["stops"]):
        if i:
            parts.append(f'<div{_attrs("route__arrow", b.get("arrow_style"))}>{escape(b["arrow"])}</div>')
        parts.append(f'<div{_attrs("route__stop", st.get("style"))}>' +
                     "".join(render_block(c) for c in st["blocks"]) + "</div>")
    return f'<div{_attrs("route", _L(b))}>{"".join(parts)}</div>'


def r_closing_panel(b: Block) -> str:
    """Full-navy closing panel (the last page): eyebrow, statements, dash, foot, as child blocks."""
    return f'<div{_attrs("closing-panel", _L(b))}>{"".join(render_block(c) for c in b["blocks"])}</div>'


# Berea 2027 Brief (2026-12-21): engine components the Brief repeats (`card` 81, `stat` 16, `banner` 7).

def r_card(b: Block) -> str:
    """Engine card (`card` plus modifiers: --navy, --muted, --roomy, --struck, --silver, and layout classes), holding
    child blocks, or inline content (`html`) when the source card holds text directly."""
    inner = b["html"] if "html" in b else "".join(render_block(c) for c in b["blocks"])
    return f'<div{_attrs(["card", *b.get("classes", [])], _L(b))}>{inner}</div>'


def r_stat(b: Block) -> str:
    """Engine stat tile: a large value over a label (`stat`, `stat--deep`)."""
    return (f'<div{_attrs(["stat", *b.get("classes", [])], _L(b))}>'
            f'<div{_attrs("stat__value", _L(b, "value"))}>{b["value"]}</div>'
            f'<div{_attrs(["stat__label", *b.get("label_classes", [])], _L(b, "label"))}>{b["label"]}</div></div>')


def r_banner(b: Block) -> str:
    """Engine banner: one navy line made of spans (statement, optional muted or Latin continuation)."""
    items = "".join(f'<span{_attrs(i.get("classes"), i.get("style"))}>{i["html"]}</span>' for i in b["items"])
    return f'<div{_attrs(["banner", *b.get("classes", [])], _L(b))}>{items}</div>'


def r_markup(b: Block) -> str:
    """Verbatim fragment of an approved page (a one-off composition)."""
    return b["html"]


RENDERERS: dict[str, Callable[[Block], str]] = {
    "kicker": r_kicker, "chapter_kicker": r_chapter_kicker, "title": r_title, "text": r_text,
    "section_bar": r_section_bar, "chips": r_chips, "question_rows": r_question_rows, "checklist": r_checklist,
    "example": r_example, "keep_in_mind": r_keep_in_mind, "apex_take": r_apex_take,
    "comparison_strip": r_comparison_strip, "worksheet": r_worksheet, "story_bank": r_story_bank, "markup": r_markup,
    "container": r_container, "panel": r_panel, "important": r_important, "star_tile": r_star_tile, "rule": r_rule,
    "question_row": r_question_row, "sequence": r_sequence,
    "comparison": r_comparison, "facts": r_facts, "mistakes": r_mistakes, "route": r_route,
    "closing_panel": r_closing_panel, "card": r_card, "stat": r_stat, "banner": r_banner,
}


def render_block(b: Block) -> str:
    try:
        return RENDERERS[b["type"]](b)
    except KeyError as e:
        raise ValueError(f"unknown or incomplete block {b.get('type')!r}: missing {e}") from None


def walk(blocks: list[Block]):
    for b in blocks:
        yield b
        yield from walk(b.get("blocks") or [])


def coverage(pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Block counts over the whole tree (containers and their children)."""
    counts: dict[str, int] = {}
    for p in pages:
        for b in walk(p["blocks"]):
            counts[b["type"]] = counts.get(b["type"], 0) + 1
    total = sum(counts.values())
    typed = total - counts.get("markup", 0)
    return {"blocks": total, "typed": typed, "markup": counts.get("markup", 0),
            "typed_pct": round(100 * typed / total, 1) if total else 0.0, "by_type": dict(sorted(counts.items()))}
