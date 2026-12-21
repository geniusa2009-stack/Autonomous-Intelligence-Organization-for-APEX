# Reference audit

Status: **complete for the 7 approved references**, 2026-12-01, local session. Ready for owner review.
Registry: `references/reference-manifest.json`. Companion documents: `APEX_VISUAL_DNA.md`, `TEMPLATE_FAMILIES.md`,
`PAGE_PROFILES.md` (this folder).

Rules applied: the reference PDF is the visual source of truth, and the Project HTML is the implementation reference.
No reference file was modified. Every measurement below comes from the registered files: PDF geometry via PyMuPDF,
CSS/HTML read statically, and offline Chromium renders of the plain-HTML sources. Units are CSS px at 96 dpi on the
816 × 1056 Letter canvas unless stated.

## 0. Inventory

| # | id | folder | source HTML (in `00-claude-design-project/project.zip`) | engine | PDF pages | paper | status |
|---|---|---|---|---|---|---|---|
| 1 | directory | `01-directory/` | `Global Scholarships - Schools Directory-print.dc.html` | dc-runtime | 4 | **A4** | approved |
| 2 | star-guide | `02-star-guide/` | `documents/star-method/STAR Method Guide.html` | plain-html | 38 | Letter | approved |
| 3 | berea-guide | `03-berea-guide/` | `documents/berea-2027/Berea College Fall 2027 Guide.html` | plain-html | 33 | Letter | approved |
| 4 | berea-brief | `04-berea-brief/` | `documents/berea-2027/Berea 2027 Brief.html` | plain-html | — (27 in HTML) | Letter | approved, **no PDF** |
| 5 | tgs-spotlight | `05-tgs-spotlight/` | `TGS 2027-28 Spotlight.dc.html` | dc-runtime | 23 | Letter | approved |
| 6 | flex-global | `06-flex-global/` | `FLEX Global 2027-28.dc.html` | dc-runtime | 28 | Letter | approved |
| 7 | template-engine | `07-template-engine/` | `templates/apex-document/demo.html` | plain-html | 10 | Letter | approved |

Supplemental: ALA 2027 Brief (PDF only, 18 pages, visual reference). Negative evidence: ApexDocument (flowing layout,
footer spill). Excluded: UWC practice page (interactive, not print). SHA-256 values are in the manifest.

## 1. HTML ↔ PDF fidelity (measured)

The plain-HTML references were rendered offline: Chromium 1255 (Skia m159), every non-`file:` request aborted,
`page.pdf(Letter, margin 0, print_background, prefer_css_page_size)`. Each render was then diffed page by page against
the approved PDF (grayscale, a pixel counts as changed when it differs by more than 32/255).

| reference | pages (render / PDF) | pages with changed pixels | result |
|---|---|---|---|
| STAR Method Guide | 38 / 38 | 0 (at both 60 and 150 dpi) | **pixel-identical** |
| Berea Fall 2027 Guide | 33 / 33 | 0 | **pixel-identical** |
| Template demo | 10 / 10 | 0 | **pixel-identical** |
| Berea 2027 Brief | 27 / — | n/a | renders cleanly; no PDF to compare against |
| negative control: STAR PDF vs Berea render | 38 / 33 | 33 of 33 (mean 19.6 %) | the diff tool detects real differences |

The approved PDFs were produced by Skia m152; the renders were made by Skia m159. The plain-HTML references
therefore reproduce **exactly, offline, across Chromium versions**. In every plain render all fonts loaded
(DejaVu Sans 400/700 and Noto Naskh Arabic 400–700), no page triggered the engine's overflow guard, and no network
request was attempted.

**dc-runtime references (Directory, TGS, FLEX) were not re-rendered.** (TGS is now reproduced pixel-exactly from a static reading of its source: §3.5.) `support.js` loads React 18.3.1, ReactDOM and
Babel from `unpkg.com` at run time, so these sources cannot render offline or deterministically. Their page counts
match the PDFs (4 / 23 / 28 `DocPage` instances). For these three, the PDF alone is the pixel truth. Their PDFs date
from 2026-10-06 (TGS), 2026-10-09 (FLEX) and 2026-11-22 (Directory), while the archive was exported on 2026-12-01, so
drift between the HTML and the approved PDF is possible and was not verified.

