"""Synthetic composition documents: seeded, NOT production content, no real programme, date or amount.

`TRAIN` and `HOLDOUT` hold different document *families*, so a held-out result is about documents the learning has never
seen the like of. The hashes of the holdout are frozen in tests/fixtures/composition/holdout.json, written before any limit
or cost was tuned; the test fails if the corpus drifts."""

from __future__ import annotations

import base64
import hashlib
import json
import random
import struct
import zlib
from typing import Any

AR = ("الطالب", "بيقدم", "على", "المنحة", "من", "الموقع", "الرسمي", "وبعدها", "بيبعت", "الورق", "المطلوب", "قبل", "الميعاد", "عشان",
      "يضمن", "إن", "ملفه", "كامل", "واللجنة", "بتراجع", "كل", "الطلبات", "مرة", "واحدة", "وبترد", "بالإيميل", "خلال", "أسابيع",
      "والقرار", "نهائي", "المدرسة", "بتطلب", "توصية", "المدرس", "وكشف", "الدرجات", "بالإنجليزي", "مترجم", "ومعتمد")
EN = ("students", "submit", "the", "form", "online", "and", "attach", "a", "transcript", "before", "review", "begins", "each",
      "applicant", "receives", "written", "confirmation", "with", "next", "steps", "for", "interview", "scheduling", "while", "staff",
      "verify", "records", "against", "published", "criteria", "so", "that", "decisions", "remain", "consistent")
LATIN = ("Need-Based Financial Aid", "I-20 Form", "Common Application", "Portal", "Transcript", "SAT", "IELTS", "Zoom")
LONG = ("Extracurricular-Recommendation", "Internationalization", "Counselor-Certification", "Reimbursement-Eligibility")
MONTHS_AR = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "September", "October", "November", "December")


class Writer:
    def __init__(self, seed: str, lang: str):
        self.r, self.lang = random.Random(seed), lang

    def words(self, n: int, mix: float = 0.08) -> str:
        pool = EN if self.lang == "en" else AR
        out = [self.r.choice(LATIN) if self.lang != "en" and self.r.random() < mix else self.r.choice(pool) for _ in range(n)]
        s = " ".join(out)
        return s[:1].upper() + s[1:] if self.lang == "en" else s

    def sentence(self, a: int = 8, b: int = 18) -> str:
        return self.words(self.r.randint(a, b)) + "."

    def para(self, sentences: int) -> str:
        return " ".join(self.sentence() for _ in range(sentences))

    def date(self) -> str:
        d, y = self.r.randint(1, 28), self.r.choice((2031, 2032))
        return f"{d} {self.r.choice(MONTHS_EN)} {y}" if self.lang == "en" else f"{d} {self.r.choice(MONTHS_AR)} {y}"

    def money(self) -> str:
        return f"${self.r.randint(2, 98)},{self.r.randint(0, 9)}00"

    def title(self) -> str:
        return self.words(self.r.randint(3, 6), 0.2)


