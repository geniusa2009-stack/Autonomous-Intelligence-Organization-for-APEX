"""Source model: a composition document, its semantic items and the identity of every piece of required text.

An *item* is one meaning-bearing unit (a paragraph, a dated sequence, a table...). An *atom* is one piece of text in it
that a reader must receive: a cell, a bullet, a label, a paragraph. Atom ids come from the content itself, so moving
an item does not rename it and changing its words does. The ids travel inside the text through every later stage as
private-use markers, and end as `data-cid` attributes in the HTML; that is what makes a loss detectable anywhere."""

from __future__ import annotations

import copy
import hashlib
import html as _html
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from bs4 import BeautifulSoup, NavigableString

from apex_one.document.editorial.fields import bind_fields, resolve
from apex_one.document.editorial.guide_blocks import MARK_CLOSE, MARK_MID, MARK_OPEN, MARK_PIECE, render_block
from apex_one.document.editorial.semantic_tokens import token_source

KIND = "composition"
ITEM_TYPES = ("prose", "heading", "events", "tasks", "steps", "contrast", "facts", "figures", "table", "restriction",
              "note", "opinion", "points", "image", "authored")
_BIDI = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\u00ad]")
_VALUE = re.compile(token_source(latin="A-Za-z\u00c0-\u024f", currency="$€£¥₹"))
_NUMBER = re.compile(r"[0-9\u0660-\u0669]+(?:[.,:/][0-9\u0660-\u0669]+)*")
SPLIT_PROSE_CHARS = 320                 # shorter paragraphs are never divided


class ContentError(ValueError):
    """The composition document is not valid."""


@dataclass
class Atom:
    id: str
    kind: str
    html: str
    item: str
    section: str
    order: int
    text: str = ""
    values: list[str] = field(default_factory=list)       # numbers, dates, amounts, ranges: must survive exactly
    links: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if k != "html"}


@dataclass
class Item:
    id: str
    type: str
    data: dict[str, Any]
    section: str
    atoms: list[Atom] = field(default_factory=list)


@dataclass
class Section:
    id: str
    kicker: str | None
    title: str | None
    items: list[Item]
    head: Item | None = None


@dataclass
class Source:
    id: str
    meta: dict[str, Any]
    sections: list[Section]
    cover: Section | None
    closing: Item | None
    sha256: str

    @property
    def items(self) -> list[Item]:
        out = [] if self.cover is None else ([self.cover.head] if self.cover.head else []) + self.cover.items
        for s in self.sections:
            out += ([s.head] if s.head else []) + s.items
        return out + ([self.closing] if self.closing else [])

    @property
    def atoms(self) -> list[Atom]:
        return [a for i in self.items for a in i.atoms]


# ------------------------------------------------------------------ text

def normalize(text: str) -> str:
    """Visible text without bidi controls, whitespace collapsed. Characters stay as written: … is not ... and m² is not m2,
    so a rewritten character is a change, and text lifted through here is still the author's."""
    return re.sub(r"\s+", " ", _BIDI.sub("", unicodedata.normalize("NFC", text))).strip()


def visible_text(fragment: str) -> str:
    if "<" not in fragment and "&" not in fragment:
        return normalize(fragment)
    soup = BeautifulSoup(fragment, "html.parser")
    for br in soup.find_all("br"):
        br.replace_with(" ")
    return normalize(soup.get_text())


def critical_values(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text)
    spans = [m.span() for m in _VALUE.finditer(text)]
    spans += [m.span() for m in _NUMBER.finditer(text) if not any(a <= m.start() < b for a, b in spans)]
    return [text[a:b].strip() for a, b in sorted(spans)]


def _sha(obj: Any, n: int = 8) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:n]


def mark(cid: str, fragment: str, piece: str = "") -> str:
    return f"{MARK_OPEN}{cid}{MARK_PIECE}{piece}{MARK_MID}{fragment}{MARK_CLOSE}"


# ------------------------------------------------------------------ paragraph pieces

