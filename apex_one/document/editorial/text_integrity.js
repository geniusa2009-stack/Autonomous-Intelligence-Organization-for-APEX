(tokenSource) => {
  // Text-integrity audit (editorial QA, rule `text_integrity`): compares the LOGICAL text (DOM order) with what
  // Chromium actually laid out (glyph boxes from Range.getClientRects), page body by page body. Read-only: it never
  // touches the DOM, so the printed PDF is unaffected. Deterministic for one render. Four signals:
  //   word_order            a word of one script (letters + combining marks, logically contiguous, one paragraph)
  //                         whose letters are not drawn in that script's direction (Latin left-to-right, Arabic
  //                         right-to-left): reversed or bidi-split words ("São" drawn "ãSo").
  //   run_order             in a right-to-left paragraph (or a paragraph whose first strong letter is Arabic), two
  //                         logically successive Arabic letters on one line drawn left-to-right. Arabic letters sit
  //                         at the paragraph's base level, so the Unicode Bidi Algorithm always draws them in
  //                         logical order right-to-left; a violation means Arabic runs are visually reordered.
  //   token_order           a semantic left-to-right token (semantic_tokens.py: "15–17.5", "1 September 2009", "80%",
  //                         "$1,000"; the pattern is passed in as `tokenSource`) whose glyphs on one line are not
  //                         drawn left-to-right in source order ("17.5–15"). Plain numbers are not tokens.
  //   detached_punctuation  punctuation written against a word or number (no space between) drawn more than
  //                         `gapEm` em away from every glyph of its own paragraph line AND from its neighbour word.
  //   bracket_pair          a bracket pair of one paragraph, both halves on one line, that does not enclose its own
  //                         content on the page (e.g. one half isolated with a Latin run and drawn "Fees))").
  //   split_row             a flex / grid container whose direct children include bare text plus other text
  //                         fragments (bare text, <bdi>, <strong>, unstyled <span>; never a classed or box-styled
  //                         part such as a number badge or bullet): one source row laid out as several items.
  //                         `columns` is true when a fragment wraps beside another one (the row no longer reads
  //                         line by line); false when the row stays on one line (only its spacing changed).
  const gapEm = 0.75, TOL = 1, MAX = 40;
  const RE_AR = /\p{Script=Arabic}/u, RE_LA = /\p{Script=Latin}/u, RE_M = /\p{M}/u, RE_L = /\p{L}/u,
        RE_N = /\p{N}/u, RE_P = /\p{P}/u, RE_WS = /\s/u;
  const PHRASING = new Set(['BDI', 'BDO', 'B', 'STRONG', 'EM', 'I', 'U', 'S', 'A', 'SMALL', 'SUB', 'SUP', 'CODE',
                            'MARK', 'Q', 'ABBR', 'CITE', 'TIME', 'SPAN']);
  const INLINE_CLASSES = new Set(['inline-en', 'money', 'number', 'date', 'latin']);
  // inline style that makes a span a layout part of a row (a badge, a bullet), not a piece of its running text
  const LAYOUT_STYLE = /(^|;)\s*(flex[-a-z]*|width|height|min-width|max-width|margin[-a-z]*|padding[-a-z]*|border[-a-z]*|background[-a-z]*|position|display)\s*:/;
  const isTextPiece = c => PHRASING.has(c.tagName) && c.textContent.trim() !== '' &&
    (c.tagName !== 'SPAN' || ([...c.classList].every(x => INLINE_CLASSES.has(x)) &&
                              !LAYOUT_STYLE.test(c.getAttribute('style') || '')));
  const styles = new Map();
  const cs = el => { let s = styles.get(el); if (!s) { s = getComputedStyle(el); styles.set(el, s); } return s; };
  const isRow = el => /^(inline-)?(flex|grid)$/.test(cs(el).display);
  // the text's paragraph: the nearest ancestor that is not an inline box. A text piece that a flex / grid row
  // turned into its own item still belongs to the row's text (so its glyphs are line mates of the row's other text)
  const paraRoot = node => {
    for (let e = node.parentElement; e; e = e.parentElement) {
      const d = cs(e).display;
      if (d === 'inline' || d === 'contents') continue;
      if (e.parentElement && isRow(e.parentElement) && isTextPiece(e)) continue;
      return e;
    }
    return null;
  };
  const kindOf = c => RE_M.test(c) ? 'M' : RE_AR.test(c) && RE_L.test(c) ? 'A' : RE_LA.test(c) && RE_L.test(c) ? 'L'
                    : RE_L.test(c) ? 'X' : RE_N.test(c) ? 'D' : RE_P.test(c) ? 'P' : 'O';
  const sameLine = (a, b) => Math.abs(a.cy - b.cy) < Math.min(a.h, b.h) / 2;
  const hGap = (a, b) => Math.max(0, a.x0 - b.x1, b.x0 - a.x1);
  const short = s => s.replace(/\s+/g, ' ').trim().slice(0, 90);

  const sheets = [...document.querySelectorAll('[data-ed-sheet]')].map(sh => sh.matches('.page') ? sh : sh.querySelector('.ed-page'));
  const out = [];
  sheets.forEach((page, pi) => {
    const body = page.querySelector('[data-ed-body], .page-body') || page;
    const chars = [];                            // logical order (document order of text), whitespace kept as breaks
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const parent = n.parentElement;
      if (!parent || parent.closest('svg, script, style')) continue;
      const pcs = cs(parent);
      if (pcs.display === 'none' || pcs.visibility === 'hidden') continue;
      const root = paraRoot(n);
      const fs = parseFloat(pcs.fontSize) || 16;
      let i = 0;
      for (const ch of n.data) {
        const len = ch.length;
        if (RE_WS.test(ch)) { chars.push({ws: true, ch: ' ', node: n, root}); i += len; continue; }
        range.setStart(n, i); range.setEnd(n, i + len); i += len;
        const r = [...range.getClientRects()].find(q => q.width > 0 || q.height > 0);
        if (!r) continue;
        chars.push({ch, kind: kindOf(ch), node: n, root, el: parent, fs, x0: r.left, x1: r.right,
                    cx: (r.left + r.right) / 2, cy: (r.top + r.bottom) / 2, h: r.height});
      }
    }
    const issues = [];
    let tokens = 0;
    const push = o => { if (issues.length < MAX) issues.push(o); };

    // ---- word_order: words of one script, logically contiguous inside one paragraph
    let word = [];
    const flushWord = () => {
      const base = word.filter(c => c.kind !== 'M');
      if (base.length >= 2) {
        const script = base[0].kind;
        for (let k = 1; k < base.length; k++) {
          const a = base[k - 1], b = base[k];
          if (!sameLine(a, b)) continue;
          const bad = script === 'L' ? b.x0 < a.x0 - TOL : b.x1 > a.x1 + TOL;
          if (bad) {
            const text = word.map(c => c.ch).join('');
            const drawn = [...base].sort((p, q) => script === 'L' ? p.cx - q.cx : q.cx - p.cx).map(c => c.ch).join('');
            push({signal: 'word_order', script: script === 'L' ? 'Latin' : 'Arabic', text, drawn,
                  context: short(base[0].root ? base[0].root.textContent : text)});
            break;
          }
        }
      }
      word = [];
    };
    for (const c of chars) {
      if (c.ws) { flushWord(); continue; }
      const letter = c.kind === 'A' || c.kind === 'L';
      if (letter && word.length && (word.find(w => w.kind !== 'M') || {}).kind === c.kind && word[0].root === c.root) {
        word.push(c);
      } else if (c.kind === 'M' && word.length) {
        word.push(c);
      } else {
        flushWord();
        if (letter) word.push(c);
      }
    }
    flushWord();

    // ---- run_order: Arabic letters of one right-to-left paragraph, in logical order, on one line
    const byRoot = new Map();
    for (const c of chars) if (!c.ws && c.root) { if (!byRoot.has(c.root)) byRoot.set(c.root, []); byRoot.get(c.root).push(c); }
    for (const [root, list] of byRoot) {
      const firstStrong = list.find(c => c.kind === 'A' || c.kind === 'L');
      const rtl = cs(root).direction === 'rtl';
      if (!rtl && !(firstStrong && firstStrong.kind === 'A')) continue;
      // in a right-to-left paragraph, an element that sets its own left-to-right direction is the author's intent
      const ar = list.filter(c => c.kind === 'A' && (!rtl || cs(c.el).direction === 'rtl'));
      for (let k = 1; k < ar.length; k++) {
        const a = ar[k - 1], b = ar[k];
        if (sameLine(a, b) && b.cx > a.cx + TOL) {
          const ia = list.indexOf(a), ib = list.indexOf(b);
          push({signal: 'run_order', text: short(list.slice(ia, ib + 1).map(c => c.ch).join('')),
                direction: cs(root).direction, context: short(root.textContent)});
          break;
        }
      }
    }

    // ---- token_order: tokens are found in the paragraph's logical text, across inline text pieces (<bdi>, <strong>,
    // plain <span>) but never across a classed or box-styled element such as a number badge
    const inlineOnly = c => {
      for (let e = c.node.parentElement; e && e !== c.root; e = e.parentElement) if (!isTextPiece(e)) return false;
      return true;
    };
    // items of a flex / grid row are separate boxes: a value never runs from one into the next (see split_row)
    const itemOf = c => { let n = c.node; while (n.parentNode && n.parentNode !== c.root) n = n.parentNode; return n; };
    const joined = (a, b) => a.node === b.node ||
      (inlineOnly(a) && inlineOnly(b) && !(isRow(a.root) && itemOf(a) !== itemOf(b)));
    const texts = new Map();
    for (const c of tokenSource ? chars : []) {
      if (!c.root) continue;
      let t = texts.get(c.root);
      if (!t) texts.set(c.root, t = {s: '', at: [], prev: null});
      if (t.prev && !joined(t.prev, c)) { t.s += '\u0000'; t.at.push(null); }
      t.prev = c;
      if (c.ws && t.s.endsWith(' ')) continue;                      // collapsed white space
      t.s += c.ch;
      for (let k = 0; k < c.ch.length; k++) t.at.push(c);
    }
    for (const [root, t] of texts) {
      for (const m of t.s.matchAll(new RegExp(tokenSource, 'gu'))) {
        const g = t.at.slice(m.index, m.index + m[0].length).filter(c => c && !c.ws && c.kind !== 'M');
        tokens += 1;
        if (!g.some((c, k) => k && sameLine(g[k - 1], c) && c.x0 < g[k - 1].x0 - TOL)) continue;
        const drawn = [...g].sort((a, b) => sameLine(a, b) ? a.cx - b.cx : a.cy - b.cy)
          .map((c, k, l) => (k && hGap(l[k - 1], c) > 0.15 * c.fs ? ' ' : '') + c.ch).join('');
        push({signal: 'token_order', text: m[0], drawn, context: short(root.textContent)});
      }
    }

    // ---- detached_punctuation: measured against the run the punctuation is written against (its neighbour's
    // directional run: the logically contiguous text up to the first letter of the other direction; a number takes
    // the direction of the nearest letter before it, so "January 2027،" belongs to the Latin run). Bidi may
    // legitimately draw "Financial Aid." with the "." beside "F", never far away.
    const strongDir = c => c.kind === 'A' ? 'R' : (c.kind === 'L' || c.kind === 'X') ? 'L' : null;
    const runOf = (j, step) => {
      const nb = chars[j], run = [];
      let dir = strongDir(nb);
      for (let k = j; !dir && k >= 0 && k < chars.length && Math.abs(k - j) < 24; k += step) {
        const c = chars[k];
        if (!c.ws && c.root !== nb.root) break;
        if (!c.ws) dir = strongDir(c);
      }
      for (let k = j; k >= 0 && k < chars.length && run.length < 80; k += step) {
        const c = chars[k];
        if (c.ws) { if (dir) continue; break; }
        if (c.root !== nb.root) break;
        if (dir ? (strongDir(c) && strongDir(c) !== dir) : !(c.kind === 'D' || c.kind === 'P')) break;
        run.push(c);
      }
      return run;
    };
    for (let k = 0; k < chars.length; k++) {
      const p = chars[k];
      if (p.ws || p.kind !== 'P') continue;
      // the neighbour is in the same paragraph (adjacent blocks have no whitespace between them in the DOM)
      const tight = c => c && !c.ws && c.root === p.root && 'ALMDX'.includes(c.kind);
      const side = tight(chars[k - 1]) ? -1 : tight(chars[k + 1]) ? 1 : 0;
      if (!side) continue;                       // spaced punctuation (separators, dashes between words)
      const run = runOf(k + side, side).filter(c => sameLine(c, p));
      if (!run.length) continue;                 // its run is on another line (not measurable as a gap)
      const d = Math.min(...run.map(c => hGap(p, c)));
      if (d > gapEm * p.fs) push({signal: 'detached_punctuation', text: p.ch, gap_px: Math.round(d),
                                  font_px: p.fs, context: short(p.root ? p.root.textContent : '')});
    }

    // ---- bracket_pair: ( ) [ ] { } « » paired in logical order within one paragraph; when the pair and its content
    // share one line, every content glyph must be drawn between the two brackets
    const OPEN = {'(': ')', '[': ']', '{': '}', '«': '»'}, CLOSE = new Set(Object.values(OPEN));
    for (const [root, list] of byRoot) {
      const stack = [];
      for (let k = 0; k < list.length; k++) {
        const c = list[k];
        if (OPEN[c.ch]) { stack.push(k); continue; }
        if (!CLOSE.has(c.ch) || !stack.length || OPEN[list[stack[stack.length - 1]].ch] !== c.ch) continue;
        const o = list[stack.pop()];
        const inner = list.slice(list.indexOf(o) + 1, k).filter(q => q.kind !== 'P' && q.kind !== 'M');
        if (!inner.length || !inner.every(q => sameLine(q, o)) || !sameLine(o, c)) continue;
        const lo = Math.min(o.cx, c.cx), hi = Math.max(o.cx, c.cx);
        const outside = inner.filter(q => q.cx < lo - TOL || q.cx > hi + TOL);
        if (outside.length) push({signal: 'bracket_pair', text: short(o.ch + inner.map(q => q.ch).join('') + c.ch),
                                  outside: outside.length, context: short(root.textContent)});
      }
    }

    // ---- split_row: one row of text laid out as several flex / grid items
    for (const el of body.querySelectorAll('*')) {
      if (el.closest('svg') || !isRow(el) || cs(el).display === 'none') continue;
      const bare = [...el.childNodes].filter(n => n.nodeType === 3 && n.data.trim());
      if (!bare.length) continue;
      const pieces = [...el.children].filter(isTextPiece);
      if (bare.length + pieces.length < 2) continue;
      const lineBoxes = n => { range.selectNodeContents(n); return [...range.getClientRects()].filter(q => q.width > 0); };
      const frags = [...bare, ...pieces].map(lineBoxes).filter(b => b.length);
      const lines = b => new Set(b.map(q => Math.round(q.top))).size;
      const bbox = b => ({top: Math.min(...b.map(q => q.top)), bottom: Math.max(...b.map(q => q.bottom))});
      // columns: a fragment that wraps onto several lines while another fragment sits beside it (vertical overlap)
      const columns = frags.some((b, i) => lines(b) > 1 && frags.some((o, j) => j !== i &&
        bbox(o).top < bbox(b).bottom - 1 && bbox(o).bottom > bbox(b).top + 1));
      push({signal: 'split_row', fragments: bare.length + pieces.length, columns,
            display: cs(el).display, cls: String(el.className).slice(0, 40), context: short(el.textContent)});
    }
    out.push({index: pi + 1, chars: chars.filter(c => !c.ws).length, tokens, issues});
  });
  return out;
}
