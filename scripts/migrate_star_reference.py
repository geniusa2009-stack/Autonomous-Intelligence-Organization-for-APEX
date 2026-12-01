"""One-time migration of the approved STAR Method Guide into APEX ONE structured content + stylesheets.

Reads only hash-pinned files from references/00-claude-design-project/project.zip and writes:
  apex_one/document/editorial/styles/engine.css        the approved engine stylesheet (font-face rules removed;
                                                        reference fonts are declared by the renderer)
  apex_one/document/editorial/styles/skills_guide.css  the STAR guide's own component styles
  apex_one/document/editorial/content/star_method_guide.yaml  38 pages of blocks

Every typed block is accepted only if its rendered markup is DOM-equivalent to the approved element; otherwise the
element is kept verbatim as a `markup` block. Words are never edited. Re-running reproduces the same files.

usage: .venv/bin/python scripts/migrate_star_reference.py"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml
from bs4 import BeautifulSoup, NavigableString, Tag

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.dom import equivalent
from apex_one.document.editorial.guide_blocks import LAYOUT_CLASSES, TEXT_CLASSES, coverage, render_block

PKG = Path(ra.__file__).parent
SOURCE = "documents/star-method/STAR Method Guide.html"
ENGINE_CSS = "templates/apex-document/apex-document.css"


def inner(el: Tag) -> str:
    return "".join(str(c) for c in el.children).strip()


def kids(el: Tag) -> list[Tag]:
    return [c for c in el.children if isinstance(c, Tag)]


def cls(el: Tag) -> list[str]:
    return list(el.get("class") or [])


def lay(**parts: str | None) -> dict | None:
    d = {k: v for k, v in parts.items() if v}
    return d or None


# ------------------------------------------------------------------ recognizers (each returns a block or None)

def rec_kicker(el):
    if el.name == "div" and cls(el) == ["kicker"] and not kids(el):
        return {"type": "kicker", "text": el.get_text(), "layout": lay(root=el.get("style"))}


def rec_chapter_kicker(el):
    k = kids(el)
    if cls(el) == ["row", "row--between"] and len(k) == 2 and cls(k[0]) == ["kicker"] and cls(k[1]) == ["micro", "ar"]:
        return {"type": "chapter_kicker", "text": k[0].get_text(), "note": k[1].get_text(),
                "layout": lay(root=el.get("style"), kicker=k[0].get("style"), note=k[1].get("style"))}


def rec_title(el):
    if el.name == "div" and cls(el) == ["page-title"]:
        return {"type": "title", "html": inner(el), "layout": lay(root=el.get("style"))}


INLINE = ("strong", "b", "span", "br", "bdi", "em")


def rec_text(el):
    c = cls(el)
    if el.name in ("p", "div") and set(c) <= TEXT_CLASSES and all(k.name in INLINE for k in kids(el)) \
            and el.get_text().strip():
        b = {"type": "text", "tag": el.name, "classes": c or None, "html": inner(el), "layout": lay(root=el.get("style"))}
        if el.name == "p":
            b.pop("tag")
        return b


def rec_section_bar(el):
    if el.name == "h2" and cls(el) == ["section-bar"]:
        return {"type": "section_bar", "html": inner(el), "layout": lay(root=el.get("style"))}


def rec_chips(el):
    c = cls(el)
    if c and c[0] == "chips" and all(k.name == "span" and "chip" in cls(k) for k in kids(el)):
        return {"type": "chips", "classes": c[1:],
                "items": [{"html": inner(k), **({"classes": cls(k)[1:]} if cls(k)[1:] else {}),
                           **({"style": k.get("style")} if k.get("style") else {})} for k in kids(el)],
                "layout": lay(root=el.get("style"))}


def rec_question_rows(el):
    c = cls(el)
    if c and c[0] == "b-rows" and all(cls(k) == ["b-row"] for k in kids(el)):
        rows = []
        for r in kids(el):
            n, t = kids(r)
            row = {"n": n.get_text(), "html": inner(t)}
            if r.get("style"):
                row["style"] = r["style"]
            if t.get("style"):
                row["text_style"] = t["style"]
            rows.append(row)
        return {"type": "question_rows", "classes": c[1:], "rows": rows, "layout": lay(root=el.get("style"))}


def rec_checklist(el):
    c = cls(el)
    if c and c[0] == "checklist" and all(cls(k) == ["checklist__item"] for k in kids(el)):
        items = []
        for it in kids(el):
            n, t = kids(it)
            item = {"n": n.get_text(), "html": inner(t)}
            if it.get("style"):
                item["style"] = it["style"]
            items.append(item)
        return {"type": "checklist", "classes": c[1:], "items": items, "layout": lay(root=el.get("style"))}


def rec_example(el):
    c = cls(el)
    if not (c and c[0] == "s-ex"):
        return None
    parts = []
    for k in kids(el):
        kc = cls(k)
        if kc == ["s-ex__head"]:
            tag, gloss = kids(k)
            parts.append({"part": "head", "tag": tag.get_text(), "gloss": inner(gloss)})
        elif kc == ["s-ex__tag"]:
            parts.append({"part": "tag", "text": k.get_text(), **({"style": k["style"]} if k.get("style") else {})})
        elif kc and kc[0] == "s-say":
            parts.append({"part": "say", "html": inner(k), **({"classes": kc[1:]} if kc[1:] else {}),
                          **({"style": k["style"]} if k.get("style") else {})})
        elif kc == ["s-why"]:
            parts.append({"part": "why", "html": inner(k), **({"style": k["style"]} if k.get("style") else {})})
        elif kc and kc[0] == "chips":
            ch = rec_chips(k)
            if not ch:
                return None
            ch["part"] = "chips"
            parts.append(ch)
        else:
            return None
    return {"type": "example", "classes": c[1:], "parts": parts, "layout": lay(root=el.get("style"))}


def rec_keep_in_mind(el):
    if cls(el) != ["keep-in-mind"]:
        return None
    k = kids(el)
    title = None
    if k and cls(k[0]) == ["keep-in-mind__title"]:
        title, k = inner(k[0]), k[1:]
    if not all(p.name == "p" and not cls(p) for p in k):
        return None
    return {"type": "keep_in_mind", "title": title,
            "paragraphs": [{"html": inner(p), **({"style": p["style"]} if p.get("style") else {})} for p in k],
            "layout": lay(root=el.get("style"))}


def rec_apex_take(el):
    if cls(el) != ["apex-take"]:
        return None
    k = kids(el)
    if len(k) < 2 or cls(k[0]) != ["apex-take__label"] or cls(k[1]) != ["apex-take__headline"]:
        return None
    paras = [{"html": inner(p), **({"classes": cls(p)} if cls(p) else {}), **({"style": p["style"]} if p.get("style")
                                                                            else {})} for p in k[2:]]
    if not all(p.name == "p" for p in k[2:]):
        return None
    return {"type": "apex_take", "label": k[0].get_text(), "headline": inner(k[1]), "paragraphs": paras,
            "layout": lay(root=el.get("style"), headline=k[1].get("style"))}


def rec_comparison_strip(el):
    if cls(el) != ["b-split"]:
        return None
    k = kids(el)
    if len(k) != 3 or cls(k[1]) != ["b-vrule"]:
        return None

    def side(s):
        lab, txt = kids(s)
        return {"label": lab.get_text(), "label_classes": " ".join(cls(lab)),
                **({"label_style": lab["style"]} if lab.get("style") else {}), "html": inner(txt),
                **({"classes": " ".join(cls(txt))} if cls(txt) else {}), **({"style": txt["style"]} if txt.get("style")
                                                                            else {})}
    return {"type": "comparison_strip", "start": side(k[0]), "end": side(k[2]), "layout": lay(root=el.get("style"))}


def rec_worksheet(el):
    if cls(el) != ["stack"] or not kids(el) or not all(cls(k) == ["s-wq"] for k in kids(el)):
        return None
    prompts = []
    for q in kids(el):
        n, body = kids(q)
        t, lines = kids(body)
        prompts.append({"n": n.get_text(), "html": inner(t), **({"lines_style": lines["style"]} if lines.get("style")
                                                                 else {})})
    return {"type": "worksheet", "prompts": prompts, "layout": lay(root=el.get("style"))}


def rec_story_bank(el):
    k = kids(el)
    if el.name != "div" or cls(el) or len(k) < 3:
        return None
    head = k[0]
    hk = kids(head)
    if len(hk) != 6 or not all(len(kids(r)) == 6 for r in k[1:]):
        return None
    rows, row_cells = [], None
    for r in k[1:]:
        first, *cells = kids(r)
        num = first.find("span", class_="num")
        if num is None:
            return None
        rest = "".join(str(c) for c in first.children if c is not num).strip()
        rows.append({"n": num.get_text(), "html": rest})
        sts = [c.get("style", "") for c in cells]
        if row_cells is None:
            row_cells = sts
        if sts != row_cells or r.get("style") != k[1].get("style") or first.get("style") != kids(k[1])[0].get("style"):
            return None
    return {"type": "story_bank", "first_column": inner(hk[0]),
            "columns": [{"text": c.get_text(), "style": c.get("style"), **({"classes": " ".join(cls(c))} if cls(c) else {})}
                        for c in hk[1:]],
            "rows": rows,
            "layout": {"root": el.get("style"), "head_row": head.get("style"), "head_first": hk[0].get("style"),
                       "row": k[1].get("style"), "row_first": kids(k[1])[0].get("style"),
                       "row_num": kids(k[1])[0].find("span", class_="num").get("style"), "row_cells": row_cells}}


def _no_loose_text(el):
    return not any(isinstance(c, NavigableString) and c.strip() for c in el.children)


def rec_panel(el):
    c = cls(el)
    if el.name == "div" and c and c[0] == "b-panel" and kids(el) and _no_loose_text(el):
        return {"type": "panel", "classes": c[1:] or None, "blocks": [to_block(k) for k in kids(el)],
                "layout": lay(root=el.get("style"))}


def rec_container(el):
    c = cls(el)
    if el.name == "div" and set(c) <= LAYOUT_CLASSES and kids(el) and _no_loose_text(el) \
            and not all(k.name in INLINE for k in kids(el)):
        return {"type": "container", "classes": c or None, "blocks": [to_block(k) for k in kids(el)],
                "layout": lay(root=el.get("style"))}


def rec_important(el):
    if cls(el) != ["important"]:
        return None
    k = kids(el)
    if len(k) != 2 or cls(k[0]) != ["important__head"] or cls(k[1]) != ["important__body"]:
        return None
    hk = kids(k[0])
    if len(hk) != 2 or cls(hk[0]) != ["apex-take__label"] or cls(hk[1]) != ["important__statement"]:
        return None
    return {"type": "important", "label": hk[0].get_text(), "statement": inner(hk[1]),
            "blocks": [to_block(x) for x in kids(k[1])],
            "layout": lay(root=el.get("style"), head=k[0].get("style"), statement=hk[1].get("style"),
                          body=k[1].get("style"))}


def rec_star_tile(el):
    c = cls(el)
    k = kids(el)
    if c and c[0] == "s-tile" and all(m.startswith("s-tile--") for m in c[1:]) and len(k) == 1 and k[0].name == "span":
        return {"type": "star_tile", "letter": k[0].get_text(), "modifiers": [m[len("s-tile--"):] for m in c[1:]] or None,
                "layout": lay(root=el.get("style"))}


def rec_rule(el):
    c = cls(el)
    if len(c) == 1 and c[0] in ("b-hair", "b-vrule", "silver-rule") and not el.get_text().strip() and not kids(el):
        return {"type": "rule", "kind": c[0], "layout": lay(root=el.get("style"))}


def rec_question_row(el):
    k = kids(el)
    if cls(el) == ["b-row"] and len(k) == 2 and cls(k[0]) == ["b-row__n"] and cls(k[1]) == ["b-row__t"]:
        return {"type": "question_row", "n": k[0].get_text(), "html": inner(k[1]),
                "layout": lay(root=el.get("style"), text=k[1].get("style"))}


def rec_sequence(el):
    if cls(el) == ["b-rail"] and kids(el) and _no_loose_text(el):
        return {"type": "sequence", "blocks": [to_block(k) for k in kids(el)], "layout": lay(root=el.get("style"))}


RECOGNIZERS = [rec_star_tile, rec_rule, rec_question_row, rec_sequence, rec_chapter_kicker, rec_kicker, rec_title, rec_section_bar, rec_chips, rec_question_rows, rec_checklist,
               rec_example, rec_keep_in_mind, rec_apex_take, rec_comparison_strip, rec_worksheet, rec_story_bank,
               rec_important, rec_panel, rec_text, rec_container]


def to_block(el: Tag) -> dict:
    for rec in RECOGNIZERS:
        try:
            b = rec(el)
        except (ValueError, TypeError, AttributeError, KeyError):
            b = None                      # structure does not fit this component: try the next one
        if b is None:
            continue
        b = {k: v for k, v in b.items() if v is not None}
        if equivalent(render_block(b), str(el)):
            return b
    return {"type": "markup", "html": str(el)}


def migrate() -> dict:
    src = ra.read_member(SOURCE).decode("utf-8")
    soup = BeautifulSoup(src, "html.parser")
    styles = PKG / "styles"
    styles.mkdir(exist_ok=True)
    engine = ra.read_member(ENGINE_CSS).decode("utf-8")
    engine_no_faces = re.sub(r"@font-face\{[^}]*\}\n?", "", engine)
    (styles / "engine.css").write_text(
        "/* APEX document engine stylesheet: verbatim from the approved reference\n"
        f"   ({ENGINE_CSS}, sha256 {ra.PINNED[ENGINE_CSS]}), with its three @font-face rules removed:\n"
        "   reference fonts are declared by apex_one.document.editorial (hash-pinned files, same family names). */\n"
        + engine_no_faces, encoding="utf-8")
    local = soup.find("style").string
    (styles / "skills_guide.css").write_text(
        "/* Skills Guide (F2) component styles: verbatim from the approved STAR Method Guide\n"
        f"   ({SOURCE}, sha256 {ra.PINNED[SOURCE]}). */" + local, encoding="utf-8")

    cfg_script = soup.find("script", src=False).string
    def cfgval(key):
        return re.search(rf'{key}:\s*"([^"]*)"', cfg_script).group(1)

    pages = []
    for sec in soup.select("section.page"):
        body = sec.select_one(".page-body")
        variant = [c for c in cls(sec) if c != "page"][0]
        blocks = []
        for el in body.children:
            if isinstance(el, NavigableString):
                if el.strip():
                    raise SystemExit(f"loose text in {sec.get('data-label')}: {el!r}")
                continue
            if isinstance(el, Tag):
                blocks.append(to_block(el))
        pages.append({"label": sec.get("data-label"), "variant": variant, "blocks": blocks})
    doc = {"schema_version": 1, "id": "star-method-guide", "family": "skills-guide",
           "source": {"archive": "references/00-claude-design-project/project.zip", "member": SOURCE,
                      "sha256": ra.PINNED[SOURCE]},
           "document": {"title": soup.title.get_text(), "lang": "ar", "dir": "rtl",
                        "program_name": cfgval("programName"), "running_header": cfgval("runningHeader")},
           "pages": pages}
    out = PKG / "content" / "star_method_guide.yaml"
    out.write_text("# STAR Method Guide: structured content migrated verbatim from the approved reference.\n"
                   "# Generated by scripts/migrate_star_reference.py; words are never edited.\n"
                   + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=100000), encoding="utf-8")
    return coverage(pages)


if __name__ == "__main__":
    cov = migrate()
    print(cov)
    sys.exit(0)
