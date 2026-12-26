# Decisions

Each entry below was adopted and is implemented in this repository. Proposed but **not adopted** items are listed at
the end, so the local session does not mistake them for settled decisions.

---

**Decision:** Every printed page is a real A4 container: `<section class="page">` at 210 × 297 mm, with
`overflow:hidden` and a page break after it.
**Reason:** Pagination must be decided by the layout, never by the browser's flow. One HTML section is one PDF page,
so geometry QA can measure each page exactly.
**Alternatives considered:** flowing HTML paginated by the print engine; CSS paged-media regions.
**Why rejected:** flow pagination splits blocks unpredictably across pages and makes page-level QA impossible.
**Files affected:** `apex_one/document/compiler/styles.py` (`.page`), `apex_one/document/compiler/compiler.py`
(`compile_page`), `apex_one/qa/print/__init__.py` (A4 size, page count).
**Current status:** implemented and tested.

**Decision:** Every footer (robot mark, "APEX", page number) is rendered *inside* its own page section, positioned
within that page.
**Reason:** A footer can then never split from its page or drift onto the next.
**Alternatives considered:** print-engine running footers (`@page` margin boxes).
**Why rejected:** Chromium support for margin boxes is limited, and they escape DOM-based QA.
**Files affected:** `apex_one/document/compiler/compiler.py` (footer ~line 237), `styles.py` (`.page-footer`).
**Current status:** implemented. The robot is still the placeholder until the official brand is imported.

**Decision:** PDF output is produced by headless Chromium (Playwright `page.pdf`, A4, `prefer_css_page_size`) as
**vector** output. Pages are never rasterized into images. WeasyPrint is only an optional fallback.
**Reason:** extractable text, embedded fonts, crisp print output, and one engine for both screenshots and the PDF.
**Alternatives considered:** WeasyPrint as primary; rasterized page images.
**Why rejected:** WeasyPrint's CSS support is narrower; raster PDFs lose text, accessibility and print quality.
**Files affected:** `apex_one/vision/render/renderer.py`, `apex_one/qa/print/__init__.py` (fonts embedded, text
extractable).
**Current status:** implemented and tested.

**Decision:** Content is separated from design. The Document AST carries semantics and Fact Locks; the design genome
and genes carry the look; the compiler joins them.
**Reason:** The same content can be laid out many ways, and facts can never be edited by design code or by models.
**Alternatives considered:** hand-written HTML per guide.
**Why rejected:** not reusable, and not verifiable against locked facts.
**Files affected:** `apex_one/document/ast/`, `apex_one/design/genome/`, `config/apex_brand.yaml`,
`apex_one/document/compiler/`.
**Current status:** implemented.

**Decision:** No generic dashboard or card aesthetic. The genome forbids gradients, glassmorphism, box shadows,
more than 2 card-like boxes per page, border radius above 4 px, and emoji icons.
**Reason:** APEX guides are editorial documents, not app dashboards.
**Files affected:** `config/apex_brand.yaml` (`invariants.forbidden`), `apex_one/qa/brand/`.
**Current status:** implemented as QA rules.

**Decision:** The native deterministic design engine is primary on every page type. A model-written page could
replace it only if it beats native with no safety loss **and** its run-to-run stability has been measured.
**Reason:** measured model pages lost on RTL, overflow and text fidelity (APEX_DESIGN_BENCH.md).
**Alternatives considered:** let LLMs write page HTML.
**Why rejected:** they lost on safety metrics; one sample has no measured stability.
**Files affected:** `apex_one/lab/final_reports.py`, `apex_one/lab/benchmarks/page_compare.py`.
**Current status:** KEEP NATIVE everywhere.

**Decision:** APEX and APEX MUN are **separate visual identities**. APEX ONE uses only official APEX master-brand
assets. No APEX MUN logo, emblem, typography or colour may be used. The fonts used by `apex-certificates` are not
assumed to be APEX fonts.
**Reason:** the owner's explicit instruction (2026-11-30).
**Files affected:** `docs/brand-intake/ASSET_INVENTORY.md`, `CLAUDE.md`.
**Current status:** adopted. The brand search excluded `apex-mun`.

