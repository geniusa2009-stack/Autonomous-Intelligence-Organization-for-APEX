"""Planned units → guide pages. The result is an ordinary template-engine guide document for `compose_guide`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from apex_one.document.composition.model import Item, Source, mark
from apex_one.document.composition.planner import Decision, variant

Block = dict[str, Any]
HEADS = ("head", "heading")


@dataclass(frozen=True)
class Part:
    """Units `a`..`b` of one item (`b` None: to the end)."""
    item: str
    a: int = 0
    b: int | None = None

    @property
    def whole(self) -> bool:
        return self.a == 0 and self.b is None


def _text(classes: list[str], html: str) -> Block:
    return {"type": "text", "tag": "div", "classes": classes, "html": html}


def furniture(text: str, kind: str = "label") -> str:
    return mark(f"@{kind}", text)


def unit(it: Item, dec: Decision | None, part: Part, index: int = 0, count: int = 1) -> Block:
    """The `composed` block of one item or of one part of it."""
    d = it.data
    if it.type == "head":
        kids = ([_text(["kicker"], d["kicker"])] if d.get("kicker") else []) + (
            [{"type": "title", "html": d["title"]}] if d.get("title") else [])
        name = "section_head"
    elif it.type == "cover":
        kids = [_text([cls], d[k]) for k, cls in (("eyebrow", "cover-eyebrow"), ("program", "cover-program"),
                                                  ("year", "cover-year"), ("subtitle", "cover-subtitle")) if d.get(k)]
        kids.append({"type": "rule", "kind": "silver-rule"})
        name = "cover_head"
    elif it.type == "closing":
        lines = d["lines"]
        kids = [{"type": "closing_panel", "blocks": [
            *([_text(["closing-panel__eyebrow"], d["eyebrow"])] if d.get("eyebrow") else []),
            _text(["closing-panel__line1"], lines[0]), {"type": "rule", "kind": "closing-panel__dash"},
            *[_text(["closing-panel__line2"], x) for x in lines[1:]],
            *([_text(["closing-panel__foot"], d["foot"])] if d.get("foot") else [])]}]
        name = "closing_panel"
    else:
        kids, name = variant(it.type, dec.variant).build(it, part.a, part.b), dec.variant
        for k in kids:
            if k["type"] in ("important", "apex_take") and k["label"] in ("IMPORTANT", "APEX TAKE"):
                k["label"] = furniture(k["label"])
    role = it.type if it.type in ("head", "heading", "prose", "cover", "closing") else "box"
    return {"type": "composed", "id": it.id, "role": role, "variant": name, "blocks": kids,
            **({"part": f"{index + 1}/{count}"} if count > 1 else {})}


def continued(section: str, title: str, rtl: bool) -> Block:
    """Slim running line at the top of a page that continues a section: the section title, repeated as furniture."""
    return {"type": "composed", "id": f"{section}/continued", "role": "continued", "variant": "continued",
            "furniture": "continuation", "blocks": [
                {"type": "text", "tag": "span", "html": f"<strong>{title}</strong>"},
                {"type": "text", "tag": "span", "html": "تابع" if rtl else "continued"}]}


def guide_doc(src: Source, pages: list[dict[str, Any]], *, gap: int | None = None) -> dict[str, Any]:
    """`pages`: [{"variant", "blocks"}]. `gap` replaces the default space between components (px)."""
    m = src.meta
    out = [{"variant": p["variant"], "blocks": p["blocks"]} for p in pages]
    if gap is not None:                                  # one custom property, set where the engine sets others: inline
        for p in out:
            p["blocks"] = [{**b, "classes": [*b.get("classes", []), f"cb-gap-{gap}"]} for b in p["blocks"]]
    return {"schema_version": 1, "id": src.id, "family": "composition",
            "document": {"title": m["title"], "lang": m.get("lang", "ar"), "dir": m.get("dir", "rtl"),
                         "program_name": m["program_name"], "running_header": m.get("running_header", ""),
                         "stylesheet": "composition.css", "fields": {}}, "pages": out}
