() => {
  // Computed-style audit of every page, for the editorial QA profile (draft). Values are Chromium's computed values.
  const pages = [...document.querySelectorAll('[data-ed-sheet]')].map(sh => sh.matches('.page') ? sh : sh.querySelector('.ed-page'));
  const out = [];
  for (const page of pages) {
    const colors = new Set(), gradients = new Set(), radii = [], shadows = new Set(), smallBody = [];
    let cards = 0, panels = 0;
    for (const el of [page, ...page.querySelectorAll('*')]) {
      if (el.closest('svg')) continue;            // the robot / footer artwork is a pinned reference asset
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      const hasText = [...el.childNodes].some(n => n.nodeType === 3 && n.data.trim());
      if (hasText) colors.add(cs.color);
      if (cs.backgroundColor && !/rgba\(0, 0, 0, 0\)|transparent/.test(cs.backgroundColor)) colors.add(cs.backgroundColor);
      for (const side of ['Top', 'Right', 'Bottom', 'Left'])
        if (parseFloat(cs['border' + side + 'Width']) > 0 && cs['border' + side + 'Style'] !== 'none') colors.add(cs['border' + side + 'Color']);
      if (cs.backgroundImage && cs.backgroundImage.includes('gradient')) gradients.add(cs.backgroundImage);
      if (cs.boxShadow && cs.boxShadow !== 'none') shadows.add(cs.boxShadow);
      const r = el.getBoundingClientRect();
      const rad = parseFloat(cs.borderTopLeftRadius) || 0;
      if (rad > 0) radii.push({cls: String(el.className).slice(0, 40), radius: cs.borderTopLeftRadius,
                               w: el.offsetWidth, h: el.offsetHeight});
      // running text: anything classed as body, or any element whose own text is longer than 70 characters
      const ownText = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join('').trim();
      if (hasText && parseFloat(cs.fontSize) < 14 && (el.matches('.body, .body-sm') || ownText.length > 70))
        smallBody.push({cls: String(el.className), size: cs.fontSize, chars: ownText.length});
      const boxed = (parseFloat(cs.borderTopWidth) > 0 || !/rgba\(0, 0, 0, 0\)/.test(cs.backgroundColor) ||
                     cs.backgroundImage.includes('gradient')) && r.width > 60 && r.height > 30 && !el.matches('.page');
      if (boxed && el.matches('.card, .s-ex, .keep-in-mind, .important, .apex-take, .fact, .b-panel, .quote-box, ' +
                              '.banner, .checklist__item, .mistake, .deadline, .closing-panel, .s-tile, .compare__side'))
        cards += 1;
      if (el.matches('.b-panel, .apex-take, .important, .closing-panel, .deadline')) panels += 1;
    }
    // Class-independent card count (FLEX/TGS evidence 2026-12-21: inline-styled sources have no classes): visible
    // boxes (a border on all four sides, or an opaque / gradient fill different from the parent's) of at least
    // 60 x 30 px holding text, outside the chrome, counted only when no other such box contains them.
    const chromeSel = '[data-ed-footer],[data-ed-header],[data-ed-watermark],[data-ed-logo],[data-ed-page-number],' +
                      '[data-ed-body],.apex-footer,.apex-running-header,.apex-watermark,.apex-cover-logo,.apex-page-number';
    const isOpaque = c => { const m = c.match(/rgba?\(([^)]*)\)/); if (!m) return false;
                            const v = m[1].split(',').map(Number); return v.length < 4 || v[3] >= 0.5; };
    const found = [];
    for (const el of page.querySelectorAll('*')) {
      if (el.matches(chromeSel) || el.closest('svg, img, [data-ed-footer], [data-ed-header], [data-ed-watermark], ' +
                                              '.apex-footer, .apex-watermark')) continue;
      const cs = getComputedStyle(el), r = el.getBoundingClientRect();
      if (r.width < 60 || r.height < 30 || !(el.innerText || '').trim()) continue;
      const border4 = ['Top', 'Right', 'Bottom', 'Left'].every(
        s => parseFloat(cs['border' + s + 'Width']) > 0 && cs['border' + s + 'Style'] !== 'none');
      const fill = (isOpaque(cs.backgroundColor) && cs.backgroundColor !== getComputedStyle(el.parentElement).backgroundColor) ||
                   (cs.backgroundImage.includes('gradient') && !cs.backgroundClip.includes('text') &&
                    !cs.backgroundImage.includes('1px, transparent 1px'));      // a grid texture is not a box
      if (border4 || fill) found.push(el);
    }
    const inBox = new Set(found);
    const outer = found.filter(b => { for (let a = b.parentElement; a && a !== page; a = a.parentElement)
                                        if (inBox.has(a)) return false; return true; });
    const boxes = outer.length;
    // Semantic density (engine component demo phase, 2026-12-21; draft): each outermost box is classified, and a
    // visually repeated structure counts once. heading = a full-width one-line bar holding an h1-h6; banner = any
    // other full-width one-line strip; chip = a one-line label under 40 px high (a row of them is labels too);
    // repeated = >= 3 sibling boxes with one visual signature and one width (+-6 %) or height (+-12 %), plus an
    // accent member (a highlighted last stop) that fits that same width / height; container = a box holding >= 2 boxes; card = the rest.
    // semantic = cards + containers + banners + repeated structures (headings and chips are not clutter).
    const body = page.querySelector('[data-ed-body], .page-body') || page;
    const cw = body.getBoundingClientRect().width;
    const lineCount = el => { const rg = document.createRange(); rg.selectNodeContents(el);
      return new Set([...rg.getClientRects()].filter(q => q.height > 4 && q.width > 1)
                     .map(q => Math.round(q.top / 4))).size; };
    const units = outer.map(el => {
      let slot = el;      // the highest ancestor that holds no other unit: units whose slots share a parent are siblings
      while (slot.parentElement && slot.parentElement !== page &&
             outer.filter(o => slot.parentElement.contains(o)).length === 1) slot = slot.parentElement;
      const cs = getComputedStyle(el), r = el.getBoundingClientRect();
      const u = {el, parent: slot.parentElement, w: r.width, h: r.height, lines: lineCount(el), group: 0,
              inner: found.filter(f => f !== el && el.contains(f)).length,
              sig: [cs.backgroundColor, cs.backgroundImage.slice(0, 60), cs.borderTopColor, cs.borderTopWidth,
                    cs.borderTopLeftRadius].join('|')};
      u.heading = u.w >= 0.75 * cw && u.lines <= 1 && u.h <= 64 &&
                  (/^H[1-6]$/.test(el.tagName) || !!el.querySelector('h1,h2,h3,h4,h5,h6'));
      return u;
    });
    const near = (a, b, tol) => Math.abs(a - b) <= tol * b;
    const median = xs => xs.slice().sort((a, b) => a - b)[xs.length >> 1];
    const byParent = new Map();
    for (const u of units.filter(x => !x.heading)) {                 // headings never form a repeated structure
      if (!byParent.has(u.parent)) byParent.set(u.parent, []); byParent.get(u.parent).push(u); }
    const groups = [];
    for (const sibs of byParent.values()) {
      const bySig = new Map();
      for (const u of sibs) { if (!bySig.has(u.sig)) bySig.set(u.sig, []); bySig.get(u.sig).push(u); }
      for (const g of bySig.values()) {
        if (g.length < 3) continue;
        const w = median(g.map(u => u.w)), h = median(g.map(u => u.h));
        const sameW = g.every(u => near(u.w, w, 0.06)), sameH = g.every(u => near(u.h, h, 0.12));
        if (sameW || sameH) {
          groups.push(g); g.forEach(u => { u.group = groups.length; });
          g.fit = u => (sameW && near(u.w, w, 0.06)) || (sameH && near(u.h, h, 0.12));
        }
      }
    }
    for (const g of groups) {         // an accent member (another fill) joins if it fits the structure's defining size
      const {group, parent} = g[0];
      for (const u of byParent.get(parent)) if (!u.group && g.fit(u)) { u.group = group; g.push(u); }
    }
    const isChip = u => u.h < 40 && u.w < 0.4 * cw && u.lines <= 1;
    const chipGroups = new Set(groups.filter(g => g.every(isChip)).map(g => g[0].group));
    const density = {heading: 0, banner: 0, chip: 0, container: 0, card: 0,
                     repeated: groups.length - chipGroups.size, repeated_items: 0, largest_repeated: 0};
    for (const g of groups) if (!chipGroups.has(g[0].group)) density.largest_repeated = Math.max(density.largest_repeated, g.length);
    for (const u of units) {
      if (u.heading) density.heading += 1;
      else if (u.group && chipGroups.has(u.group)) density.chip += 1;
      else if (u.group) density.repeated_items += 1;
      else if (u.w >= 0.75 * cw && u.lines <= 1 && u.h <= 64) density.banner += 1;
      else if (isChip(u)) density.chip += 1;
      else if (u.inner >= 2) density.container += 1;
      else density.card += 1;
    }
    const semantic = density.card + density.container + density.banner + density.repeated;
    out.push({index: +page.dataset.edSheet || +page.closest('[data-ed-sheet]').dataset.edSheet,
              colors: [...colors], gradients: [...gradients], radii, shadows: [...shadows], smallBody, cards, panels,
              boxes, semantic, density});
  }
  return out;
}