**Decision:** The brand package is accepted only through the contract. That means:
- SVG-only logos and mascot; real font files with licence evidence; confirmed colours; usage rules;
- a strict manifest (no duplicate keys, version 1, no template markers);
- a per-file SHA-256 checksum for every file;
- a staged install that re-checks everything after copying;
- `brand doctor`, which runs exactly the importer's rules.

Placeholders, redrawn logos and inferred assets are never accepted.
**Reason:** no FINAL artifact may carry unapproved branding.
**Files affected:** `apex_one/release/assets.py`, `config/asset_contract.yaml`, `BRAND_PACKAGE_INTAKE.md`,
`docs/brand-intake/`.
**Current status:** implemented and tested. No official assets yet.

**Decision:** A release needs a token-authenticated approver. The approval binds identity, job, timestamp,
`final.pdf`/`final.html` SHA-256, decision and comment in a hash-chained ledger. Approving bytes the approver did not
review is refused, and FINAL is refused if the artifact changes after approval.
**Files affected:** `apex_one/core/auth.py`, `apex_one/core/governor/runner.py`, `apex_one/release/__init__.py`.
**Current status:** implemented and tested. No real approver yet.

**Decision:** Production acceptance is a machine-readable rule. PRODUCTION_READY = YES only when brand,
approver, real opportunity, load, offline pipeline and local routing are all YES. Experimental items (Gemini,
GraphicDesignBench expansion, larger models, remote providers) never block a release.
**Files affected:** `config/production_acceptance.yaml`, `apex_one/lab/blockers.py`; command `apex-one release check`.
**Current status:** implemented.

**Decision:** The validated system is frozen as `APEX_ONE_OFFLINE_VALIDATED_BASELINE`. Routing, memory-policy and
acceptance changes need new evidence and a deliberate, reasoned baseline update.
**Files affected:** `apex_one/release/baseline.py`, `docs/evidence/APEX_ONE_OFFLINE_VALIDATED_BASELINE.json`.
**Current status:** UNCHANGED.

**Decision:** Acceptance evidence must live in committed `docs/evidence/`, not only in gitignored `artifacts/`.
**Reason:** a container rebuild deleted `artifacts/bench/`, and the release check silently changed as a result.
**Files affected:** `apex_one/lab/blockers.py`, `apex_one/lab/reports.py`, `docs/evidence/load_test_report.json`
(labelled transcription).
**Current status:** fixed.

