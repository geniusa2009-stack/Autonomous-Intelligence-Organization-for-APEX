() => {
  // Real DOM geometry of an editorial document, in document CSS px (after zoom/transform: physical layout).
  // Works for both chrome variants: Directory sheets (.ed-sheet > .ed-page) and template-engine pages (section.page).
  const R = (el) => { const r = el.getBoundingClientRect();
    return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, r: r.right + scrollX, b: r.bottom + scrollY}; };
  const sheets = [...document.querySelectorAll('[data-ed-sheet]')];
  const out = {sheets: [], scaling: (document.querySelector('meta[name="apex-scaling"]') || {}).content || null};
  for (const sh of sheets) {
    const page = sh.matches('.page') ? sh : sh.querySelector('.ed-page');
    const sheetBox = getComputedStyle(sh).display === 'contents' ? R(page) : R(sh);
    const body = page.querySelector('[data-ed-body]');
    const bodyR = R(body);
    // the part of an element that can actually paint: its box clipped by every overflow-clipping ancestor
    const visible = (el) => {
      let r = R(el);
      for (let a = el.parentElement; a && a !== page; a = a.parentElement) {
        const cs = getComputedStyle(a);
        if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') {
          const c = R(a);
          r = {x: Math.max(r.x, c.x), y: Math.max(r.y, c.y), r: Math.min(r.r, c.r), b: Math.min(r.b, c.b)};
          r.w = Math.max(0, r.r - r.x); r.h = Math.max(0, r.b - r.y);
        }
      }
      return r;
    };
    const overflowing = [];
    for (const el of body.querySelectorAll('*')) {
      const r = visible(el);
      if (r.w <= 0 || r.h <= 0) continue;
      if (r.b > bodyR.b + 0.5 || r.r > bodyR.r + 0.5 || r.x < bodyR.x - 0.5 || r.y < bodyR.y - 0.5)
        overflowing.push({cls: String(el.className || el.tagName).slice(0, 60), b: r.b - bodyR.b, r: r.r - bodyR.r,
                          x: bodyR.x - r.x});
    }
    // text cut off inside the body: glyph lines that pass the edge of a box that clips them (px of the worst cut).
    // `overflowing` cannot see it, because it measures only what can paint. Shapes and aria-hidden text are decoration.
    const cut = new Map();
    const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      const host = t.parentElement;
      if (!t.data.trim() || host.closest('[aria-hidden="true"]') || getComputedStyle(host).visibility !== 'visible') continue;
      const range = document.createRange();
      range.selectNodeContents(t);
      const lines = [...range.getClientRects()].filter(q => q.width > 0 && q.height > 0);
      for (let a = host; a && a !== body; a = a.parentElement) {
        const cs = getComputedStyle(a);
        if (cs.display === 'inline' || (cs.overflowX === 'visible' && cs.overflowY === 'visible')) continue;
        const c = a.getBoundingClientRect();
        const px = Math.max(0, ...lines.map(q => Math.max(q.bottom - c.bottom, c.top - q.top, q.right - c.right, c.left - q.left)));
        if (px > 2 && px > ((cut.get(a) || {}).px || 0))
          cut.set(a, {box: String(a.className || a.tagName).slice(0, 60), px: Math.round(px * 10) / 10,
                      text: t.data.trim().slice(0, 80)});
      }
    }
    const hiddenText = [...cut.values()];
    const clipped = [];
    for (const el of page.querySelectorAll('.dir-entry__name, .dir-entry__expansion, .dir-heading__title, .ed-rh-program')) {
      if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1) clipped.push(el.textContent);
    }
    const nameEl = (e) => e.querySelector('.dir-entry__name');
    out.sheets.push({
      index: +sh.dataset.edSheet,
      sheet: sheetBox,
      page: R(page),
      body: bodyR,
      bodyScroll: {sh: body.scrollHeight, ch: body.clientHeight, sw: body.scrollWidth, cw: body.clientWidth},
      footers: [...page.querySelectorAll('[data-ed-footer]')].map(R),
      robots: [...page.querySelectorAll('[data-ed-robot], .apex-footer > .apex-footer__robot')].map(R),
      headers: [...page.querySelectorAll('[data-ed-header]')].map(R),
      watermarks: [...page.querySelectorAll('[data-ed-watermark]')].map(R),
      pageNumbers: [...page.querySelectorAll('[data-ed-page-number]')].map(e => ({text: e.textContent, ...R(e)})),
      entries: [...page.querySelectorAll('[data-ed-entry]')].map(e => ({n: +e.dataset.edEntry, style: e.dataset.style,
        name: nameEl(e).textContent, ...R(e)})),
      range: (() => { const r = page.querySelector('[data-ed-range]');
        return r ? {first: +r.dataset.first, last: +r.dataset.last, total: +r.dataset.total, text: r.innerText} : null; })(),
      overflowing, clipped, hiddenText,
    });
  }
  // every footer/robot in the whole document, so a fragment outside any page is caught too
  out.allFooters = document.querySelectorAll('[data-ed-footer]').length;
  out.allRobots = document.querySelectorAll('[data-ed-robot], .apex-footer > .apex-footer__robot').length;
  return out;
}
