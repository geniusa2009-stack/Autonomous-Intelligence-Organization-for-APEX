# Editorial QA in the release pipeline (REPORT_ONLY)

Status, 2026-12-21: integrated. Editorial QA runs on every editorial release candidate in **REPORT_ONLY** mode. It
writes durable evidence bound to the candidate's exact bytes and **never blocks a release on its findings**.
BLOCKING exists, and is tested, but it is not enabled.

Code: `apex_one/qa/editorial/report.py` (modes, report, summary, evidence verification, release guard) ·
`apex_one/document/editorial/candidate.py` (the candidate flow and release decision) · `config/editorial_qa_profile.yaml`
(rules, severities, `operating_mode`) · tests: `tests/test_editorial_qa_release.py`.

## 1. Where QA sits in the release path

The governor job pipeline (`apex_one/core/governor/runner.py`, `apex_one/release`) is the only release path in
the repo, and it compiles with the legacy compiler. Before this phase the editorial renderer had no release path.
Production editorial rendering is refused until a VALID brand package and an approved brand typography profile
exist. So the integration has two parts:

1. **The editorial candidate flow** (`build_candidate`, CLI `apex-one editorial candidate`) runs the stages in this
   fixed order. A failing stage stops the flow, so QA never sees partially compiled content.

   | # | stage | what happens |
   |---|---|---|
   | 1 | content validation | YAML parse + the family's schema (`validate_guide` / `validate_docpage`); the exact bytes are kept as `content.yaml` |
   | 2 | field binding | template-engine `document.fields` validated (an unresolvable `data-field` also fails here during compile) |
   | 3 | compile | `build_guide_html` / `build_docpage_html`, the same calls the reference reproductions make → `final.html` |
   | 4 | render | `render_html_to_pdf` (offline Chromium, vector) → `final.pdf`, `render_mode.json` |
   | 5 | analysis | geometry, style audit, Chromium rendered-font audit → `qa/` |
   | 6 | editorial QA | `editorial_qa_report.json` + `editorial_qa_summary.md` (skipped in OFF) |
   | 7 | release evidence | `candidate.json`: identity, hashes, the stage record |
   | 8 | release decision | `release_check.json`: candidate problems, editorial QA, production gates, overall |

2. **The existing release-side guards read the same workspace.** `editorial_qa_problems(job_dir)` is called from
   `JobRunner.h_release_candidate` (release blockers) and from `approval_binding_problems`, which `release verify`
   and `export_final` use, right beside `render_mode_problems`. It only concerns a workspace with a `candidate.json`
   of kind `apex.editorial_candidate`. Every legacy job returns `[]` and is unaffected.

The candidate flow calls the renderers exactly as the reproductions do. All 11 reference builds and the Directory
rebuild byte-identical, and legacy A4 is unchanged (13 pages; html `9c190b6c64d081b6`, metrics `4b0c75cfa6658d27`).

## 2. Operating modes

`config/editorial_qa_profile.yaml` → `operating_mode` (default **REPORT_ONLY**). A per-run override is available
(`--qa-mode`, `qa_mode=`).

| mode | QA runs | findings | missing / stale evidence |
|---|---|---|---|
| OFF | no | none | not required |
| **REPORT_ONLY** | yes, fully | recorded with their real result; **never** block | a release problem |
| BLOCKING (not enabled) | yes | findings of a `blocking_severities` severity block | a release problem |

Every report records its mode in `qa.mode` and `disposition.mode`. Evidence written in one mode is not evidence
for another: changing the mode makes old reports STALE.

**Why REPORT_ONLY first.** The profile was derived from seven approved references, and its rules were tuned on
them. No independent document has been through it yet. A blocking rule that misfires on the first real opportunity
would block a correct document, and the owner would learn about the rule from a false stop. REPORT_ONLY collects
the evidence of a real run first, and that review decides whether blocking is safe.

## 3. Severity model

Severities are defined centrally in `severity_model`. Each rule names one.