## 2. Cross-cutting export findings

| finding | evidence | effect |
|---|---|---|
| Paper is Letter in 6 of 7 PDFs | 215.9 × 279.4 mm; `@page{size:letter}` | owner decision: A4 production plus a Letter profile for regression (`PAGE_PROFILES.md`) |
| A4 Directory = Letter design on an A4-ratio canvas, scaled 0.9725 | measured: side margin 70.0 px (72 × 0.9725), "UWC" 25.28 px (26 × 0.9725), footer band 13.07 px (13.44 × 0.9725), watermark 523 px wide (537.6 × 0.9725), page 793.3 × 1122.6 px | the approved precedent for A4 adaptation |
| Arabic embedded as Type3 | the Noto Naskh Arabic **variable** font is emitted as Type3 by Skia; text is still extractable (STAR: 8 640 Arabic characters) | print QA must accept Type3 for this font, or a static Noto Naskh instance must be used (which risks metric drift; test first) |
| Gradient text gets a viewer-dependent hairline box | `background-clip:text` is exported as a soft mask over a full-width rectangle (STAR p1: 54–558 pt). MuPDF draws faint edges; the screen render has none | not part of the design. Coded output with the same CSS reproduces the same PDF structure. Do not "fix" it in the references |
| Logo and watermark are raster | `assets/apex-logo.png` drawn as a 692 × 604 image (cover logo and 4 % watermark) | reference-only asset; the production brand contract stays SVG-only |
| Robot glow is rasterized | the `feGaussianBlur` filter on the eyes and mouth gives two small images per page (96 × 56 and 48 × 12) | acceptable (the page stays vector); record it in print QA as an allowed exception |
| PDF titles are wrong | most PDFs are titled "TGS 2027-28 Spotlight Document" or "APEX Design System" | identify references only through the manifest |
| Footer/robot spill (negative evidence) | ApexDocument.pdf: the flowing `DocDocument` pushed the footer and robot to the top of pages 2–4 | confirms fixed page containers |
| Body tokens differ between DS and engine | `_ds/tokens/typography.css`: body 13 px / title 28 px (letterhead era). `apex-document.css`: body 15 px / title 26 px, and its README says body never below 14 px | the engine values (which the approved PDFs use) win; the DS tokens are historical |
| Documents override engine tokens inline | 699 inline `style=` in STAR, 675 in Berea Guide, 885 in TGS, 911 in FLEX; font sizes 13–34 px outside the token scale | templates must expose the measured per-component values, not only the engine tokens |

## 3. Per-design audit

Every design inherits the shared chrome described in `APEX_VISUAL_DNA.md` §3: watermark, cover logo or running
header, footer peaks with the robot dome, and page number. Only differences from that chrome are listed below.

### 3.1 Global Scholarships & Schools Directory (`01-directory`)

- **Pages:** 4 (cover-index page + 3 continuation index pages). 47 entries: 10 / 14 / 14 / 9.
- **Page families:** directory-cover, directory-continuation.
- **Page size:** A4 (793.3 × 1122.6 px). Design canvas 816 × 1154, scaled 0.9725 (see §2).
- **Typography (design px; printed × 0.9725):**
  - eyebrow "APEX RESOURCE": 12 px bold, letter-spaced;
  - title: 28 px bold, centred, navy;
  - subtitle: 18 px bold, centred;
  - section label "THE DIRECTORY": 11 px, tracking .18em, `#7d8593`;
  - range "01 — 10": 11 px, with "/ 47" in `#b4b9c1`;
  - entry number: 13 px, tracking .12em, `#7d8593`, under a short rule;
  - entry name: **26 px / 32 px with tracking .04em for acronyms** (UWC, ALA, FLEX, HMC, ASSIST, YES, AFS), and **20 px / 28 px with tracking −.005em for full names**;
  - expansion line: 14 px regular, `#4a505a`.
- **Colours:** navy `#12264d`, muted `#7d8593`, secondary `#4a505a`, faint `#b4b9c1`, hairline `#e4e6ea`.
- **Margins / grid:**
  - side margin 72 design px;
  - two equal columns (column gap 48 px);
  - each entry is a number column plus the text (inner gap 8 px);
  - entry rows are spaced generously; there are no row borders on the A4 print variant.