**Decision:** Reports are not regenerated in an environment that lacks the measured artifacts. A pending record
explains why, and it is cleared only by a real regeneration.
**Files affected:** `docs/evidence/REPORT_REGENERATION_PENDING.json`, `tests/test_report_consistency.py`.
**Current status:** pending (KNOWN_ISSUES.md #2).

**Decision:** Critical dates are computed deterministically; models may never compute them. Facts are locked from
≥ 2 sources or human confirmation.
**Files affected:** `apex_one/core/dates.py`, `apex_one/research/verification/`.
**Current status:** implemented.

**Decision:** $0 compute only. Paid APIs are never used, and infrastructure failures are never scored as quality zero.
**Files affected:** `apex_one/compute/firewall/`, `apex_one/compute/local/supervisor.py`.
**Current status:** implemented.

---

## Design-system decisions adopted in the local session (2026-12-01)

The owner decided these after the reference audit (`docs/design-system/REFERENCE_AUDIT.md`).

**Decision:** ADOPTED. Extend the existing Python 3.13 + HTML/CSS + Playwright/Chromium renderer for the APEX Editorial
Design System. No React/TypeScript layer is added unless a later reference proves a concrete capability gap.
**Evidence:**
- The strongest references (STAR, Berea Guide, Berea Brief, the template engine) are plain HTML/CSS plus about 9 KB of
  vanilla JS.
- Rendered offline in Chromium, they reproduce their approved PDFs pixel-for-pixel (0 changed pixels at 150 dpi;
  REFERENCE_AUDIT.md §1).
- They use one fixed `section.page` per sheet, the model APEX ONE already uses.
- The React (`.dc.html`) references need Claude Design's runtime, which loads React/ReactDOM/Babel from unpkg.com at
  run time.
- The React flowing layout (ApexDocument) is the one export with the footer/robot spill.
**Why:**
- deterministic offline output;
- the fixed page containers already prevent the spill;
- the approval, QA, fact-lock and release systems stay integrated.
**Alternatives considered:** a React + TypeScript renderer called from Python; vendoring the Claude Design runtime.
**Why rejected:**
- no capability gap was found; every component is static HTML/CSS;
- the runtime is CDN-dependent and non-deterministic;
- a second stack would duplicate the A4 model, PDF path and QA.
**Impact:**
- The editorial templates are built in `apex_one/document/` as an editorial layer beside the legacy genome.
- The engine's JS duties (page chrome, numbering, bidi isolation, overflow guard) move into the Python compiler.
**Migration cost:** low. The CSS is ported; no new toolchain.
**Testing impact:** adds reference visual-regression tests; the existing suite is unchanged.
**Current status:** adopted; implementation not started (awaiting owner review of the audit).

**Decision:** ADOPTED. Page profiles. A4 is the production default; LETTER is supported for reference reproduction and
for explicit, approved requests. Letter pages are never stretched to A4. The A4 hard-coding becomes a validated
page-size setting, not a removal.
**Evidence:**
- 6 of the 7 approved PDFs are Letter.
- The approved A4 Directory is the 816-px design canvas made A4-proportioned (816 × 1154) and scaled 0.9727: margin
  72 → 70 px, 26 → 25.28 px type, 13.44 → 13.07 px footer band (PAGE_PROFILES.md §1).
**Why:**
- A4 is the APEX production paper.
- Regression must compare at the reference's own size.
- Uniform scaling of a taller canvas preserves hierarchy, proportions, whitespace character, typographic
  relationships and chrome, while the extra height allows intentional reflow.
**Alternatives considered:** Letter everywhere; A4 by stretching Letter; a separate hand-made A4 design per template.
**Why rejected:**
- Letter contradicts the production decision.
- Stretching distorts proportions.
- Hand-made A4 variants double the design surface with no approved precedent.
**Impact:**
- `config/page_profiles.yaml` plus a validated loader.
- `styles.py`, `renderer.py`, `qa/print` and geometry QA read the job's profile.
- A `page_profile` field on the document.
**Migration cost:** small. Three hard-coded sites become lookups; legacy A4 output must stay byte-identical.
**Testing impact:**
- profile validation tests;
- per-profile print QA;
- a legacy byte-identity test;
- Letter reference regressions and an A4 Directory regression.
**Current status:** adopted; design in `docs/design-system/PAGE_PROFILES.md`. The scaling mechanism needs a spike
(acceptance: reproduce the A4 Directory).

**Decision:** ADOPTED. Reference fidelity and production brand validation are separate concerns.
- The reference PNG logo (`assets/apex-logo.png` in the archive) is a **visual reference only**, used unchanged and
  only in `reference` render mode for regression. It is not traced, not wrapped in SVG, and not replaced by an
  invented vector.
- The production brand contract is unchanged (SVG only). `BRAND_ASSETS_VALIDATED` stays NO until the official vector
  logo is imported.
- Reference-mode artifacts are stamped and refused by the release gate.
**Evidence:** the logo exists only as a 216 KB PNG; the brand contract requires SVG.
**Why:** match the approved designs exactly without letting a reference asset into a FINAL artifact.
**Alternatives considered:** accept the PNG as the brand logo; auto-trace it to SVG.
**Why rejected:** the owner did not confirm it as the master asset; tracing invents geometry.
**Impact:** a `render_mode` (`reference` | `production`) on renders; release refuses `reference`.
**Migration cost:** small.
**Testing impact:** a test that the release gate refuses reference-mode output.
**Current status:** adopted; not implemented.

**Decision:** ADOPTED. Two typography concepts.
- **Reference typography:** the fonts required to reproduce a specific approved design. Today this is DejaVu Sans
  400/700 + Noto Naskh Arabic variable 400–700, the exact files from the archive. Metrics are preserved and IBM Plex
  or Readex are never silently substituted.
- **Brand typography:** the fonts formally approved for general APEX production. This is **undecided**; the legacy
  candidates (IBM Plex Sans Arabic / Readex Pro / IBM Plex Mono) are not promoted, and DejaVu/Noto are not promoted.
**Evidence:** every approved PDF embeds DejaVu Sans (Type0) and Noto Naskh Arabic (Type3, because the font is variable).
**Why:** substitution changes line breaks and pagination; promotion needs an explicit brand decision.
**Impact:**
- Each editorial template declares its reference typography.
- Production records which typography it used.
- A future brand font becomes a new typography profile with its own baselines.
**Migration cost:** none now.
**Testing impact:** the regression harness asserts the embedded font families per reference.
**Current status:** adopted.

**Decision:** ADOPTED. A new editorial token layer is derived from the approved references:
- navy `#12264D` and the deep-navy gradient family;
- silver and neutral greys;
- white;
- no gold or yellow.

The legacy genome (`config/apex_brand.yaml`, including `signal #C8A75A`) is **not** deleted or mutated. It stays
isolated to legacy output until migration is complete. The gold signal is never used in reference-derived templates.
**Evidence:** a full colour inventory of the 7 sources (APEX_VISUAL_DNA.md §1) finds only navy, blue-grey, silver and
white; the engine README forbids gold.
**Why:** the references are the approved visual source; mutating the genome would change validated legacy output and
the baseline.
**Impact:**
- An editorial token file (for example `config/editorial_tokens.yaml` or CSS).
- The editorial layer needs its own reference-derived brand QA profile, because the legacy rules (no gradients, at most
  2 cards per page) reject every approved reference. **That QA profile is an open owner decision**; the legacy rules
  are not weakened.
**Migration cost:** none for legacy.
**Testing impact:** a token test that the editorial layer contains no gold or yellow.
**Current status:** adopted; tokens not yet implemented.

**Decision:** ADOPTED. References are registered under `references/` (manifest schema 2):
- **one** shared, unchanged project archive in `references/00-claude-design-project/project.zip`;
- one folder per approved design, `01-…` to `07-…`, each with its unchanged `reference.pdf`.

Berea Brief has no PDF (`approved_no_pdf`). ALA is supplemental. ApexDocument is negative evidence. UWC is excluded.
**Evidence:**
- All 8 project zips on the owner's machine have identical contents.
- Every design is a file inside the one archive.
**Why:** storing the 7 MB archive once avoids seven identical copies.
**Alternatives considered:** a copy of `project.zip` per folder (the earlier README layout).
**Why rejected:** 49 MB of duplicates with no information gain.
**Impact:** `references/README.md` describes the layout. All files are read-only locally.
**Current status:** done.

**Decision:** ADOPTED. Local-environment portability fixes (narrow, not design changes).
- `find_chromium()` also searches the per-user Playwright cache (macOS `~/Library/Caches/ms-playwright`, Linux
  `~/.cache/ms-playwright`). `APEX_CHROMIUM_PATH` and `PLAYWRIGHT_BROWSERS_PATH` keep priority, `/opt/pw-browsers` is
  still searched first, and the newest revision is chosen numerically.
- The optional WeasyPrint fallback test skips with a clear reason when Pango/GObject are absent; WeasyPrint raises
  OSError, not ImportError.
- The primary Chromium path is unchanged.
**Files affected:** `apex_one/compute/hardware.py`, `tests/conftest.py`, `tests/test_render_qa.py`,
`tests/test_hardware_portability.py` (7 tests), `docs/evidence/REPORT_REGENERATION_PENDING.json`.
**Current status:** done; tests pass.

**Decision:** ADOPTED. Editorial pages reach the paper through CSS `zoom: <render_scale>` on the design canvas, not
`transform: scale()`.
**Evidence (measured; PAGE_PROFILE_SPIKE.md):**
- Zoom reproduces the approved A4 Directory with 0 differing pixels at 72, 150 and 300 dpi, identical text
  positions (0.000 px), line breaks, fonts, images and vector paths.
- Transform gives about 0.6–1.0 % of pixels above 32/255, word shifts up to 1.15 px, and 16 extra soft-mask images.
- The reference itself used `zoom: 0.97267`, height 1154.
**Why:** exact reproduction with the least machinery; DOM geometry is directly physical.
**Alternatives considered:** transform inside a clipping sheet.
**Why rejected:** measurable drift and extra raster masks.
**Impact:** `apex_one/document/editorial/components.py` (`editorial_css`). Legacy output is untouched (still `210mm × 297mm`
sections at scale 1).
**Testing impact:**
- `tests/test_editorial_directory.py`: visual regression (tolerance 0.05 % of pixels above 32/255, fixed, never
  auto-updated), a negative control, footer/robot geometry, 47-entry integrity, and a font-load gate.
- The legacy regression was verified before and after.
**Current status:** adopted; implemented for the Directory spike.

**Decision:** ADOPTED. Template-engine guides (STAR, then the Opportunity Spotlights) are compiled ahead of time.
- The engine's runtime JavaScript (page chrome, numbering, bidi isolation) is ported to Python
  (`engine_chrome.py`, `bidi.py`).
- The approved engine stylesheet is used verbatim, minus its `@font-face` rules.
- Content lives in structured YAML blocks, with layout overrides kept in a separate `layout` field.
**Evidence:**
- STAR Letter is reproduced with 0 differing pixels at 150 and 300 dpi.
- At 72 dpi one page differs: 105 pixels on page 38, a Skia m152 vs m159 rasterisation difference.
- Compiled bidi equals the engine's own JS on all 38 pages.
**Why:**
- The output is deterministic and inspectable HTML, and no reference JS runs at render time.
- The same engine serves the remaining template-engine references.
**Alternatives considered:** running the reference `apex-document.js` at render time.
**Why rejected:** it would execute reference implementation code in production rendering, and the DOM would no longer
be final before QA.
**Current status:** adopted for STAR (Letter + A4).

**Decision:** ADOPTED. Components are extracted only where a pattern repeats.
- Typed blocks must render DOM-equivalent markup (enforced by the migration and by
  `test_star_content_reproduces_every_approved_page_body_exactly`).
- One-off compositions stay verbatim `markup` leaves: 53 of 572 STAR blocks.
- They are converted when a second template (Opportunity Spotlight) proves reuse.
**Current status:** adopted.

**Decision:** ADOPTED. Editorial PDFs are printed tagged (`page.pdf(tagged=True)`).
**Evidence:** both approved reference PDFs are tagged (StructTreeRoot and marked content). The Directory and STAR stay
pixel-identical with tagging.
**Why:** it matches the approved PDF structure and improves accessibility.
**Current status:** adopted for editorial renders. Legacy rendering is unchanged.

**Decision:** PROPOSED (draft, inactive). Editorial QA profile (`config/editorial_qa_profile.yaml`,
`docs/design-system/EDITORIAL_QA_PROFILE.md`).
- Gradients are allowed with editorial-family stops.
- Up to 16 cards per page.
- Corner radius at most 4 px, no shadows, body text at least 14 px.
- Page integrity and font audit.
- The legacy brand QA is unchanged.
**Current status:** awaiting owner review; not wired into the pipeline.

**Decision:** ADOPTED. Chromium selection prefers the build the installed Playwright declares: `APEX_CHROMIUM_PATH`,
then the installed Playwright's own revision (its driver `browsers.json`) in the container and per-user caches, then
the newest compatible build only when that revision is absent.
**Evidence:** on 2026-12-20 another Playwright install left build 1259 in the shared cache, and the previous
newest-first rule selected it under Playwright 1.65.2, which expects 1255.
**Why:** driver and browser must match; parity is measured against a pinned engine.
**Impact:** `apex_one/compute/hardware.py`; tests in `tests/test_hardware_portability.py`. No browser is deleted.
**Current status:** adopted.

**Decision:** ADOPTED. One migration and composition pipeline for every template-engine document.
- A registry, per-document verbatim stylesheets, and structured `document.fields`.
- `data-field` is bound strictly at compile time (`fields.py`): unknown, missing or empty values fail.
- Spotlight components are added only where reuse is proven across the family.
**Evidence:** Berea reproduces with 0 differing pixels at 72, 150 and 300 dpi on the first render; STAR is
unchanged. **Current status:** adopted (STAR, Berea).

**Decision:** ADOPTED. The editorial pixel-regression tolerance is tightened to 0.005 % per page (100 dpi, >32/255),
from 0.05 %.
**Evidence:** every approved reference measures 0.0 at 100 dpi; a one-line date change measured only 0.038 %.
**Why:** a regression gate must catch a changed date. This is stricter, never looser, and is never updated
automatically. **Current status:** adopted in the Directory, STAR and Berea tests.

**Decision:** ADOPTED. React / dc-runtime Claude Design sources are migrated by a static reader, never run.
- `apex_one/document/editorial/dc_source.py` parses the template the way the runtime does: Chromium's
  `template.innerHTML`, in a blank page with every request aborted. It reproduces the runtime's text rule, `sc-for`
  and `{{ }}` holes.
- Logic arrays are read as JSON literals; the logic class is never executed by the migration. A test runs it once,
  offline with a stub base class, to prove the Python port returns the same values.
- Unsupported constructs (tables, `sc-if`, `dc-import`, holes in attributes) fail explicitly.
- Output is plain HTML/CSS: no React, Babel, CDN or script. The page frame is the shared DocPage chrome
  (`components.editorial_page`), the same one Directory uses.
- A block is typed only if its renderer reproduces the source fragment byte for byte; anything else stays verbatim.
**Why:** the runtime loads React and Babel from unpkg, so it cannot render offline and its runtime equivalence cannot
be measured. The approved PDF is the authority.
**Evidence:** TGS reproduces with 0 differing pixels at 72, 150 and 300 dpi.
**Current status:** adopted (TGS). Candidate for FLEX after review.

**Decision:** ADOPTED. The DocPage frame reproduces the runtime's `html,body{height:100%}` with the print rule
`body{background:#fff}`, in `docpage_css` only.
**Evidence:** without it, page 1 has 17 vector paths against the reference's 18; the extra path is an invisible
full-page white fill. With it, the paths are equal on all 23 pages. Directory, STAR and Berea CSS are unchanged.
**Current status:** adopted (TGS).

**Decision:** RECORDED. The pixel gate alone does not catch every one-glyph change. One digit of the TGS closing
deadline (12.5 px text on navy) differs on 0.003 % of pixels, under the 0.005 % gate. The text comparison catches it,
and both checks run in every parity test. Both negative controls are tests (`tests/test_editorial_tgs.py`).
**Current status:** gate unchanged. The text check is mandatory alongside it, never optional.

**Decision:** ADOPTED. The React-source migration path is shared across DocPage documents. FLEX was reproduced with the
TGS reader, migration, components, chrome and renderer; no second parser or stack was added.
- Shared changes were limited to:
  - reading arrays of string pairs;
  - accepting FLEX's exact, layout-neutral page frame;
  - two component fields (APEX TAKE label, closing-panel type scale) whose defaults are the TGS values.
- FLEX-specific structures are separate, documented types: `story_bank`, `question_list`, `plan_steps`,
  `checklist_rows`, and the `muted` paragraph variant. None is a hidden conditional.
**Evidence:** after each shared change, TGS re-migrates to the identical committed YAML and stays pixel-exact at 72,
150 and 300 dpi. The eight shared Spotlight components render byte-identically to their sources in both documents.
**Current status:** adopted (TGS, FLEX).

**Decision:** RECORDED. FLEX Letter has a residual 1–2 pages per dpi of glyph-level pixel differences (≤ 0.001 % of
pixels > 32/255). They are classified as PDF float noise.
**Evidence:**
- The content streams have the same operators and glyphs as the reference.
- Only the combining-mark offsets differ, by one float32 step (≤ 3.1 × 10⁻⁵ pt).
- TGS has twice that drift and is pixel-exact.
- A different page flips at each dpi, and the page frame does not change it.
**Why acceptable:** it is under the unchanged 0.005 % gate with a 5× margin, while text, fonts, images and paths are
identical. **Current status:** recorded. The gate is not loosened.

**Decision:** PROPOSED (draft profile, inactive). Card density uses the larger of the class-based count and a
class-independent geometry count.
**Evidence:** TGS and FLEX have no classes (class count 0, geometry up to 15 and 16). No false positive on the nine
approved outputs; the threshold of 16 is unchanged, and FLEX page 19 sits at it.
**Current status:** in the draft profile; activation is still an owner decision.

**Decision:** FROZEN. Two editorial migration paths, not merged.
- The template-engine path (STAR, Berea) and the React / dc-runtime path (TGS, FLEX) keep their own reader,
  components, composition, chrome and bidi.
- They share reference assets, page profiles, render modes, tokens, the renderer, visual diff and QA.
**Evidence:**
- Each path's typed-block rule, chrome port and bidi strategy reproduces its own source format exactly.
- The near-duplicates (`coverage()`, `story_bank`) count or render differently, so merging them would change output.
**Guard:** `tests/test_editorial_architecture.py`. **Current status:** frozen (`EDITORIAL_ARCHITECTURE.md`).

**Decision:** KEPT VERBATIM. The silver 1 px divider and the `text-wrap:pretty` paragraph stay local to each document.
**Evidence:**
- The margins differ by instance (divider 18/18, 30/0 and 22/0; paragraph bottom 18 and 10).
- The only TGS instances sit inside the TGS cover composition.
- Promoting either would create a FLEX-only component, not a shared one.
**Current status:** decided; no shared code changed.

**Decision:** CONFIRMED (draft profile). Card density: ≤ 16 passes and > 16 fails, on the larger of the class and
geometry counts. The limit is not raised for headroom. Contrast stays a candidate rule with five documented
requirements. **Current status:** draft and inactive; the activation verdict is KEEP DRAFT (`EDITORIAL_QA_PROFILE.md`).

## Berea 2027 Brief: structural reproduction (2026-12-21)

- **Authority:** without an approved PDF, the approved HTML run by its own engine is the authority. The gate is
  engine-runtime DOM and geometry equivalence in the same Chromium (`engine_snapshot.py`). No pixel parity is
  claimed and no pixel baseline is written.
- **Same template-engine path, extended narrowly:**
  - an optional document stylesheet;
  - optional page labels;
  - `card` / `stat` / `banner` components, opt-in per document so STAR and the Berea Guide do not change.
  - No third migration architecture.
- **The 16-card limit:** it is not raised. The approved Brief page 19 breaks it (17 by class, 18 by geometry), so
  the rule is recorded as not general and the profile stays KEEP DRAFT until it is redesigned.

## Engine component demo and the final editorial QA evaluation (2026-12-21)

- **Two gates, both required:** a template-engine document with an approved PDF must pass engine-runtime equivalence
  AND PDF parity (`DUAL_GATE`). The demo passes both exactly. A one-digit text change sits below the pixel tolerance,
  so the text gates are required, not optional.
- **Coverage:** no new component for a single instance. The demo reuses the opt-in card / stat / banner components;
  one-offs stay verbatim.
- **Density:** the 16-card count is **replaced** by a semantic count, with the same limit of 16. Repeated structures
  count once, and headings and chips count zero. All 13 approved outputs pass with headroom 6; synthetic clutter
  still fails.
- **Contrast:** stays a candidate.
- **Verdict:** QA PROFILE READY TO ACTIVATE, but **not activated**. Activation is the owner's decision (rule set,
  density at 16 semantic units, no contrast rule), followed by wiring.