_SENT = re.compile(r"(?<=[.!?؟۔…])\s+")
_CLAUSE = re.compile(r"(?<=[،؛;,:])\s+")
QUALIFIER = re.compile(r"^(?:إلا|لكن|ولكن|بس|بشرط|ما عدا|باستثناء|however\b|but\b|unless\b|except\b|provided\b|"
                       r"only if\b|subject to\b|this does not\b)", re.I)


def _cuts(fragment: str, rx: re.Pattern[str]) -> list[str]:
    """Split at `rx` outside tags only (never inside a link or an emphasised phrase)."""
    depth, spans, pos = 0, [], 0
    for m in re.finditer(r"<(/?)([a-zA-Z0-9]+)[^>]*?(/?)>", fragment):
        if depth == 0:
            spans.append((pos, m.start()))
        if not (m[3] or m[2].lower() == "br"):
            depth += -1 if m[1] else 1
        pos = m.end()
    if depth == 0:
        spans.append((pos, len(fragment)))
    out, last = [], 0
    for m in rx.finditer(fragment):
        if any(a <= m.start() and m.end() <= b for a, b in spans):
            out.append(fragment[last:m.end()])
            last = m.end()
    return [*out, fragment[last:]] if fragment[last:].strip() else out


def prose_pieces(fragment: str) -> list[str]:
    """Pieces a long paragraph may be divided into, at sentence ends. A sentence too long for that falls back to
    clause marks, then to groups of 12 words. A piece that opens with a qualification stays with what it limits."""
    if len(visible_text(fragment)) < SPLIT_PROSE_CHARS:
        return [fragment]
    parts: list[str] = []
    for s in _cuts(fragment, _SENT):
        if len(s) <= 500:
            parts.append(s)
            continue
        for c in _cuts(s, _CLAUSE):
            if len(c) <= 500:
                parts.append(c)
                continue
            words = _cuts(c, re.compile(r"\s+"))
            parts += ["".join(words[i:i + 12]) for i in range(0, len(words), 12)]
    out: list[str] = []
    for p in parts:
        if out and QUALIFIER.match(visible_text(p)):
            out[-1] += p
        else:
            out.append(p)
    return out


# ------------------------------------------------------------------ atoms of each item type

class _Marker:
    def __init__(self, item: Item, start: int):
        self.item, self.n = item, start

    def __call__(self, key: str, kind: str, fragment: str, *, pieces: bool = False) -> str:
        fragment = str(fragment)
        text = visible_text(fragment)
        if not text:
            return fragment
        cid = f"{self.item.id}.{key}"
        links = [a["href"] for a in BeautifulSoup(fragment, "html.parser").select("a[href]")] if "<a" in fragment else []
        self.item.atoms.append(Atom(cid, kind, fragment, self.item.id, self.item.section, self.n, text,
                                    critical_values(visible_text(re.sub(r"(<[^>]+>)", r" \1 ", fragment)) if ">" in fragment else text), links))
        self.n += 1
        ps = prose_pieces(fragment) if pieces else [fragment]
        return mark(cid, fragment) if len(ps) == 1 else [mark(cid, p, str(i)) for i, p in enumerate(ps)]


def _mark_markup(m: _Marker, markup: str) -> str:
    """A finished fragment (an author's block as it is rendered): every element with text of its own becomes an atom (its inline children included)."""
    soup, n = BeautifulSoup(markup, "html.parser"), 0
    inline = {"span", "strong", "b", "em", "i", "bdi", "a", "br", "small", "sub", "sup", "u", "s"}
    for el in soup.find_all(True):
        if el.find_parent(attrs={"data-cid": True}) or not any(
                isinstance(c, NavigableString) and str(c).strip() for c in el.children):
            continue
        if any(getattr(c, "name", None) and c.name not in inline for c in el.children):
            for c in list(el.children):                 # mixed text and blocks: the loose text gets its own span
                if isinstance(c, NavigableString) and str(c).strip():
                    s = soup.new_tag("span")
                    c.wrap(s)
                    m(f"m{n}", "markup", _html.escape(str(c)))
                    s["data-cid"] = m.item.atoms[-1].id
                    n += 1
            continue
        m(f"m{n}", "markup", el.decode_contents())
        el["data-cid"] = m.item.atoms[-1].id
        n += 1
    return str(soup)