- **Hierarchy:** the cover title block is centred (the only centred cover). Entries are scanned by name; the acronym or name size switch carries the hierarchy.
- **Watermark / logo / robot / footer:** standard chrome. The cover logo is top-left; continuation pages carry the running header. Page numbers are in the band.
- **Unique components:** directory entry (number with rule, name, optional expansion); range indicator "NN — NN / total"; name-length-driven size switch.
- **RTL / bilingual:** LTR, English only.
- **Print:** `<doc-page size="a4">`, explicit `section.page`.
- **PDF vs HTML:** not re-rendered (dc-runtime). Page count matches. The Letter screen variant in the archive is not the approved source.
- **Defects:** none observed. Long names wrap to 3 lines ("Türkiye Diyanet Foundation High School Scholarship", "Pestalozzi International Foundation / Village Trust"); the layout absorbs them.

### 3.2 STAR Method Guide (`02-star-guide`)

- **Pages:** 38. Cover; 34 content pages; 2 worksheets; checklist; final word; closing panel.
- **Page families:** guide-cover, chapter-explainer, framework-hero, weak-vs-strong, letter-anatomy (S/T/A/R), question-type, workbook-table (Story Bank), workbook-worksheet (ruled), mistakes-recap, submission-checklist, final-word, closing. Chapters are numbered in the kicker: "01 · WHAT STAR ACTUALLY MEANS" … "32 · FINAL SUBMISSION CHECKLIST".
- **Page size:** Letter.
- **Typography:**
  - cover "STAR" 46 px navy, "METHOD" 84 px silver-ink gradient;
  - page title 26 px;
  - body 15 px / 1.9;
  - kicker 11 px .32em;
  - micro labels 10.5 px .26em;
  - many inline 15.5–34 px display sizes.
- **Colours:** engine palette only (navy family, silver family, `#3a3f47` body, `#7d8593` muted, `#f3f5f8` muted surface).
- **Margins:** 72 px sides, 96 px top on content pages (192 px on the cover), 88 px bottom.
- **Hierarchy:** kicker → title → body, then one dominant panel per page (navy framework hero, comparison table, or worksheet).
- **Unique components:**
  - S/T/A/R letter tiles (bordered square glyph tiles, on navy and on white);
  - "+ Reflection" silver-gradient tile;
  - framework hero panel (navy with grid texture);
  - Story Bank matrix (navy header row; columns Reflection / R / A / T / S / situation; 10 numbered rows);
  - ruled worksheet (numbered prompts with 2–3 answer lines);
  - 1-2-3 ranking boxes;
  - "WEAK / STRONGER" paired examples;
  - number-dot vertical stepper (pages 12 and 22).
- **Shared components used:** kicker, page-title, body, section-bar, chip (17), checklist (19 items), mistake (10), important (3), keep-in-mind (5), apex-take (2), process (4 steps), quote-box (2), numbered, silver-text (11).
- **RTL / bilingual:** RTL pages. English terms are isolated (`inline-en` 35, `latin` 53). English kickers align right on RTL pages.
- **Print:** engine print CSS; one `.page` per sheet.
- **PDF vs HTML:** pixel-identical (§1).
- **Defects:** none. Gradient-text hairlines appear in MuPDF only (§2).

### 3.3 Berea College Fall 2027 Guide (`03-berea-guide`)

- **Pages:** 33.
- **Page families:** spotlight-cover, why-this-opportunity, at-a-glance (facts grid + date strip), deadline-hero, eligibility, application-file list, test-minimums stat grid, funding (100 % tiles), cost-breakdown comparison, deposit, work-program, admissions-profile (2×2 numbered tiles), essay, recommendations, financial file, competition stat, admitted-student profiles, programs grid, campus-life stats, visa steps (F-1), mistakes, personal deadline, APEX plan (4 steps), final checklist, final word, closing.
- **Page size:** Letter.
- **Typography:** as STAR, plus large stat numerals (48 px silver gradient; 68 / 95 / 980 display numbers) and a deadline hero "30" in an outline frame.
- **Unique components:**
  - 100 % tile grid on navy;
  - admitted-student profile blocks (name 26 px, chip row of origin/school/degree);
  - "MINIMUM ≠ COMPETITIVE" banner;
  - struck-through example text (`.struck`);
  - "< 40" stat;
  - F-1 visa badge with step list.
