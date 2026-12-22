"""Reusable RTL / bidi primitives for editorial documents.

The approved engine (`apex-document.js`, `autoIsolate`) wraps every Latin run inside Arabic text in `<bdi>` at load
time. This module does the same thing deterministically at compile time, so the HTML that reaches Chromium is
final, inspectable and testable. The rules are the engine's, verbatim:

- only text nodes that contain BOTH Arabic and Latin letters are touched;
- nodes inside `bdi`, `[dir=ltr]`, `.ltr`, `.inline-en`, `.money`, `.date`, `.number`, `.latin`, `code`, `script`,
  `style` or `svg` are left alone (they are already isolated or LTR by construction);
- a Latin run is a Latin letter (or `$`) followed by Latin letters, digits and the punctuation `$%&@'’+-–/.:,`,
  optionally continued by space-separated Latin words (which may also contain parentheses);
- trailing `.`, `,` and `:` stay outside the `<bdi>`, on the Arabic side ("Host Family." never jumps sides).

One deliberate departure (2026-12-21, AFS real-opportunity run): "Latin letter" means a letter of the Latin SCRIPT,
not ASCII A-Z. The engine's `[A-Za-z]` split "São Paulo" into `<bdi>S</bdi>ã<bdi>o Paulo</bdi>`, which Chromium drew
as "PauloãS o". Latin-script letters are derived from the Unicode database (`unicodedata`), and combining marks
continue a run, so "São", "México", "résumé", "naïve" (precomposed or decomposed) stay one run. Text is never
normalised or rewritten. ASCII text isolates exactly as before; no approved reference has a non-ASCII Latin letter
inside Arabic text, so every reference compiles byte-identically.

Mixed-script rows (`coalesce_row_text`): a flex or grid container lays every child out as its own item, and each run
of bare text becomes an anonymous item. Once a Latin run inside such a row is wrapped in `<bdi>`, one sentence becomes
several side-by-side items (columns, detached punctuation). In the COHERENT text layout the row's inline text is
wrapped in ONE `<span class="ed-row-text">`, so it stays one item and wraps as text; isolation still applies inside it.
COHERENT runs also never take half of a bracket pair, and semantic left-to-right tokens (`semantic_tokens.py`:
"15–17.5", "1 September 2009", "80%", "$1,000") are isolated whole (`isolate_text(coherent=True)`). Reproductions of
approved references keep the approved engine's output (APPROVED_ENGINE): the approved Berea Brief itself contains
such rows, and its reproduction must stay byte-identical.

Explicit helpers (`inline_en`, `number`, `ltr_line`, ...) produce the engine's own markup for content authors."""

from __future__ import annotations

import re
import unicodedata
from enum import Enum
from functools import lru_cache
from html import escape

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from soupsieve import SelectorSyntaxError

from apex_one.document.editorial.semantic_tokens import token_source


@lru_cache(maxsize=1)
def script_classes() -> tuple[str, str, str]:
    """Regex character-class bodies (no brackets) for Latin letters, combining marks and currency signs, from the
    Unicode database of this Python: a letter (category L*) whose character name has the word LATIN, and a mark
    (category M*) whose name starts with COMBINING (the script-neutral diacritics written with Latin: U+0300-036F,
    1AB0-1AFF, 1DC0-1DFF, 20D0-20FF, FE20-FE2F). Arabic marks are named ARABIC ... and are never included. Currency
    signs are category Sc."""
    def ranges(pred) -> str:
        out: list[tuple[int, int]] = []
        start = prev = -1
        for cp in range(0x20000):                       # every Latin and combining block lies below U+20000
            if pred(chr(cp)):
                if start < 0:
                    start = cp
                prev = cp
            elif start >= 0:
                out.append((start, prev))
                start = -1
        if start >= 0:
            out.append((start, prev))
        return "".join(f"\\U{a:08x}" if a == b else f"\\U{a:08x}-\\U{b:08x}" for a, b in out)

    latin = ranges(lambda c: unicodedata.category(c)[0] == "L" and "LATIN" in unicodedata.name(c, "").split())
    marks = ranges(lambda c: unicodedata.category(c)[0] == "M" and unicodedata.name(c, "").startswith("COMBINING"))
    return latin, marks, ranges(lambda c: unicodedata.category(c) == "Sc")


