# Page-profile spike: reproducing the approved A4 Directory

Date: 2026-12-01 (local session). Status: **complete; zoom chosen.** Reproduce with
`.venv/bin/python scripts/editorial_directory_spike.py`. It writes PDFs, rasters, diff images and JSON to
`artifacts/lab/editorial-spike/` (gitignored).

## Goal
Prove that the native APEX ONE Python/HTML/CSS + Chromium renderer can reproduce the approved A4 Global
Scholarships & Schools Directory (`references/01-directory/reference.pdf`: A4, 4 pages, 47 entries, LTR) from
structured data. No original HTML is embedded or framed, and no PDF page is used as an image.

## What was built
- `config/page_profiles.yaml` + `apex_one/document/page_profiles.py`: validated A4 / LETTER profiles. Every derived
  value is recomputed from `paper_mm` and must match. A4 is the default.
- Legacy A4 sites now read the A4 profile, with the same values: `styles.py`, `renderer.py`, `qa/print`.
- `config/editorial_tokens.yaml` + `apex_one/document/editorial/tokens.py`: the reference-derived palette, gradients, chrome
  geometry and Directory metrics. It is separate from the legacy genome, and gold or warm colours are rejected.
- `apex_one/document/editorial/` (separate from `apex_one/editorial/`, the content pipeline):
  - `components.py`: page, watermark, cover logo, running header, page number, footer + robot;
  - `directory.py`: content model, pagination, composition;
  - `render.py`: offline Chromium render with a font/image gate and geometry capture;
  - `modes.py`: reference vs production;
  - `reference_assets.py`: pinned, hash-verified reference resources;
  - `visual_diff.py`: comparison tooling;
  - `geometry.js`: DOM geometry capture.
- `apex_one/document/editorial/content/global_scholarships_directory.yaml`: the 47 entries as data, extracted verbatim from
  the approved source.

## Method under test

Both methods lay out the page on the 816 × 1154 design canvas (A4 aspect at Letter width) and print it onto A4 at
0.97267:
- **A: CSS `zoom: 0.97267`** on the page section (`.ed-sheet` is `display:contents`).
- **B: `transform: scale(0.97267)`**, with `transform-origin 0 0`, inside a physical 793.70 × 1122.52 px sheet with
  `overflow:hidden`.

Everything else is identical:
- the same HTML, CSS, fonts (reference DejaVu Sans 400/700 from the archive), PNG logo and robot;
- Chromium 1255 (Skia m159), offline;
- `page.pdf(format=A4, prefer_css_page_size, margin 0)`.

The approved PDF was produced by Skia m152, through Claude Design's `doc-page` with `zoom: 0.97267, height: 1154`.

## Results (measured)

Pixel metrics: share of pixels differing at all (`any`), by more than 8/255 (`t8`), and by more than 32/255 (`t32`),
plus the mean and max absolute grey difference. Both PDFs are rasterised by PyMuPDF at the same DPI.

### A: zoom

| dpi | page | any % | t8 % | t32 % | mean abs | max abs |
|---|---|---|---|---|---|---|
| 72, 150 and 300 | 1–4 | **0.0** | **0.0** | **0.0** | **0.0** | **0** |

| check | result |
|---|---|
| page count / size | 4 / 594.96 × 841.92 pt, equal to the reference |
| extracted text | identical on all pages |
| word positions | max shift **0.000 px**, mean 0.000 px (all words matched, 84 / 88 / 87 / 75) |
| line wraps | identical line breaks on every page (including the 3-line "Türkiye Diyanet Foundation High School Scholarship" and "Pestalozzi International Foundation / Village Trust") |
| fonts | DejaVuSans + DejaVuSans-Bold, Type0, embedded; identical to the reference; no fallback face |
| images (watermark, cover logo, soft masks, robot glow) | 70 = 70, identical sizes and positions |
| vector paths per page | 23 / 28 / 28 / 23, identical to the reference |
| watermark / footer / page edges | identical (0 differing pixels) |
| clipping / overflow | 0 / 0 (DOM check on every element of every page body) |
| footers / robots | 4 / 4, one per page, inside the page |
| network requests | 0 |

### B: transform

| dpi | page 1 t32 % | page 2 | page 3 | page 4 | mean abs (max) |
|---|---|---|---|---|---|
| 72 | 0.714 | 0.671 | 1.043 | 0.631 | 0.51–1.06 (219) |
| 150 | 0.984 | 1.042 | 0.702 | 0.722 | 0.77–1.17 (219) |
| 300 | 0.644 | 0.855 | 0.729 | 0.625 | 0.78–1.07 (219) |

| check | result |
|---|---|
| extracted text | identical |
| word positions | max shift 0.85 / 1.09 / 1.09 / 1.15 px; mean 0.25–0.37 px (sub-pixel baseline and advance drift) |
| line grouping in the PDF | differs on pages 2 and 4: the word sort order changes with the sub-pixel offsets. Visually the wraps are the same |
| images | 86 vs 70: the clipped transformed sheet adds full-page 861 × 1219 soft masks, and the header "APEX" becomes 126 × 40 masks |
| vector paths | 23 / 30 / 30 / 25 vs 23 / 28 / 28 / 23 |
| diff picture | an outline on every glyph, rule, peak and the dome (see `transform/diff-*/p*-diff.png`) |

### Negative control
The test swaps entries 03 and 04 and renders with zoom:
- page 1 t32 rises far above the 0.05 % tolerance, and its text differs;
- pages 2–4 stay at 0.

So the comparison catches a real content regression and attributes it to the right page
(`tests/test_editorial_directory.py::test_negative_control_a_real_change_is_caught`).

## Decision: zoom (A)

- It is the only method that reproduces the approved PDF exactly: pixels, text positions, fonts, images and PDF
  structure.
- It is the approved reference's own mechanism (`zoom: 0.97267`, canvas height 1154).
- It has the lowest long-term complexity: no wrapper sheet, no clipping container, no extra soft masks. DOM
  geometry is reported directly in physical page coordinates.
- Transform costs about 1 % pixel drift, sub-pixel text shifts and extra raster masks, for no benefit.

**Caveat.** CSS `zoom` depends on Chromium's standardised zoom behaviour, which this renderer pins by using Playwright
Chromium only. The geometry test and the visual-regression test would catch a future engine change; nothing is
re-baselined automatically.

## Legacy A4 regression (must not change)
The legacy golden test document (`tests/test_render_qa.py` fixture, seed 11, 13 pages) was rendered before and after
the page-profile change.
- With node/claim IDs and lock hashes normalised (they are random per run), the HTML was identical: sha256
  `95c76136…42fc41` both times.
- DOM geometry was identical: `89399209…5a74ef`.
- The PDF showed 0 differing pixels at 100 dpi on all 13 pages.
- A second "before" render confirmed that the legacy path itself is deterministic under that normalisation.

## Remaining differences against the reference
- **None visible.** The coded PDF is pixel-identical to the approved PDF at 72, 150 and 300 dpi.
- Non-visual: PDF metadata differs (producer Skia/PDF m159 vs m152; title; creation date; the new
  `apex-render-mode=reference` keyword).

## Not done in this spike (by instruction)
- STAR, Opportunity Spotlight and the remaining audited components.
- Page numbers: the Directory reference has none. `editorial_page_number` exists and is unused here.
- Production-mode editorial output: refused until the brand package is VALID and a brand typography profile exists.
