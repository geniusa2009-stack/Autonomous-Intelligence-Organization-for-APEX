# TGS 2027-28 Spotlight: React-source migration, Letter reproduction and A4 variant

Date: 2026-12-21 (local session), from `cbc7c61`. Reproduce with
`.venv/bin/python scripts/editorial_guide_reproduction.py tgs_spotlight`. It writes the PDFs, metrics and 150 dpi diff
images to `artifacts/lab/editorial-tgs_spotlight/` (gitignored).

- **Reference:** `references/05-tgs-spotlight/reference.pdf` (23 pages, US Letter), the visual source of truth.
- **Family:** F1 Opportunity Spotlight. TGS is the first document whose source is a React / dc-runtime Claude Design
  export, not the template engine. The source audit is in `REFERENCE_AUDIT.md` §3.5.
- **Environment:** Playwright 1.65.2 and Chromium headless shell 1255, unchanged.

## Migration path (React / dc-runtime source)

```
references/…/TGS 2027-28 Spotlight.dc.html (pinned sha256)
  └─ dc_source.py: static reader. Chromium parses the template offline (template.innerHTML), with the runtime's own
     text rule, sc-for, {{ }} holes, and x-import props. Logic arrays are read as JSON, never executed.
       └─ scripts/migrate_react_reference.py: DocPage props → page variant/dir/label checks;
          SectionBar → typed section_bar; other children → recognizers (docpage_blocks.py) or verbatim markup
            └─ content/tgs_spotlight.yaml (structured content: document, source pin, 23 pages, 146 blocks)
                 └─ docpage_document.py: validate + compose with the shared DocPage chrome (components.editorial_page)
                      └─ render.py: render_reference_docpage → the shared Chromium renderer, render modes,
                         geometry/style audit, font audit, network block
```

- **No runtime:** the output has no React, Babel, script, CDN URL, iframe, `x-import`, `sc-for` or `{{` (tested).
  The only external file it loads is the pinned reference logo PNG, in reference mode only.
- **Exactness rule:** a typed block is kept only if its renderer outputs the source fragment byte for byte. Otherwise
  the block stays verbatim markup. Recognizers fail soft.
- **Unsupported constructs fail:** tables, `select`, `sc-if` / `sc-else`, `dc-import`, holes outside loops, and holes
  in attributes. Host styles on `x-import` are refused.
- **Reused, not duplicated:** page profiles (LETTER, A4 via zoom), render modes and the production refusal, reference
  assets (logo, robot, fonts), DocPage chrome (`components.editorial_page`, from Directory), visual diff, geometry
  and style audits, the font gate and the draft QA profile.
- **New:** `dc_source.py` (reader), `docpage_blocks.py` (components), `docpage_document.py` (model + composition),
  `scripts/migrate_react_reference.py` (registry with one document) and `render_reference_docpage`.

## Content model

- `document`: id, title, family, program name ("THINK Global School"), brand APEX, signature `dome`, page numbers.
- `source`: archive member, sha256, reference folder and engine (`dc-runtime`).
- `pages[]`: `variant` (`first` only on page 1), `dir` (`rtl` on all 23), `blocks[]`.
- **Page labels are computed** (`NN / 23`); the migration checks each against the source's literal label.
- **Wording is untouched:** the words of every page equal the source text in order (tested). Typos and
  mixed-script spellings are kept.

## Components and coverage

146 top-level blocks: **85 typed (58.2 %)**, **61 verbatim**. Coverage was not pushed further: the remaining blocks
are one-offs.

| component | TGS | also in FLEX source | shared? |
|---|---|---|---|
| `section_bar` (DS SectionBar port, levels 1 / 2, Latin accent) | 11 | yes | shared |
| `kicker` | 17 | 22 | shared |
| `page_title` | 16 | 23 | shared |
| `paragraph` (body / compact, optional bold) | 26 | 50 | shared |
| `apex_take` | 4 | 2 | shared |
| `callout` (silver edge rule) | 3 | 6 | shared |
| `trait_card` (numbered card) | 4 | 6 | shared |
| `closing_panel` (blueprint grid) | 1 | 3 grid textures | shared |
| `statement` (large navy line) | 2 | — | TGS only |
| `checklist` (11 items from the logic array) | 1 | 0 | TGS only |
| `markup` (verbatim) | 61 | — | — |

