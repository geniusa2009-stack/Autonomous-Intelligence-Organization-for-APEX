# Berea 2027 Brief: structural reproduction (no approved PDF)

Date: 2026-12-21, from `93bebe8`. Reproduce with `.venv/bin/python scripts/editorial_guide_reproduction.py berea_brief`.
It writes `artifacts/lab/editorial-berea_brief/` (gitignored), containing:
- the Letter and A4 PDFs;
- `letter/source-equivalence.json`;
- `summary.json` (density per page and QA).

**This is not a visual-parity reproduction.** The design was approved without a PDF
(`references/04-berea-brief/NO_PDF.md`), so the approved HTML, run by its own engine, is the authority. The native
document is compared with that engine output for structure, content, typography and geometry. No pixel baseline
exists, and none is claimed.

## Source audit (measured from the pinned source)

- **Source:** `documents/berea-2027/Berea 2027 Brief.html`, sha256 `e021da12…92e3`, pinned.
  - The manifest says `source_engine: plain-html`, but the file loads `apex-document.css` and `apex-document.js`: it
    is a template-engine document. The manifest is not modified.
- **Pages:** 27 `section.page`: 1 cover, 25 content, 1 full-visual (closing). Page profile: Letter (816 × 1056).
- **No page `data-label` and no `dir`:** the engine adds `Page N` and `rtl` at build time. The Berea Guide has labels
  on all 33 pages.
- **Config:** no `runningHeader`, so the running header falls back to `programName` ("Berea College"). It differs from
  the Guide in other ways too:
  - `documentTitle` has no "· USA";
  - `country: "USA"` is declared but never bound.
- **`data-field`:** 9 bindings (verified):
  - page 1: `documentTitle`, `programName`, `year`, `documentSubtitle`;
  - page 27: `programName`, `year`, `closingStatement.0`, `closingStatement.1`, `deadline`.
- **No `<style>` block:** all 139 classes used are defined in the engine stylesheet. The Guide has its own 4.6 KB
  stylesheet.
- **Cards:** 81 `.card` elements (`--navy` 19, `--muted` 16, `--roomy` 13, `--struck` 11, `--silver` 2).
- **Other components:**
  - stat 17 (`--deep` 5; 16 typed, 1 inside a verbatim composition), chip 31, compare 12 (24 sides), route 3, checklist 3, mistake 7, banner 7, keep-in-mind 8;
  - one-offs: deadline 2, profile 2, timeline (10 steps), process (6 steps), numbered, covered, hero-deep,
    compare-table, extras, bullets 2.
  - Compared with the Berea Guide, the new engine components are stat, deadline, timeline, process, profile,
    numbered, covered, hero-deep and the card variants.
- **Blocks:** 203 top-level page-body elements.
  - Families follow the Opportunity Spotlight flow: cover, not a small scholarship, quick facts, eligibility,
    application, English/test, money, personal costs, deposit, work program, essay, essay pattern, example,
    financial recommendation, interview, admitted students, the pattern, majors, campus life, visa, mistakes,
    personal deadline, action plan, final checklist, in the end, closing.
- **Inline styles:** 150 `style=` (font-size 54, padding 44, text-align 18, margin 16 …). The Guide has 675.
- **Bidi:** 0 `<bdi>` in the source and one element-level `dir="rtl"`. All isolation is the engine's runtime
  `autoIsolate`: 177 `<bdi>` after the build. The source also marks 39 `.ltr`, 66 `.latin` and 8 `.inline-en` runs.
- **Fonts:** the engine faces only: DejaVu Sans and Noto Naskh Arabic (variable).
- **Colours:**
  - 16 computed, all navy / blue-grey / silver / white;
  - `rgba(207,224,255,.32)` and `rgba(255,255,255,.75)` on navy.
- **Gradients:** 7, all engine tokens.
- **Radii:** 4 px (225) and 50 % (15); no shadows.
- **Font sizes:** 33, from 8 px to 84 px.
  - 8 px is the page number and 9.5 px the running-header brand: engine chrome, as in STAR and Berea.
  - No running text is below 14 px.
- **Images / SVG:** none in the page bodies; only chrome.
- **Unsupported constructs:** none. Two engine behaviours were not yet exercised by the native path and were added
  narrowly (below).

## Migration (template-engine path, extended narrowly)

| change | where | effect on STAR / Berea Guide |
|---|---|---|
| registered `berea_brief`; pinned source | `migrate_engine_reference.py`, `reference_assets.py` | none |
| a document's own `<style>` is optional (`stylesheet: null`) | migration + `compose_guide` | none (both have one) |
| page `data-label` is optional; the chrome labels `Page N` (the engine rule, already ported in `engine_chrome`) | migration + `compose_guide` | none (all labelled) |
| `card`, `stat`, `banner` components (`guide_blocks.py`), **opt-in per document** (`components` in the registry) | migration | none: applied globally they would retype 1 STAR and 3 Berea Guide blocks, so they are opt-in |
| `engine_snapshot.py`: engine-runtime vs native DOM/geometry equivalence | new module (engine path) | read-only |

