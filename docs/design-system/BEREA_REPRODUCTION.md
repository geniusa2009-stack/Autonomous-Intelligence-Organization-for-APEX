# Berea College Fall 2027 Guide: Letter reproduction and A4 reflow

Date: 2026-12-20 (local session). Reproduce with
`.venv/bin/python scripts/editorial_guide_reproduction.py berea_guide`. It writes the PDFs, metrics and 150 dpi diff
images to `artifacts/lab/editorial-berea_guide/` (gitignored).
Reference: `references/03-berea-guide/reference.pdf` (33 pages, US Letter; the visual source of truth). Family: F1
Opportunity Spotlight. Berea is the first Spotlight reproduced, and it shares the template engine with STAR.

## Environment (gate before any visual conclusion)
- Playwright **1.65.2**, Chromium headless shell **1255** (Chrome 159.0.8154.6): the build that produced the
  STAR and Directory parity.
- Another Playwright on this machine left build 1259 in the shared cache. `find_chromium()` used to pick the newest
  build, so it now prefers the revision the installed Playwright declares (its `browsers.json`). Build 1259 is
  untouched.
- **Baseline first:** Directory and STAR were re-rendered on clean `8a7cdf4` before any Berea work. Both were
  unchanged (Directory 0 differing pixels; STAR only the known 72 dpi page-38 difference).

## Generalized pipeline (reused, not duplicated)
- **Migration:** `scripts/migrate_engine_reference.py` works from a registry of template-engine documents
  (`star_method_guide`, `berea_guide`). It writes the verbatim engine CSS, a per-document stylesheet
  (`styles/<name>.css`, verbatim), structured `document.fields`, and typed blocks with a verbatim fallback.
  Recognizers fail soft, to the next recognizer and finally to exact source markup. A typed block is kept only if it
  is DOM-equivalent to the approved element.
- **`data-field` binding:** `apex_one/document/editorial/fields.py`, a strict port of the engine's `bindFields()`.
  - Values come from `document.fields`; bound elements stay empty in the markup, at their source positions.
  - Binding runs at compile time, in the engine order: bind, then chrome, then bidi.
  - An unknown, missing or empty field, or an out-of-range index, fails explicitly.
- **Unchanged and reused:** page profiles, render modes, bidi, engine chrome, reference assets, visual diff,
  geometry QA, font audit.

## Letter reproduction (measured)

| dpi | pages with any differing pixel | text identical | line breaks identical | max word shift |
|---|---|---|---|---|
| 72 | 0 / 33 | 33 / 33 | 33 / 33 | 0.0013 px |
| 150 | 0 / 33 | 33 / 33 | 33 / 33 | 0.0013 px |
| 300 | 0 / 33 | 33 / 33 | 33 / 33 | 0.0013 px |

- **Structure:** fonts, the image set and vector paths per page are identical to the reference.
- **The 0.0013 px shift is classified as the PDF engine, not the layout:** floating-point noise in the bounding
  boxes of 382 Arabic Type3 glyphs. The largest is 1/750 of a pixel, and nothing is visible.
- **Compiled vs the engine's own JavaScript (live):** the DOM is equivalent on all 33 pages, including all 9 `data-field`
  bindings (8 source lines; `programName` and `year` are each bound twice) and all 71 `<bdi>` isolations.
- **Chrome:** 33 footers, robots and watermarks, one each per page; page numbers `01 / 33` … `33 / 33`; no
  page-boundary spill; no overflow.
- **Network and fonts:** no network requests. Only DejaVu Sans (10 300 glyphs) and Noto Naskh Arabic (25 191 glyphs)
  rendered, both custom faces.

## Components
- **Coverage:** Berea 524 of 587 blocks typed (89.3 %); 63 kept verbatim.
- **New Opportunity Spotlight components:**
  - `comparison` (4 in Berea; 12 items in the Berea Brief);
  - `facts` (quick facts, with modifiers such as `span-all`);
  - `mistakes`, `route` and `closing_panel` (one each in Berea; also in the Berea Brief and/or STAR, so reuse is proven
    across the family).
- **Kept verbatim on purpose:** the page-7 stat-style facts grid (label + large numeral + caption) is one of a kind.
- **STAR side effect:** the new recognizers also type STAR's mistakes list and closing panel, only because both are
  DOM-equivalent. STAR is now 526 of 578 typed (91.0 %), and its parity is unchanged.

## A4 reflow (no approved A4 Berea: not pixel-matched)
- **33 pages.** Pages are fixed compositions; on the 816 × 1154 canvas every page gains 98 design px and none
  overflows, so no page needed splitting. The count was not forced.
- **Typography:** body text prints at 14.59 px (15 × 0.97267), and no running text is below 14 px.
- **QA:** geometry, overflow, page isolation, font and footer/robot QA show 0 problems.
- **Human review:** `artifacts/lab/editorial-berea_guide/a4/berea_guide.pdf`.

## Regression gate tightened
- The pixel tolerance for all editorial parity tests is now **0.005 %** of pixels above 32/255 per page at 100 dpi
  (previously 0.05 %).
- Evidence: every approved reference measures 0.0 at 100 dpi, and the Berea negative control (a changed deadline date
  on page 33) measures only 0.038 %. The old gate alone would have missed it; the parity tests also require identical
  text, which did catch it.