| severity | meaning | rules | would block in BLOCKING |
|---|---|---|---|
| critical | release safety | colors, gradients, body_text (< 14 px running text), page_integrity (footer/robot/overflow), fonts, text_integrity `word_order` / `run_order` | **yes** (`blocking_severities: [critical]`) |
| critical, report only | text or graphics lost in another PDF engine | renderer_compatibility `text_obscured` / `text_missing` / `text_clipped` / `missing_graphic` | no: the rule itself is `operating_mode: REPORT_ONLY` |
| major | visible design-system violation | corner_radius, box_shadow, text_integrity `token_order` / `detached_punctuation` / `bracket_pair` / `split_row` in columns, renderer_compatibility `unexpected_fill` / `divergence` | no |
| minor | heuristic signal with known limits | card_density (semantic, limit 16), text_integrity `split_row` on one line | no |
| informational | measurement only | none yet | no |

Each finding carries `would_block_in_blocking_mode`. Results: critical and major findings are **FAIL**, minor is
WARN, informational is INFO. In REPORT_ONLY a FAIL stays FAIL; only the *disposition* reads
`NON-BLOCKING — REPORT ONLY`.

## 4. The report (`editorial_qa_report.json`, schema `apex.editorial_qa_report` v2)

| section | contents |
|---|---|
| `qa` | mode; profile path, **sha256 of the exact profile bytes**, schema version, status; severity model; blocking severities; `rules_evaluated` (rule, severity, threshold); `rules_not_evaluated` (raster, contrast, with reasons); `contrast: {status: candidate_only, enforced: false}` |
| `candidate` | document id, family, revision (`revision` field or the content hash prefix), render mode, page profile, page count, `content_sha256`, `compiled_html_sha256`, `pdf_sha256` |
| `renderer` | engine, Chromium revision (number only, never a path), Playwright, Python, scaling method |
| `measurements` | per page: semantic density + the class / geometry legacy counts + the `density` breakdown, small running text, footers, robots, overflow; fonts observed vs allowed; geometry summary; network (blocked requests) |
| `renderer_compatibility` | baseline renderer, one row per comparison renderer (version, pages checked, differing pages, serious findings, tolerated differences), soft masks in the PDF, digest of `qa/renderer_compatibility.json` (section 11) |
| `findings` | id, rule, check, severity, page, **measured**, **threshold**, message, result, would_block_in_blocking_mode |
| `summary` | counts per severity, result PASS / WARN / FAIL |
| `disposition` | mode, QA result, blocks_release, release_effect, blocking findings (BLOCKING only) |
| `binding` | sha256 over the canonical JSON of everything else: an edited report is detected |

The report has no timestamp, because existing evidence (`render_env`, `quality_report.json`) records none per
render. Its content is deterministic: two renders of the same content give the same report except
`candidate.pdf_sha256`, and therefore `binding.digest`, because Chromium writes a creation date into every PDF
(`strip_per_render()`). The `renderer` fields describe the machine, so they differ across machines.

**Inspect it:**

```bash
.venv/bin/python -m json.tool <candidate>/editorial_qa_report.json
```

```bash
cat <candidate>/editorial_qa_summary.md
```

The summary is generated only from the report, so the two cannot disagree (a test enforces it). It holds the mode,
the disposition, PASS/WARN/FAIL with counts, the identity hashes, density, fonts, overflow and network, a findings
table with measured value and threshold, and what is not enforced.

## 5. Candidate identity and stale evidence

`verify_evidence(candidate_dir)` recomputes everything and returns VALID, STALE (with reasons), MISSING or
NOT_REQUIRED (OFF). Evidence is STALE if any of these changed after QA:

- `content.yaml`, `final.html` or `final.pdf`, compared with the hashes in the report;
- the QA profile bytes, including a comment-only edit, which counts as a new profile;
- the operating mode;
- `qa/renderer_compatibility.json`: missing, edited, or not the file whose digest the report holds;
- the report itself (binding digest).