_L, _M, _SC = script_classes()
ARABIC = re.compile(r"[؀-ۿ]")
LATIN_LETTER = re.compile(f"[{_L}]")
LATIN_RUN = re.compile(f"[{_L}$][{_L}{_M}0-9$%&@'’+\\-–/.:,]*(?:[ \u00a0]+[{_L}{_M}0-9$%&@'’+\\-–/.:,()]+)*")
SEMANTIC_TOKEN = re.compile(token_source(latin=_L, currency=_SC))
TRAILING = re.compile(r"[.,:]+$")
SKIP_TAGS = {"bdi", "code", "script", "style", "svg"}
SKIP_CLASSES = {"ltr", "inline-en", "money", "date", "number", "latin"}


class TextLayout(str, Enum):
    """How mixed-script text inside flex / grid rows is compiled (module docstring)."""
    APPROVED_ENGINE = "approved-engine"   # the approved engine's output, exactly: reproductions of approved references
    COHERENT = "coherent"                 # one inline-text item per row: every other document (the default)


def _skipped(node: Tag | None) -> bool:
    while node is not None and isinstance(node, Tag):
        if node.name in SKIP_TAGS or node.get("dir") == "ltr" or SKIP_CLASSES & set(node.get("class") or ()):
            return True
        node = node.parent
    return False


def _first_unpaired_bracket(run: str) -> int | None:
    """Index of the first bracket in `run` whose partner is not in `run` (None when every bracket pairs inside)."""
    opened: list[int] = []
    for i, ch in enumerate(run):
        if ch == "(":
            opened.append(i)
        elif ch == ")":
            if not opened:
                return i
            opened.pop()
    return opened[0] if opened else None


def _token_spans(text: str) -> list[tuple[int, int]]:
    """Semantic tokens of one text node that need isolating. A node without Arabic counts only when one token is all
    its content (`<strong>15–17.5</strong>` inside an Arabic sentence): a longer Latin phrase already orders itself,
    and isolating its tokens one by one would reorder the phrase."""
    spans = [m.span() for m in SEMANTIC_TOKEN.finditer(text)]
    if spans and not ARABIC.search(text):
        a, b = spans[0]
        if len(spans) > 1 or any(c.isalnum() for c in text[:a] + text[b:]):
            return []
    return spans


def _isolate_with_tokens(text: str, tokens: list[tuple[int, int]]) -> list[tuple[str, bool]]:
    """Latin runs and semantic tokens as LTR pieces; a token and a run that overlap or touch are one piece
    ("1" + "September 2009", "3" + "D")."""
    spans, pos = [], 0
    for seg, is_latin in isolate_text(text, coherent=True, _tokens=False):
        if is_latin:
            spans.append((pos, pos + len(seg)))
        pos += len(seg)
    merged: list[list[int]] = []
    for a, b in sorted(spans + tokens):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out: list[tuple[str, bool]] = []
    last = 0
    for a, b in merged:
        out += [(text[last:a], False), (text[a:b], True)]
        last = b
    out.append((text[last:], False))
    return out


def isolate_text(text: str, *, coherent: bool = False, _tokens: bool = True) -> list[tuple[str, bool]]:
    """Split one text node into (segment, is_ltr_run) pieces exactly as the engine does. Pure function.

    `coherent` (COHERENT text layout) adds two things. Semantic tokens (semantic_tokens.py) are isolated whole, also
    in text with no Latin letter. And a run never takes half of a bracket pair. The engine lets continuation words
    contain parentheses, so "(Excessive Baggage Fees)." isolated "Excessive Baggage Fees)" and left "(" on the
    Arabic side: the two halves resolved in different directions and were drawn as "Fees))". The run now ends before
    its first unpaired bracket, which stays on the Arabic side with its partner; the rest of the text is scanned
    again. Paired brackets inside a run ("Ciudad de México (CDMX)") stay in it."""
    if coherent and _tokens and (tokens := _token_spans(text)):
        return _isolate_with_tokens(text, tokens)
    if not (ARABIC.search(text) and LATIN_LETTER.search(text)):
        return [(text, False)]
    out: list[tuple[str, bool]] = []
    last = pos = 0
    while (m := LATIN_RUN.search(text, pos)) is not None:
        start, end = m.span()
        if coherent and (cut := _first_unpaired_bracket(text[start:end])) is not None:
            end = start + len(text[start:start + cut].rstrip(" \u00a0"))
        run = text[start:end]
        core = TRAILING.sub("", run)
        tail = run[len(core):]
        out.append((text[last:start], False))
        out.append((core, True))
        out.append((tail, False))
        last = pos = end
    out.append((text[last:], False))
    return out