- **Shared components used:** facts / fact (13), compare (4, including `compare--weighted`), compare-table, route (4 stops), checklist (11), mistake (7), important, keep-in-mind, apex-take, chip (34), banner (2).
- **RTL / bilingual:** RTL, with 4 LTR pages or blocks; English inline heavy (`inline-en` 93).
- **PDF vs HTML:** pixel-identical.
- **Defects:** none.

### 3.4 Berea 2027 Brief (`04-berea-brief`)

Verified from the pinned source on 2026-12-21; full audit in `BEREA_BRIEF_REPRODUCTION.md`.

- **Source:** a template-engine document. It loads `apex-document.css` and `apex-document.js`; the manifest's
  `plain-html` label is left unchanged.
- **Pages:** 27 `section.page`: cover, 25 content, closing. Pages have no `data-label` and no `dir`: the engine adds
  them.
- **Bindings:** 9 `data-field`; no `runningHeader` (the header falls back to `programName`).
- **Styles:** no document `<style>`; every class is in the engine stylesheet.
- **Cards and components:** 81 `.card` (`--navy` 19, `--muted` 16, `--roomy` 13, `--struck` 11, `--silver` 2), plus
  `stat` 17, `chip` 31, `compare` 12, `timeline` (10 steps), `process` (6), `route` 3, `mistake` 7.
- **Blocks:** 203 top-level page-body blocks.
- **Bidi:** 0 source `<bdi>`; runtime `autoIsolate` yields 177.
- **PDF vs HTML:** **no approved PDF.** Reproduced structurally: equivalent to the engine runtime in DOM and geometry
  (0.00 px). No pixel parity is claimed.

### 3.5 TGS 2027-28 Spotlight (`05-tgs-spotlight`)

Audited in full on 2026-12-21 before migration (the TGS phase). Counts come from the pinned source, parsed the way the
dc-runtime parses it (`apex_one/document/editorial/dc_source.py`), and from the approved PDF.

- **Pages:** 23 `DocPage` instances, one per PDF page. All `dir="rtl"`. Page 1 is `variant="first"` (cover logo, body
  top 192); pages 2–23 are `continuation` with the running header "THINK Global School" (body top 96, bottom 88).
  Every page carries its label literally (`page-label="NN / 23"`) and `signature="{{ signature }}"` (prop default
  `dome`).
- **Page structures and families** (top-level blocks per page in brackets):

  | page | family | page | family |
  |---|---|---|---|
  | 1 | spotlight cover: kicker, name, silver-ink year, quote box, 4-country route, 3 facts (1) | 13 | most-important-point: Need-Aware hero, funding bars, APEX TAKE (7) |
  | 2 | not-a-trip: struck misconception, 7 numbered steps, deadline + decision cards (10) | 14 | financial documents: doc tiles, chip callout, cost / not-cost lists (9) |
  | 3 | quick facts: 3×3 fact grid, 3 stat tiles (6) | 15 | essays: 5 prompt tiles, worked example with steps and tags (6) |
  | 4 | what TGS looks for: anti-list, trait cards 01–02 (7) | 16 | why TGS: worst / strongest answer, 6 interview questions (7) |
  | 5 | trait cards 03–04 (2) | 17 | an Egyptian at TGS: alumni profile, 5-node pattern (8) |
  | 6 | the pattern: 8-node two-row flow, founder comparison (9) | 18 | common mistakes: 6 numbered cards (3) |
  | 7 | how learning works: struck chain, 3 pillars, term rhythm bar, callout (11) | 19 | APEX TAKE, project ideas by interest (5) |
  | 8 | eligibility: 3 facts, grades, APEX TAKE (9) | 20 | your plan: vertical timeline (4) |
  | 9 | English: skill tiles, 5-stage admissions timeline (9) | 21 | checklist: 11 items from the dc logic (`sc-for`) (4) |
  | 10 | stage 01: application parts, PBL challenge steps (10) | 22 | in the end: countries, traits grid, callout (9) |
  | 11 | stages 02–04 rail, APEX TAKE (2) | 23 | closing panel (full-height navy, blueprint grid) (1) |
  | 12 | the money: $94,050 hero, aid flow (7) | | **146 top-level blocks** |