## Editorial QA in the release pipeline, REPORT_ONLY (2026-12-21)

- **Where:** the editorial renderer had no release path, and the governor job pipeline uses the legacy compiler.
  So the integration is (a) the editorial candidate flow, `apex-one editorial candidate`, with stages in a fixed
  order, and (b) the existing release-side guards: `editorial_qa_problems` sits beside `render_mode_problems` in
  `h_release_candidate` and `approval_binding_problems`. No parallel release command; legacy jobs are unaffected.
- **Mode:** `operating_mode: REPORT_ONLY` (OFF / REPORT_ONLY / BLOCKING). Findings never block. Missing or stale
  evidence does. BLOCKING is implemented and tested but not enabled. Enabling it needs an independent
  real-opportunity run, a review of its findings, and owner approval.
- **Identity:** the report binds the content, HTML, PDF and profile sha256 and the mode, plus a digest over itself.
  Any change makes the evidence STALE. A report is never edited, only regenerated.
- **Severities** are central (`severity_model`); `blocking_severities: [critical]`. Density stays minor and
  contrast is not enforced. The rules, thresholds and severities are unchanged, and `status` stays draft (the rules
  are not owner-approved).
- **Gates:** QA is reported separately from `BRAND_ASSETS_VALIDATED`, `AUTHORIZED_APPROVER_CONFIGURED` and
  `REAL_OPPORTUNITY_VALIDATED`, and cannot set any of them. A reference candidate stays unreleasable whatever its QA
  says.
