# FLEX Global 2027-28: second React-source reproduction, and proof of the shared migration

Date: 2026-12-21 (local session), from `3bc0c23`. Reproduce with
`.venv/bin/python scripts/editorial_guide_reproduction.py flex_global`. It writes the PDFs, metrics and 150 dpi diff
images to `artifacts/lab/editorial-flex_global/` (gitignored).

- **Reference:** `references/06-flex-global/reference.pdf` (28 pages, US Letter), the visual source of truth.
- **Source audit:** `REFERENCE_AUDIT.md` §3.6.
- **Purpose:** to show that the React-source path built for TGS is reusable, not TGS-specific. No new stack, parser or
  renderer was added. The Playwright / Chromium build is the same pinned one.

## TGS vs FLEX architecture

| aspect | TGS | FLEX | classification |
|---|---|---|---|
| runtime, DS bundle, helmet, print CSS | pinned | byte-identical | shared behaviour |
| DocPage props (variant, dir, label, program, logo, signature) | 23 pages | 28 pages, same props | shared behaviour |
| page container | DocPage directly in `#doc` | DocPage inside a page-size frame `div` | FLEX variant (validated, layout-neutral, unwrapped) |
| SectionBar | 11 (one with an accent) | 12 (no accent) | shared behaviour |
| logic arrays | 1 string array | 2 string arrays, 2 arrays of string pairs, `.map` | shared reader extended (tuples); per-document Python port |
| loop numbering | `padStart(2)` | `padStart(2)`, and plain `i + 1` for the plan | FLEX port |
| `sc-for` loops | 1 (checklist) | 4 (stories, questions, plan, checklist) | FLEX-only list components |
| element-level `dir="rtl"` inside pages | 13 | 0 | measured independently; nothing to port |
| `<bdi>` | 118 | 135 (4 with dir + style) | shared behaviour (verbatim) |
| gradients | 10 | 10, none new | shared tokens |
| `999px` pills | 5 | 0 | TGS-only |
| one-off compositions | cover, money hero, pattern flow, funding bars, stage rail | cover, deadline / email / "Fully Funded" heroes, age bar, flow, person cards | one-off verbatim layouts |
| tables, `sc-if`, `dc-import`, attribute holes | none | none | unsupported constructs: none found (they would fail explicitly) |

## What changed in shared code (each followed by a TGS parity check)

| change | TGS content | TGS pixels |
|---|---|---|
| `string_array_literals`: bracket-matched literal (strings or arrays of strings); an unterminated literal fails | identical | 0 at 72/150/300 |
| `doc_pages`: the exact FLEX page frame is accepted and unwrapped; any other frame, or mixed framed/unframed pages, fails | identical | 0 |
| `apex_take`: the label text is a field (default "APEX TAKE") | identical | 0 |
| `closing_panel`: the two display lines' type scale is a field (defaults are the TGS values) | identical | 0 |
| `paragraph`: new documented variant `muted` (FLEX only, 3 uses) | identical | 0 |
| style audit: class-independent card count (`boxes`) | — | 0 (read-only audit) |

"Identical" means re-running the migration produces the committed TGS YAML byte for byte (tested).

## Components

190 top-level blocks: **114 typed (60.0 %)**, **76 verbatim**.

| component | TGS | FLEX | status |
|---|---|---|---|
| `section_bar` | 11 | 12 | **proven shared** |
| `kicker` | 17 | 21 | **proven shared** |
| `page_title` | 16 | 21 | **proven shared** |
| `paragraph` | 26 | 41 (3 `muted`) | **proven shared**, plus a FLEX variant |
| `apex_take` | 4 | 3 (1 with a topic label) | **proven shared** |
| `callout` | 3 | 6 | **proven shared** |
| `trait_card` | 4 | 4 | **proven shared** |
| `closing_panel` | 1 | 1 (own type scale) | **proven shared** |
| `statement` | 2 | 1 | used in both |
| `checklist` (grid rows) | 1 | 0 | TGS only |
| `checklist_rows`, `story_bank`, `question_list`, `plan_steps` | 0 | 1 each | FLEX only (logic-array lists) |
| `markup` (verbatim) | 61 | 76 | one-offs |

- **Proven** means every instance renders byte-identically to its source fragment in both documents.
- **Verbatim on purpose:**
  - person cards (2, one page);
  - "Be normal." title with accent;
  - centred statement;
  - dashed chips;
  - the hero compositions.
