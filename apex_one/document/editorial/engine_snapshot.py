"""Source-equivalence snapshots for template-engine documents (used where no approved PDF exists).

The approved source is run as its authors ran it: the pinned archive is extracted to a scratch folder, the document
is opened in the same pinned Chromium (offline: every non-file request is aborted), and `apex-document.js` builds the
pages (bindFields, chrome, autoIsolate). The native document compiled by APEX ONE is opened in the same browser, at
the same viewport and media. Both are snapshotted page by page in one format:

- the page's DOM (outerHTML of every `.page`, chrome included);
- every element in document order: tag, classes and its box relative to its page;
- every non-blank text node: its text and the box of its glyph run, relative to its page;
- the computed font family / size / weight / colour of every element with its own text;
- every image's decoded size and the SHA-256 of its bytes (the file names differ by design);
- the page's own box, and whether the engine's overflow guard flagged it.

`compare()` reports every difference beyond a sub-pixel tolerance. Nothing is rasterized and no pixel parity is
claimed: this is DOM and geometry equivalence with the authoritative source."""

from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from bs4 import BeautifulSoup, Comment, NavigableString

from apex_one.document.editorial import reference_assets as ra

SNAPSHOT_JS = r"""
async () => {
  await document.fonts.ready;
  const r2 = (v) => Math.round(v * 100) / 100;
  return [...document.querySelectorAll('.page')].map(page => {
    const o = page.getBoundingClientRect();
    const box = (r) => [r2(r.left - o.left), r2(r.top - o.top), r2(r.width), r2(r.height)];
    const els = [], texts = [], styles = [], images = [];
    for (const el of page.querySelectorAll('*')) {
      els.push([el.tagName.toLowerCase(), el.getAttribute('class') || '', box(el.getBoundingClientRect())]);
      const own = [...el.childNodes].filter(n => n.nodeType === 3 && n.data.trim()).map(n => n.data).join('');
      if (own) {
        const cs = getComputedStyle(el);
        styles.push([own.trim().slice(0, 40), cs.fontFamily, cs.fontSize, cs.fontWeight, cs.color, cs.lineHeight]);
      }
      if (el.tagName === 'IMG') images.push([el.getAttribute('class') || '', el.naturalWidth, el.naturalHeight,
                                            el.currentSrc, box(el.getBoundingClientRect())]);
    }
    const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const t = walker.currentNode;
      if (!t.data.trim() || t.parentElement.closest('svg, style, script')) continue;
      const rg = document.createRange(); rg.selectNodeContents(t);
      texts.push([t.data, box(rg.getBoundingClientRect())]);
    }
    return {box: [r2(o.width), r2(o.height)], html: page.outerHTML, elements: els, texts, styles, images,
            overflowing: page.classList.contains('is-overflowing')};
  });
}
"""

# attributes APEX ONE adds for its own geometry QA and that the engine does not emit; image file names differ by
# design (the snapshot compares image bytes instead)
_QA_ATTRS = re.compile(r' data-ed-[a-z-]+(?:="[^"]*")?')
_SRC = re.compile(r' src="[^"]*"')


# a number inside an attribute value (not part of a word, an id or a hex colour)
_NUMBER = re.compile(r"(?<![\w#.-])-?(?:\d+\.?\d*|\.\d+)(?![\w])")


def _numbers(v: str) -> str:
    return _NUMBER.sub(lambda m: repr(round(float(m.group(0)), 6)), v)


def normalized_page_html(html: str) -> str:
    html = _SRC.sub(' src=""', _QA_ATTRS.sub("", html))
    # the engine marks built pages and the overflow guard result; both are compared separately
    html = html.replace(' data-apex-built="1"', "").replace(" is-overflowing", "")
    return str(BeautifulSoup(html, "html.parser"))


def page_tree(html: str) -> tuple:
    """The page's DOM as a comparable tree. Serialization-only differences are removed, nothing else:
    comments (the native HTML uses `<!-- -->` to keep `autoIsolate`'s text-node splits), whitespace-only text between
    tags (source indentation; its layout effect is checked separately by geometry), adjacent text nodes merged, and
    numbers inside attribute values compared to 6 decimals (`offset=".18"` == `offset="0.18"`; the engine's
    JavaScript writes `71.03999999999999` where the chrome port writes `71.04`). Class order is kept."""
    soup = BeautifulSoup(normalized_page_html(html), "html.parser")

    def node(n) -> tuple | None:
        if isinstance(n, Comment):
            return None
        if isinstance(n, NavigableString):
            return ("#text", str(n)) if str(n).strip() else None
        attrs = []
        for k, v in sorted(n.attrs.items()):
            v = " ".join(v) if isinstance(v, list) else v
            attrs.append((k, v if k == "class" else _numbers(v)))
        kids: list[tuple] = []
        for c in n.children:
            t = node(c)
            if t is None:
                continue
            if t[0] == "#text" and kids and kids[-1][0] == "#text":
                kids[-1] = ("#text", kids[-1][1] + t[1])
            else:
                kids.append(t)
        return (n.name, tuple(attrs), tuple(kids))

    return node(soup.find())


