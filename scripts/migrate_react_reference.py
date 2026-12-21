"""Migration of approved React / dc-runtime references (`DocPage` documents) into APEX ONE structured content.

These sources cannot be the renderer: `support.js` loads React, ReactDOM and Babel from a CDN, and every element is
styled inline. The migration therefore reads the source statically (apex_one.document.editorial.dc_source, which
reproduces the dc-runtime's parsing rules) and writes deterministic, offline content:

  1. the template between <x-dc> and </x-dc> is parsed by Chromium's HTML parser into an inert template, offline;
  2. the logic values the template refers to (`renderVals`) are rebuilt by a declared Python port per document, from
     the string arrays in the logic script (read as JSON, never executed); tests check the port against the script;
  3. every `DocPage` becomes a page record (variant, dir, signature); its label and program name are checked against
     the values the renderer computes, so they are not stored twice;
  4. every top-level element of a page body becomes a typed block when a recognizer's rendering is *exactly* the
     source fragment (same elements, attributes, declarations and text), otherwise a verbatim `markup` block.
Words are never edited. Page count, order and variants are preserved. Re-running reproduces the same file.

usage: .venv/bin/python scripts/migrate_react_reference.py [name ...]   (default: every registered document)"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from apex_one.document.editorial import dc_source as dc
from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.docpage_blocks import RECOGNIZERS, coverage, render_block

PKG = Path(ra.__file__).parent
ARCHIVE = "references/00-claude-design-project/project.zip"


def _tgs_values(props: dict[str, Any], arrays: dict[str, list[str]]) -> dict[str, Any]:
    """Port of the TGS logic `renderVals()`: signature defaults to "dome"; checklist = items with 2-digit numbers."""
    return {"signature": props.get("signature") or "dome",
            "checklist": [{"t": t, "n": f"{i + 1:02d}"} for i, t in enumerate(arrays["items"])]}


def _flex_values(props: dict[str, Any], arrays: dict[str, list]) -> dict[str, Any]:
    """Port of the FLEX logic `renderVals()`: stories / questions / checklist numbered with 2 digits, plan with plain
    integers (`n: i + 1`, rendered by the template as "1" … "8")."""
    def pad(i: int) -> str:
        return f"{i + 1:02d}"
    return {"signature": props.get("signature") or "dome",
            "stories": [{"tag": tag, "t": t, "n": pad(i)} for i, (tag, t) in enumerate(arrays["stories"])],
            "questions": [{"t": t, "n": pad(i)} for i, t in enumerate(arrays["questions"])],
            "plan": [{"t": t, "d": d, "n": i + 1} for i, (t, d) in enumerate(arrays["plan"])],
            "checklist": [{"t": t, "n": pad(i)} for i, t in enumerate(arrays["items"])]}


# Registered DocPage documents: name -> archive member, ids, family, logic port.
DOCUMENTS: dict[str, dict[str, Any]] = {
    "tgs_spotlight": {"member": "TGS 2027-28 Spotlight.dc.html", "id": "tgs-2027-28-spotlight",
                      "title": "TGS 2027-28 Spotlight", "family": "opportunity-spotlight",
                      "reference": "references/05-tgs-spotlight/", "values": _tgs_values},
    "flex_global": {"member": "FLEX Global 2027-28.dc.html", "id": "flex-global-2027-28",
                    "title": "FLEX Global 2027-28", "family": "opportunity-spotlight",
                    "reference": "references/06-flex-global/", "values": _flex_values},
}


def read_source(name: str) -> str:
    return ra.read_member(DOCUMENTS[name]["member"]).decode("utf-8")


def logic_values(name: str, src: str) -> dict[str, Any]:
    port: Callable = DOCUMENTS[name]["values"]
    return port(dc.dc_props(src), dc.string_array_literals(dc.dc_logic(src)))


# FLEX wraps every DocPage in a page frame the size of the page itself (no background, border or padding), so the
# frame adds nothing to the layout. It is accepted only in exactly this form; anything else between pages is refused.
PAGE_FRAME_STYLE = "width:816px;height:1056px"


def _kids(n: dc.Node) -> list[dc.Node]:
    return [c for c in n["c"] if not ("x" in c and not dc.keep_text(c["x"]))]


def page_frame(n: dc.Node, i: int) -> dc.Node:
    """The DocPage inside a FLEX page frame `<div data-document-role="page" data-label="Page N" style=…>`."""
    want = [["data-document-role", "page"], ["data-label", f"Page {i}"], ["style", PAGE_FRAME_STYLE]]
    kids = _kids(n)
    if n["a"] != want or len(kids) != 1 or kids[0].get("t") != "x-import":
        raise dc.DcSourceError(f"page {i}: unsupported page frame {n['a']} with {len(kids)} children")
    return kids[0]


def doc_pages(src: str, vals: dict[str, Any], *, frames: list[bool] | None = None) -> list[dc.XImport]:
    tree = dc.parse_fragment(dc.dc_template(src))
    doc = dc.find(tree, lambda n: dc.attrs(n).get("id") == "doc")
    if doc is None:
        raise dc.DcSourceError("no #doc container")
    pages = []
    seen: list[bool] = []
    for n in doc["c"]:
        if "x" in n:
            if dc.keep_text(n["x"]):
                raise dc.DcSourceError(f"text between pages: {n['x'][:40]!r}")
            continue
        framed = n["t"] == "div"
        if framed:
            n = page_frame(n, len(pages) + 1)
        seen.append(framed)
        if n["t"] != "x-import":
            raise dc.DcSourceError(f"<{n['t']}> between pages")
        x = dc.ximport(n, vals)
        if x.component != "DocPage":
            raise dc.DcSourceError(f"{x.component} between pages")
        pages.append(x)
    if len(set(seen)) > 1:
        raise dc.DcSourceError("some pages are framed and some are not")
    if frames is not None:
        frames[:] = seen
    return pages


def body_block(n: dc.Node, vals: dict[str, Any]) -> dict[str, Any]:
    if "x" in n:
        return {"type": "markup", "html": dc.serialize([n])}
    if n["t"] == "x-import":
        x = dc.ximport(n, vals)
        if x.component == "SectionBar":
            b = {"type": "section_bar", "html": dc.serialize(dc.expand(x.children, vals))}
            if x.props.get("level", 1) != 1:
                b["level"] = x.props["level"]
            if x.props.get("accent"):
                b["accent"] = x.props["accent"]
            return b
        raise dc.DcSourceError(f"unsupported component {x.component} in a page body")
    plain = dc.expand([n], vals)[0]
    source_html = dc.serialize([plain])
    for rec in RECOGNIZERS:
        try:
            b = rec(plain)
        except (KeyError, IndexError, ValueError, TypeError):
            b = None                                  # fail-soft: an unexpected shape stays verbatim
        if b is not None and render_block(b) == source_html:
            return b
    return {"type": "markup", "html": source_html}


def migrate(name: str) -> dict[str, Any]:
    spec = DOCUMENTS[name]
    src = read_source(name)
    vals = logic_values(name, src)
    frames: list[bool] = []
    pages = doc_pages(src, vals, frames=frames)
    total = len(pages)
    program = None
    out_pages = []
    for i, x in enumerate(pages, 1):
        p = x.props
        if p.get("pageLabel") != f"{i:02d} / {total:02d}":
            raise dc.DcSourceError(f"page {i}: label {p.get('pageLabel')!r} is not the computed one")
        if p.get("variant") == "continuation":
            program = program or p.get("programName")
            if p.get("programName") != program:
                raise dc.DcSourceError(f"page {i}: program name differs ({p.get('programName')!r})")
        if p.get("logoSrc") != "./assets/apex-logo.png":
            raise dc.DcSourceError(f"page {i}: unexpected logo {p.get('logoSrc')!r}")
        blocks = [body_block(n, vals) for n in x.children if not ("x" in n and not dc.keep_text(n["x"]))]
        page = {"variant": p.get("variant", "first"), "dir": p.get("dir", "ltr")}
        if p.get("signature", "dome") != vals.get("signature", "dome"):
            page["signature"] = p["signature"]
        page["blocks"] = blocks
        out_pages.append(page)
    return {
        "schema_version": 1,
        "kind": "docpage",
        "document": {"id": spec["id"], "title": spec["title"], "family": spec["family"], "program_name": program,
                     "brand": "APEX", "signature": vals.get("signature", "dome"), "page_numbers": True},
        "source": {"archive": ARCHIVE, "member": spec["member"], "sha256": ra.PINNED[spec["member"]],
                   "reference": spec["reference"], "engine": "dc-runtime (React DocPage), read statically",
                   **({"page_frame": PAGE_FRAME_STYLE} if any(frames) else {})},
        "pages": out_pages,
    }


def write(name: str, doc: dict[str, Any]) -> Path:
    path = PKG / "content" / f"{name}.yaml"
    header = (f"# {doc['document']['title']}: approved content, migrated verbatim by scripts/migrate_react_reference.py\n"
              f"# from {doc['source']['member']} (sha256 {doc['source']['sha256'][:12]}…). Do not edit the words.\n")
    path.write_text(header + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=100000),
                    encoding="utf-8")
    return path


if __name__ == "__main__":
    for nm in sys.argv[1:] or list(DOCUMENTS):
        d = migrate(nm)
        p = write(nm, d)
        print(nm, "->", p.relative_to(PKG.parents[2]), coverage(d["pages"]))