- **Candidate artifacts** go to `artifacts/candidates/` (now gitignored), so real-opportunity data is never committed
  by accident.

---

## Mixed-script text integrity (2026-12-21)

- **Latin is a script, not A-Z.** The letter class comes from Python's Unicode database, so there is no hand-kept list.
- **Fix the engine without changing approved output.** The approved Berea Brief contains the same split rows as the
  AFS candidate, so a global row fix would have changed an approved reference. Guide documents therefore compile
  `COHERENT` by default, and `APPROVED_ENGINE` only with recorded approved provenance. Rejected: changing
  `engine.css` (it is embedded in every reference) and rewriting the affected content.
- **Row text becomes one flex item at compile time.** Bidi isolation stays inside it; number badges and bullets keep
  their own items.
- **Text integrity is measured, not pattern-matched.** The rule compares logical order with laid-out glyph boxes.
  English inside Arabic is never a finding in itself. It reports only; REPORT_ONLY, the thresholds and the profile
  status are unchanged.
- **Semantic values stay left to right in new documents (owner decision, 2026-12-22).** A grammar of values, not a rule
  for every digit: a number is a token only when a dash, sign, month name, AM/PM or attached letter would otherwise be
  reordered. Approved reproductions are untouched, and QA reports the values their sources draw in reverse.