def tree_difference(a: tuple, b: tuple, path: str = "") -> str | None:
    if a == b:
        return None
    if a[0] != b[0] or (a[0] != "#text" and a[1] != b[1]) or a[0] == "#text":
        return f"{path}: {str(a)[:200]} != {str(b)[:200]}"
    if len(a[2]) != len(b[2]):
        return f"{path}/{a[0]}: {len(a[2])} children != {len(b[2])}"
    for i, (x, y) in enumerate(zip(a[2], b[2])):
        d = tree_difference(x, y, f"{path}/{a[0]}[{i}]")
        if d:
            return d
    return None


def extract_engine_source(member: str, dest: Path) -> Path:
    """Extract the pinned document and the engine (CSS, JS, fonts, logo) exactly as the archive lays them out."""
    ra.read_member(member)                                   # integrity: the member must be hash-pinned
    folder = member.rsplit("/", 1)[0] + "/"
    with zipfile.ZipFile(ra._archive()[0]) as z:          # manifest-verified archive
        for m in z.namelist():
            if m.startswith((folder, "templates/apex-document/")) and not m.endswith("/"):
                z.extract(m, dest)
    path = dest / member
    if hashlib.sha256(path.read_bytes()).hexdigest() != ra.PINNED[member]:
        raise ra.ReferenceIntegrityError(f"{member}: extracted copy does not match its pin")
    return path


def snapshot(html_path: Path, *, pages: int, media: str = "print", viewport: tuple[int, int] = (1200, 1000),
             engine: bool = False) -> dict[str, Any]:
    """Open one document offline and snapshot it. `engine=True` waits for apex-document.js to build every page."""
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    blocked: list[str] = []
    console: list[str] = []
    exe = find_chromium()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        try:
            pg = b.new_page(viewport={"width": viewport[0], "height": viewport[1]})
            pg.on("console", lambda m: console.append(m.text))

            def route(r):
                if r.request.url.startswith("file:"):
                    r.continue_()
                else:
                    blocked.append(r.request.url)
                    r.abort()
            pg.route("**/*", route)
            pg.emulate_media(media=media)
            pg.goto(html_path.resolve().as_uri())
            if engine:
                pg.wait_for_function(f"document.querySelectorAll('.page[data-apex-built]').length === {pages}")
                pg.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")  # overflow guard
            snap = pg.evaluate(SNAPSHOT_JS)
        finally:
            b.close()
    digests: dict[str, str] = {}
    for page in snap:                     # file URL -> SHA-256 of the image bytes (names differ by design)
        for im in page["images"]:
            url = im[3]
            if url not in digests:
                digests[url] = hashlib.sha256(Path(unquote(urlparse(url).path)).read_bytes()).hexdigest()
            im[3] = digests[url]
    return {"pages": snap, "blocked": blocked, "console": console}


def compare(engine: dict[str, Any], native: dict[str, Any], *, tol: float = 0.01) -> dict[str, Any]:
    """Per-page differences between the engine snapshot and the native snapshot (empty lists mean equivalent)."""
    out: dict[str, Any] = {"pages": (len(engine["pages"]), len(native["pages"])), "per_page": []}
    for i, (a, c) in enumerate(zip(engine["pages"], native["pages"]), 1):
        d: dict[str, Any] = {"page": i}
        d["dom_difference"] = tree_difference(page_tree(a["html"]), page_tree(c["html"]))
        d["dom_equal"] = d["dom_difference"] is None
        d["box_equal"] = a["box"] == c["box"]
        d["elements"] = (len(a["elements"]), len(c["elements"]))
        d["element_order_equal"] = [e[:2] for e in a["elements"]] == [e[:2] for e in c["elements"]]
        shifts = [max(abs(x - y) for x, y in zip(ea[2], ec[2])) for ea, ec in zip(a["elements"], c["elements"])]
        d["max_element_shift_px"] = round(max(shifts, default=0.0), 3)
        d["text_equal"] = [t[0] for t in a["texts"]] == [t[0] for t in c["texts"]]
        tshift = [max(abs(x - y) for x, y in zip(ta[1], tc[1])) for ta, tc in zip(a["texts"], c["texts"])]
        d["text_runs"] = len(a["texts"])
        d["max_text_shift_px"] = round(max(tshift, default=0.0), 3)
        d["styles_equal"] = a["styles"] == c["styles"]
        d["images_equal"] = a["images"] == c["images"]
        d["overflowing"] = (a["overflowing"], c["overflowing"])
        d["equivalent"] = (d["dom_equal"] and d["box_equal"] and d["element_order_equal"] and d["text_equal"]
                           and d["styles_equal"] and d["images_equal"] and d["max_element_shift_px"] <= tol
                           and d["max_text_shift_px"] <= tol and not any(d["overflowing"]))
        out["per_page"].append(d)
    out["equivalent"] = out["pages"][0] == out["pages"][1] and all(d["equivalent"] for d in out["per_page"])
    return out
