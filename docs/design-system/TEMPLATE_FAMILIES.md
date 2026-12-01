# Template families

Status: draft for owner review, 2026-12-01. The families are grouped from evidence in `REFERENCE_AUDIT.md`. The
suggested taxonomy was tested against the references: "Comparison", "Report", "Competition Guide" and "Announcement"
have **no approved reference** and are not created. "Application / Interview Guide" and "Workbook" are one reference
(STAR), so they form one family.

| family | references | pages | paper of the approved PDF | direction |
|---|---|---|---|---|
| **F1 Opportunity Spotlight** | TGS (23), FLEX (28), Berea Guide (33), Berea Brief (27, no PDF); ALA (18, supplemental) | 23–33 | Letter | RTL |
| **F2 Skills Guide & Workbook** | STAR (38) | 38 | Letter | RTL |
| **F3 Directory** | Global Scholarships Directory (4) | 4 | **A4** | LTR |
| **F0 Shared chrome and components** | template engine / demo (10) | 10 | Letter | RTL |

F0 is not a deliverable family. It is the shared layer every family is built from.

---

## F0: shared page primitives (all families)

| primitive | source | notes |
|---|---|---|
| `page` (A4 or LETTER profile) | `.page` | fixed box, `overflow:hidden`, one per sheet |
| `cover-page` / `content-page` / `full-visual-page` | `.page.*` | content top 192 / 96 / 96 |
| page-body box | `.page-body` | absolute; 72 sides, 88 bottom |
| watermark | `apex-watermark` | reference PNG in reference mode; production waits for the official logo |
| cover logo | `apex-cover-logo` | the same rule |
| running header | `.running-header` | programme name and "APEX" |
| footer (peaks, strip, band, dome, robot) | `footer()` in `apex-document.js` | per page, inside the page |
| page number | `.page-number` | `NN / NN`, counted at compile time |
| overflow guard | `checkOverflow()` | becomes a compile/QA failure (geometry QA) |
| bidi isolation | `autoIsolate()` | moved into the compiler as a deterministic transform |
| config binding | `data-field` | replaced by the Document AST and Fact Locks |

## Shared-component map

The usage counts below are class occurrences in each source. TGS and FLEX implement the same components with
inline styles, so their usage was identified visually.

| component | engine class | STAR | Berea G | Berea B | TGS | FLEX | demo | families |
|---|---|---|---|---|---|---|---|---|
| kicker + page title | `.kicker` `.page-title` | 36 / 33 | 31 / 28 | 25 / 25 | ✓ | ✓ | 8 / 8 | F1 F2 |
| body / body-sm | `.body` `.body-sm` | 50 | 50 / 9 | 52 / 6 | ✓ | ✓ | 4 | F1 F2 |
| section bar | `.section-bar` | 4 | 7 | 15 | 11 (DS) | 12 (DS) | 8 | F1 F2 |
| chip / chips | `.chip` | 17 | 34 | 31 | ✓ | ✓ | 6 | F1 F2 |
| card (+ muted, navy, deep, silver, struck) | `.card` | — | 2 | 81 | ✓ | ✓ | 12 | F1 |
| facts grid | `.facts` `.fact` | — | 13 | 7 | ✓ | ✓ | 7 | F1 |
| stat (silver numeral) | `.stat` | — | ✓ | 17 | ✓ | ✓ | 3 | F1 |
| deadline card | `.deadline` | — | ✓ (hero) | ✓ | ✓ | ✓ | 2 | F1 |
| numbered cards / trait tags | `.numbered` | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | F1 F2 |
| APEX TAKE | `.apex-take` | 2 | 3 | ✓ | ✓ (2 pages) | ✓ | 2 | F1 F2 |
| IMPORTANT | `.important` | 3 | 2 | ✓ | ✓ | ✓ | ✓ | F1 F2 |
| keep in mind | `.keep-in-mind` | 5 | 4 | 8 | ✓ | ✓ | ✓ | F1 F2 |
| timeline (dots) | `.timeline` | — | ✓ | 10 | ✓ | ✓ | 5 | F1 |
| process / route | `.process` `.route` | 4 / — | — / 4 | 6 / 12 | ✓ | ✓ | 5 / 5 | F1 F2 |
| checklist | `.checklist` | 19 items | 11 | 22 | ✓ | ✓ | 5 | F1 F2 |
| comparison / compare-table | `.compare` `.compare-table` | — | 4 / 2 | 12 | ✓ | ✓ | 2 | F1 (F2 uses its own weak/strong) |
| mistakes grid | `.mistake` | 10 | 7 | 7 | ✓ | ✓ | 3 | F1 F2 |
| profile card | `.profile` | — | 2 | ✓ | ✓ | ✓ | ✓ | F1 |
| financial aid (hero-deep, covered, extras, aid-bars) | `.hero-deep` … | — | ✓ | 6 | ✓ | ✓ | ✓ | F1 |
| banner | `.banner` | — | 2 | 7 | ✓ | ✓ | — | F1 |
| quote box | `.quote-box` | 2 | ✓ | ✓ | ✓ | ✓ | ✓ | F1 F2 (cover) |
| silver rule | `.silver-rule` | 1 | ✓ | ✓ | ✓ | ✓ | ✓ | all |
| closing panel | `.closing-panel` | 1 | 1 | 1 | 1 | 1 | 1 | F1 F2 |

