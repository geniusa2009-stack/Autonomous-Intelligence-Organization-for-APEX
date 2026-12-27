"""Is every required piece of the source on a page, once, unchanged and visible?

Expected content is the list of atoms of the source. It is looked for at each stage, and a stage never vouches for a
later one:

1. plan: the marked text in the guide pages;
2. html: the `data-cid` elements of the compiled file, joined over the parts of a divided paragraph;
3. rendered: the same elements in Chromium: drawn, inside the page, not cut, not covered, not transparent;
4. pdf: the characters MuPDF finds inside each atom's own line boxes, ignoring invisible text. Arabic glyph order in a PDF is
   visual, so letters are compared as counts, while every number, date and amount must be readable left to right.

An atom that cannot be checked at a stage is `unverified`. The result is COMPLETE only when nothing is missing, changed,
duplicated, out of order or unverified."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from apex_one.document.composition.model import Source, critical_values, normalize, visible_text
from apex_one.document.editorial.guide_blocks import MARK

SCHEMA = "apex.content_completeness"
SCHEMA_VERSION = 1
MIN_VISIBLE = 0.985          # share of an atom's box that must be inside every clipping box
MAX_COVERED = 0.34           # one of three sample points on a line may touch a neighbour; two may not
MIN_PDF_MATCH = 0.97         # letters found inside the atom's boxes
LOST_PDF_MATCH = 0.5
MIN_INK_CASE = 0.7           # fewer letters than this in the text layer is never settled by ink
MIN_INK = 0.9                # lowest window correlation between PDF and browser ink (intact text measured 0.92 and up)


def _squash(t: str) -> str:
    return re.sub(r"\s+", "", t)


def _letters(t: str) -> Counter[str]:
    """Base letters and digits: accents, hamza marks and the elongation stroke do not count."""
    return Counter(c for c in unicodedata.normalize("NFKD", _squash(normalize(t))) if c.isalnum() and c != "\u0640")


def _walk(o: Any):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _walk(v)


def plan_atoms(pages: list[dict[str, Any]]) -> list[tuple[str, str, str, bool]]:
    """(id, piece, text, furniture) in reading order from the guide pages."""
    out = []
    for p in pages:
        for b in p["blocks"]:
            for blk in b["blocks"]:
                repeated = bool(blk.get("continued"))
                for key, val in blk.items():
                    for s in _walk(val):
                        for m in MARK.finditer(s):
                            if not m[1].startswith("@"):
                                out.append((m[1], m[2], visible_text(m[3]), repeated and key == "columns"))
                        if 'data-cid="' in s:
                            out += html_atoms(s)
    return out


def html_atoms(markup: str) -> list[tuple[str, str, str, bool]]:
    soup = BeautifulSoup(markup, "html.parser")
    for br in soup.find_all("br"):
        br.replace_with(" ")
    return [(el["data-cid"], el.get("data-cp", ""), normalize(el.get_text()),
             el.find_parent(attrs={"data-furniture": True}) is not None) for el in soup.select("[data-cid]")]


def _compare(src: Source, seen: list[tuple[str, str, str, bool]], stage: str) -> dict[str, list[dict[str, Any]]]:
    want = {a.id: a for a in src.atoms}
    got: dict[str, list[tuple[str, str]]] = {}
    dup = []
    for cid, piece, text, furn in seen:
        if furn:
            continue
        if any(p == piece for p, _ in got.get(cid, [])):
            dup.append({"id": cid, "piece": piece, "stage": stage, "text": text[:120]})
            continue
        got.setdefault(cid, []).append((piece, text))
    missing = [{"id": a.id, "kind": a.kind, "stage": stage, "text": a.text[:160], "values": a.values}
               for a in src.atoms if a.id not in got]
    changed = []
    for cid, parts in got.items():
        if cid not in want:
            changed.append({"id": cid, "stage": stage, "problem": "unknown content id", "observed": parts[0][1][:120]})
            continue
        text = _squash("".join(t for _, t in parts))
        if text != _squash(want[cid].text):
            obs = Counter(critical_values(" ".join(t for _, t in parts)))
            changed.append({"id": cid, "stage": stage, "expected": want[cid].text[:160],
                            "observed": " ".join(t for _, t in parts)[:160],
                            "values_lost": sorted((Counter(want[cid].values) - obs).elements()),
                            "values_new": sorted((obs - Counter(want[cid].values)).elements())})
    return {"missing": missing, "duplicated": dup, "changed": changed}


def _item_order(src: Source, seen: list[tuple[str, str, str, bool]], stage: str) -> list[dict[str, Any]]:
    owner, rank = {a.id: a.item for a in src.atoms}, {}
    for a in src.atoms:
        rank.setdefault(a.item, len(rank))
    order = list(dict.fromkeys(owner[c] for c, _, _, f in seen if not f and c in owner))
    out, high = [], -1
    for it in order:
        if rank[it] < high:
            out.append({"item": it, "stage": stage})
        high = max(high, rank[it])
    return out


def _pdf_chars(page: Any) -> list[tuple[str, float, float]]:
    """(character, x centre, y centre) of the visible text of a PDF page, ligatures expanded in place."""
    import pymupdf

    out = []
    for block in page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if not span.get("char_flags", 16) & 48 or span.get("alpha", 255) < 13:
                    continue                             # neither filled nor stroked, or fully transparent
                for ch in span["chars"]:
                    x0, y0, x1, y1 = ch["bbox"]
                    out.append((ch["c"], (x0 + x1) / 2, (y0 + y1) / 2))
    return out


def _digits(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", normalize(t)) if c.isdigit())


class _Chars:
    """The characters of a page, found by height: a page holds thousands and every line box asks for its own."""

    def __init__(self, chars: list[tuple[str, float, float]]):
        self.chars = chars
        self.order = sorted(range(len(chars)), key=lambda i: chars[i][2])
        self.ys = [chars[i][2] for i in self.order]

    def between(self, y0: float, y1: float) -> list[tuple[int, str, float, float]]:
        """In the order of the PDF, both ends included."""
        return [(i, *self.chars[i]) for i in sorted(self.order[bisect_left(self.ys, y0):bisect_right(self.ys, y1)])]


def _near(chars: _Chars, used: set[int], lines: list[list[float]], k: float,
          need: Counter[str]) -> list[tuple[float, float, str]]:
    """Arabic fonts draw some letters as a mark whose box lies just outside the line. A letter still missing is looked for
    within 5 pt of the line's ends, on the line's own height."""
    out = []
    need = Counter(need)
    for x0, y0, x1, y1 in lines if need else []:
        for i, c, x, y in chars.between(y0 * k - 1, y1 * k + 1):
            if i in used or not x0 * k - 5 <= x <= x1 * k + 5:
                continue
            key = next(iter(_letters(c)), None)
            if key and need[key] > 0:
                used.add(i)
                need[key] -= 1
                out.append((round(y / 4), x, c))
    return out


def pdf_check(pdf: Path, atoms: list[dict[str, Any]], page_w_px: float, values: dict[str, list[str]] | None = None) -> dict[str, dict[str, Any]]:
    """Per element record of the rendered audit: share of its letters found in the PDF, and values not readable there."""
    import pymupdf

    out: dict[str, dict[str, Any]] = {}
    with pymupdf.open(str(pdf)) as doc:
        cache: dict[int, _Chars] = {}
        for n, a in enumerate(atoms):
            if a["page"] > len(doc):
                out[str(n)] = {"match": 0.0, "values": critical_values(a["text"])}
                continue
            pg = doc[a["page"] - 1]
            if a["page"] not in cache:
                cache[a["page"]] = _Chars(_pdf_chars(pg))
            chars = cache[a["page"]]
            k = pg.rect.width / page_w_px
            hit: list[tuple[float, float, str]] = []
            used: set[int] = set()
            for x0, y0, x1, y1 in a["lines"]:
                for i, c, x, y in chars.between(y0 * k - 1, y1 * k + 1):
                    if i not in used and x0 * k - 1.2 <= x <= x1 * k + 1.2:
                        used.add(i)
                        hit.append((round(y / 4), x, c))
            want, got = _letters(a["text"]), _letters("".join(c for *_, c in hit))
            for y, x, ch in _near(chars, used, a["lines"], k, want - got):
                hit.append((y, x, ch))
                got.update(_letters(ch))
            total = sum(want.values())
            found = sum((want & got).values())
            line = "".join(c for *_, c in sorted(hit, key=lambda h: h[1]))
            rows: dict[float, list[tuple[float, str]]] = {}
            for y, x, c in hit:
                rows.setdefault(y, []).append((x, c))
            runs = [_digits("".join(c for _, c in sorted(r))) for r in rows.values()] + [_digits(line)]
            joined = "".join(_digits("".join(c for _, c in sorted(rows[y]))) for y in sorted(rows))
            lost = [v for v in (values or {}).get(a["id"]) or critical_values(a["text"]) if (d := _digits(v)) and not any(d in r for r in [*runs, joined])]
            out[str(n)] = {"match": round(found / total, 3) if total else 1.0, "values": lost}
    return out


def ink_layer(pdf: Path, page: int, shot: Any) -> tuple[Any, Any]:
    """One page as the browser paints it and as the PDF paints it: two equally sized, slightly blurred grey arrays."""
    import numpy as np
    import pymupdf
    from PIL import Image, ImageFilter

    with pymupdf.open(str(pdf)) as doc:
        r = doc[page - 1].rect
        pm = doc[page - 1].get_pixmap(matrix=pymupdf.Matrix(shot.width / r.width, shot.height / r.height), colorspace=pymupdf.csGRAY)
    blur = ImageFilter.GaussianBlur(1.6)
    return (np.asarray(shot.filter(blur), dtype=float),
            np.asarray(Image.frombytes("L", (pm.width, pm.height), pm.samples).resize(shot.size).filter(blur), dtype=float))


def ink_match(layer: tuple[Any, Any], lines: list[list[float]], scale: float = 2.0) -> float:
    """How well the PDF's painted text matches the browser's inside an atom's line boxes: the lowest correlation of
    any window about three letters wide, so that one letter that is not painted cannot hide in a long line. The two
    painters round glyph positions differently, so a window may sit one pixel (half a CSS pixel) off in either direction."""
    import numpy as np

    a, b = layer
    worst = 1.0
    for x0, y0, x1, y1 in lines:
        x0, y0, x1, y1 = (max(int(v * scale), 0) for v in (x0, y0, x1 + 1, y1 + 1))
        step = max(int((y1 - y0) * 0.9), 8)
        for x in range(x0, max(x1 - step // 2, x0 + 1), step // 2):
            x2, best = min(x + step, x1), 0.0
            p = a[y0:y1, x:x2]
            if p.size < 20:
                continue
            for dy, dx in ((0, 0), (0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                if y0 + dy < 0 or x + dx < 0:
                    continue
                q = b[y0 + dy:y1 + dy, x + dx:x2 + dx]
                if q.shape != p.shape:
                    continue
                if p.std() < 6 and q.std() < 6:
                    best = 1.0                                           # both empty: a word space
                elif min(p.std(), q.std()) >= 3:
                    best = max(best, float(np.corrcoef(p.ravel(), q.ravel())[0, 1]))
                if best >= 0.97:
                    break
            worst = min(worst, best)
    return round(worst, 3)


def build_report(src: Source, *, pages: list[dict[str, Any]], html: str, audit: dict[str, Any] | None,
                 pdf: Path | None = None, shot: Callable[[int], Any] | None = None) -> dict[str, Any]:
    """The `content_completeness.json` record. `audit`: composition_audit.js of the document as rendered.
    `shot`: picture of a page in the browser, asked for only when the PDF's text layer alone cannot settle an atom."""
    stages: dict[str, Any] = {}
    problems: dict[str, list[dict[str, Any]]] = {k: [] for k in ("missing", "duplicated", "changed", "reordered", "hidden",
                                                                 "unidentified")}
    for stage, seen in (("plan", plan_atoms(pages)), ("html", html_atoms(html))):
        r = _compare(src, seen, stage)
        r["reordered"] = _item_order(src, seen, stage)
        stages[stage] = {k: len(v) for k, v in r.items()}
        for k, v in r.items():
            problems[k] += v
    unverified: list[dict[str, Any]] = []
    inked: list[dict[str, Any]] = []
    where: dict[str, list[int]] = {}
    source_links = Counter(link for a in src.atoms for link in a.links)
    html_links = Counter(a["href"] for a in BeautifulSoup(html, "html.parser").select("[data-ed-body] a[href]"))
    lost_links = sorted((source_links - html_links).elements())
    if audit is None:
        unverified = [{"id": a.id, "stage": "rendered", "reason": "not rendered"} for a in src.atoms]
    else:
        recs = [r for r in audit["atoms"] if not r["furniture"]]
        r = _compare(src, [(a["id"], a["piece"], normalize(a["text"]), False) for a in recs], "rendered")
        for k in ("missing", "duplicated", "changed"):
            problems[k] += [x for x in r[k] if (x["id"], x.get("piece")) not in {(y["id"], y.get("piece")) for y in problems[k]}]
        problems["unidentified"] = audit["unidentified"]
        body = {p["page"]: p for p in audit["pages"]}
        for a in recs:
            where.setdefault(a["id"], [])
            if a["page"] not in where[a["id"]]:
                where[a["id"]].append(a["page"])
            why = []
            if a["visible"] < MIN_VISIBLE:
                why.append(f"{100 * (1 - a['visible']):.0f}% not visible (cut {a['hiddenPx']} px)")
            if a["covered"] > MAX_COVERED:
                why.append("covered by another element")
            if a["faint"]:
                why.append("transparent text")
            b = body[a["page"]]["body"]
            if any(l[3] > b[3] + 2 or l[2] > b[2] + 2 or l[0] < b[0] - 2 or l[1] < b[1] - 2 for l in a["lines"]):
                why.append("drawn outside the page body")
            if why:
                problems["hidden"].append({"id": a["id"], "page": a["page"], "reason": "; ".join(why), "text": a["text"][:120]})
        stages["rendered"] = {"elements": len(recs), "hidden": len(problems["hidden"]),
                              "unidentified": len(problems["unidentified"])}
        if pdf is None:
            unverified += [{"id": a.id, "stage": "pdf", "reason": "no PDF was made"} for a in src.atoms]
        else:
            parts = Counter(a["id"] for a in recs)
            res = pdf_check(pdf, recs, audit["pages"][0]["w"], {a.id: a.values for a in src.atoms if parts[a.id] == 1})
            low, shots = 0, {}
            for n, a in enumerate(recs):
                c = res[str(n)]
                if c["match"] < LOST_PDF_MATCH:
                    problems["missing"].append({"id": a["id"], "stage": "pdf", "page": a["page"], "text": a["text"][:160],
                                                "match": c["match"], "values": c["values"]})
                elif c["match"] < MIN_PDF_MATCH or c["values"]:
                    # Chromium maps some Arabic letter pairs to one glyph whose text entry lacks a letter. The ink decides.
                    if shot and c["match"] >= MIN_INK_CASE and not c["values"]:
                        if a["page"] not in shots:
                            shots[a["page"]] = ink_layer(pdf, a["page"], shot(a["page"]))
                        ink = ink_match(shots[a["page"]], a["lines"])
                        if ink >= MIN_INK:
                            inked.append({"id": a["id"], "page": a["page"], "text_match": c["match"], "ink_match": ink})
                            continue
                        c["ink_match"] = ink
                    low += 1
                    unverified.append({"id": a["id"], "stage": "pdf", "page": a["page"], "match": c["match"],
                                       "values_not_readable": c["values"], "text": a["text"][:120],
                                       **({"ink_match": c["ink_match"]} if "ink_match" in c else {})})
            stages["pdf"] = {"elements": len(recs), "unverified": low, "missing": sum(x["stage"] == "pdf" for x in problems["missing"])}
    texts = Counter(a.text for a in src.atoms if len(a.text) > 40)
    repeated = [t[:120] for t, k in texts.items() if k > 1]
    failed = any(problems.values()) or bool(lost_links)
    atoms = src.atoms
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "document": src.id, "source_sha256": src.sha256,
            "status": "INCOMPLETE" if failed else "UNVERIFIED" if unverified else "COMPLETE",
            "expected": {"atoms": len(atoms), "characters": sum(len(a.text) for a in atoms),
                         "critical_values": sum(len(a.values) for a in atoms), "links": sum(source_links.values()),
                         "by_kind": dict(sorted(Counter(a.kind for a in atoms).items()))},
            "observed": {"atoms": len(where), "stages": stages}, **problems, "lost_links": lost_links,
            "unverified": unverified, "verified_by_ink": inked, "repeated_in_source": repeated,
            "locations": {a.id: {"kind": a.kind, "item": a.item, "pages": where.get(a.id, []), "values": a.values,
                                 "text": a.text[:80]} for a in atoms}}
