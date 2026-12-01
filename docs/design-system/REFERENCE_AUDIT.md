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

**dc-runtime references (Directory, TGS, FLEX) were not re-rendered.** `support.js` loads React 18.3.1, ReactDOM and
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

- **Pages:** 27 (HTML).
- **Page families:** the same spotlight flow, condensed: cover, quick facts, eligibility, application, test result, money, personal costs, deposit, work program, essay, essay pattern, example, financial recommendation, interview, admitted students, pattern, majors, campus life, visa, mistakes, personal deadline, action plan, final checklist, in the end, closing.
- **Character:** card-dense. It uses `card` 81 times (`--navy` 19, `--muted` 16, `--roomy` 13, `--struck` 11), plus `stat` 17, `timeline` 10 steps, `compare` 12 and `route` 12.
- **PDF vs HTML:** **no approved PDF.** The render is clean (27 pages, no overflow, no network). It stays a structural reference until a PDF is supplied.

### 3.5 TGS 2027-28 Spotlight (`05-tgs-spotlight`)

- **Pages:** 23.
- **Page families:** spotlight-cover (with a 4-country tile row and route), not-a-trip, quick-facts (3×3 fact grid), what-they-look-for (numbered traits 01–04 with section bars), the-pattern (8-node flow), how-learning-works, eligibility, English, application stages (4 numbered stage blocks), APEX TAKE, the money ($94,050 hero), most-important-point, financial documents, essays, why-TGS, an-Egyptian-at-TGS (profile), common mistakes (6 cards), APEX TAKE, your plan (vertical timeline), before-you-submit checklist, in the end, closing.
- **Page size:** Letter.
- **Typography:** the engine origin; body 14.5–15 px in the inline styles; display numbers (money hero "$94,050" at 92 px with "$188,100" at 24 px; deadline "1" and "15").
- **Colours:** the widest inline use of the palette: `#12264d` ×293, `#e4e6ea` ×143, `#7d8593`, `#3a3f47`, `#a7adb6`, `#b9bfc9`, `#c4c6ca`, `#8b929d`, `#f3f5f8`, `#1c3766`, `#f4f6fa`, `#142a5c`, `#0b1838`.
- **Unique components:** money hero (outlined gradient numeral on a deep-navy panel, with a sub-line and a secondary amount); 4-country tile strip; trait card with a numbered navy tag; aid-flow (3 boxes with arrows).
- **Implementation:** React `DocPage` × 23 and `SectionBar` × 11. Everything else is inline-styled `div`s (885 `style=`).
- **PDF vs HTML:** not re-rendered (dc-runtime); page count matches.
- **Defects:** none visible in the PDF.

### 3.6 FLEX Global 2027-28 (`06-flex-global`)

- **Pages:** 28.
- **Page families:** spotlight-cover (with depart/return route), not-a-summer-camp, quick facts (5:00 PM deadline hero), age check (date-range bar), APEX TAKE, trait cards (Adaptability 01, Leadership 02, Independence 03, English 04), application format, send-it (email hero), inside-the-form (document checkboxes), application flow (6-node timeline), interviews, pre-departure, financial coverage ("Fully Funded" hero), personal extras, host family, essays, story bank, interview, Egyptian examples, be yourself, numbered key points, important, deadline, action plan (8 steps), final checklist, in the end, closing.
- **Typography / colours:** as TGS; uses `#070f26` (deepest navy) 22 times.
- **Unique components:** age-eligibility date bar; email hero; "Fully Funded" gradient headline; document checkbox list; 8-step action grid.
- **Implementation:** React `DocPage` × 28 and `SectionBar` × 12, with 911 inline styles.
- **PDF vs HTML:** not re-rendered; page count matches.

### 3.7 Template engine: component demo (`07-template-engine`)

- **Pages:** 10, one per component group: cover; typography + facts; statistics + deadline; numbered cards + APEX TAKE; important + keep-in-mind; timeline + process; checklist + comparison; financial aid; profiles + mistakes; closing.
- **Role:** the canonical component catalogue. `apex-document.css` (all tokens and about 40 components), `apex-document.js` (page chrome, numbering, config binding, auto-bidi, overflow guard), `master.html` (cover → content → closing), and `components/*.html` (16 snippets).
- **PDF vs HTML:** pixel-identical.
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