- **Determinism:** STAR, Berea Guide and Brief re-migrate byte-identically (tested in a scratch copy).
- **Coverage:** 353 blocks in the tree, **300 typed (85.0 %)**, **53 verbatim**.
- **Kept verbatim:** the 8 `keep-in-mind` variants (label, text and title in varying order), the deadline / timeline /
  process / profile / numbered / hero compositions, the cover lines and the page-12 RULE callout (one nested card).
- 81 cards in the source: 80 typed. 17 stats: 16 typed.

## Source-equivalence gate (primary gate; no PDF)

The pinned archive is extracted and the original page is opened in the pinned Chromium (offline). `apex-document.js`
binds, builds the chrome and isolates bidi. The native build is opened in the same browser at the same viewport,
with print media, and both are snapshotted per page.

| check | result |
|---|---|
| pages | 27 = 27 |
| DOM tree (chrome included; comments, inter-tag whitespace and number spelling normalized) | equal on 27 / 27 |
| element order (tag + classes) | equal, 3,226 elements |
| element boxes relative to the page | max shift **0.00 px** |
| text runs (1,030) | identical text; max shift **0.00 px** |
| computed font family / size / weight / colour / line height | equal on 27 / 27 |
| images (decoded size, bytes, box) | equal |
| engine overflow guard | no page flagged; native geometry: no overflow |
| network | 0 requests (engine run and native) |

- **The gate is not vacuous.** It also passes on STAR (38 pages) and the Berea Guide (33), both pixel-exact against
  their approved PDFs.
- **Negative controls:** it fails, on exactly the right pages, for:
  - a changed word (p3, text);
  - two swapped blocks (p6, order and DOM);
  - a changed inline margin (p10, DOM and geometry, more than 1 px).

## Data, bidi and fonts

- **Bindings:** all 9 resolve to the exact config values at their source positions. A missing, unknown or empty
  field, or an out-of-range index, fails.
- **Text runs:** equal between the engine and native runs, so every token matches. Measured counts:
  - `$2,200` / `$2,000` ×5;
  - 12 percentages;
  - 15 years;
  - "30 نوفمبر" ×10;
  - 31 مارس 2027 and 1 مايو 2027.
- **Punctuation:** ، 49, ؟ 34, : 49, … 9, — 6, – 2. Order and wording are not normalized anywhere.
- **Bidi:** 177 `<bdi>`, identical to the engine's own `autoIsolate` output.
- **Fonts:** Noto Naskh Arabic 26,951 glyphs and DejaVu Sans 5,746 glyphs, both from the pinned files, with no
  fallback. Letter and A4 are identical.

## Chrome (Letter)

- **Per page:** one footer, robot and watermark.
- **Cover:** the logo on page 1.
- **Running header:** "Berea College" on pages 2–27.
- **Page numbers:** `01 / 27` … `27 / 27`.
- **Labels:** `Page 1` … `Page 27`.
- **Boundaries:** nothing crosses a page edge.

## Card density: the stress test

| | class-based | geometry (outermost boxes) | rule (max of both) |
|---|---|---|---|
| min / median / max per page | 0 / 4 / 17 | 1 / 8 / 18 | 1 / 8 / 18 |
| pages ≥ 14 | — | — | 11 (16), 14 (14), 18 (15), 19 (18) |
| pages > 16 | 19 (17) | 19 (18) | **19** |

**Page 19 (MAJORS)** counts:
- 15 one-line `.card` tiles in a 3-column grid ("Biology", "Physics" …), each 44–89 px tall;
- a `.banner`, a `.keep-in-mind` and a `.section-bar`.

Classification:
- **The tiles are `.card` by markup but semantically one list.** They are tags with no heading or body. Counting them
  one by one measures list length, not visual clutter.
- **The section bar is a heading.** The geometry heuristic counts it because it has a navy fill. This is overcounting;
  the same happens with section bars, chips and route stops on pages 11 and 18.
- **The class-based count alone (17) still exceeds 16.** So the approved design breaks the limit even without the
  geometry heuristic.

**Verdict: the Brief invalidates 16 as a universal per-page card limit.** The limit is not raised. The rule is
recorded as not general: it counts list items and headings as cards. A rule that could hold would count a grid of
homogeneous tiles as one structure, exclude headings, and measure visual density rather than element count. That
needs evidence from more documents, starting with the engine component demo.

## A4 (no approved A4)

- **Method:** zoom profile; 27 pages; the page count was not forced.
- **QA:**
  - chrome intact (27 footers, robots and labels);
  - no overflow or clipping;
  - no running text below 14 px;
  - the same fonts and glyph counts.
- **Density and QA:** density per page is identical to Letter, and the QA profile reports the same single issue (card
  density, page 19).
- **Review file:** `artifacts/lab/editorial-berea_brief/a4/berea_brief.pdf`. No parity is claimed.

## Found in this phase: reference-marker detection

`modes.html_mode()` matched only `<meta name=… content=…>`. Template-engine HTML passes through BeautifulSoup, which
writes `content` first, so the HTML half of the release guard did not see the REFERENCE stamp in STAR, Berea or Brief
output.
- **Mitigation already in place:** the PDF stamp and `render_mode.json` still blocked release.
- **Fix:** detection is now attribute-order independent, with a test. No output changes.
