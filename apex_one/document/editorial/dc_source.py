"""Static reading of Claude Design `dc-runtime` sources (React `DocPage` documents: TGS, FLEX, the Directory).

These sources are not runnable offline: `support.js` loads React, ReactDOM and Babel from a CDN at run time. They are
therefore never executed. This module reproduces, statically and at migration time only, the few dc-runtime rules
that decide what DOM the approved PDF was printed from (`support.js` in the registered archive):

1. the template is the text between `<x-dc>` and the last `</x-dc>`, parsed by the browser's own HTML parser
   (`template.innerHTML`; here Chromium, offline, so parsing is exact and no source script can run);
2. `walkText`: a whitespace-only text node is dropped unless it contains a literal space (U+0020); every other text
   node is kept verbatim;
3. `walkXImport`: `<x-import component-from-global-scope="NS.Name" a-b="v">` becomes `Name({aB: "v"})`; `{{ expr }}`
   attribute values resolve against the logic values; the wrapper is a `display:contents` div (layout-transparent);
4. `walkFor`: `<sc-for list="{{ name }}" as="c">` repeats its children once per list item, `{{ c.key }}` in text;
5. `walkElement`: plain elements keep their tag, attributes and inline style (React re-applies the same declarations).

Unsupported constructs (tables, `sc-if`, `dc-import`, partial `{{ }}` in text outside a loop) raise, so a source this
reader does not understand can never be migrated silently."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

Node = dict[str, Any]          # {"t": tag, "a": [[name, value], ...], "c": [children]} | {"x": text}

_XDC_OPEN = re.compile(r"<x-dc(?:\s[^>]*)?>")
_HOLE = re.compile(r"^\s*\{\{([\s\S]+?)\}\}\s*$")
_ANY_HOLE = re.compile(r"\{\{([\s\S]+?)\}\}")
UNSUPPORTED_TAGS = {"table", "tbody", "thead", "tfoot", "tr", "td", "th", "caption", "select", "sc-if", "sc-else",
                    "dc-import"}


class DcSourceError(ValueError):
    """The source uses a dc-runtime construct this static reader cannot reproduce exactly."""


def dc_template(src: str) -> str:
    """`parseDcText`: the raw template between `<x-dc …>` and the last `</x-dc>`."""
    m = _XDC_OPEN.search(src)
    close = src.rfind("</x-dc>")
    if not m or close < m.end():
        raise DcSourceError("no <x-dc> block: not a Design Component source")
    return src[m.end():close]


def dc_props(src: str) -> dict[str, Any]:
    """Declared component props with their defaults (`data-props` on the dc logic script)."""
    m = re.search(r'<script type="text/x-dc" data-dc-script data-props="([^"]*)"', src)
    if not m:
        return {}
    raw = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&"))
    return {k: v.get("default") for k, v in raw.items() if not k.startswith("$")}


def dc_logic(src: str) -> str:
    m = re.search(r'<script type="text/x-dc" data-dc-script[^>]*>([\s\S]*?)</script>', src)
    return m.group(1) if m else ""


def _literal_end(js: str, start: int) -> int:
    """Index after the `]` closing the array literal that opens at `start`, skipping double-quoted strings."""
    depth, i, n = 0, start, len(js)
    while i < n:
        ch = js[i]
        if ch == '"':
            i += 1
            while i < n and js[i] != '"':
                i += 2 if js[i] == "\\" else 1
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise DcSourceError("unterminated array literal in the dc logic")


def string_array_literals(js: str) -> dict[str, list]:
    """`const NAME = [ … ]` array literals whose items are double-quoted strings (TGS `items`) or arrays of
    double-quoted strings (FLEX `stories`, `plan`), read as JSON and never evaluated. What follows the literal (`;` or a
    `.map(…)` the document's Python port reproduces) is not interpreted. Any other literal is not returned."""
    out: dict[str, list] = {}
    for m in re.finditer(r"const\s+([A-Za-z_$][\w$]*)\s*=\s*\[", js):
        start = m.end() - 1
        try:
            v = json.loads(js[start:_literal_end(js, start)])
        except json.JSONDecodeError:              # not a plain data literal (identifiers, numbers…): not read
            continue
        if isinstance(v, list) and all(isinstance(s, str) or (isinstance(s, list) and all(isinstance(x, str) for x in s))
                                       for s in v):
            out[m.group(1)] = v
    return out


_PARSE_JS = """(src) => {
  const t = document.createElement('template');
  t.innerHTML = src;
  const walk = n => {
    if (n.nodeType === 3) return {x: n.nodeValue};
    if (n.nodeType !== 1) return null;
    const kids = n.localName === 'template' ? n.content.childNodes : n.childNodes;
    return {t: n.localName, a: [...n.attributes].map(a => [a.name, a.value]),
            c: [...kids].map(walk).filter(Boolean)};
  };
  return [...t.content.childNodes].map(walk).filter(Boolean);
}"""


def parse_fragment(html: str) -> list[Node]:
    """Parse with Chromium's HTML parser into a template (inert: nothing runs, nothing loads), offline."""
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    exe = find_chromium()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        try:
            page = browser.new_page()
            page.route("**/*", lambda r: r.abort())
            page.set_content("<!DOCTYPE html><html><head></head><body></body></html>")
            return page.evaluate(_PARSE_JS, html)
        finally:
            browser.close()


def attrs(n: Node) -> dict[str, str]:
    return dict(n.get("a", []))


def keep_text(t: str) -> bool:
    """`walkText`: whitespace-only text survives only when it contains a literal space."""
    return bool(t.strip()) or " " in t


def find(nodes: list[Node], pred) -> Node | None:
    for n in nodes:
        if "t" in n:
            if pred(n):
                return n
            hit = find(n["c"], pred)
            if hit:
                return hit
    return None


@dataclass
class XImport:
    component: str                     # e.g. "DocPage", "SectionBar"
    props: dict[str, Any]
    children: list[Node] = field(default_factory=list)


def _resolve(expr: str, vals: dict[str, Any]) -> Any:
    expr = expr.strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", expr):
        return int(expr) if "." not in expr else float(expr)
    cur: Any = vals
    for part in expr.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise DcSourceError(f"unresolved template value {{{{ {expr} }}}}")
        cur = cur[part]
    return cur


def _camel(k: str) -> str:
    return re.sub(r"-([a-z])", lambda m: m.group(1).upper(), k)


def ximport(n: Node, vals: dict[str, Any]) -> XImport:
    a = attrs(n)
    name = a.get("component-from-global-scope", "")
    if not name or "{{" in name:
        raise DcSourceError(f"x-import without a literal global component: {a}")
    props: dict[str, Any] = {}
    for k, v in n["a"]:
        if k in ("component-from-global-scope", "hint-size", "data-dc-tpl"):
            continue
        if k == "style" or k.startswith("style-"):
            raise DcSourceError("x-import host styles are not supported by the static reader")
        m = _HOLE.match(v)
        props[_camel(k)] = _resolve(m.group(1), vals) if m else v
    return XImport(component=name.rsplit(".", 1)[-1], props=props, children=n["c"])


def expand(nodes: list[Node], vals: dict[str, Any], *, scope: dict[str, Any] | None = None) -> list[Node]:
    """Apply walkText / walkFor to plain content (x-import children are expanded by their own renderer)."""
    out: list[Node] = []
    for n in nodes:
        if "x" in n:
            t = n["x"]
            if not keep_text(t):
                continue
            if "{{" in t:
                if scope is None:
                    raise DcSourceError(f"template value in text outside a loop: {t[:60]!r}")
                t = _ANY_HOLE.sub(lambda m: str(_resolve(m.group(1), {**vals, **scope})), t)
            out.append({"x": t})
            continue
        tag = n["t"]
        if tag in UNSUPPORTED_TAGS:
            raise DcSourceError(f"<{tag}> is not supported by the static dc reader")
        if tag == "sc-for":
            a = attrs(n)
            m = _HOLE.match(a.get("list", ""))
            if not m:
                raise DcSourceError("sc-for without a {{ list }}")
            items = _resolve(m.group(1), vals)
            name = a.get("as", "item")
            for it in items:
                out.extend(expand(n["c"], vals, scope={**(scope or {}), name: it}))
            continue
        if tag == "x-import":
            out.append(n)                  # left for the caller: components are not plain DOM
            continue
        for k, v in n["a"]:
            if "{{" in v:
                raise DcSourceError(f"template value in attribute {k} of <{tag}>")
        out.append({"t": tag, "a": [list(x) for x in n["a"]], "c": expand(n["c"], vals, scope=scope)})
    return out


def serialize(nodes: list[Node]) -> str:
    """HTML for plain nodes (no x-import). Attribute order and values are kept as written in the source."""
    from html import escape

    VOID = {"br", "img", "hr", "meta", "link", "input"}
    out = []
    for n in nodes:
        if "x" in n:
            out.append(escape(n["x"], quote=False))
            continue
        if n["t"] == "x-import":
            raise DcSourceError("serialize() got an x-import: render components first")
        a = "".join(f' {k}="{escape(v)}"' for k, v in n["a"])
        if n["t"] in VOID:
            out.append(f"<{n['t']}{a}>")
        else:
            out.append(f"<{n['t']}{a}>{serialize(n['c'])}</{n['t']}>")
    return "".join(out)


def text_of(nodes: list[Node]) -> str:
    return "".join(n["x"] if "x" in n else text_of(n["c"]) for n in nodes)