def _doc(id_: str, w: Writer, sections: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
    ar = w.lang != "en"
    return {"schema_version": 1, "kind": "composition", "id": id_, "document": {
        "title": f"{id_} (synthetic fixture)", "lang": "ar" if ar else "en", "dir": "rtl" if ar else "ltr",
        "program_name": "Synthetic Fixture"}, "cover": {"eyebrow": "TEST FIXTURE", "program": "Synthetic Fixture", "year": "2031",
                                                        "subtitle": w.title(), "content": [{"type": "prose", "text": w.para(2)}]},
        "sections": sections, "closing": {"eyebrow": "TEST FIXTURE", "lines": [w.words(5), w.words(6)], "foot": "2031"}, **kw}


def _sec(w: Writer, *content: dict[str, Any]) -> dict[str, Any]:
    return {"kicker": "SECTION", "title": w.title(), "content": list(content)}


def _facts(w: Writer, n: int, a: int, b: int, long: float = 0.0) -> dict[str, Any]:
    def value() -> str:
        v = w.words(w.r.randint(a, b), 0.2)
        return f"{v} {w.r.choice(LONG)}" if w.r.random() < long else v
    return {"type": "facts", "items": [{"label": w.words(2, 0), "value": value()} for _ in range(n)]}


def _events(w: Writer, n: int, words: int, note: bool = False) -> dict[str, Any]:
    return {"type": "events", "items": [{"when": w.date(), "title": w.words(words), **({"note": w.words(6)} if note else {})} for _ in range(n)]}


def _table(w: Writer, rows: int, cols: int, a: int = 1, b: int = 5) -> dict[str, Any]:
    return {"type": "table", "caption": w.words(6), "columns": [w.words(2, 0) for _ in range(cols)],
            "rows": [[w.words(2)] + [w.money() if w.r.random() < 0.3 else w.words(w.r.randint(a, b)) for _ in range(cols - 1)] for _ in range(rows)]}


def _limit(w: Writer) -> dict[str, Any]:
    return {"type": "restriction", "statement": w.sentence(5, 9), "paragraphs": [w.para(2)], "with_previous": True}


def scholarship(seed: int) -> dict[str, Any]:
    w = Writer(f"scholarship{seed}", "ar")
    r = w.r
    return _doc(f"fx-scholarship-{seed}", w, [
        _sec(w, {"type": "prose", "text": w.para(3)}, _facts(w, r.randint(3, 7), 1, 4, 0.25), _limit(w)),
        _sec(w, {"type": "figures", "items": [{"value": f"{r.randint(2, 99)}%", "label": w.words(4)} for _ in range(r.randint(2, 4))]},
             {"type": "prose", "text": w.para(4)}, {"type": "note", "title": w.title(), "paragraphs": [w.para(2)]}),
        _sec(w, _events(w, r.randint(3, 5), r.randint(3, 7), r.random() < 0.5), {"type": "prose", "text": w.para(2)}),
        _sec(w, {"type": "tasks", "items": [{"text": w.words(r.randint(3, 7), 0.2)} for _ in range(r.randint(5, 12))]}, _limit(w)),
        _sec(w, {"type": "contrast", "sides": [{"label": w.words(2), "value": w.sentence(), "tone": "no"},
                                              {"label": w.words(2), "value": w.sentence(), "tone": "yes"}]},
             {"type": "opinion", "headline": w.title(), "paragraphs": [w.para(2)]})])


def instructions(seed: int) -> dict[str, Any]:
    w = Writer(f"instructions{seed}", "ar")
    r = w.r
    return _doc(f"fx-instructions-{seed}", w, [
        _sec(w, {"type": "prose", "text": w.para(2)}, {"type": "steps", "items": [
            {"title": w.words(4), "text": w.para(1)} for _ in range(r.randint(4, 9))]}, _limit(w)) for _ in range(r.randint(2, 4))] + [
        _sec(w, {"type": "steps", "items": [{"title": w.words(2, 0)} for _ in range(r.randint(3, 5))]},
             {"type": "points", "items": [w.sentence() for _ in range(r.randint(4, 9))]})])


def technical(seed: int) -> dict[str, Any]:
    w = Writer(f"technical{seed}", "en")
    r = w.r
    return _doc(f"fx-technical-{seed}", w, [
        _sec(w, {"type": "prose", "text": w.para(5)}, {"type": "heading", "text": w.title()}, _table(w, r.randint(4, 9), r.randint(3, 5)),
             {"type": "prose", "text": w.para(4)}),
        _sec(w, _facts(w, r.randint(4, 8), 1, 3, 0.4), {"type": "points", "items": [w.words(4) for _ in range(r.randint(6, 11))]}),
        _sec(w, {"type": "steps", "items": [{"title": w.words(4), "text": w.para(2)} for _ in range(5)]}, _limit(w))])


def finance(seed: int) -> dict[str, Any]:
    w = Writer(f"finance{seed}", "ar")
    r = w.r
    return _doc(f"fx-finance-{seed}", w, [
        _sec(w, {"type": "figures", "items": [{"value": w.money(), "label": w.words(4)} for _ in range(r.randint(2, 5))]}, _limit(w)),
        _sec(w, _table(w, r.randint(6, 16), 3), {"type": "prose", "text": w.para(3)}),
        _sec(w, _facts(w, r.randint(3, 9), 1, 3, 0.35), _events(w, 1, 5, True), {"type": "note", "paragraphs": [w.para(2)]})])


# ------------------------------------------------------------------ holdout families (never trained on)

def comparison(seed: int) -> dict[str, Any]:
    w = Writer(f"comparison{seed}", "en")
    r = w.r

    def pair(n: int) -> dict[str, Any]:
        return {"type": "contrast", "sides": [{"label": w.words(2), "items": [w.words(r.randint(4, 9)) for _ in range(n)]} for _ in range(2)]}
    return _doc(f"hx-comparison-{seed}", w, [
        _sec(w, {"type": "prose", "text": w.para(2)}, pair(r.randint(3, 7)), _limit(w)),
        _sec(w, _table(w, r.randint(5, 12), r.randint(4, 6)), pair(2)),
        _sec(w, {"type": "contrast", "sides": [{"label": w.words(2), "value": w.para(2)} for _ in range(3)]}, _facts(w, 6, 1, 3, 0.4))])


def directory(seed: int) -> dict[str, Any]:
    w = Writer(f"directory{seed}", "ar")
    r = w.r
    return _doc(f"hx-directory-{seed}", w, [
        _sec(w, *[x for _ in range(r.randint(3, 5)) for x in (
            {"type": "heading", "text": w.title()}, {"type": "prose", "text": w.para(1)}, _facts(w, r.randint(3, 6), 1, 4, 0.3))])
        for _ in range(r.randint(2, 3))])


def deadlines(seed: int) -> dict[str, Any]:
    w = Writer(f"deadlines{seed}", "ar")
    r = w.r
    return _doc(f"hx-deadlines-{seed}", w, [
        _sec(w, _events(w, r.randint(2, 5), r.randint(2, 9), r.random() < 0.6), _limit(w)) for _ in range(3)] + [
        _sec(w, _events(w, r.randint(9, 16), 7), {"type": "tasks", "items": [{"text": w.words(3, 0.3)} for _ in range(8)]})])


def handbook(seed: int) -> dict[str, Any]:
    w = Writer(f"handbook{seed}", "en")
    r = w.r
    return _doc(f"hx-handbook-{seed}", w, [
        _sec(w, *[{"type": "prose", "text": w.para(r.randint(3, 12))} for _ in range(r.randint(2, 6))],
             {"type": "points", "items": [w.sentence(5, 12) for _ in range(r.randint(3, 10))]}) for _ in range(r.randint(3, 5))])


def mixed(seed: int) -> dict[str, Any]:
    w = Writer(f"mixed{seed}", "ar")
    return _doc(f"hx-mixed-{seed}", w, [
        _sec(w, {"type": "image", "src": diagram(900, 500 + 60 * seed), "alt": "synthetic diagram", "caption": w.words(6)},
             {"type": "prose", "text": w.para(5)}, _facts(w, 5, 2, 6, 0.2)),
        _sec(w, _table(w, 30 + seed, 4), _limit(w)),
        _sec(w, {"type": "tasks", "items": [{"text": w.words(5)} for _ in range(34)]})])


TRAIN = [(f, s) for f in (scholarship, instructions, technical, finance) for s in (1, 2, 3)]
VALIDATION = [(f, s) for f in (scholarship, instructions, technical, finance) for s in (4, 5)]      # gates a learned state
HOLDOUT = [(f, s) for f in (comparison, directory, deadlines, handbook, mixed) for s in (1, 2)]


def documents(pairs: list[tuple[Any, int]]) -> list[dict[str, Any]]:
    return [f(s) for f, s in pairs]


def fingerprint(doc: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------ images and scaling documents

def diagram(w: int, h: int) -> str:
    """A PNG with a frame and a cross (data URI), small enough to be drawn without any image library."""
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for x in range(w):
            edge = x < 8 or y < 8 or x >= w - 8 or y >= h - 8 or abs(x * h - y * w) < 5 * h
            rows += b"\x0b\x1f\x4b" if edge else b"\xf2\xf4\xf8"
    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


def scaled(sections: int, lang: str = "ar") -> dict[str, Any]:
    """The same mix of components repeated: used to see how cost grows with length."""
    w = Writer(f"scaled{sections}{lang}", lang)
    return _doc(f"sx-scaled-{sections}-{lang}", w, [
        _sec(w, {"type": "prose", "text": w.para(5)}, _facts(w, 6, 1, 4), _table(w, 7, 3), {"type": "points", "items": [w.sentence() for _ in range(4)]},
             _limit(w)) for _ in range(sections)])


def tiny() -> dict[str, Any]:
    w = Writer("tiny", "ar")
    d = _doc("sx-tiny", w, [_sec(w, {"type": "prose", "text": w.sentence()})])
    d.pop("cover"), d.pop("closing")
    return d


def extremes() -> dict[str, Any]:
    """Everything that breaks naive layouts in one document: huge paragraph, long headings, dense numbers, mixed script."""
    w = Writer("extremes", "ar")
    return _doc("sx-extremes", w, [
        {"kicker": "LONG", "title": w.words(22, 0.2), "content": [{"type": "prose", "text": w.para(60)}]},
        _sec(w, {"type": "prose", "text": " ".join(f"{w.money()} – {w.r.randint(1, 99)}.{w.r.randint(0, 9)}% ({w.date()})." for _ in range(40))}),
        _sec(w, {"type": "heading", "text": w.words(18)}, {"type": "points", "items": [w.words(3) for _ in range(70)]}),
        _sec(w, _table(w, 60, 5), _table(w, 6, 9), {"type": "prose", "text": w.words(160, 0.5)})])
