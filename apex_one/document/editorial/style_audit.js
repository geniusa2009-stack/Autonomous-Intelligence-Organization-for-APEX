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
    out.push({index: +page.dataset.edSheet || +page.closest('[data-ed-sheet]').dataset.edSheet,
              colors: [...colors], gradients: [...gradients], radii, shadows: [...shadows], smallBody, cards, panels});
  }
  return out;
}