- **Shared candidates deferred** (they appear in both sources, but promoting them would retype TGS content):
  - the silver 1 px divider (TGS 1, FLEX 4);
  - the `text-wrap:pretty` paragraph (1 + 1).

## Letter reproduction (measured)

| dpi | pages with any differing pixel | > 32/255 (worst page) | text identical | line breaks identical | max word shift |
|---|---|---|---|---|---|
| 72 | 1 / 28 (p13) | 0.0008 % | 28 / 28 | 28 / 28 | 0.001 px |
| 100 (gate) | 0 / 28 | 0 | 28 / 28 | 28 / 28 | — |
| 150 | 1 / 28 (p2) | 0.0002 % | 28 / 28 | 28 / 28 | 0.001 px |
| 300 | 2 / 28 (p1, p2) | 0.001 % | 28 / 28 | 28 / 28 | 0.001 px |

- **Structure:** fonts (DejaVuSans, DejaVuSans-Bold Type0; Noto Naskh Arabic Type3), the image set and the vector
  paths per page are identical: 19, 30, 32, 37, 24, 34, 34, 29, 34, 29, 35, 27, 24, 26, 30, 34, 30, 43, 34, 36, 34,
  40, 34, 33, 24, 48, 34, 16.
- **The residual pixels are understood: PDF engine float noise crossing the rasterizer's sub-pixel boundary.**
  - The page content streams have the same operators, glyph ids and order as the reference on every page.
  - Only the `Td` offsets of Arabic combining marks differ, by one float32 step: at most 3.1 × 10⁻⁵ pt over 2,332
    numbers.
  - TGS shows the same drift (6.1 × 10⁻⁵ pt over 1,656 numbers) and is pixel-exact.
  - All 106 Type3 glyph programs are identical.
  - Each differing cluster is a single mark glyph ("جا" on p2 and p13; one line of marks on p1), and a different page
    flips at each dpi. That pattern is quantization, not layout.
  - Reproducing the source's page frame changes nothing, so the frame is not the cause.
  - The worst page is at a fifth of the 0.005 % gate. The gate was not changed.
- **Fonts:** Noto Naskh Arabic (33,871 glyphs) and DejaVu Sans (5,221), both from the pinned files, with no fallback.
- **Network:** 0 requests.
- **Chrome:** one footer, robot and watermark per page; the cover logo on p1; the running header "FLEX Global" on
  p2–28; labels `01 / 28` … `28 / 28`; no overflow or clipping.

## Bidi and data (measured independently of TGS)

- **Source:** 135 `<bdi>`, 130 LTR elements, 0 element-level RTL. Every word in the page bodies equals the source text
  in order (tested).
- **Position check:** every percentage (13), time (6), year (34) and programme-name token (49) in the reference PDF
  has the same text and bounding box in the reproduction.
- **Punctuation:** counts are equal (، 64, ؟ 47, « » 15 each, — 20, … 17, ؛ 1).
- **Words:** page text is identical on all 28 pages, so dates, numbers and mixed Arabic/English runs are exact.

## Source validation

| check | result |
|---|---|
| page bodies equal the expanded source, byte for byte | 28 / 28 |
| words in order | equal |
| logic port vs the source logic class (offline, stub base) | equal (all four arrays, numbering included) |
| list components vs logic arrays | equal (stories, questions, plan, checklist) |
| page frame | exact form on all 28 pages; any other form fails (tested) |
| migration determinism | FLEX and TGS re-migrate to the committed files |

## Negative controls (100 dpi)

| mutation | pages flagged | > 32/255 | pixel gate alone | text check |
|---|---|---|---|---|
| plan steps 3 and 4 swapped | 25 only | 0.39 % | catches | fails on 25 only |
| closing deadline "31" → "30" | 28 only | **0.0047 %** | **misses** | fails on 28 only |
| "80%+" → "85%+" (measured, not a test) | 26 only | 0.0053 % | catches, just barely | fails on 26 only |

As with TGS, a single digit can stay under the pixel gate, and the text comparison is what catches it.

## A4 (no approved reference; for human review)

- **Method:** the existing page profile (A4 by zoom, as for Directory / Berea / TGS).
- **Pages:** 28. The count was not forced; every page fits.
- **QA:** chrome intact (28 footers, robots and labels); no overflow or clipping; no running text below 14 px; the
  same fonts and glyph counts; the QA profile reports 0 issues.
- **Review file:** `artifacts/lab/editorial-flex_global/a4/flex_global.pdf`. No parity is claimed.