"Shared" means it is listed in `SHARED_SPOTLIGHT` and the same declarations were found in the FLEX source
(read-only grep; no FLEX work). It is not yet proven by a FLEX reproduction.

## Letter reproduction (measured)

| dpi | pages with any differing pixel | text identical | line breaks identical | max word shift |
|---|---|---|---|---|
| 72 | 0 / 23 | 23 / 23 | 23 / 23 | 0.001 px |
| 150 | 0 / 23 | 23 / 23 | 23 / 23 | 0.001 px |
| 300 | 0 / 23 | 23 / 23 | 23 / 23 | 0.001 px |

- **Every metric is 0 on every page:** any change, > 8/255, > 32/255, mean and max.
- **Structure:** the fonts (DejaVuSans and DejaVuSans-Bold Type0, Noto Naskh Arabic Type3), the image set and the
  vector paths per page are identical to the reference: 18, 29, 34, 44, 32, 32, 50, 37, 29, 33, 31, 21, 26, 45, 40,
  29, 29, 67, 39, 36, 49, 34, 16.
- **The 0.001 px shift is floating-point noise** in the PDF word boxes; no pixel differs.
- **Fonts:** Chromium audit shows only the reference faces (Noto Naskh Arabic 30,170 glyphs, DejaVu Sans 5,108), both
  loaded from the pinned files under unique family names with no generic fallback. Sora is declared by the source but
  renders no glyph, so it is not loaded.
- **Network:** 0 blocked requests; every non-file request would be aborted.
- **Chrome:** 1 footer, robot and watermark per page; the cover logo on page 1; the running header on pages 2–23;
  labels `01 / 23` … `23 / 23`; no overflow or clipped elements.
- **One fix was needed:** the runtime frame CSS. Without it, page 1 had 17 vector paths instead of 18 (an invisible
  full-page white fill). See `DECISIONS.md`.

## Source validation (React source vs migration)

| check | result |
|---|---|
| page bodies equal the expanded source (structure, text order, inline style values), byte for byte | 23 / 23 |
| `style=` attribute counts per page | equal |
| words in order (whitespace-insensitive) | equal; 8,421 Arabic letters |
| logic port vs the source logic class, run offline with a stub base | equal |
| runtime rules reproduced (walkText, `display:contents` wrapper, FULL_PAGE_CSS) | present in pinned `support.js` |
| DocPage / SectionBar geometry | present in the pinned DS bundle |
| asset refs | 23 × `./assets/apex-logo.png` = pinned reference logo |
| computed geometry | measured on the PDF (paths, word boxes); the runtime cannot render offline |

## Negative controls (100 dpi against the approved PDF)

| mutation | pages flagged | > 32/255 | text check |
|---|---|---|---|
| two checklist items swapped (page 21) | 21 only | 0.2597 % | fails on page 21 only |
| one digit of the closing deadline, "1" → "2" (page 23) | 23 only | **0.003 %, under the 0.005 % gate** | fails on page 23 only |

The second control shows that the pixel gate alone is not enough for a single small glyph on a dark panel. The text
comparison catches it, and both checks run in every parity test.

## A4 variant (no approved reference; for human review)

- **Method:** the Directory/Berea method. The Letter design canvas (816 px wide) is zoomed to A4 (0.97267) on a taller
  816 × 1154 canvas. Nothing is rewritten or scaled down below the source sizes.
- **Pages:** 23, as on Letter. The page count was not forced; every page fits with extra space at the bottom, and the
  closing panel fills the taller page.
- **Geometry:** 23 footers, robots and page labels; no overflow or clipped elements; no running text below 14 px;
  the QA profile reports 0 issues.
- **Review file:** `artifacts/lab/editorial-tgs_spotlight/a4/tgs_spotlight.pdf`. No parity is claimed.

## Regressions (this phase)

| output | result |
|---|---|
| Directory A4 | 0 differing pixels at 72 / 150 / 300 dpi; paths equal |
| STAR Letter | unchanged: only the known 72 dpi page-38 difference (0.0217 %); 150 / 300 dpi 0 |
| Berea Letter | 0 differing pixels at 72 / 150 / 300 dpi |
| Legacy A4 golden | normalized HTML and metrics hashes equal to `cbc7c61`; 0 differing pixels on 13 pages |
| Reference / production | TGS reference output is stamped `reference`; production mode is refused |
