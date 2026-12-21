# Engine component demo (`07-template-engine`): reproduction and final editorial QA evaluation

Date: 2026-12-21, from `7e177da`. Reproduce with:

```
.venv/bin/python scripts/editorial_guide_reproduction.py engine_demo
```

Output goes to `artifacts/lab/editorial-engine_demo/` (gitignored): the Letter and A4 PDFs, `summary.json`,
`letter/source-equivalence.json` and the comparisons at 72 / 150 / 300 dpi.

## Source audit (measured)

- **Source:** `templates/apex-document/demo.html`, sha256 `cf6b69c4…f5a1c`, 16,154 bytes, now pinned.
  - The manifest says `plain-html`, but it is the template engine's own catalogue: it loads `apex-document.css` and
    `apex-document.js`. The manifest is unchanged.
- **Approved PDF:** 10 pages, 612 × 792 pt (Letter), sha256 `9831269d…f5a1`.
  - Fonts: DejaVuSans, DejaVuSans-Bold (Type0), and Noto Naskh Arabic embedded as Type3.
  - 286 images, which are the chrome logo, robot and footer artwork.
  - Vector paths per page: 19, 26, 22, 28, 19, 26, 40, 29, 32, 15.
- **Pages:** 10 `section.page`: cover, 8 content pages, closing.
  - Every page has `data-label="Page N"` and `dir="rtl"`, like the Berea Guide and unlike the Brief.
- **Bindings:** 9 `data-field`, the same keys as the Brief:
  - page 1: `documentTitle`, `programName`, `year`, `documentSubtitle`;
  - page 10: `programName`, `year`, `closingStatement.0`, `closingStatement.1`, `deadline`.
  - Placeholder values are things like "Program Name" and "2030–2031". There is no `runningHeader`, so the header
    falls back to `programName`.
- **Inventory:** 143 classes and 63 top-level blocks (per page: 9, 7, 5, 6, 4, 8, 7, 7, 5, 1).
  - Elements: div 250, span 48, p 8, h2 8, strong 1.
  - 12 inline styles. No `<style>`, `<img>` or `<svg>` in the page bodies.
- **Component groups**, one per page:
  1. cover with quote box, facts and route;
  2. typography with section bars (plain, `--sub`, with accent) and facts;
  3. statistics and deadlines (`deadline--light`);
  4. numbered cards and APEX take with chips;
  5. important and keep-in-mind;
  6. timeline, stage head, process and route;
  7. checklists (plain, `--roomy` with tags) and comparison / compare table;
  8. hero-deep, covered, extras and aid bars;
  9. profile and mistakes;
  10. closing panel.
- **Card and tile structures:** 12 `.card`, 7 `.fact`, 4 cover tiles, and route stops (5 across the demo).
- **Not used by STAR, the Berea Guide or the Brief:** 17 classes.
  - aid-bars family; stage-head family;
  - `chip--dark`, `chip--silver`, `deadline--light`, `checklist__item--optional`, `checklist__tag`;
  - `numbered__num`, `process__en`, `section-bar__accent`, `card__label`.
- **Typography:** 27 font sizes, 8 px to 84 px.
  - Text below 14 px is only labels: 13 px captions, 11 px "Step" captions, 10 px step numbers, the 9.5 px header
    brand and the 8 px page number.
  - No running text is below 14 px.
- **Colour and shape:**
  - 17 computed colours and 7 gradients, all engine tokens;
  - corner radii 4 px (58), 50 % (11) and 2 px (2); no shadows.
- **Bidi:** 0 source `<bdi>`. The engine's `autoIsolate` adds 2; the rest of the Latin text sits in `.latin` / `.ltr`
  elements, which the engine skips.
- **Not a "simple" document:** it has the most component variety per page of any reference. Thirteen of its
  compositions appear nowhere else as a typed component.

## Migration (template-engine path, no new architecture)

- **Registration:** `engine_demo` is added to the registry of `migrate_engine_reference.py`.
- **Components:** the same opt-in `card` / `stat` / `banner` engine components as the Brief.
  - No new recognizer or renderer.
  - No change to the chrome, bidi, field binding or page-profile code.
- **Determinism:** STAR, Berea Guide and Brief re-migrate byte-identically.
- **Coverage:** **89 blocks, 65 typed (73.0 %), 24 verbatim.**
  - Verbatim, because they occur once here: timeline, process, stage-head, hero-deep, covered, extras, aid-bars,
    profile, numbered, compare-table, section-bar `--sub`, the cover tiles and spacer.
  - Verbatim, because they are near-misses of proven components; widening those recognizers would risk the committed
    STAR / Berea / Brief content for 4 blocks:
    - `route mt-*`: a spacing class on the route;
    - APEX take with a chips row;
    - keep-in-mind with a micro label;
    - roomy checklist with tags.

## Gate A: engine-runtime equivalence (same Chromium)

| check | result |
|---|---|
| pages | 10 = 10 |
| DOM tree (chrome included), element order | equal on 10 / 10; 1,115 elements |
| element boxes and text runs (239) | max shift **0.00 px** |
| computed font family / size / weight / colour / line height | equal on 10 / 10 |
| images, `<bdi>` (2), bound fields | equal |
| overflow, network, console | none, 0 requests, empty |

## Gate B: approved-PDF parity

| dpi | changed pixels (any / > 32) | max difference | text | line breaks | fonts | images | vector paths |
|---|---|---|---|---|---|---|---|
| 72 | 0 % / 0 % on every page | 0 | 10 / 10 | 10 / 10 | equal | 286 = 286 | equal |
| 150 | 0 % / 0 % | 0 | 10 / 10 | 10 / 10 | equal | equal | equal |
| 300 | 0 % / 0 % | 0 | 10 / 10 | 10 / 10 | equal | equal | equal |

The native build is **pixel-identical** to the approved PDF at all three resolutions.

## Negative controls (both gates, one build, three independent mutations)

| mutation | engine-runtime gate | PDF gate |
|---|---|---|
| p2: one digit (`15px` → `16px` in running text) | text differs (p2 only) | text differs; pixels 0.0046 % at 100 dpi, **below** the 0.005 % pixel tolerance |
| p7: two blocks swapped (the checklists) | DOM and element order differ | text order and pixels differ (above tolerance) |
| p3: a 12 px margin on a section bar | DOM differs; boxes move ≥ 11 px | pixels differ (above tolerance); the words are unchanged |

No other page differs. The one-digit change is the case the text gates exist for: the pixel gate alone would have
accepted it.

## A4 (no approved A4)

- **Method:** zoom profile; 10 pages; the page count was not forced.
- **Checks:**
  - chrome correct (10 footers, robots and labels; `01 / 10` … `10 / 10`);
  - no overflow;
  - the same two custom fonts;
  - no running text below 14 px;
  - semantic density identical to Letter;
  - draft QA profile: 0 issues.
- **For human review:** `artifacts/lab/a4-review/engine_demo_a4.pdf` and `engine_demo_a4_contact.png`. The Brief's A4
  PDF and contact sheet were added to the same package. No parity is claimed.

## Density model redesign (see `EDITORIAL_QA_PROFILE.md`)

The 16-card count that the approved Brief broke is replaced in the draft profile by a semantic count, with the same
limit of 16.
- **Repeated structures:** a visually repeated structure counts once.
- **Not counted:** headings and chips.
- **Results:**
  - every approved output measures at most 10;
  - 13 of 13 outputs have 0 issues;
  - synthetic clutter is still caught;
  - Letter = A4 on every page.