def _need(d: dict[str, Any], *keys: str) -> None:
    for k in keys:
        if d.get(k) in (None, "", []):
            raise ContentError(f"{d.get('type')}: {k} required")


def _mark_item(item: Item, start: int) -> int:
    """Validate one item, register its atoms and leave marked text in `item.data`."""
    d, t, m = copy.deepcopy(item.data), item.type, _Marker(item, start)
    if t == "prose":
        _need(d, "text")
        d["text"] = m("text", "paragraph", d["text"], pieces=not d.get("keep_together"))
    elif t == "heading":
        _need(d, "text")
        d["text"] = m("text", "heading", d["text"])
    elif t in ("events", "tasks", "steps", "facts", "figures"):
        _need(d, "items")
        keys = {"events": ("when", "title", "note"), "tasks": ("n", "text", "tag"), "steps": ("n", "title", "text"),
                "facts": ("label", "value"), "figures": ("value", "label")}[t]
        for i, it in enumerate(d["items"]):
            _need({"type": t, **it}, next(k for k in keys if k != "n"))
            for k in keys:
                if it.get(k) not in (None, ""):
                    it[k] = m(f"{i}.{k}", {"when": "date", "tag": "label", "n": "number"}.get(k, k), it[k])
    elif t == "points":
        _need(d, "items")
        d["items"] = [m(f"{i}", "bullet", x) for i, x in enumerate(d["items"])]
    elif t == "contrast":
        _need(d, "sides")
        for i, s in enumerate(d["sides"]):
            _need({"type": t, **s}, "label")
            s["label"] = m(f"{i}.label", "label", s["label"])
            if s.get("value"):
                s["value"] = m(f"{i}.value", "value", s["value"])
            s["items"] = [m(f"{i}.i{j}", "bullet", x) for j, x in enumerate(s.get("items") or [])]
    elif t == "table":
        _need(d, "columns", "rows")
        if any(len(r) != len(d["columns"]) for r in d["rows"]):
            raise ContentError(f"table {item.id}: every row needs {len(d['columns'])} cells")
        if d.get("caption"):
            d["caption"] = m("caption", "caption", d["caption"])
        d["columns"] = [m(f"h{j}", "column", c) for j, c in enumerate(d["columns"])]
        d["rows"] = [[m(f"r{i}c{j}", "cell", c) for j, c in enumerate(r)] for i, r in enumerate(d["rows"])]
    elif t in ("restriction", "opinion", "note"):
        main = {"restriction": "statement", "opinion": "headline", "note": "title"}[t]
        if t != "note":
            _need(d, main)
        for k in ("label", main):
            if d.get(k):
                d[k] = m(k, "label" if k == "label" else t, d[k])
        d["paragraphs"] = [m(f"p{i}", "paragraph", p) for i, p in enumerate(d.get("paragraphs") or [])]
    elif t == "image":
        _need(d, "src", "alt")
        if d.get("caption"):
            d["caption"] = m("caption", "caption", d["caption"])
    elif t == "authored":
        _need(d, "block")
        d["block"] = {"type": "markup", "html": _mark_markup(m, render_block(d["block"]))}
    elif t in ("head", "cover", "closing"):
        for k in ("kicker", "eyebrow", "title", "program", "year", "subtitle", "foot"):
            if d.get(k):
                d[k] = m(k, "heading", d[k])
        d["lines"] = [m(f"l{i}", "statement", x) for i, x in enumerate(d.get("lines") or [])]
    item.data = d
    return m.n


# ------------------------------------------------------------------ loading

