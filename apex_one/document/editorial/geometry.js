() => {
  // Real DOM geometry of an editorial document, in document CSS px (after zoom/transform: physical layout).
  const R = (el) => { const r = el.getBoundingClientRect();
    return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, r: r.right + scrollX, b: r.bottom + scrollY}; };
  const sheets = [...document.querySelectorAll('[data-ed-sheet]')];
  const out = {sheets: [], scaling: (document.querySelector('meta[name="apex-scaling"]') || {}).content || null};
  for (const sh of sheets) {
    const page = sh.querySelector('.ed-page');
    // the physical sheet: the wrapper when it has a box (transform), else the zoomed page itself
    const sheetBox = getComputedStyle(sh).display === 'contents' ? R(page) : R(sh);
    const body = page.querySelector('[data-ed-body]');
    const bodyR = R(body);
    const overflowing = [];
    for (const el of body.querySelectorAll('*')) {
      const r = R(el);
      if (r.w === 0 && r.h === 0) continue;
      if (r.b > bodyR.b + 0.5 || r.r > bodyR.r + 0.5 || r.x < bodyR.x - 0.5 || r.y < bodyR.y - 0.5)
        overflowing.push({cls: el.className || el.tagName, b: r.b - bodyR.b, r: r.r - bodyR.r});
    }
    const clipped = [];
    for (const el of page.querySelectorAll('.dir-entry__name, .dir-entry__expansion, .dir-heading__title, .ed-rh-program')) {
      if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1) clipped.push(el.textContent);
    }
    out.sheets.push({
      index: +sh.dataset.edSheet,
      sheet: sheetBox,
      page: R(page),
      body: bodyR,
      bodyScroll: {sh: body.scrollHeight, ch: body.clientHeight, sw: body.scrollWidth, cw: body.clientWidth},
      footers: [...page.querySelectorAll('[data-ed-footer]')].map(R),
      robots: [...page.querySelectorAll('[data-ed-robot]')].map(R),
      headers: [...page.querySelectorAll('[data-ed-header]')].map(R),
      watermarks: [...page.querySelectorAll('[data-ed-watermark]')].map(R),
      entries: [...page.querySelectorAll('[data-ed-entry]')].map(e => ({n: +e.dataset.edEntry, style: e.dataset.style,
        name: e.querySelector('.dir-entry__name').textContent, nameLines: Math.round(
          e.querySelector('.dir-entry__name').getBoundingClientRect().height /
          (parseFloat(getComputedStyle(e.querySelector('.dir-entry__name')).lineHeight) *
           (e.querySelector('.dir-entry__name').getBoundingClientRect().height / e.querySelector('.dir-entry__name').offsetHeight || 1))),
        ...R(e)})),
      range: (() => { const r = page.querySelector('[data-ed-range]');
        return r ? {first: +r.dataset.first, last: +r.dataset.last, total: +r.dataset.total, text: r.innerText} : null; })(),
      overflowing, clipped,
    });
  }
  // every footer/robot in the whole document, so a fragment outside any page is caught too
  out.allFooters = document.querySelectorAll('[data-ed-footer]').length;
  out.allRobots = document.querySelectorAll('[data-ed-robot]').length;
  return out;
}
