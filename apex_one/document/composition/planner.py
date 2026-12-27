"""Component decisions: which existing APEX component carries which kind of content, and why.

Every item type has a short list of variants. A variant has hard constraints (a fact about the content that makes it
unreadable or misleading: too many steps for one row, values too long for a narrow tile) and a fit score between 0 and 1.
Constraints are absolute. The score may be adjusted by the design memory, by at most `MAX_LEARNED`, so history can order
valid options and can never admit an invalid one. Ties break on the declared order. Each decision is recorded with
its reason, the alternatives and the constraints that applied."""

from __future__ import annotations

import re
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from apex_one.document.composition.model import Item, Source, mark, visible_text
from apex_one.document.editorial.guide_blocks import MARK

MAX_LEARNED = 0.25
Block = dict[str, Any]


def plain(marked: str | list[str] | None) -> str:
    if isinstance(marked, list):
        return " ".join(plain(x) for x in marked)
    return visible_text(MARK.sub(lambda m: m[3], marked or ""))


@dataclass
class Variant:
    name: str
    build: Callable[[Item, int, int | None], list[Block]]        # (item, from, to) → blocks of that slice
    fit: Callable[[dict[str, float]], float]
    check: Callable[[dict[str, float]], str | None] = lambda f: None      # reason it is impossible, or None
    why: str = ""
    split: str | None = None                                     # selector of the units a page break may separate
    keep: int = 1                                                # units that must stay together on either side


@dataclass
class Decision:
    item: str
    type: str
    variant: str
    reason: str
    features: dict[str, float]
    alternatives: list[dict[str, Any]]
    score: float
    learned: float = 0.0
    evidence: list[str] = field(default_factory=list)
    override: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


# ------------------------------------------------------------------ features

_ARABIC = re.compile("[\u0600-\u06ff]")
_LATIN = re.compile("[A-Za-z]")


def _longest_word(t: str) -> int:
    return max((len(w) for w in t.split()), default=0)


def _cells(item: Item) -> list[tuple[str, str]]:
    """(main, secondary) text of every repeated unit."""
    d = item.data
    keys = {"events": ("title", "when"), "tasks": ("text", "tag"), "steps": ("title", "text"), "facts": ("value", "label"),
            "figures": ("value", "label")}.get(item.type)
    if keys:
        return [(plain(i.get(keys[0]) or i.get(keys[1])), plain(i.get(keys[1]))) for i in d["items"]]
    if item.type == "points":
        return [(plain(i), "") for i in d["items"]]
    if item.type == "contrast":
        return [(plain([s.get("value") or "", *s["items"]]), plain(s["label"])) for s in d["sides"]]
    if item.type == "table":
        return [(plain(c), "") for r in d["rows"] for c in r]
    if item.type in ("restriction", "opinion", "note"):
        main = d.get("statement") or d.get("headline") or d.get("title") or ""
        return [(plain(main), plain(d["paragraphs"]))]
    return [(plain(d.get("text", "")), "")]


def features(item: Item) -> dict[str, float]:
    cells = _cells(item)
    main, side = [len(a) for a, _ in cells], [len(b) for _, b in cells]
    text = " ".join(a.text for a in item.atoms)
    ar, la = len(_ARABIC.findall(text)), len(_LATIN.findall(text))
    d = item.data
    return {"n": float(len(d["rows"]) if item.type == "table" else len(cells)), "chars": float(len(text)),
            "main_max": float(max(main, default=0)), "main_mean": round(statistics.fmean(main), 1) if main else 0.0,
            "side_max": float(max(side, default=0)), "word_max": float(_longest_word(text)),
            "latin": round(la / (ar + la), 2) if ar + la else 0.0, "values": float(sum(len(a.values) for a in item.atoms)),
            "columns": float(len(d["columns"])) if item.type == "table" else 0.0,
            "notes": float(sum(bool(i.get("note")) for i in d["items"])) if item.type == "events" else 0.0,
            "paired": float(item.type == "contrast" and len(d["sides"]) == 2 and
                            len(d["sides"][0]["items"]) == len(d["sides"][1]["items"]) >= 2),
            "single": float(item.type == "events" and len(d["items"]) == 1)}


# ------------------------------------------------------------------ builders (marked text → typed guide blocks)

def _slice(seq: list[Any], a: int, b: int | None) -> list[Any]:
    return seq[a:len(seq) if b is None else b]


def _prose(it: Item, a: int, b: int | None) -> list[Block]:
    t = it.data["text"]
    html = "".join(_slice(t, a, b)) if isinstance(t, list) else t
    return [{"type": "text", "classes": ["body-sm" if it.data.get("role") == "small" else "body"], "html": html}]