A report copied from another candidate fails on all three file hashes. STALE or MISSING evidence is a release
problem in every mode except OFF. It shows in `release_check.json`, `apex-one release check --candidate`,
`h_release_candidate`, `release verify` and `export_final`. The fix is to regenerate the candidate. A report is
never edited.

## 6. Release decision: three separate reasons

```
Editorial QA:
* mode: REPORT_ONLY
* profile: <sha256 prefix>
* findings: 0 critical / 0 major / 0 minor (PASS)
* candidate evidence: VALID
* blocking: NO

Production gates:
* brand assets: NO
* authorized approver: NO
* real opportunity: NO

Overall:
BLOCKED
```

Candidate problems (reference mode, failed stage, secrets), editorial QA, and the production gates
(`BRAND_ASSETS_VALIDATED`, `AUTHORIZED_APPROVER_CONFIGURED`, `REAL_OPPORTUNITY_VALIDATED`, read from the live
maturity probe that `apex-one release check` uses) are reported separately. Any one of them blocks. QA can never
set a gate. A reference-mode candidate is blocked by `render_mode_problems` even with clean QA and every gate YES,
and rewriting `render_mode.json` does not unlock it, because the HTML and PDF stamps remain. A production-mode
candidate is refused at compile (`ProductionBrandUnavailable`), before any QA, until the brand package is VALID.
Reference assets cannot satisfy it.

## 7. Moving to BLOCKING (not done)

Required, in order:

1. at least one **independent real-opportunity** document through `apex-one editorial candidate`;
2. a review of its findings: each finding is a true defect, or the rule is fixed with evidence (never by raising
   a threshold to fit);
3. **owner approval**.

Then set `operating_mode: BLOCKING`. That changes the profile hash, so every earlier report goes STALE and has to
be regenerated. After the switch, critical findings block. Major and minor findings still only report, unless
`blocking_severities` is changed too, which is a separate decision. The semantic-density rule stays minor.

## 8. Known limits that matter for a real document

