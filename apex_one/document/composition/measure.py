"""One browser session for every measurement of a composition, with a persistent cache.

Heights come from Chromium laying out the real component with the real stylesheet and fonts, all units of a request
in one document. A height depends only on the unit's markup, the stylesheet and the browser build, so those three make the
cache key and an unchanged unit is never laid out twice. The browser starts on the first cache miss and is reused."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any

from apex_one.compute.hardware import find_chromium
from apex_one.compute.local.host import render_slot, wait_for_room
from apex_one.document.composition.pages import guide_doc
from apex_one.document.editorial.guide_blocks import render_block
from apex_one.document.editorial.guide_document import STYLES_DIR
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import GEOMETRY_JS, STYLE_AUDIT_JS, TEXT_INTEGRITY_JS, build_guide_html
from apex_one.document.editorial.semantic_tokens import js_token_source
from apex_one.document.editorial.text_layout import TextLayout
from apex_one.document.page_profiles import PageProfile, get_profile
from apex_one.qa.editorial.report import chromium_revision

AUDIT_JS = (Path(__file__).with_name("composition_audit.js")).read_text(encoding="utf-8")
# text the components add themselves: numerals, arrows, dots. Never content.
FURNITURE = (".checklist__n, .covered__item .num, .mistake__n, .timeline__dot, .process__dot, .b-row__n, .route__arrow, "
             ".s-wq__n")
# first and last block of every measuring page: margins of the first and last child differ, so no real block is either
PROBE = {"type": "composed", "id": "@probe", "role": "box", "variant": "probe", "blocks": [{"type": "text", "html": "."}]}
UNITS_JS = """(specs) => {
  const body = document.querySelector('[data-ed-body]'), kids = [...body.children];
  return specs.map((sel, i) => { const el = kids[i], r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const units = sel ? [...el.querySelectorAll(sel === '.cb>.facts' ? ':scope>.facts' : sel)].map(u => {
      const rs = u.matches('[data-cp]') ? [...u.getClientRects()] : [u.getBoundingClientRect()];
      return [Math.min(...rs.map(q => q.top)) - r.top, Math.max(...rs.map(q => q.bottom)) - r.top]; }) : [];
    return {h: r.height, after: parseFloat(cs.marginBottom) || 0, before: parseFloat(cs.marginTop) || 0, units,
            wide: Math.max(0, ...[...el.querySelectorAll('*')].map(e => e.getBoundingClientRect().right - r.right),
                              ...[...el.querySelectorAll('*')].map(e => r.left - e.getBoundingClientRect().left))}; });
}"""
TALL_CSS = (".apex-doc{display:block!important;padding:0!important}.page{height:auto!important;overflow:visible!important}"
            ".page-body{position:static!important;margin:0 var(--page-padding)}.page-body>:first-child{margin-top:0!important}"
            ".apex-footer,.apex-watermark,.running-header,.page-number,.apex-cover-logo{display:none!important}")


def css_key() -> str:
    h = hashlib.sha256()
    for n in ("engine.css", "composition.css"):
        h.update((STYLES_DIR / n).read_bytes())
    return h.hexdigest()[:16]


class Session:
    """`with Session(work) as s:` — `measure` for heights, `audit` for a whole composed document."""

    def __init__(self, work: Path | None = None, cache: Path | None = None, *, slot_s: float = 5.0):
        self._tmp = tempfile.TemporaryDirectory() if work is None else None
        self.work = Path(self._tmp.name) if self._tmp else work
        self.work.mkdir(parents=True, exist_ok=True)
        # two sessions in one folder would overwrite each other's measuring pages and read wrong heights
        self._slot = render_slot(self.work / ".session.lock", timeout_s=slot_s)
        self._slot.__enter__()
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(cache) if cache else ":memory:", timeout=60)
        self.db.execute("create table if not exists heights (key text primary key, value text)")
        self.env = f"{css_key()}|{chromium_revision()}"
        self.stats = {"launches": 0, "layouts": 0, "measured": 0, "cached": 0, "audits": 0, "restarts": 0, "browser_s": 0.0}
        self._pw = self._browser = self._page = None

    def __enter__(self) -> Session:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def release(self) -> None:
        """Free the browser now (it restarts if needed again). Called before the final print opens its own."""
        if self._browser:
            self._browser.close()
            self._pw.stop()
        self._pw = self._browser = self._page = None

    def close(self) -> None:
        self.release()
        self.db.commit()
        self.db.close()
        self._slot.__exit__(None, None, None)
        if self._tmp:
            self._tmp.cleanup()

    def _open(self, html: Path, viewport: tuple[int, int]) -> Any:
        """The page, loaded with its fonts. On an overloaded machine Chromium can stall on a local file: it gets one fresh
        browser, and a second stall is an error."""
        from playwright.sync_api import TimeoutError as Stalled

        try:
            return self._load(html, viewport)
        except Stalled:
            self.stats["restarts"] += 1
            self.release()
            return self._load(html, viewport)

    def _load(self, html: Path, viewport: tuple[int, int]) -> Any:
        if self._page is None:
            from playwright.sync_api import sync_playwright

            wait_for_room(timeout_s=120)                       # refuses (HostBusy) if the machine stays under critical pressure
            self._pw = sync_playwright().start()
            exe = find_chromium()
            self._browser = self._pw.chromium.launch(executable_path=exe) if exe else self._pw.chromium.launch()
            self._page = self._browser.new_page()
            self._page.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
            self.stats["launches"] += 1
        p = self._page
        p.set_viewport_size({"width": viewport[0], "height": viewport[1]})
        p.goto(html.resolve().as_uri(), wait_until="load")
        p.emulate_media(media="print")
        bad = p.evaluate("""async () => { await Promise.all([...document.fonts].map(f => f.load().catch(() => null)));
            await document.fonts.ready; return [...document.fonts].filter(f => f.status !== 'loaded').map(f => f.family); }""")
        if bad:
            raise RuntimeError(f"font faces not loaded: {bad}")
        return p

    # ---------------------------------------------------------------- heights
    def measure(self, src: Any, units: list[dict[str, Any]], splits: list[str | None], gap: int | None = None,
                profile: PageProfile | None = None) -> list[dict[str, Any]]:
        """Height, outer gaps and divisible units of each block, in design px, laid out on the paper that will be printed:
        A4 is the same canvas at 0.973, and there line boxes round to other heights (about 1 px a block)."""
        prof = profile or get_profile("LETTER")
        meta = src.meta
        keys = [hashlib.sha256(json.dumps([render_block(u), s, gap, meta.get("dir", "rtl"), self.env, prof.id],
                                          ensure_ascii=False).encode()).hexdigest() for u, s in zip(units, splits)]
        got: dict[str, dict[str, Any]] = {}
        for k in keys:
            row = self.db.execute("select value from heights where key=?", (k,)).fetchone()
            if row:
                got[k] = json.loads(row[0])
        todo = [i for i, k in enumerate(keys) if k not in got]
        self.stats["cached"] += len(keys) - len(todo)
        if todo:
            t0 = time.perf_counter()
            doc = guide_doc(src, [{"variant": "content-page", "blocks": [PROBE, *(units[i] for i in todo), PROBE]}], gap=gap)
            html = build_guide_html("measure", self.work, profile=prof, mode=RenderMode.REFERENCE, doc=doc,
                                    text_layout=TextLayout.COHERENT)
            page = self._open(html, prof.viewport_px)
            page.add_style_tag(content=TALL_CSS)
            for i, r in zip(todo, page.evaluate(UNITS_JS, [None, *(splits[i] for i in todo), None])[1:-1]):
                k = prof.render_scale
                r.update(h=r["h"] / k, wide=r["wide"] / k, units=[[a / k, b / k] for a, b in r["units"]])
                got[keys[i]] = r
                self.db.execute("insert or replace into heights values (?,?)", (keys[i], json.dumps(r)))
            self.db.commit()                                   # the cache may be shared: never hold its write lock while laying out
            self.stats["layouts"] += 1
            self.stats["measured"] += len(todo)
            self.stats["browser_s"] += time.perf_counter() - t0
        return [got[k] for k in keys]

    def shot(self, number: int, scale: float = 2.0) -> Any:
        """Greyscale picture of one page of the document opened last, as the browser paints it."""
        import io

        from PIL import Image

        el = self._page.query_selector(f'[data-ed-sheet="{number}"]')
        cdp = self._page.context.new_cdp_session(self._page)
        el.scroll_into_view_if_needed()
        box = el.evaluate("e => { const r = e.getBoundingClientRect(); return [r.x + scrollX, r.y + scrollY, r.width, r.height]; }")
        import base64

        raw = cdp.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {
            "x": box[0], "y": box[1], "width": box[2], "height": box[3], "scale": scale}})["data"]
        cdp.detach()
        return Image.open(io.BytesIO(base64.b64decode(raw))).convert("L")

    def pdf(self, path: Path, profile: PageProfile) -> Path:
        """Print the document opened last (fixtures and benchmarks; a candidate is printed by `render_html_to_pdf`)."""
        w, h = profile.css_px
        self._page.pdf(path=str(path), width=f"{w}px", height=f"{h}px", print_background=True, prefer_css_page_size=True)
        return path

    # ---------------------------------------------------------------- a whole document, without printing it
    def audit(self, html: Path, profile: PageProfile) -> dict[str, Any]:
        t0 = time.perf_counter()
        page = self._open(html, profile.viewport_px)
        out = {"geometry": page.evaluate(GEOMETRY_JS), "style": page.evaluate(STYLE_AUDIT_JS),
               "text_integrity": page.evaluate(TEXT_INTEGRITY_JS, js_token_source()),
               "composition": page.evaluate(AUDIT_JS, {"furniture": FURNITURE})}
        self.stats["audits"] += 1
        self.stats["browser_s"] += time.perf_counter() - t0
        return out