- **Inline styles:** 885 `style=` attributes, 415 distinct strings, one CSS variable only (`var(--font-doc-latin)`,
  195×). Most used properties: color 580, font-size 530, font-weight 340, border-radius 268, padding 259, font-family 195,
  display 182. Layout is grid/flex inline (`grid-template-columns` 49×), never a class.
- **Repeated patterns** (identical declarations, measured; also present in FLEX unless noted): kicker 17
  (`11px / .32em / #7d8593`, LTR, right-aligned); page title 16 (24 / 26 / 28 px, line-height 1.5, navy); body
  paragraph 26 (15 px / 1.9 or 14.5 px / 1.85, `#3a3f47`); `SectionBar` 11 (level 1 ×10, level 2 ×1 with a Latin
  `accent`); APEX TAKE panel 4 (deep-navy gradient, silver label with a short rule); silver-rule callout 3
  (`#f3f5f8`, 3 px silver edge on the inline-start side); numbered trait card 4 (navy bar, silver numeral, Latin
  title, Arabic note); closing panel 1 (FLEX: grid texture ×3). TGS only: the checklist row (`28px 22px 1fr` grid,
  checkbox square), generated by `sc-for` from the logic's `items` array.
- **One-off compositions:** the cover hero; the $94,050 money hero (92 px silver numeral, $188,100 at 24 px); the
  8-node pattern flow; the funding bars (page 13); the admissions stage rail (pages 9 and 11); the alumni profile
  (page 17); the vertical plan timeline (page 20).
- **Chrome variant:** the design system's React `DocPage` + `PeakFooter` + `ApexRobot` (glow), the same component the
  approved Directory print uses, here at Letter with page labels and RTL pages. Geometry equals the template-engine
  chrome used by STAR / Berea (same tokens: watermark 537.6 × 469.23 at 4 %, cover logo 129.6 × 113.12, header at 38,
  footer 66, label 8 px .2em white 75 %); the DOM implementation differs, so it is reproduced as the DocPage variant
  (`components.editorial_page`), not through the engine port.
- **Fonts:** stacks `--font-doc` DejaVu Sans → Noto Naskh Arabic, `--font-doc-latin` DejaVu Sans → Sora, `--font-doc-arabic`
  Noto Naskh Arabic → DejaVu Sans (RTL pages use the Arabic stack). PDF: DejaVuSans and DejaVuSans-Bold (Type0) and Noto
  Naskh Arabic (variable, Type3). Sora is declared but never renders a glyph.
- **Colours:** navy `#12264d` ×291, hairline `#e4e6ea` ×143, muted `#7d8593` ×102, body `#3a3f47` ×84, white ×80,
  silvers (`#a7adb6`, `#b9bfc9`, `#c4c6ca`, `#8b929d`, `#dfe2e6`, `#f2f3f5`, `#7b7e84`), surfaces (`#f3f5f8`,
  `#f4f6fa`), deep navies (`#1c3766`, `#142a5c`, `#0b1838`, `#070f26`), and on-dark blue-greys new to the editorial
  outputs: `#eef3ff`, `#cfd6e4`, `#9aa8c4`, `rgba(207,224,255,.28 / .18)`. No warm colour.
- **Gradients:** 10 distinct: navy bar ×22, silver text ×16, deep panel ×13, short silver rule
  (`90deg,#7b7e84,#f2f3f5`) ×5, silver fill ×5, silver edge ×3, silver rule ×2, chrome strip as a 2 px rule ×2,
  silver ink ×1, blueprint grid ×1.
- **Assets:** no `<img>` in any page body. The only raster is the DocPage logo (`./assets/apex-logo.png` = the pinned
  reference PNG) as cover logo and watermark; the robot comes from the PeakFooter. One inline SVG exists, in the
  bundler thumbnail `<template>`, which is never printed.
