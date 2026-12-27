(selectors) => {
  // Every identified text of a composed page, as it is really shown, and the graphic boxes around it. Read-only.
  // Coordinates are CSS px relative to the page (after zoom). `selectors.furniture`: text the engine itself adds.
  const pages = [...document.querySelectorAll('[data-ed-sheet]')];
  const out = {atoms: [], unidentified: [], blocks: [], images: [], overlaps: [], tables: [], pages: []};
  const round = x => Math.round(x * 10) / 10;
  const area = r => Math.max(0, r.r - r.x) * Math.max(0, r.b - r.y);
  const inter = (a, b) => ({x: Math.max(a.x, b.x), y: Math.max(a.y, b.y), r: Math.min(a.r, b.r), b: Math.min(a.b, b.b)});
  const parse = c => { const m = (c || '').match(/rgba?\(([^)]*)\)/); if (!m) return null;
                       const v = m[1].split(',').map(Number); return v.length < 4 ? [...v, 1] : v; };
  for (const page of pages) {
    page.scrollIntoView({block: 'start'});
    const no = +page.dataset.edSheet, o = page.getBoundingClientRect(), body = page.querySelector('[data-ed-body]');
    const rel = q => ({x: q.left - o.left, y: q.top - o.top, r: q.right - o.left, b: q.bottom - o.top});
    const sheet = {x: 0, y: 0, r: o.width, b: o.height};
    // what clips an element: every overflow-clipping ancestor up to the page
    const window_ = el => { let w = sheet;
      for (let a = el; a && a !== page; a = a.parentElement) { const cs = getComputedStyle(a);
        if (cs.display !== 'inline' && (cs.overflowX !== 'visible' || cs.overflowY !== 'visible')) w = inter(w, rel(a.getBoundingClientRect())); }
      return w; };
    const opacity = el => { let v = 1; for (let a = el; a && a !== page.parentElement; a = a.parentElement) v *= +getComputedStyle(a).opacity; return v; };
    const vp = page.getBoundingClientRect();
    const covered = (host, r) => {                 // is something else painted over the middle of this line?
      const y = (r.y + r.b) / 2; let hit = 0, all = 0;
      for (const f of [0.15, 0.5, 0.85]) {
        const px = vp.left + r.x + (r.r - r.x) * f, py = vp.top + y;
        if (py < 0 || py >= innerHeight || px < 0 || px >= innerWidth) continue;
        const top = document.elementsFromPoint(px, py).find(e => !e.matches('.apex-watermark, [data-ed-watermark]'));
        all += 1;
        if (top && !top.contains(host) && !host.contains(top) && !(top.closest('[data-cid]') && host.closest('[data-cid]') === top.closest('[data-cid]'))) hit += 1;
      }
      return all ? hit / all : 0; };
    const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT), byKey = new Map();
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!t.data.trim()) continue;
      const host = t.parentElement;
      if (host.closest('style,script')) continue;
      const el = host.closest('[data-cid]');
      // identified text is content wherever it stands (an author's own list number); only a declared repeat is furniture
      let furn = host.closest('[data-furniture]') || (el ? null : host.closest(selectors.furniture));
      if (el && furn && el.contains(furn)) furn = null;
      if (!el) {
        if (!furn) out.unidentified.push({page: no, text: t.data.trim().slice(0, 120)});
        continue;
      }
      const key = el.dataset.cid + '|' + (el.dataset.cp || '');
      let rec = byKey.get(el);
      if (!rec) { rec = {id: el.dataset.cid, piece: el.dataset.cp || '', page: no, block: (el.closest('[data-cblock]') || {dataset: {}}).dataset.cblock || null,
                         furniture: !!furn, text: '', visible: 0, chars: 0, hiddenPx: 0, covered: 0, faint: false, tag: el.closest('svg') ? 'svg' : el.tagName.toLowerCase(), lines: []};
                  byKey.set(el, rec); out.atoms.push(rec); }
      const cs = getComputedStyle(host), rg = document.createRange();
      rg.selectNodeContents(t);
      const rects = [...rg.getClientRects()].filter(q => q.width > 0.3 && q.height > 0.3).map(rel);
      const w = window_(host), shown = cs.visibility === 'visible' && cs.display !== 'none' && opacity(host) > 0.05;
      const len = t.data.trim().length;
      rec.text += t.data; rec.chars += len;
      let vis = 0, all = 0;
      for (const r of rects) {
        const a = area(r), v = area(inter(r, w));
        all += a; vis += v;
        rec.hiddenPx = Math.max(rec.hiddenPx, round(Math.max(w.y - r.y, r.b - w.b, w.x - r.x, r.r - w.r, 0)));
        if (a > 20) rec.covered = Math.max(rec.covered, covered(host, r));
        rec.lines.push([round(r.x), round(r.y), round(r.r), round(r.b)]);
      }
      const col = parse(cs.color), fill = parse(cs.webkitTextFillColor);
      const clear = (fill ? fill[3] : col ? col[3] : 1) < 0.05 && !cs.backgroundClip.includes('text');
      if (clear) rec.faint = true;
      rec.visible += shown && !clear && all ? len * vis / all : 0;
    }
    for (const rec of byKey.values()) { rec.visible = rec.chars ? Math.round(1000 * rec.visible / rec.chars) / 1000 : 0; rec.text = rec.text.replace(/\s+/g, ' ').trim(); }
    // graphics: images and drawings with what the page shows of them
    for (const el of body.querySelectorAll('img, svg, canvas')) {
      const r = rel(el.getBoundingClientRect()), cs = getComputedStyle(el), full = area(r), v = area(inter(r, window_(el.parentElement)));
      const rec = {page: no, block: (el.closest('[data-cblock]') || {dataset: {}}).dataset.cblock || null, tag: el.tagName.toLowerCase(),
                   box: [round(r.x), round(r.y), round(r.r), round(r.b)], shown: full ? round(100 * v / full) / 100 : 0,
                   intentional: !!el.closest('[data-crop="intentional"]'), broken: el.tagName === 'IMG' && !el.naturalWidth,
                   objectCut: 0, stretched: 0, labelsCut: 0};
      if (el.tagName === 'IMG' && el.naturalWidth) {
        const W = r.r - r.x, H = r.b - r.y, k = (W / H) / (el.naturalWidth / el.naturalHeight);
        if (cs.objectFit === 'cover') rec.objectCut = round(100 * (1 - Math.min(k, 1 / k))) / 100;
        if (cs.objectFit === 'fill') rec.stretched = round(100 * (1 - Math.min(k, 1 / k))) / 100;
      }
      if (el.tagName.toLowerCase() === 'svg' && getComputedStyle(el).overflow !== 'visible') for (const t of el.querySelectorAll('text, rect, circle, path, line, polygon, ellipse')) {
        const q = rel(t.getBoundingClientRect()), a = area(q); const c = Math.max(r.x - q.x, q.r - r.r, r.y - q.y, q.b - r.b);
        if ((a > 0 || t.tagName === 'line') && c > 2) rec.labelsCut += 1; }
      out.images.push(rec);
    }
    for (const t of body.querySelectorAll('table, .facts, .checklist, .grid, .timeline, .process')) {
      const spill = Math.max(t.scrollWidth - t.clientWidth, 0), b = rel(t.getBoundingClientRect()), h = rel(body.getBoundingClientRect());
      const cells = [...t.querySelectorAll('td, th, .fact, .timeline__step, .process__step, .checklist__item')].filter(c => c.scrollWidth > c.clientWidth + 2).length;
      if (spill > 2 || cells || b.r > h.r + 1 || b.x < h.x - 1) out.tables.push({page: no, cls: String(t.className || t.tagName).slice(0, 40), spill, cells,
        block: (t.closest('[data-cblock]') || {dataset: {}}).dataset.cblock || null});
    }
    // direct children of the page body: the units of the layout
    const b0 = rel(body.getBoundingClientRect()), kids = [...body.children].map(el => ({el, r: rel(el.getBoundingClientRect())}));
    const boxOf = el => { const c = el.matches('.cb') ? el.firstElementChild || el : el; const cs = getComputedStyle(c);
      return parseFloat(cs.borderTopWidth) > 0 || (parse(cs.backgroundColor) || [0, 0, 0, 0])[3] > 0.5 || cs.backgroundImage.includes('gradient'); };
    kids.forEach(({el, r}, i) => {
      const cs = getComputedStyle(el.matches('.cb') ? el.firstElementChild || el : el);
      const cols = [...((el.querySelector('.grid, .compare, .route') || {}).children || [])].map(c => rel(c.getBoundingClientRect()));
      out.blocks.push({page: no, id: el.dataset.cblock || null, role: el.dataset.ctype || null, variant: el.dataset.cvariant || String(el.className).slice(0, 40), part: el.dataset.cpart || null,
        box: [round(r.x), round(r.y), round(r.r), round(r.b)], boxed: boxOf(el), dark: !!el.querySelector('.important__head, .apex-take, .process, .closing-panel, .deadline, .b-panel') || el.matches('.apex-take, .important, .process, .deadline, .b-panel'),
        chars: el.innerText.trim().length, font: parseFloat(cs.fontSize),
        columns: cols.length > 1 ? cols.map(c => [round(c.x), round(c.y), round(c.r), round(c.b)]) : [],
        fill: [...(el.querySelectorAll('.grid > *, .compare > *') || [])].map(c => { const rg = document.createRange(); rg.selectNodeContents(c); const q = rg.getBoundingClientRect(), k = c.getBoundingClientRect(); return k.height ? round(100 * q.height / k.height) / 100 : 1; })});
      for (const other of kids.slice(i + 1)) { const x = inter(r, other.r);
        if (x.r - x.x > 2 && x.b - x.y > 2) out.overlaps.push({page: no, a: el.dataset.cblock || String(el.className).slice(0, 30), b: other.el.dataset.cblock || String(other.el.className).slice(0, 30), px: round(Math.min(x.r - x.x, x.b - x.y))}); }
    });
    out.pages.push({page: no, role: page.classList.contains('cover-page') ? 'cover' : body.querySelector('.closing-panel') ? 'closing' : 'content',
                    body: [round(b0.x), round(b0.y), round(b0.r), round(b0.b)], w: round(o.width), h: round(o.height),
                    label: (page.querySelector('.page-number') || {}).textContent || null});
  }
  return out;
}