- **Approved layout for a candidate needs the exact committed file.** A copied `source` block is not enough.

## PDFs that look the same in every viewer (2026-12-22)

- **Fix the output, not the PDF.** Gradient text cannot be printed without soft masks, so new documents use solid
  palette silver. Rejected: patching the PDF operators (the text would stay inside a mask), rasterised text, and a new
  colour.
- **Same boundary as the text fixes.** `COHERENT` documents get the safe silver; approved reproductions stay byte for
  byte, and QA reports their PDFKit defects as known findings.
- **QA looks at the finished PDF in another engine.** Findings are about text and regions, not a page-wide pixel
  percentage, because a covered heading is a small share of a page.
- **The rule reports only.** It has its own `operating_mode: REPORT_ONLY`, so enabling BLOCKING would not enable it.

## Page blocks are never squeezed (2026-12-26)
- An overfull page must fail QA, not hide content. New (COHERENT) documents get `.page-body>*{flex-shrink:0}`; approved
  references are compiled as before, byte for byte. The remedy for an overfull page is less content or another page.
- Hidden text is reported under the existing `page_integrity` rule, so the QA profile and its hash are unchanged.
  Editorial QA stays REPORT_ONLY.

## Owner proposals: status after the local session

- **React + TypeScript:** rejected for now (see the stack decision above).
- **Approved Claude Design exports as the visual source of truth:** adopted. The PDF is the visual truth; the Project HTML is the implementation reference.
- **Design references remain immutable:** adopted, through `references/` and the manifest.
- **Visual regression tests against the reference PDFs:** adopted. The tooling is proven (the audit diff harness); the committed tests come with implementation.
- **Visual fidelity takes priority over speed:** adopted.

## Earlier owner proposals (cloud session record)

These come from the owner's handoff brief. No reference was supplied, so none of them could be implemented or
decided here. Decide them in the local session (NEXT_STEPS.md, Phase 0):
- **React + TypeScript** as the implementation stack. The existing stack is Python + HTML/CSS + Chromium.
- **Approved Claude Design exports as the visual source of truth.** Project HTML would be the implementation
  reference, and the reference PDF the final visual reference.
- **Design references remain immutable.** This is compatible with the existing rule never to edit evidence; it would
  be enforced via `references/`.
- **Visual regression tests against the reference PDFs.** Only metric and deterministic regression exists today
  (`tests/test_pipeline.py::test_golden_ultra_quality_never_regresses`).
- **Visual fidelity takes priority over speed.**