## Unique-component map

| component | only in | description |
|---|---|---|
| STAR letter tiles | F2 (STAR) | bordered square glyph tiles S/T/A/R, on navy and on white |
| "+ Reflection" tile | F2 | silver-gradient label tile with a plus |
| framework hero | F2 | navy grid panel with the letter-tile row and a caption |
| weak / stronger pair | F2 | two stacked examples labelled WEAK / STRONGER |
| ranking boxes 1-2-3 | F2 | three outlined boxes with large numerals |
| Story Bank matrix | F2 | navy header row (Reflection, R, A, T, S, situation) and 10 numbered rows |
| ruled worksheet | F2 | numbered prompts with 2–3 rule lines each; write-in page |
| chapter-numbered kicker | F2 | `NN · TITLE` sequence across the guide |
| cover legend strip | F2 | 5 letter tiles with labels at the cover foot |
| money hero | F1 (TGS, FLEX, Berea) | 92 px outlined gradient numeral on a deep panel, with a secondary amount |
| 100 % coverage tiles | F1 (Berea) | 2×2 deep-navy tiles with outlined "100%" |
| country / route strip | F1 (TGS, FLEX) | cover tile row (countries) or depart → return route |
| age-eligibility bar | F1 (FLEX) | date-range bar with two dates |
| admitted-student profile | F1 (Berea) | name, chips, story paragraph |
| visa step list | F1 (Berea, FLEX) | badge (F-1 / J-1) plus a numbered step list |
| directory entry | F3 | number with short rule, name (acronym vs full-name size), optional expansion |
| range indicator | F3 | `NN — NN / total` |
| centred cover title block | F3 | the only centred cover |

## Families in detail

### F1 Opportunity Spotlight
- **Page sequence (observed, stable across TGS, FLEX, Berea):**
  1. cover;
  2. what-it-is / not-a-X;
  3. quick facts;
  4. eligibility / age check;
  5. what they look for (traits);
  6. application format and stages;
  7. deadline hero;
  8. money / coverage and personal costs;
  9. essays and story bank;
  10. interviews;
  11. examples / profiles;
  12. common mistakes;
  13. APEX TAKE;
  14. action plan;
  15. final checklist;
  16. in the end;
  17. closing.
- **Pagination:** fixed pages; the author decides the page breaks, one idea per page. The closing page is always last and uses a full-visual page. When a section overflows, it is split into a continuation page with the same kicker; type is never shrunk.
- **Content model:**
  - programme meta: name, year, country, eyebrow, subtitle, deadline;
  - fact items with Fact Lock references (dates, money, eligibility);
  - stage lists, traits, documents checklist, mistakes, profiles;
  - APEX TAKE (opinion text, flagged as opinion);
  - the closing statement (2 lines).
- **RTL:** RTL pages with isolated English; money and dates as isolated Latin figures.
- **Print:** Letter (regression) / A4 (production); 23–33 pages.

### F2 Skills Guide & Workbook
- **Page sequence:**
  1. cover;
  2. before we start;
  3. framework;
  4. numbered chapters (explainer → anatomy → weak/strong);
  5. workbook pages (Story Bank, worksheets);
  6. mistakes recap;
  7. submission checklist;
  8. final word;
  9. closing.
- **Pagination:** chapter-per-page. Workbook pages are fixed forms: the number of rows and lines is a design constant per page, never derived from content.
- **Content model:**
  - chapters: number, kicker, title, body, panel type, examples (weak / stronger);
  - worksheet prompts;
  - story-bank row labels;
  - checklist items.
- **RTL:** as F1. Workbook pages must keep ruled lines writable (no content in the rule area).
- **Print:** Letter (regression) / A4 (production).

### F3 Directory
- **Pagination:** a fixed number of entries per page (10 on the cover page, 14 on continuation pages, in the approved A4 PDF). Entries never split. The range indicator is computed per page.
- **Content model:** an ordered list of entries (number, display name, optional expansion); a title, subtitle and eyebrow; the total.
- **Typography rule:** acronyms of up to about 6 letters use 26 / 32 with tracking .04em; full names use 20 / 28.
- **RTL:** none (LTR). If an Arabic directory is needed later, that is a new design, not a mirror.
- **Print:** A4 is the approved PDF. A Letter rendition exists only as an unapproved screen variant.

## Not families (excluded)
- ApexDocument flowing layout: negative evidence only (the footer spills).
- UWC practice page: an interactive web page.