def _facts(cols: int):
    def build(it: Item, a: int, b: int | None) -> list[Block]:
        items = _slice(it.data["items"], a, b)
        if it.type == "events":
            items = [{"label": i["when"], "value": i.get("title") or "" if not i.get("note") else
                      f'{i.get("title") or ""}<br>{i["note"]}'} for i in items]
        out = []
        for k, f in enumerate(items):
            span = 3 if cols == 1 else 1
            if cols == 3 and k == len(items) - 1 and len(items) % 3:
                span = 3 - len(items) % 3 + 1                    # the last tile closes the row: no empty grey cell
            if cols == 2 and k == len(items) - 1 and len(items) % 2:
                span = 2
            out.append({"label": f["label"], "value": f.get("value") or "",
                        **({"classes": [f"span-{span}"]} if span > 1 else {}),
                        **({"value_classes": ["ltr", "latin"]} if f.get("latin") else {})})
        b_: Block = {"type": "facts", "items": out}
        if cols == 2:
            b_["layout"] = {"root": "grid-template-columns:repeat(2,minmax(0,1fr))"}
        return [b_]
    return build


def _timeline(it: Item, a: int, b: int | None) -> list[Block]:
    return [{"type": "timeline", "note_dir": it.data.get("_dir"),
             "items": [{"title": i["when"], "note": "<br>".join(x for x in (i.get("title"), i.get("note")) if x)}
                       for i in _slice(it.data["items"], a, b)]}]


def _deadline(it: Item, a: int, b: int | None) -> list[Block]:
    i = it.data["items"][0]
    return [{"type": "deadline", "label": i.get("title"), "date": i["when"], "note": i.get("note")}]


def _checklist(it: Item, a: int, b: int | None) -> list[Block]:
    return [{"type": "checklist", "items": [
        {"n": i.get("n") or f"{a + k + 1:02d}", "html": i["text"] + (f' <span class="muted">{i["tag"]}</span>' if i.get("tag") else "")}
        for k, i in enumerate(_slice(it.data["items"], a, b))]}]


def _covered(it: Item, a: int, b: int | None) -> list[Block]:
    items = _slice(it.data["items"], a, b)
    out = {"type": "covered", "items": [{"n": i.get("n") or f"{a + k + 1:02d}", "html": i["text"] + (
        f' <span class="muted">{i["tag"]}</span>' if i.get("tag") else "")} for k, i in enumerate(items)]}
    if len(items) % 2:
        out["classes"] = ["covered--odd"]
    return [out]


def _steps(it: Item, a: int, b: int | None) -> list[Block]:
    return [{"type": "mistakes", "items": [{"n": i.get("n") or str(a + k + 1), "title": i["title"], "text": i.get("text")}
                                           for k, i in enumerate(_slice(it.data["items"], a, b))]}]


def _process(it: Item, a: int, b: int | None) -> list[Block]:
    return [{"type": "process", "items": [f'{i["n"]} {i["title"]}' if i.get("n") else i["title"] for i in it.data["items"]]}]


def _side_value(s: dict[str, Any]) -> str:
    return "<br>".join([*([s["value"]] if s.get("value") else []), *s["items"]])


def _contrast(it: Item, a: int, b: int | None) -> list[Block]:
    sides = it.data["sides"]
    tones = [s.get("tone") for s in sides]
    if not any(tones) and len(sides) == 2:
        return [{"type": "container", "classes": ["grid", "cols-2", "gap-lg"], "blocks": [
            {"type": "card", "classes": ["card--roomy"], "blocks": [
                {"type": "text", "tag": "div", "classes": ["label"], "html": s["label"]},
                {"type": "text", "tag": "div", "classes": ["b-cell", "strong"], "html": _side_value(s)}]} for s in sides]}]
    return [{"type": "comparison", "sides": [{"label": s["label"], "value": _side_value(s),
                                              **({"kind": s["tone"]} if s.get("tone") else {})} for s in sides]}]


def _compare_table(it: Item, a: int, b: int | None) -> list[Block]:
    s, t = it.data["sides"]
    rows = list(zip(s["items"], t["items"]))
    if s.get("value") or t.get("value"):
        rows.insert(0, (s.get("value") or "", t.get("value") or ""))
    return [{"type": "compare_table", "heads": [s["label"], t["label"]], "rows": rows}]


