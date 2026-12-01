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

Explicit helpers (`inline_en`, `number`, `ltr_line`, ...) produce the engine's own markup for content authors."""

from __future__ import annotations

import re
from html import escape

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

ARABIC = re.compile(r"[؀-ۿ]")
LATIN_LETTER = re.compile(r"[A-Za-z]")
LATIN_RUN = re.compile(r"[A-Za-z$][A-Za-z0-9$%&@'’+\-–/.:,]*(?:[  ]+[A-Za-z0-9$%&@'’+\-–/.:,()]+)*")
TRAILING = re.compile(r"[.,:]+$")
SKIP_TAGS = {"bdi", "code", "script", "style", "svg"}
SKIP_CLASSES = {"ltr", "inline-en", "money", "date", "number", "latin"}


def _skipped(node: Tag | None) -> bool:
    while node is not None and isinstance(node, Tag):
        if node.name in SKIP_TAGS or node.get("dir") == "ltr" or SKIP_CLASSES & set(node.get("class") or ()):
            return True
        node = node.parent
    return False


def isolate_text(text: str) -> list[tuple[str, bool]]:
    """Split one text node into (segment, is_latin_run) pieces exactly as the engine does. Pure function."""
    if not (ARABIC.search(text) and LATIN_LETTER.search(text)):
        return [(text, False)]
    out: list[tuple[str, bool]] = []
    last = 0
    for m in LATIN_RUN.finditer(text):
        run = m.group(0)
        core = TRAILING.sub("", run)
        tail = run[len(core):]
        out.append((text[last:m.start()], False))
        out.append((core, True))
        out.append((tail, False))
        last = m.end()
    out.append((text[last:], False))
    return out


def auto_isolate(root: Tag) -> int:
    """Wrap Latin runs inside Arabic text nodes under `root` in <bdi>. Returns the number of runs isolated."""
    soup = root
    while soup.parent is not None:
        soup = soup.parent
    count = 0
    for node in list(root.find_all(string=True)):
        if not isinstance(node, NavigableString) or type(node) is not NavigableString:
            continue                                   # comments, CDATA, doctype: never touched
        if _skipped(node.parent):
            continue
        parts = isolate_text(str(node))
        if len(parts) == 1:
            continue
        new_nodes = []
        for seg, is_latin in parts:
            if is_latin:
                b = soup.new_tag("bdi")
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


def isolate_rtl_bodies(html_text: str, body_selector: str = '.page[dir="rtl"] .page-body') -> tuple[str, int]:
    """Apply `auto_isolate` to every RTL page body of a whole document."""
    soup = BeautifulSoup(html_text, "html.parser")
    n = sum(auto_isolate(b) for b in soup.select(body_selector))
    return str(soup), n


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