def load_source(doc: dict[str, Any]) -> Source:
    if doc.get("schema_version") != 1 or doc.get("kind") != KIND:
        raise ContentError("composition content: schema_version 1 and kind composition required")
    meta = doc.get("document") or {}
    for k in ("title", "program_name"):
        if not meta.get(k):
            raise ContentError(f"composition content: document.{k} required")
    if meta.get("dir", "rtl") not in ("rtl", "ltr"):
        raise ContentError("document.dir must be rtl or ltr")
    if not doc.get("id") or not doc.get("sections"):
        raise ContentError("composition content: id and at least one section required")
    seen: dict[str, int] = {}

    def unique(base: str) -> str:
        seen[base] = seen.get(base, 0) + 1
        return base if seen[base] == 1 else f"{base}-{seen[base]}"

    order = 0

    def make(type_: str, data: dict[str, Any], section: str) -> Item:
        nonlocal order
        it = Item(unique(data.get("id") or f"{section}/{type_}-{_sha(data)}"), type_, data, section)
        order = _mark_item(it, order)
        return it

    def build(raw: dict[str, Any], sid: str, head_type: str, head_keys: tuple[str, ...]) -> Section:
        head = {k: raw[k] for k in head_keys if raw.get(k)}
        h = make(head_type, head, sid) if head else None
        items = []
        for c in raw.get("content") or []:
            if not isinstance(c, dict) or c.get("type") not in ITEM_TYPES:
                raise ContentError(f"section {sid}: unknown item type {c.get('type') if isinstance(c, dict) else c!r}")
            items.append(make(c["type"], c, sid))
        return Section(sid, raw.get("kicker"), raw.get("title"), items, h)

    cover = build(doc["cover"], "cover", "cover", ("eyebrow", "program", "year", "subtitle")) if doc.get("cover") else None
    sections = [build(s, unique(s.get("id") or f"s-{_sha([s.get('kicker'), s.get('title')])}"), "head", ("kicker", "title"))
                for s in doc["sections"]]
    closing = make("closing", doc["closing"], "closing") if doc.get("closing") else None
    src = Source(doc["id"], meta, sections, cover, closing, _sha(doc, 64))
    if not src.atoms:
        raise ContentError("composition content has no text")
    return src


# ------------------------------------------------------------------ existing guide content → structured content

def _bare(b: dict[str, Any], *allowed: str) -> bool:
    return set(b) <= {"type", *allowed}


def _numbered(i: dict[str, Any], k: int) -> dict[str, Any]:
    """The author's own number, kept as content when it is not simply the position (a list that counts on)."""
    n = str(i.get("n") or "")
    return {"n": n} if n and n.lstrip("0") != str(k) else {}


def lift_block(b: dict[str, Any]) -> list[dict[str, Any]]:
    """The semantic items of one typed guide block. Only structures whose meaning is certain are lifted; anything else
    stays an `authored` block, used as it is. No word is changed either way."""
    t = b["type"]
    if t == "section_bar" and _bare(b, "html"):
        return [{"type": "heading", "text": b["html"]}]
    if t == "text" and not b.get("field") and "body" in (b.get("classes") or []) and not b.get("layout"):
        return [{"type": "prose", "text": b["html"]}]
    if t == "facts" and all(set(f) <= {"label", "value", "classes", "value_classes"} for f in b["items"]):
        return [{"type": "facts", "items": [{"label": f["label"], "value": f["value"],
                                             **({"latin": True} if "ltr" in (f.get("value_classes") or []) else {})}
                                            for f in b["items"]]}]
    if t == "checklist" and all(set(i) <= {"n", "html"} for i in b["items"]) and _bare(b, "items"):
        return [{"type": "tasks", "items": [{**_numbered(i, k), "text": i["html"]} for k, i in enumerate(b["items"], 1)]}]
    if t == "mistakes" and all(set(i) <= {"n", "title", "text"} for i in b["items"]):
        return [{"type": "steps", "items": [{**_numbered(i, j), **{k: i[k] for k in ("title", "text") if i.get(k)}}
                                             for j, i in enumerate(b["items"], 1)]}]
    if t == "comparison" and all(set(s) <= {"label", "value", "kind"} and s.get("value") for s in b["sides"]):
        return [{"type": "contrast", "sides": [{"label": s["label"], "value": s["value"],
                                                **({"tone": s["kind"]} if s.get("kind") else {})} for s in b["sides"]]}]
    if t == "important" and all(c["type"] == "text" for c in b["blocks"]):
        return [{"type": "restriction", "label": b["label"], "statement": b["statement"],
                 "paragraphs": [c["html"] for c in b["blocks"]]}]
    if t == "keep_in_mind":
        return [{"type": "note", **({"title": b["title"]} if b.get("title") else {}),
                 "paragraphs": [p["html"] for p in b["paragraphs"]]}]
    if t == "apex_take":
        return [{"type": "opinion", "label": b["label"], "headline": b["headline"],
                 "paragraphs": [p["html"] for p in b.get("paragraphs", [])]}]
    if t == "container":
        kids = b["blocks"]
        if all(k["type"] == "stat" for k in kids):
            return [{"type": "figures", "items": [{"value": k["value"], "label": k["label"]} for k in kids]}]
        cls = set(b.get("classes") or [])
        if "stack" in cls and all(k["type"] == "card" and "html" in k and not k.get("classes") for k in kids):
            return [{"type": "points", "items": [k["html"] for k in kids]}]
        if not cls & {"grid", "row", "stack"} and not b.get("layout"):
            return [i for k in kids for i in lift_block(k)]
    return [{"type": "authored", "block": b}]