def auto_isolate(root: Tag, *, coherent: bool = False) -> int:
    """Wrap Latin runs inside Arabic text nodes under `root` in <bdi>. Returns the number of runs isolated. `coherent`:
    see `isolate_text`; a run that does not open with a Latin letter ("15–17.5") states its direction, because
    <bdi> would otherwise take it from the first strong letter."""
    soup = root
    while soup.parent is not None:
        soup = soup.parent
    count = 0
    for node in list(root.find_all(string=True)):
        if not isinstance(node, NavigableString) or type(node) is not NavigableString:
            continue                                   # comments, CDATA, doctype: never touched
        if _skipped(node.parent):
            continue
        parts = isolate_text(str(node), coherent=coherent)
        if len(parts) == 1:
            continue
        new_nodes = []
        for seg, is_latin in parts:
            if is_latin:
                b = soup.new_tag("bdi", attrs={"dir": "ltr"} if coherent and not LATIN_LETTER.match(seg) else {})
                b.string = seg
                new_nodes.append(b)
                count += 1
            else:
                new_nodes.append(NavigableString(seg))
        # The engine appends each segment as its own DOM text node (a trailing "." and the following Arabic stay two
        # nodes). Serialised HTML would merge adjacent text when re-parsed, which changes Blink's text runs, so an
        # empty comment keeps them apart (no layout effect). Empty segments create no layout object and are dropped.
        new_nodes = [n for n in new_nodes if not (isinstance(n, NavigableString) and str(n) == "")]
        spaced: list = []
        for n in new_nodes:
            if spaced and isinstance(n, NavigableString) and isinstance(spaced[-1], NavigableString) \
                    and not isinstance(spaced[-1], Comment):
                spaced.append(Comment(""))
            spaced.append(n)
        node.replace_with(*spaced)
    return count


def isolate_rtl_bodies(html_text: str, body_selector: str = '.page[dir="rtl"] .page-body', *,
                       layout: TextLayout = TextLayout.APPROVED_ENGINE,
                       row_selectors: tuple[str, ...] = ()) -> tuple[str, int]:
    """Apply `auto_isolate` to every RTL page body of a whole document. APPROVED_ENGINE: the approved engine's output,
    byte for byte. COHERENT: runs keep bracket pairs and semantic tokens whole, and every page body's
    flex / grid rows (`row_selectors`, see `row_container_selectors`) keep their inline text as one item
    (`coalesce_row_text`)."""
    coherent = layout == TextLayout.COHERENT
    soup = BeautifulSoup(html_text, "html.parser")
    n = sum(auto_isolate(b, coherent=coherent) for b in soup.select(body_selector))
    if coherent:
        for b in soup.select(".page .page-body"):
            coalesce_row_text(b, row_selectors)
    return str(soup), n


# ---------------------------------------------------------------- mixed-script rows (COHERENT text layout)

ROW_DISPLAY = re.compile(r"(?:^|;|\s)display\s*:\s*(?:inline-)?(?:flex|grid)\b")
# Elements that are pieces of running text, not layout parts of a row: phrasing tags, and spans that are unclassed or
# carry only the engine's inline-text helper classes. A classed span (`.num`, `.checklist__tag`, `.chip`) is a layout
# part of the row and keeps its own item.
PHRASING_TAGS = frozenset({"bdi", "bdo", "b", "strong", "em", "i", "u", "s", "a", "small", "sub", "sup", "code", "mark",
                           "q", "abbr", "cite", "time", "br", "span"})
INLINE_TEXT_CLASSES = frozenset({"inline-en", "money", "number", "date", "latin"})
# inline style that makes an unclassed span a layout part of the row (a badge, a bullet), not running text
LAYOUT_STYLE = re.compile(r"(?:^|;)\s*(?:flex[-a-z]*|width|height|min-width|max-width|margin[-a-z]*|padding[-a-z]*|"
                          r"border[-a-z]*|background[-a-z]*|position|display)\s*:")
ROW_TEXT_CLASS = "ed-row-text"


STATE_PSEUDO = re.compile(r":(?:hover|focus|active|visited|before|after)\b")


