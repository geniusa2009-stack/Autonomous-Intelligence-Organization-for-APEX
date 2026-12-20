# STAR Method Guide: Letter reproduction and A4 reflow

Date: 2026-12-01 (local session). Reproduce with `.venv/bin/python scripts/editorial_guide_reproduction.py star_method_guide`. It writes
the PDFs, per-page rasters, diff images and metrics to `artifacts/lab/editorial-star_method_guide/` (gitignored).
Reference: `references/02-star-guide/reference.pdf` (38 pages, US Letter; the visual source of truth).

## Architecture (template-engine family)

| layer | module | what it does |
|---|---|---|
| content | `apex_one/document/editorial/content/star_method_guide.yaml` | 38 pages × blocks (572 blocks in a tree): the approved words verbatim plus per-instance layout overrides kept in a separate `layout` field |
| migration | `scripts/migrate_engine_reference.py` | one-time, deterministic: reads only hash-pinned archive files; a typed block is accepted only when its rendering is DOM-equivalent to the approved element, otherwise a verbatim `markup` leaf is kept |
| components | `apex_one/document/editorial/guide_blocks.py` | 23 block types (below), each emitting the engine's own markup |
| page chrome | `apex_one/document/editorial/engine_chrome.py` | compile-time port of the engine's `build()`: watermark, cover logo / running header + silver hairline, page number `NN / NN`, footer peaks + chrome strip + navy band + robot dome; every piece inside its own page |
| bidi | `apex_one/document/editorial/bidi.py` | compile-time port of the engine's `autoIsolate` (Latin runs inside Arabic wrapped in `<bdi>`, trailing `. , :` kept on the Arabic side), plus explicit helpers |
| styles | `styles/engine.css` (the approved engine CSS, verbatim minus `@font-face`), `styles/star_method_guide.css` (STAR's own styles, verbatim) | |
| composition | `apex_one/document/editorial/guide_document.py` | blocks → pages → chrome → bidi → stylesheet for the page profile |
| render | `apex_one/document/editorial/render.py` | offline Chromium; font + image gate; rendered-font audit; geometry + computed-style audit; tagged PDF; render-mode stamp |

### Components extracted (only where the pattern repeats)
- **STAR-specific:**
  - STAR letter tile and Reflection tile: `star_tile`, 17 uses;
  - Weak / Stronger / muted example card: `example`, 16;
  - numbered question rows: `question_rows` (4) and `question_row` (10);
  - Story Bank write-in matrix: `story_bank`;
  - ruled worksheet: `worksheet`, 2;
  - chapter kicker with side note: `chapter_kicker`, 3;
  - result / reflection sequence: `sequence`, 2;
  - comparison strip (THE MYTH / THE REAL PROBLEM): `comparison_strip`, 2;
  - framework panel: `panel`, 13.
- **Shared engine components:** `kicker` (33), `title` (33), `text` (252: body, lead, statement, quotes, cells, numerals), `section_bar`, `chips`, `checklist`, `keep_in_mind` (5), `apex_take` (2), `important` (2), `rule`, `container` (109 layout groups and grids).
- **Coverage:** 519 of 572 blocks typed (90.7 %). **53 verbatim `markup` leaves remain.** They are one-off compositions (for example the `s-bar` bar chart, `s-key` legends, two example cards whose structure differs, the cover headline, the closing panel), and become components only when Opportunity Spotlight proves reuse.

## Letter reproduction: measured

Every metric compares against the approved PDF, with both PDFs rasterised by the same engine (PyMuPDF).

| dpi | pages with any differing pixel | max % differing at all / by > 32/255 | text identical | line breaks identical | max word shift |
|---|---|---|---|---|---|
| 72 | **1** (page 38) | 0.0217 % / 0.0078 % (105 pixels, max 96/255) | 38 / 38 | 38 / 38 | 0.000 px |
| 150 | **0** | 0 / 0 | 38 / 38 | 38 / 38 | 0.000 px |
| 300 | **0** | 0 / 0 | 38 / 38 | 38 / 38 | 0.000 px |

- **Structure:** page count, page size, fonts, image set and vector paths per page are identical to the reference.
- **The page-38 difference is classified as a rendering-engine difference, not an implementation bug:**
  - it appears only at 72 dpi, in a 24 × 9 px area of the gradient-masked closing headline;
  - DOM, text, glyph procedures and image list are identical;
  - it persists with the PDF made tagged like the reference.
  - The reference was printed by Skia m152, ours by Skia m159.
- **Bidi:** the compiled `<bdi>` isolation equals the engine's own JavaScript output on all 38 pages (live test). An
  empty comment keeps a trailing "." as its own text node, as the engine does: without it, Blink's text runs and PDF
  text order changed on page 29.

## Typography and Type3
- **Fonts:**
  - DejaVu Sans 400/700 and Noto Naskh Arabic (variable 400–700), the exact archive files, under the engine's own family names;
  - loaded and checked before any measurement or printing (`FontLoadError` otherwise);
  - not promoted to brand typography.
- **No fallback (Chromium's own report, `CSS.getPlatformFontsForNode` over every element):**
  - Letter: DejaVu Sans 9 183 glyphs and Noto Naskh Arabic 29 209 glyphs, both custom;
  - no system face anywhere.
- **Type3:**
  - Skia embeds the variable Arabic face as Type3 in both PDFs: 95 Type3 fonts, 1 851 glyph procedures, 268 unique;
  - every glyph procedure is byte-identical between reference and reproduction;
  - Arabic text extraction is identical (8 640 Arabic characters), and all locked-value/text QA works on it.
  - Type3 therefore does not hurt fidelity or text QA. Replacing the variable font with static instances would remove
    Type3 at the risk of metric drift; this was not done.
- **Tagged PDF:** the approved PDFs are tagged (StructTreeRoot). Editorial renders now pass `tagged=True`, which
  matches that structure and helps accessibility. The Directory is still pixel-identical.

## Chrome and safety (Letter and A4)
- **38 pages, 38 footers, 38 robots:**
  - exactly one footer, one robot and one watermark per page;
  - the running header on pages 2–38 only, the cover logo on page 1 only;
  - page numbers `01 / 38` … `38 / 38`.
- **Inside the page:**
  - every footer, robot and page number lies within its own sheet and overlaps no other sheet;
  - in the PDF, robot fragments sit only in the bottom band, and no footer band or robot fragment is near any page top.
- **Overflow:** none. The check is clip-aware; a bar fill clipped by its `overflow:hidden` track is not overflow.

## A4 reflow (no approved A4 STAR PDF: not pixel-matched)
- **Page profile:** A4, with the engine canvas raised to 816 × 1154 and printed with `zoom: 0.97267` (Directory precedent).
- **38 pages.** Every page fits its taller canvas, so no page needed splitting. The page count is not forced; it
  happens to stay 38.
- **Layout:** each page gains 98 design px. Bottom-anchored blocks (APEX TAKE, closing strips) stay at the foot, and
  flex areas (the Story Bank grid, worksheet line stacks) grow into the extra height. Hierarchy, type relationships,
  component proportions and chrome are unchanged.
- **Body text prints at 15 × 0.97267 = 14.59 px**, at or above the 14 px minimum, and no `.body` / `.body-sm` falls
  below 14 px.
- **QA:** geometry and overflow QA show 0 problems, 38 / 38 / 38 footers, robots and page numbers, and reference
  fonts only.
- **Needs human visual review:** the A4 PDF is `artifacts/lab/editorial-star_method_guide/a4/star_method_guide.pdf`.

## Remaining visual differences
- Letter: page 38 at 72 dpi only (rendering-engine difference, above); none at 150 or 300 dpi.
- PDF metadata differs (producer, dates, the render-mode keyword).
- A4: there is no reference to compare against; human review is pending.