def lift_guide(doc: dict[str, Any]) -> dict[str, Any]:
    """A manually paginated guide as composition content: same words, same order, no page assignment."""
    meta, f = doc["document"], doc["document"].get("fields") or {}
    named = {k: f.get(v) for k, v in (("eyebrow", "documentTitle"), ("program", "programName"), ("year", "year"),
                                      ("subtitle", "documentSubtitle")) if f.get(v)}
    own = {visible_text(_html.escape(v)) for v in named.values()}
    out: dict[str, Any] = {"schema_version": 1, "kind": KIND, "id": f"{doc['id']}-composed",
                           "document": {k: meta[k] for k in ("title", "lang", "dir", "program_name", "running_header")
                                        if meta.get(k)}, "sections": []}
    for p in doc["pages"]:
        blocks = [_bind(b, f) for b in p["blocks"]]
        if p["variant"] == "cover-page":
            texts = [visible_text(b.get("html", "")) for b in blocks]
            rest = [b for b, t in zip(blocks, texts) if b["type"] != "rule" and t not in own and
                    not (b["type"] == "markup" and not t)]
            out["cover"] = {**{k: _html.escape(v) for k, v in named.items()},
                            "content": [i for b in rest for i in lift_block(b)]}
            continue
        if len(blocks) == 1 and blocks[0]["type"] == "closing_panel":
            texts = [_spaced(b) for b in blocks[0]["blocks"] if b["type"] != "rule"]
            texts = [x for x in texts if x]
            lines = [visible_text(_html.escape(x)) for x in f.get("closingStatement") or texts[1:3]]
            rest = [x for x in texts if x not in lines]
            out["closing"] = {"eyebrow": rest[0], "lines": lines, "foot": " · ".join(rest[1:])}
            continue
        sec: dict[str, Any] = {"content": []}
        if blocks and blocks[0]["type"] == "kicker":
            sec["kicker"] = blocks.pop(0)["text"]
        if blocks and blocks[0]["type"] == "title":
            sec["title"] = blocks.pop(0)["html"]
        sec["content"] = [i for b in blocks for i in lift_block(b)]
        out["sections"].append(sec)
    return out


def _bind(b: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    """The block with every `data-field` reference replaced by its value (the compiler does the same later)."""
    out = {k: v for k, v in b.items() if k != "field"}
    if b.get("field"):
        out["html"] = _html.escape(resolve(fields, b["field"]))
    elif "data-field" in b.get("html", ""):
        soup = BeautifulSoup(b["html"], "html.parser")
        bind_fields(soup, fields)
        for el in soup.select("[data-field]"):
            del el["data-field"]
        out["html"] = str(soup)
    if b.get("blocks"):
        out["blocks"] = [_bind(c, fields) for c in b["blocks"]]
    return out


def _spaced(b: dict[str, Any]) -> str:
    return normalize(" · ".join(x for x in BeautifulSoup(b.get("html", ""), "html.parser").stripped_strings if x != "·"))