- **Density** (KNOWN_ISSUES #40): the semantic count is a geometry heuristic. Chips are defined by size, so a short
  one-line card can count as a chip. Repeated structures need at least 3 siblings. The limit of 16 was fixed
  before the model was redesigned and has not been tuned since. That is why it is minor.
- **Contrast is not enforced.** Measuring it properly needs alpha compositing, the rendered background (gradients,
  images), gradient text, an exemption for decorative text, and enforcement on running text only. The profile keeps
  contrast as a `candidate_rules` entry, and the report states `enforced: false`. A contrast rule needs its own
  evidence phase.
- **raster** is declared but not measured. The renderer prints HTML to a vector PDF.
- Content must use one of the two existing schemas: a template-engine guide or a DocPage. New page variants or
  components still need code.

## 9. The first independent real-opportunity validation

Prepare one content YAML, without editing source:

1. Copy the reproduced document closest to the opportunity's structure as a starting point: an engine guide
   (`apex_one/document/editorial/content/berea_brief.yaml`, `engine_demo.yaml`) or a DocPage (`tgs_spotlight.yaml`,
   `flex_global.yaml`).
2. Put it under `artifacts/candidates/` (gitignored, so a real opportunity's data and PDFs are never committed by accident), e.g. `artifacts/candidates/<opportunity>.yaml`.
3. Replace the text, the `document.fields` / `document` metadata and the `id` with the real opportunity's facts.
4. Set `revision:` if you want a human revision label; otherwise the content hash is used.

Then run:

```bash
.venv/bin/apex-one editorial candidate artifacts/candidates/<opportunity>.yaml --out artifacts/candidates/<opportunity> --page LETTER
```

```bash
.venv/bin/apex-one release check --candidate artifacts/candidates/<opportunity>
```

The output is `final.pdf`, `editorial_qa_report.json`, `editorial_qa_summary.md`, `candidate.json` and
`release_check.json`. The candidate renders in reference mode (`--render-mode reference`, the default), because
production rendering is refused until the brand package exists. The candidate is therefore never releasable, and the
decision is BLOCKED for that reason and for the three gates. The point of the run is the QA evidence. Review every
finding before any decision about BLOCKING, and do not tune the semantic model against another approved reference.

## 10. Result of the first independent run, and the text-integrity rule (2026-12-21)

The first run (AFS Global STEM Academies 2027, 14 Letter pages) reported 0 findings while three pages were visibly
corrupted: "São Paulo" was drawn as "PauloãS o", and mixed Arabic / English rows in `covered__item` and
`extras__item` were split into columns. Both were shared-engine defects, and no rule measured text.

**Engine fixes** (`apex_one/document/editorial/bidi.py`):

- Latin letters are the Unicode Latin script (derived from `unicodedata`), not `[A-Za-z]`. Combining marks continue a
  word. Text is never normalised.
- Guide documents compile in one of two text layouts. `COHERENT` keeps the running text of a flex / grid row in one
  `<span class="ed-row-text">` and never isolates half of a bracket pair. `APPROVED_ENGINE` is the approved engine's
  output, and applies only to content whose `source` records the approved archive, sha256 and reference folder.
  A release candidate compiles `COHERENT` unless its content file is, byte for byte, the committed content of an
  approved reference. An edited copy of a reference is a new document. `candidate.json` records `text_layout`.
- `COHERENT` isolates semantic left-to-right tokens whole (`semantic_tokens.py`, 2026-12-22): dates with an English
  month name, AM/PM and zoned times, ranges, percentages, currency and plus-signed amounts, and digit-letter compounds
  (`3D`). Plain numbers (`2027`, `1,000`, `10:30`, `24/7`, `10/01/2027`), a number before an Arabic word (`13 مارس`)
  and Arabic-Indic digits are not tokens: they already keep their order.

**The `text_integrity` rule** compares logical text with the glyph boxes Chromium laid out
(`text_integrity.js`, read-only, stored as `qa/text_integrity.json`):

| signal | fires when | severity |
|---|---|---|
| `word_order` | the letters of one Latin or Arabic word are not drawn in its script's direction | critical |
| `run_order` | Arabic runs of one right-to-left paragraph are drawn out of logical order | critical |
| `token_order` | the glyphs of one semantic token are not drawn left to right in source order ("17.5–15") | major |
| `detached_punctuation` | punctuation is more than 0.75 em from the run it is written against | major |
| `bracket_pair` | a bracket pair does not enclose its own content | major |
| `split_row` | one row's text is laid out as several flex / grid items | major in columns, minor on one line |

**Evidence.** The rule reports 26 findings (1 critical, 15 major, 10 minor) on the first AFS render and 0 on the
re-render of the same YAML. Each signal has a synthetic failing fixture, and a page of legitimate mixed text reports
nothing (`tests/test_editorial_text_integrity.py`).

**Approved references.** STAR, the Berea Guide and the Directory have 0 findings. Defects in the approved sources
themselves are reported. Split rows: Berea Brief 4 minor, TGS 2 major and 4 minor, FLEX 1 minor. Values drawn in
reverse (`token_order`, major): TGS 9, FLEX 10, Berea Brief 1, engine demo 1. The
reproductions keep them, because they must match the approved PDFs. None is critical.

**One grammar.** The compiler and the audit use the same token pattern (`semantic_tokens.py`), so they agree about what
a token is. A value outside that grammar is neither isolated nor reported (limits: KNOWN_ISSUES #46). DocPage content is
audited, but not repaired: it isolates its own runs.

## 11. Renderer compatibility (2026-12-22)

The second independent run (Phillips Exeter, 18 pages) passed every automated rule, but Apple Preview showed solid
silver boxes over the cover year, two amounts and the closing line. Every raster QA had looked at came from Chromium
or MuPDF, which draw these PDFs correctly.

**Root cause.** For `background-clip:text`, Chromium writes the gradient as a full rectangle painted twice through
alpha soft masks (`/SMask /S /Alpha`): once through an opaque mask inverted by `/TR {1 exch sub}`, which should
paint nothing, and once through a mask that holds the glyphs. The selectable text is a third, invisible copy. PDFKit
evaluates a soft mask only over the page's width and height counted in the mask's own units. Chromium prints under a
0.24 scale, so on a Letter page the mask ends 147 pt right of and 190 pt below the corner of the element. Past that
point the mask reads as 0: the inverted pass paints a solid box, and the glyph pass paints nothing. This was
reproduced with single-operator patches and minimal PDFs. Removing the inverted pass alone would hide the box and lose
the text, so the PDF is not patched.

A second PDFKit defect: a gradient over a background colour with rounded corners is written as a form group, and
PDFKit misplaces the gradient inside it. The silver chip loses its dark band; the text stays readable.

**Fix, new documents only** (`apex_one/document/editorial/pdf_safe.py`). It uses the existing `COHERENT` /
`APPROVED_ENGINE` boundary (`text_layout.py`, shared by both compilers), for guides and DocPages. Gradient text becomes solid palette silver (`#dfe2e6` on navy,
`#8b929d` on white), so the PDF has no soft mask, and the text is drawn once, visibly. A background colour hidden under
an opaque gradient is dropped. Approved reproductions keep their bytes. `candidate.json` records `silver_text`.

**The rule** (`apex_one/qa/editorial/renderer_compat.py`). It compares Chromium's picture of `final.html` with
`final.pdf` rendered by PDFKit (called programmatically, macOS only) and by MuPDF as a control, at 144 dpi. Without
PDFKit the rule is listed in `rules_not_evaluated`, never as passed.

| finding | fires when | severity |
|---|---|---|
| `text_obscured` | at least 35 % of the background beside the glyphs of a line-height window is covered | critical |
| `text_missing` / `text_clipped` | at least 85 % of a fragment's ink, or 35 % of one window's ink, is gone | critical |
| `missing_graphic` | a drawn region is plain page in the PDF | critical |
| `unexpected_fill` | a plain region is filled in the PDF | major |
| `divergence` | both show something, materially different; or the page size differs | major |

Text is judged window by window, so one covered word counts even when the page barely changes. Elsewhere a pixel is
explained if it is within 40 grey levels of the other raster's 5 x 5 neighbourhood, and a finding needs 6 connected
12 px cells. Glyph anti-aliasing, sub-pixel shifts, faint shadows, gradient interpolation and hairlines stay below
that, and are only counted as tolerated differences. The report holds no path and no timestamp; its digest covers
everything else, including the renderer versions, so another macOS or MuPDF version gives another digest.

**Evidence.** Exeter before: pages 1, 6, 14, 18; after: none. AFS before: 1, 7, 14; after: none. MuPDF: none in any
run. 12 negative and 7 legitimate controls run in both engines (`tests/test_editorial_renderer_compat.py`).

**Known legacy findings (PDFKit, Letter).** The approved references keep gradient text and are not rewritten:

| reference | pages |
|---|---|
| STAR | 1, 15, 19, 21, 27, 38 |
| Berea Guide | 1, 2, 4, 9, 11, 13, 15, 18, 19, 21, 26, 27, 33 |
| Berea Brief | 1, 2, 7, 9, 10, 12, 20, 23, 26, 27 |
| TGS | 1, 12, 13, 23 |
| FLEX | 1, 4, 14, 22, 24, 28 |
| Engine demo | 1, 8, 10 |
| Directory (A4) | none |

**Limits.** Grey rasters do not see a pure hue change of equal lightness. Text with too little contrast to measure is
counted as `unjudged`, not as passed. Only PDFKit and MuPDF are compared, not Acrobat, Chrome's viewer or a printer.

## 12. Hidden text (2026-12-26)

`page_integrity` also fails when text is cut off by a box that clips it. `geometry.js` compares every text line in the
page body with each clipping ancestor and records the worst cut per box as `hiddenText` (box class, px, start of the
text). Cuts of 2 px or less, `aria-hidden` text and shapes without text are ignored. The report lists the pages under
`measurements.geometry.hidden_text_pages`. Tests: `tests/test_editorial_hidden_content.py`. Background: KNOWN_ISSUES 48.