def row_container_selectors(css: str) -> tuple[str, ...]:
    """Selectors that make an element a flex or grid container in `css`: every selector of a rule declaring
    `display: (inline-)flex | (inline-)grid`, in stylesheet order (rules nested in @media included; selectors with a
    pseudo-element or a state pseudo-class are skipped: they never apply to the printed text of an element). This is
    a superset by design (a rule overridden later still counts): wrapping a block's inline text in one span is
    layout-neutral outside a flex / grid container."""
    out: list[str] = []
    for sel_group, decls in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not ROW_DISPLAY.search(decls):
            continue
        for sel in sel_group.split(","):
            sel = sel.strip()
            if sel and not sel.startswith("@") and "::" not in sel and not STATE_PSEUDO.search(sel):
                out.append(sel)
    return tuple(dict.fromkeys(out))


def row_containers(root: Tag, selectors: tuple[str, ...]) -> list[Tag]:
    """Flex / grid containers under `root`, in document order: elements matched by `selectors` (soupsieve; a
    selector it cannot parse is skipped) or carrying an inline `display: flex | grid` style."""
    ids: set[int] = set()
    for sel in selectors:
        try:
            ids.update(id(e) for e in root.select(sel))
        except SelectorSyntaxError:                     # unsupported here: the text_integrity QA still sees the row
            continue
    return [e for e in root.find_all(True) if id(e) in ids or ROW_DISPLAY.search(e.get("style") or "")]


def _inline_piece(n) -> bool:
    if isinstance(n, NavigableString):
        return True                                    # text, and the empty comments that keep text nodes apart
    if not isinstance(n, Tag) or n.name not in PHRASING_TAGS:
        return False
    if n.name == "span":
        return set(n.get("class") or ()) <= INLINE_TEXT_CLASSES and not LAYOUT_STYLE.search(n.get("style") or "")
    return True


def coalesce_row_text(root: Tag, row_selectors: tuple[str, ...]) -> int:
    """In every flex / grid row under `root`, wrap each maximal run of inline text pieces that holds bare text AND at
    least two text fragments in one `<span class="ed-row-text">`: the run becomes one flex / grid item, laid out and
    wrapped as text, with any `<bdi>` isolation kept inside it. Layout parts (a classed span such as `.num`, a block)
    keep their own items. Rows already made of one text item are untouched. Returns the number of runs wrapped."""
    soup = root
    while soup.parent is not None:
        soup = soup.parent
    wrapped = 0
    for el in row_containers(root, row_selectors):
        runs: list[list] = [[]]
        for c in list(el.children):
            if _inline_piece(c):
                runs[-1].append(c)
            elif runs[-1]:
                runs.append([])
        for run in runs:
            while run and isinstance(run[0], NavigableString) and not str(run[0]).strip():
                run.pop(0)                             # whitespace / comments at the edges stay outside
            while run and isinstance(run[-1], NavigableString) and not str(run[-1]).strip():
                run.pop()
            bare = [n for n in run if type(n) is NavigableString and str(n).strip()]
            texts = bare + [n for n in run if isinstance(n, Tag) and n.get_text().strip()]
            if not bare or len(texts) < 2:
                continue
            span = soup.new_tag("span", attrs={"class": ROW_TEXT_CLASS})
            run[0].insert_before(span)
            for n in run:
                span.append(n.extract())
            wrapped += 1
    return wrapped


# ---------------------------------------------------------------- explicit helpers (engine classes)

def inline_en(text: str) -> str:
    """An English run inside Arabic, isolated and set in the Latin face."""
    return f'<span class="inline-en">{escape(text)}</span>'


def number(text: str) -> str:
    """Latin figures: isolated, LTR, tabular, never wrapped."""
    return f'<span class="number">{escape(text)}</span>'


def money(text: str) -> str:
    return f'<span class="money">{escape(text)}</span>'


def latin_date(text: str) -> str:
    """Latin dates only (15/8/2010). Arabic dates stay plain Arabic text."""
    return f'<span class="date">{escape(text)}</span>'


def ltr_line(text: str, tag: str = "div", align_start: bool = False) -> str:
    """A whole English line (kicker, quote, heading) on an RTL page: sits on the Arabic reading edge unless
    `align_start`."""
    cls = "ltr align-start" if align_start else "ltr"
    return f'<{tag} class="{cls}">{escape(text)}</{tag}>'