def _contrast_stack(it: Item, a: int, b: int | None) -> list[Block]:
    return [{"type": "facts", "items": [{"label": s["label"], "value": _side_value(s), "classes": ["span-3"]}
                                        for s in _slice(it.data["sides"], a, b)]}]


def _figures(it: Item, a: int, b: int | None) -> list[Block]:
    items = it.data["items"]
    n = len(items)
    size = "font-size:34px" if max(len(plain(i["value"])) for i in items) > 5 or n > 3 else None
    return [{"type": "container", "classes": ["grid", f"cols-{n}", "gap-lg"], "blocks": [
        {"type": "stat", **({"classes": ["stat--deep"]} if k == n // 2 and n > 1 else {}), "value": i["value"],
         "label": i.get("label") or "", **({"layout": {"value": size}} if size else {})} for k, i in enumerate(items)]}]


def column_widths(it: Item) -> list[float]:
    """Shares by content: the square root of the text each column holds, never below 60 % of an equal share."""
    n = len(it.data["columns"])
    w = [max(len(plain(it.data["columns"][j])), statistics.fmean(len(plain(r[j])) for r in it.data["rows"])) ** 0.5 + 1
         for j in range(n)]
    w = [max(x / sum(w), 0.6 / n) for x in w]
    return [round(100 * x / sum(w), 1) for x in w]


def _table(it: Item, a: int, b: int | None) -> list[Block]:
    d = it.data
    return [{"type": "table", "columns": d["columns"], "rows": _slice(d["rows"], a, b), "widths": column_widths(it),
             **({"continued": True} if a else {"caption": d.get("caption")})}]


def _records(it: Item, a: int, b: int | None) -> list[Block]:
    """A table too wide for the page, as one titled group per row. Column names repeat as furniture after the first."""
    out: list[Block] = []
    last = len(it.data["columns"]) - 1
    span = {0: "span-3", **({last: f"span-{4 - last % 3}"} if last % 3 else {})}      # the last value fills its row: no empty cell
    if not a and it.data.get("caption"):
        out.append({"type": "text", "tag": "div", "classes": ["label"], "html": it.data["caption"]})
    for k, r in enumerate(_slice(it.data["rows"], a, b)):
        first = a + k == 0
        names = [c if first else f'<span data-furniture="column">{MARK.sub(lambda m: m[3], c)}</span>'
                 for c in it.data["columns"]]
        out.append({"type": "facts", "classes": ["mt-s"] if k else [], "items": [
            {"label": n, "value": c, **({"classes": [span[j]]} if j in span else {})} for j, (n, c) in enumerate(zip(names, r))]})
    return out


def _important(it: Item, a: int, b: int | None) -> list[Block]:
    d = it.data
    head = {"type": "important", "label": d.get("label") or "IMPORTANT", "statement": d["statement"],
            "blocks": [{"type": "text", "classes": ["body"], "html": p} for p in d["paragraphs"]]}
    if not d["paragraphs"]:
        head["layout"] = {"body": "display:none"}
    return [head]


def _callout(it: Item, a: int, b: int | None) -> list[Block]:
    d = it.data
    title = d.get("title") or d.get("statement")
    if d.get("label") and it.type == "restriction":
        title = f'{d["label"]} {mark("@separator", "·")} {title}'
    return [{"type": "keep_in_mind", "title": title, "paragraphs": [{"html": p} for p in d["paragraphs"]]}]


def _take(it: Item, a: int, b: int | None) -> list[Block]:
    d = it.data
    return [{"type": "apex_take", "label": d.get("label") or "APEX TAKE", "headline": d["headline"],
             "paragraphs": [{"html": p} for p in d["paragraphs"]]}]


def _bullets(cols: int):
    def build(it: Item, a: int, b: int | None) -> list[Block]:
        return [{"type": "bullets", "classes": ["bullets--2"] if cols == 2 else [], "items": _slice(it.data["items"], a, b)}]
    return build


def _cards(it: Item, a: int, b: int | None) -> list[Block]:
    return [{"type": "container", "classes": ["stack"], "blocks": [{"type": "card", "html": x}
                                                                   for x in _slice(it.data["items"], a, b)]}]


def _image(it: Item, a: int, b: int | None) -> list[Block]:
    d = it.data
    lay = {}
    if d.get("height"):
        fit = "cover" if d.get("crop") == "intentional" else "contain"
        lay = {"frame": f'height:{int(d["height"])}px', "image": f"height:100%;object-fit:{fit}"}
    return [{"type": "figure", "src": d["src"], "alt": d["alt"], "caption": d.get("caption"), "crop": d.get("crop"),
             **({"layout": lay} if lay else {})}]


def _more(limit: float, key: str, what: str):
    return lambda f: f"{what}: {f[key]:g} > {limit:g}" if f[key] > limit else None


def _all(*checks):
    return lambda f: next((r for c in checks if (r := c(f))), None)


def _near(x: float, ideal: float, width: float) -> float:
    return max(0.0, 1 - abs(x - ideal) / width)


NARROW_WORD = 16          # longest unbroken word a one-third tile holds at 16 px

VARIANTS: dict[str, list[Variant]] = {
    "prose": [Variant("paragraph", _prose, lambda f: 1.0, why="continuous explanation reads best as prose",
                      split="[data-cp]", keep=2)],
    "heading": [Variant("section_bar", lambda it, a, b: [{"type": "section_bar", "html": it.data["text"]}],
                        lambda f: 1.0, why="the engine's own subsection bar")],
    "events": [
        Variant("timeline", _timeline, lambda f: 0.95 - 0.004 * f["side_max"] - 0.004 * max(0, f["main_max"] - 24),
                _all(_more(5, "n", "events in one row"), _more(64, "main_max", "characters under one date"),
                     lambda f: "a single date is not a sequence" if f["n"] < 2 else None,
                     _more(NARROW_WORD, "word_max", "longest word in a narrow column")),
                "a short ordered sequence is seen at a glance on one line"),
        Variant("deadline", _deadline, lambda f: 0.9, lambda f: None if f["single"] else "more than one date",
                "one decisive date deserves the deadline card"),
        Variant("dated_rows", _facts(1), lambda f: 0.7, why="full-width rows hold long descriptions and any number of dates",
                split=".facts>.fact")],
    "tasks": [
        Variant("checklist", _checklist, lambda f: 0.8, why="things to prepare are ticked off one by one",
                split=".checklist>.checklist__item"),
        Variant("two_column_list", _covered, lambda f: 0.35 + 0.05 * min(f["n"], 10) - 0.004 * f["main_mean"],
                _all(_more(44, "main_max", "characters in a half-width cell"), _more(22, "word_max", "longest word"),
                     lambda f: "fewer than 6 entries" if f["n"] < 6 else None),
                "many short entries fit two columns without losing order", ".covered>.covered__item", 2)],
    "steps": [
        Variant("process_band", _process, lambda f: 0.85, _all(
            _more(5, "n", "steps in one band"), _more(18, "main_max", "characters in a step title"),
            lambda f: "steps have explanations" if f["side_max"] else None,
            lambda f: "a single step is not a process" if f["n"] < 2 else None), "short titles without explanations form one line"),
        Variant("numbered_steps", _steps, lambda f: 0.8, why="ordered instructions with room for an explanation each",
                split=".mistakes>.mistake")],
    "contrast": [
        Variant("compare_table", _compare_table, lambda f: 0.9, lambda f: None if f["paired"] else "sides are not paired lists",
                "paired statements are compared row by row"),
        Variant("comparison", _contrast, lambda f: 0.85 - 0.001 * f["main_max"], _all(
            _more(2, "n", "sides"), _more(260, "main_max", "characters in one side")), "two sides are read against each other"),
        Variant("stacked_sides", _contrast_stack, lambda f: 0.5, why="long or many sides need the full width",
                split=".facts>.fact")],
    "facts": [
        Variant("facts_grid_3", _facts(3), lambda f: 0.62 + 0.3 * _near(f["main_mean"], 12, 30) - 0.1 * (f["n"] % 3 > 0), _all(
            _more(34, "main_max", "characters in a one-third tile"), _more(36, "side_max", "characters in its label"),
            _more(NARROW_WORD, "word_max", "longest word"), lambda f: "fewer than 3 facts" if f["n"] < 3 else None),
            "short equivalent values are scanned in a grid", ".facts>.fact"),
        Variant("facts_grid_2", _facts(2), lambda f: 0.6 + 0.15 * _near(f["main_mean"], 30, 40) - 0.08 * (f["n"] % 2), _all(
            _more(72, "main_max", "characters in a half tile"), _more(26, "word_max", "longest word"),
            lambda f: "one fact" if f["n"] < 2 else None), "medium values need half the width", ".facts>.fact"),
        Variant("facts_rows", _facts(1), lambda f: 0.55 + 0.25 * min(1, f["main_mean"] / 80),
                why="long values need the full width", split=".facts>.fact")],
    "figures": [
        Variant("stat_tiles", _figures, lambda f: 0.9 - 0.05 * max(0, f["n"] - 3), _all(
            _more(4, "n", "figures in one row"), _more(8, "main_max", "characters in a 34 px figure"),
            _more(70, "side_max", "characters in a label")), "a few headline numbers are read first"),
        Variant("facts_grid_3", _facts(3), lambda f: 0.6, _all(_more(34, "main_max", "characters in a one-third tile"),
                                                               _more(NARROW_WORD, "word_max", "longest word")),
                "many figures are a table of values, not headlines", ".facts>.fact"),
        Variant("facts_rows", _facts(1), lambda f: 0.4, why="long figures need the full width", split=".facts>.fact")],
    "table": [
        Variant("table", _table, lambda f: 0.9, _all(_more(6, "columns", "columns"), lambda f: (
            f"longest word {f['word_max']:g} does not fit {f['columns']:g} columns"
            if f["word_max"] * 9 > 672 / max(f["columns"], 1) * 1.25 - 24 else None)),
                "rows and columns are the content's own structure", ".ctable tbody>tr", 2),
        Variant("records", _records, lambda f: 0.5, why="too wide for columns: one titled group per row",
                split=".cb>.facts")],
    "restriction": [
        Variant("important", _important, lambda f: 0.9 - 0.002 * max(0, f["main_max"] - 60), _more(150, "main_max", "characters in the statement"),
                "a restriction must be seen before anything is decided"),
        Variant("callout", _callout, lambda f: 0.5, why="a long restriction reads better as a callout")],
    "note": [Variant("callout", _callout, lambda f: 1.0, why="a reminder beside the main text")],
    "opinion": [Variant("apex_take", _take, lambda f: 1.0, why="APEX's opinion is always marked as opinion")],
    "points": [
        Variant("cards", _cards, lambda f: 0.72 - 0.05 * max(0, f["n"] - 4), _more(6, "n", "stacked cards"),
                "a few separate statements", ".stack>.card"),
        Variant("bullets", _bullets(1), lambda f: 0.65, why="a plain list for several statements", split=".bullets>div", keep=2),
        Variant("bullets_2", _bullets(2), lambda f: 0.4 + 0.05 * min(f["n"], 9), _all(
            _more(48, "main_max", "characters in half a column"), _more(24, "word_max", "longest word"),
            lambda f: "fewer than 6 entries" if f["n"] < 6 else None), "many short entries fit two columns",
            ".bullets>div", 2)],
    "image": [Variant("figure", _image, lambda f: 1.0, why="the image with its caption")],
    "authored": [Variant("authored", lambda it, a, b: [it.data["block"]], lambda f: 1.0, why="block supplied by the author")],
}


def variant(type_: str, name: str) -> Variant:
    return next(v for v in VARIANTS[type_] if v.name == name)


def decide(item: Item, memory: Any = None, forced: str | None = None) -> Decision:
    """The component for one item. `component:` in the content is an explicit author choice and always wins."""
    f = features(item)
    override = item.data.get("component")
    if override and override not in [v.name for v in VARIANTS[item.type]]:
        raise ValueError(f"{item.id}: unknown component {override!r} for {item.type}; "
                         f"known: {[v.name for v in VARIANTS[item.type]]}")
    rows = []
    for v in VARIANTS[item.type]:
        blocked = v.check(f)
        delta, evidence = memory.adjustment(item.type, v.name, f) if memory and not blocked else (0.0, [])
        delta = max(-MAX_LEARNED, min(MAX_LEARNED, delta))
        base = round(max(0.0, min(1.0, v.fit(f))), 4)
        rows.append({"variant": v.name, "base": base, "learned": round(delta, 4), "score": round(base + delta, 4),
                     "blocked": blocked, "why": v.why, "evidence": evidence})
    valid = [r for r in rows if not r["blocked"]]
    best = max(valid, key=lambda r: r["score"])                  # max keeps the first of equals: declared order
    name, reason, by = best["variant"], best["why"], None
    if forced or override:
        name, by = forced or override, "repair" if forced else "author"
        best = next(r for r in rows if r["variant"] == name)
        reason = "chosen by a repair step" if forced else "explicit author choice"
    return Decision(item.id, item.type, name, reason, f, [r for r in rows if r["variant"] != name], best["score"],
                    best["learned"], best["evidence"], by)


def plan(src: Source, memory: Any = None, forced: dict[str, str] | None = None) -> dict[str, Decision]:
    for it in src.items:
        it.data["_dir"] = src.meta.get("dir", "rtl")
    return {it.id: decide(it, memory, (forced or {}).get(it.id)) for it in src.items if it.type in VARIANTS}
