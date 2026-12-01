"""DOM equivalence for editorial markup: two fragments are equivalent when they have the same element tree, the same
attributes (class order and CSS-declaration spacing ignored) and the same text (whitespace runs collapsed;
whitespace-only nodes between elements ignored). Used to prove a coded component reproduces the approved markup."""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

WS = re.compile(r"\s+")


def _style(v: str) -> tuple[tuple[str, str], ...]:
    decls = []
    for d in v.split(";"):
        if ":" in d:
            k, val = d.split(":", 1)
            decls.append((k.strip().lower(), WS.sub(" ", val.strip())))
    return tuple(decls)


def normalize(node: Any) -> Any:
    if isinstance(node, Comment):
        return None
    if isinstance(node, NavigableString):
        t = WS.sub(" ", str(node))
        return None if t.strip() == "" else ("#text", t)
    if isinstance(node, Tag):
        attrs = []
        for k, v in sorted(node.attrs.items()):
            if k == "class":
                v = tuple(sorted(v if isinstance(v, list) else v.split()))
            elif k == "style":
                v = _style(v)
            elif isinstance(v, list):
                v = tuple(v)
            attrs.append((k, v))
        return (node.name, tuple(attrs), _merge_text(node.children))
    return None


def _merge_text(children) -> tuple:
    """Adjacent text nodes (for example split by an empty comment) are one run of text for equivalence:
    serialised HTML cannot express node boundaries."""
    out: list = []
    for c in children:
        if isinstance(c, Comment):
            continue
        if isinstance(c, NavigableString):
            if out and isinstance(out[-1], str):
                out[-1] += str(c)
            else:
                out.append(str(c))
            continue
        out.append(c)
    norm = []
    for c in out:
        if isinstance(c, str):
            t = WS.sub(" ", c)
            if t.strip():
                norm.append(("#text", t))
        else:
            n = normalize(c)
            if n is not None:
                norm.append(n)
    return tuple(norm)


def fragment_tree(html: str) -> tuple:
    soup = BeautifulSoup(html, "html.parser")
    return _merge_text(soup.children)


def equivalent(a: str, b: str) -> bool:
    return fragment_tree(a) == fragment_tree(b)


def first_difference(a: str, b: str) -> str | None:
    ta, tb = fragment_tree(a), fragment_tree(b)
    if ta == tb:
        return None

    def walk(x: Any, y: Any, path: str) -> str | None:
        if x == y:
            return None
        if not (isinstance(x, tuple) and isinstance(y, tuple)) or len(x) != len(y) or (x and y and x[0] != y[0]):
            return f"{path}: {str(x)[:160]} != {str(y)[:160]}"
        if len(x) == 3 and isinstance(x[0], str) and x[0] != "#text":
            if x[1] != y[1]:
                return f"{path}<{x[0]}> attrs {x[1]} != {y[1]}"
            if len(x[2]) != len(y[2]):
                return f"{path}<{x[0]}> {len(x[2])} children != {len(y[2])}"
            for i, (cx, cy) in enumerate(zip(x[2], y[2])):
                d = walk(cx, cy, f"{path}/{x[0]}[{i}]")
                if d:
                    return d
        for i, (cx, cy) in enumerate(zip(x, y)):
            d = walk(cx, cy, f"{path}[{i}]")
            if d:
                return d
        return f"{path}: differs"
    return walk(ta, tb, "")