- **Bidi:** no runtime isolation (unlike the template engine's `autoIsolate`): 118 explicit `<bdi>`, 100 `dir="ltr"`
  elements (all Latin kickers, numerals, English labels) and 13 element-level `dir="rtl"` inside LTR grids.
- **Data-bearing text:** deadline "1 ديسمبر 2026" (pages 2, 9, 10, 20, 23), decision "15 مارس 2027", cost $94,050 /
  $188,100, cohort 27, 21 countries, ~10 % acceptance, birth date after 1 June 2010, Grade 10 → 11, the 2027–28 route
  Botswana → Mexico → India → Greece, fee ~$100, the 11 checklist items (logic array).
- **Special typography:** silver-gradient text via `background-clip:text` 17×; display sizes 84 px (year) and 92 px
  (cost); struck examples (`text-decoration: line-through` with a coloured decoration) 16×; pill chips (`999px`) in 5
  places; `text-wrap: pretty` once.
- **Page-specific exceptions:** the cover body is a full-height flex column; the closing panel is `flex:1` (fills the
  page); pages 5 and 11 have no kicker or title; page 21's rows come from `sc-for`; page 1 carries one extra invisible
  full-page white fill (the runtime's `html,body{height:100%}` with the print `body{background:#fff}`).
- **Runtime:** `support.js` loads React 18.3.1, ReactDOM and Babel from `unpkg.com`; the source cannot run offline. Its
  parsing rules are reproduced statically instead: newline-only text nodes are dropped, text containing a space is
  kept, `x-import` children are wrapped in `display:contents`.
- **PDF vs reproduction:** **pixel-identical** at 72, 150 and 300 dpi after migration (`TGS_REPRODUCTION.md`).
- **Defects:** none visible in the PDF.

### 3.6 FLEX Global 2027-28 (`06-flex-global`)

Audited in full on 2026-12-21, before migration, with the same static reader as TGS (§3.5).

- **Pages:** 28 `DocPage`s, one per PDF page, all `dir="rtl"`. Page 1 is `variant="first"`; pages 2–28 are
  `continuation`, with the running header "FLEX Global". Labels are literal `NN / 28`, the logo is
  `./assets/apex-logo.png` and the signature is `{{ signature }}` (default `dome`): the same props as TGS.
- **Page frame (new):** every DocPage sits in
  `<div data-document-role="page" data-label="Page N" style="width:816px;height:1056px">`. That is the page's own
  size, with no fill, border or padding. Rendering with and without it gives identical output, so the migration
  validates it exactly and unwraps it.
- **Page families (top-level blocks):**
  - p1 cover with the depart/return route (1)
  - p2 not-a-summer-camp (9)
  - p3 quick facts with the 5:00 PM deadline hero (7)
  - p4 age check with the date-range bar (11)
  - p5 eligibility and APEX TAKE (7)
  - p6–8 trait cards 01–04 (Adaptability, Leadership, Independence, English) and APEX TAKE (4 / 2 / 2)
  - p9 application format (8)
  - p10 send-it, with the email hero (10)
  - p11 inside-the-form, with document checkboxes (9)
  - p12 application flow, a 6-node timeline (11)
  - p13 interviews and the bar comparison (13)
  - p14 "Fully Funded" (5)
  - p15–17 personal extras, host family and essays (6 / 13 / 8)
  - p18 story bank, `sc-for` stories (5)
  - p19 interview: "Be normal." and `sc-for` questions (12)
  - p20 Egyptian examples, two person cards (4)
  - p21–22 be yourself and numbered key points (7 / 6)
  - p23 important (7)
  - p24 deadline (6)
  - p25 action plan, `sc-for` plan (4)
  - p26 checklist, `sc-for` checklist (4)
  - p27 in the end (8)
  - p28 closing panel (1)
  - **190 top-level blocks** in total.
- **Logic:** four arrays: `stories` (8 [tag, text] pairs), `questions` (8), `plan` (8 [title, detail] pairs, numbered
  `i + 1`, not zero-padded) and `items` (16, the checklist). TGS has one string array. They are read as JSON literals
  and never executed.
- **Inline styles:** 911 `style=` attributes, 450 distinct, one CSS variable (`var(--font-doc-latin)` ×184). The most
  used properties are color 583, font-size 546, font-weight 391, padding 259 and border-radius 256.
- **Typography:** the same stacks and faces as TGS. 34 font sizes from 9.5 px to 96 px. New against TGS: 9.5, 13.5,
  30, 36, 62, 76 and 96 px. 9.5 px is used only by the "STEP" label.
- **Colours:** the TGS families, plus more alpha steps of `rgba(207,224,255,…)` (.16 / .2 / .24 / .3 / .32) and
  `#4a5160`. All cool, none warm.
- **Gradients:** 10, none new: every one already occurs in TGS.
- **Radii:** 4 px (223), 50 % (32) and 2 px (1). No `999px` pill (TGS has 5).
- **Images / SVG:** none in the page bodies; only the DocPage logo and watermark and the PeakFooter robot. The PDF
  has 3–4 images per page, the same as TGS.
- **Bidi:** 135 `<bdi>` (4 with their own `dir="ltr"` and style), 130 LTR elements (94 div, 36 span). There is no
  element-level `dir="rtl"` inside a page (TGS has 13).
- **Data-bearing text:**
  - deadline 31 October 2026, 5:00 PM;
  - birth dates between 15 August 2010 and 15 August 2012;
  - Grade 9–11 in 2026/27;
  - 80 %+ in 2024/25 and 2025/26;
  - departure August 2027, return May / June 2028;
  - email `flexglobal.egy@afs.org` (as text, not a link);
  - the 16 checklist items.
- **Special typography:**
  - silver-gradient text via `background-clip:text` 46×;
  - struck examples 11×;
  - 15 absolutely positioned elements (TGS 5);
  - `text-wrap: pretty` once.
- **Runtime:** identical to TGS: the same `support.js`, DS bundle, helmet and print CSS, byte for byte.
- **PDF:** 28 Letter pages, Skia/PDF m152, created 2026-10-09, with the same fonts as TGS. The metadata title is
  "TGS 2027-28 Spotlight Document" (both PDFs were printed from the same project; recorded, not changed).
- **PDF vs reproduction:** see `FLEX_REPRODUCTION.md`. Text, fonts, images and paths are identical, and 0 pages
  differ at 100 dpi. 1–2 pages per dpi show glyph-level rasterizer noise (≤ 0.001 % > 32/255).

### 3.7 Template engine: component demo (`07-template-engine`)

- **Pages:** 10, one per component group: cover; typography + facts; statistics + deadline; numbered cards + APEX TAKE; important + keep-in-mind; timeline + process; checklist + comparison; financial aid; profiles + mistakes; closing.
- **Role:** the canonical component catalogue. `apex-document.css` (all tokens and about 40 components), `apex-document.js` (page chrome, numbering, config binding, auto-bidi, overflow guard), `master.html` (cover → content → closing), and `components/*.html` (16 snippets).
- **PDF vs HTML:** pixel-identical.
- **Reproduced 2026-12-21** (`ENGINE_DEMO_REPRODUCTION.md`):
  - 10 labelled RTL pages; 9 `data-field`; 63 top-level blocks; 143 classes, 17 of them unused by STAR, the
    Berea Guide and the Brief;
  - engine-runtime equivalent (1,115 elements, 0.00 px) and pixel-identical to the approved PDF at 72, 150 and
    300 dpi.
- **Note:** the engine README says it was "extracted 1:1 from the finished TGS and FLEX Spotlight documents". STAR, Berea Guide and Berea Brief are built on it.

## 4. Implications for implementation

1. The plain-HTML engine (`apex-document.css` + `.js`) is a proven, offline, pixel-exact reference. The coded APEX ONE
   templates should reproduce its CSS and move its JS duties into the Python compiler.
2. Pixel regression is achievable at a strict tolerance for STAR, Berea Guide and the demo, and against the PDF for
   Directory, TGS and FLEX.
3. Fonts must be the reference fonts, with the exact files from the archive, inside reference reproductions
   (`APEX_VISUAL_DNA.md` §5).
4. A4 production should follow the Directory precedent: the 816-wide design canvas at A4 aspect (816 × 1154), scaled
   0.9725, with content reflowed into the extra height (`PAGE_PROFILES.md`).
