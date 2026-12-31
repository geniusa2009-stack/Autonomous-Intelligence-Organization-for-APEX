# Known issues and discoveries

Entries 1–11 were observed in the cloud session; entries 12–19 in the local session (2026-12-01). The last section covers categories the owner
asked about that were **not** investigated, because the references were not supplied.

## 1. Measured artifacts are gitignored and are lost when the environment is rebuilt
**Evidence:** after a container rebuild, `artifacts/bench/` and `var/` were gone, and `apex-one release check`
dropped PRODUCTION_LOAD_VALIDATED to NO.
**Current behavior:** the load-test and queue-state probes fall back to committed `docs/evidence/`. The load-test
record is a **labelled transcription** of the committed `MODEL_SERVER_RELIABILITY.md`
(`docs/evidence/load_test_report.json`, `provenance.kind = transcribed`). The VISION_GATE probe still reads NO
without artifacts, where the committed state says PARTIAL; it is not a release dimension.
**Expected behavior:** every acceptance input is committed evidence.
**Workaround:** `apex-one reports` now keeps a copy of the load-test report. Re-running the load test on a machine with
the model replaces the transcription.
**Status:** fixed for release acceptance; VISION_GATE fallback not implemented.

## 2. Report regeneration pending
**Evidence:** `docs/evidence/REPORT_REGENERATION_PENDING.json`.
**Current behavior:** generated reports are stamped `17c6ca3`. Four report-input files changed after that:
`apex_one/lab/blockers.py`, `apex_one/lab/reports.py`, `apex_one/release/assets.py`,
`apex_one/research/evidence_pack.py`. None of the changes alters report content.
**Expected behavior:** reports are regenerated from current code.
**Workaround:** run `apex-one reports` only where the measured artifacts exist. Running it without them rebuilds
every report from missing inputs and destroys their content.
**Status:** open (it needs the artifacts, or re-runs on a machine with the models).

## 3. Official APEX brand assets missing
**Evidence:** `apex-one brand validate` → INCOMPLETE. `docs/brand-intake/ASSET_INVENTORY.md` records the cross-repo
search.
**Current behavior:** pages use the placeholder wordmark and robot
(`apex_one/assets/brand/*_placeholder*.svg`, `apex_robot_signature.svg`). The Brand Production Gate blocks real
jobs.
**Expected behavior:** official APEX SVGs, fonts, colours and usage rules, imported and VALID.
**Workaround:** none (owner input).
**Status:** open.

## 4. Brand candidates exist only inline, and their provenance is unclear
**Evidence:** `geniusa2009-stack/apex-certificates` @ `a1003a1`: `APEX Certificate.dc.html` contains the mark
(lines 23–33) and the robot (~108). `PROJECT-MANIFEST.md` lists a Gemini-generated logo JPG that is not in that
repository.
**Current behavior:** these are not used anywhere in APEX ONE.
**Expected behavior:** the owner confirms or rejects them. If confirmed, extract them as drawn (no redraw) into
standalone SVGs. Their gradient colours (#5E6168 and others) would have to be in the official palette.
**Status:** open (owner decision).

## 5. Bundled fonts lack full licence texts
**Evidence:** `apex_one/assets/fonts/FONTS_LICENSE.md` is a 675-byte summary. The fonts embed only an OFL URL.
**Current behavior:** the fonts render and are embedded in the PDF, but they cannot pass the brand contract as
licensed.
**Expected behavior:** if the owner confirms them as APEX fonts, the full OFL text for each family goes into
`brand/fonts/licences/`.
**Status:** open.

## 6. Model-written pages lose to the native engine
**Evidence:** `APEX_DESIGN_BENCH.md`. For example, OpportunitySnapshot RTL scored 79 vs 100, and other model pages
showed overflow and text-fidelity losses.
**Current behavior:** native is kept on every page type.
**Status:** by design. Not a bug in the native engine.

## 7. Bug found and fixed: `evidence run` misreported release candidates
**Evidence:** a job at state HUMAN_APPROVAL / status RELEASE_CANDIDATE was reported `release_candidate: False`.
**Status:** fixed in `apex_one/research/evidence_pack.py`; covered by `tests/test_brand_intake_and_pilot.py`.

## 8. Undeclared dependencies (fixed)
**Evidence:** a fresh environment lacked `tinycss2` and `lica-gdb`, so 5 tests failed.
**Status:** fixed: both are declared in `pyproject.toml`.

## 9. Lint is not a gate
**Evidence:** `ruff check apex_one tests scripts` → 367 pre-existing findings. There is no ruff config, and the
`Makefile` `lint` target has no recipe. No type-checker is configured.
**Status:** open (low).

## 10. Test warnings
**Evidence:** a Starlette/httpx deprecation warning, and pytest-asyncio's unset `asyncio_default_fixture_loop_scope`.
**Status:** open (cosmetic).

## 11. Absolute visual quality is not measured
**Evidence:** no robust vision judge exists (VISION_JUDGE_ROBUSTNESS.md). Qwen3-VL 8B is only an advisory
finalist judge at 640 px.
**Current behavior:** the release candidate states visual quality NOT_MEASURED, and the human approver reviews the
PDF.
**Status:** open (not a release dependency).

## 12. Server-reliability tests cannot run inside the local agent sandbox
**Evidence:** in the Claude Code sandbox on macOS, `apex_one/lab/fake_model_server.py:157` `os.killpg(...)` raises
`PermissionError: [Errno 1] Operation not permitted`. It is intermittent: 3 tests failed in one run and 2 in the next
(`test_fault_injection_drill_classifies_every_fault_without_false_zeros`,
`test_measured_memory_lifecycle_of_own_fake_server`, `test_memory_that_does_not_come_back_is_flagged`).
2026-12-21 (TGS phase): in the full run, the two memory tests failed earlier, with `RESOURCE_BLOCKED ... of the
machine's 0.0 GB`. `resources.meminfo()` reads Linux `/proc/meminfo`, which macOS does not have. Run alone, the
same file failed 3 tests with the `os.killpg` PermissionError. `apex_one/compute` is unchanged since `cbc7c61`.
**Current behavior:** environment-only. The tests and code were deliberately not changed.
**Workaround:** run `.venv/bin/python -m pytest -q tests/test_server_reliability.py` in a normal terminal.
**Status:** open (environment).

## 13. Recorded test count is stale until an unsandboxed full run
**Evidence:** `tests/test_report_consistency.py::test_test_counts_are_one_number_and_current` compares
`CURRENT_STATE.json` (264 passed) with the collected count (271, after 7 portability tests were added).
**Expected behavior:** after a full run with 271 passed, update `CURRENT_STATE.json` `last_test_result` and add a
`PROGRESS.md` line. Do not record a pass count that was not observed.
**Status:** open (needs the run from #12).

## 14. Claude Design `.dc.html` references cannot be rendered offline
**Evidence:** `support.js` loads React 18.3.1, ReactDOM and Babel from `unpkg.com` (Directory, TGS, FLEX).
**Current behavior:** these three are compared only against their PDFs; HTML ↔ PDF drift was not verified.
**Status:** by design (stack decision).

## 15. Arabic is embedded as Type3 in the reference PDFs
**Evidence:** Skia emits the variable Noto Naskh Arabic as Type3 glyphs (text remains extractable).
**Expected behavior:** print QA for editorial output must accept this explicitly, or a static instance must be proven
metric-identical first.
**Status:** open (implementation-time decision).

## 16. Gradient text shows a viewer-dependent hairline box in the PDFs
**Evidence:** `background-clip:text` is exported as a soft mask over a full-width rectangle. MuPDF draws faint edges;
the screen render has none.
**Current behavior:** present in the approved PDFs. Coded output with the same CSS reproduces the same structure.
**Status:** recorded; not a design element. In Apple PDFKit the same structure is a solid box over the text: #47.

## 17. Berea 2027 Brief has no approved PDF
**Status:** open (owner input). It is a structural reference only until `references/04-berea-brief/reference.pdf`
exists. Since 2026-12-21 it is reproduced structurally (`BEREA_BRIEF_REPRODUCTION.md`).

## 18. Legacy brand QA rejects every approved reference
**Evidence:** `config/apex_brand.yaml` forbids gradients (critical) and more than 2 card-like boxes per page. The
references use 8 gradient tokens and up to 9+ tiles per page.
**Expected behavior:** the editorial templates get a reference-derived brand-QA profile. The legacy rules are not
weakened.
**Status:** open (owner decision).

## 19. Design-system tokens and engine tokens disagree; documents override inline
**Evidence:**
- `_ds/…/tokens/typography.css` sets body 13 px / title 28 px; `apex-document.css` sets body 15 px / title 26 px.
- The reference documents carry 650–900 inline `style=` attributes with one-off sizes.
**Expected behavior:** the engine values and the measured per-component values win. The DS token file is historical.
**Status:** recorded for implementation.

## 20. Editorial fidelity depends on the pinned Chromium build
**Evidence:** the Directory reproduction is pixel-exact with Playwright Chromium 1255 (Skia m159) against PDFs made
by Skia m152. CSS `zoom` and text rasterisation can change between engine versions.
**Current behavior:** `tests/test_editorial_directory.py` fails on drift (fixed tolerance, never re-baselined
automatically).
**Status:** recorded; re-measure on every Playwright upgrade.

## 21. `approve()` render-mode refusal is guarded but not exercised end-to-end
**Evidence:** `GovernorRunner.approve` refuses reference-mode artifacts, and the release-candidate stage adds them as
blockers. The tests cover the shared guard (`render_mode_problems`), FINAL (`approval_binding_problems`) and
`export_final`, but no full job is driven to approval with a reference artifact.
**Status:** open (low). Add an end-to-end test when editorial output enters the job pipeline.

## 22. STAR page 38 differs at 72 dpi only (rendering engine)
**Evidence:** 105 pixels (0.0217 %; max 96/255) on the gradient-masked closing headline. Text, glyph procedures,
images and vector paths are identical, and the difference persists with tagged output. 150 and 300 dpi show 0.
**Classification:** rendering-engine difference: Skia m152 (reference) vs m159.
**Status:** recorded; within the fixed regression tolerance (0.05 % at 100 dpi).

## 23. STAR A4 has no approved reference
**Current behavior:** the A4 PDF passes geometry, overflow and draft-profile QA, but is not pixel-matched.
**Status:** open: human visual review of `artifacts/lab/editorial-star_method_guide/a4/star_method_guide.pdf`.

## 24. 53 STAR blocks remain verbatim markup leaves
**Evidence:** `coverage()` reports 519 of 572 typed (90.7 %).
**Status:** by design until Opportunity Spotlight proves reuse.

## 25. The working copy must stay on an APFS/HFS+ disk, never a FAT32 or exFAT drive
**Evidence (2026-12-20):**
- FAT32 cannot store Unix permissions, so git showed 402 mode-only changes.
- It cannot store the venv's symlinks, so `.venv/bin/python` was missing.
**Current behavior:** the canonical working copy lives on the Mac's internal disk. External FAT32 drives hold only
backups, references, exported PDFs and large artifacts, never `.venv` or the Playwright browser cache.
**Status:** recorded (environment).

## 26. Editorial fidelity pins Playwright 1.65.2 / Chromium 1255
**Evidence:** `pyproject.toml` allows `playwright>=1.44`, and a fresh install pulled 1.66.1 (Chromium 1259).
**Current behavior:** pinned manually in the venv; `find_chromium()` now selects the declared build.
**Status:** open: decide whether to pin Playwright in `pyproject.toml`. Re-measure all parity on any upgrade.

## 27. Berea 2027 Brief still has no approved PDF
**Status:** open (owner input). Its HTML provides cross-family evidence for components (mistakes, route,
comparison), but it cannot be pixel-tested.

## 28. TGS A4 has no approved reference
**Status:** open (human review). The A4 output (23 pages, no overflow, chrome intact, no body text below 14 px) is
for review only: no parity is claimed.

## 29. 61 TGS blocks remain verbatim markup
**Status:** by design. They are one-off compositions (cover hero, money hero, pattern flow, funding bars, stage rail,
alumni profile, plan timeline, grids). They are typed only once FLEX or a later document proves reuse.

## 30. The TGS source runtime cannot be executed offline
**Evidence:** `support.js` loads React 18.3.1, ReactDOM and Babel from unpkg.com.
**Status:** accepted. Validation compares the static structure, text, inline styles and logic values with the
source, and the pixels with the approved PDF. No runtime-equivalence claim is made.

## 31. FLEX Letter: glyph-level rasterizer noise on 1–2 pages per dpi
**Evidence:** p13 at 72 dpi (0.0008 %), p2 at 150 (0.0002 %), and p1, p2 at 300 (≤ 0.001 %). 0 pages differ at the
100 dpi gate resolution. The cause is float32 mark offsets in the PDF (`FLEX_REPRODUCTION.md`).
**Status:** accepted and understood; under the gate; text, fonts, images and paths are identical.

## 32. FLEX A4 has no approved reference
**Status:** open (human review): 28 pages, no overflow, chrome intact. No parity is claimed.

## 33. FLEX page 19 sits at the card-density limit
**Evidence:** 16 boxes by geometry, where the draft limit is 16.
**Status:** open (owner input before activating the profile). The approved design has no headroom here.

## 34. Shared candidates deferred: the silver divider and the `text-wrap:pretty` paragraph
**Status:** decided 2026-12-21: kept verbatim. They are not identical (the margins differ by instance), and the
TGS copies live inside the cover composition (`EDITORIAL_ARCHITECTURE.md`). Revisit if a third document repeats one
at top level with identical declarations.

## 35. The editorial QA profile has not been run on two approved references
**Evidence:** `07-template-engine` (component demo, approved PDF) has no reproduction yet, so the draft profile has
never evaluated it. `04-berea-brief` was evaluated on 2026-12-21 (Letter and A4; see #36).
**Status:** cleared 2026-12-21. The component demo was reproduced (both gates) and evaluated: 0 issues.

## 36. The 16-card limit fails on an approved design (Berea Brief page 19)
**Evidence:** the approved Brief page 19 (MAJORS) counts 17 by class and 18 by geometry. That is 15 one-line major
tiles in one 3-column grid, a banner, a keep-in-mind, and a section bar that the geometry count includes. The draft
profile reports `editorial.card_density` on that page, on Letter and A4 (`EDITORIAL_QA_PROFILE.md`).
**Status:** resolved 2026-12-21 (engine demo phase). The draft rule now counts semantic units: a repeated structure
counts once, and headings and chips count zero. Page 19 = 3 units. The threshold is unchanged at 16. Owner approval is
still needed before activation.

## 37. The geometry card count includes headings, chips and route stops
**Evidence:** Brief pages 11, 18 and 19: navy section bars, 32 px chips and route stops are counted as card-like
boxes (pages 11: 8 by class / 16 by geometry; 18: 9 / 15).
**Status:** resolved 2026-12-21 by the semantic classification (headings 0, chips 0, routes and tile grids as one
structure). The legacy counts are still recorded for comparison.

## 38. Berea Brief: no pixel baseline, 53 verbatim blocks, no approved A4
**Evidence:** there is no approved PDF (#17/#27), so the Brief is gated by engine-runtime DOM and geometry
equivalence (27/27 pages, 0.00 px), not pixels. 300 of 353 blocks are typed (85.0 %). The 53 verbatim blocks are
the keep-in-mind variants and the one-off compositions. The A4 build (27 pages) has no reference.
**Status:** open (owner input: a PDF export; human review of A4).

## 39. The HTML reference-mode marker was missed in template-engine output (fixed)
**Evidence:** `modes.html_mode()` matched only `name` before `content`. BeautifulSoup writes `content` first, so
STAR, Berea Guide and Brief HTML were not detected. The PDF stamp and `render_mode.json` still blocked release.
**Status:** fixed 2026-12-21: detection is independent of attribute order, with a test. No output changes.

## 40. Semantic density: known limits (minor rule)
**Evidence:** `EDITORIAL_QA_PROFILE.md` (engine demo round).
1. A repeated structure counts once whatever its size: a 40-tile grid passes. `largest_repeated` is recorded
   (approved maximum 15) but is not a rule.
2. Chips are defined by size: a one-line box under 40 px high is a label.
3. The model was designed with the six approved references in view; it has no held-out validation yet.
**Status:** open (accepted for activation; review on the first production documents). Since 2026-12-21 every
editorial candidate records the semantic and the legacy counts per page (`measurements.pages`), which gives the
review its data.

## 41. Engine demo: 24 verbatim blocks and four near-miss components
**Evidence:** these one-off catalogue compositions stay verbatim: timeline, process, stage-head, hero-deep, covered,
extras, aid-bars, profile, numbered, compare-table and section-bar `--sub`. Four blocks are near-misses of proven
components:
- `route` with a spacing class;
- APEX take with a chips row;
- keep-in-mind with a micro label;
- roomy checklist with tags.
Widening those recognizers would risk the committed STAR / Berea / Brief content.
**Status:** open (type them, opt-in, when a production document repeats one). No new component was invented for a
single instance.

## 42. Engine demo A4 has no approved reference
**Status:** open (human review): 10 pages, no overflow, chrome intact, QA 0 issues. Review package
`artifacts/lab/a4-review/` (it also now holds the Brief A4). No parity is claimed.

## 43. Editorial candidates are not governor jobs
**Evidence:** `EDITORIAL_QA_RELEASE.md` §1. The governor job pipeline compiles with the legacy compiler. An
editorial candidate is a separate workspace (`apex-one editorial candidate`), not a JobRunner job. The release-side
guards (`editorial_qa_problems` beside `render_mode_problems` in `h_release_candidate` and
`approval_binding_problems`) read both kinds of workspace. Approval and FINAL export of an editorial candidate
need a job record, which does not exist yet, and production editorial rendering is refused anyway (no brand
package).
**Status:** open (by design until the brand package exists; a production editorial job path comes with it).

## 44. Editorial QA is report-only; three rules are not enforced
**Evidence:** `editorial_qa_report.json` → `qa.rules_not_evaluated`, `qa.contrast.enforced = false`.
1. In REPORT_ONLY, findings (including critical ones) never block. Only missing or stale evidence does.
2. Contrast is a candidate rule only. `raster` is declared, not measured.
3. `pdf_sha256` differs between two renders of the same content (Chromium's PDF creation date). Identity is
   therefore per rendered file, and a re-render needs a new report. The `renderer` fields describe the machine.
**Status:** open. BLOCKING needs an independent real-opportunity run, a review of its findings, and owner approval.

## 45. Mixed-script text corruption in real content (fixed for new documents)
Found by the first independent real-opportunity run (AFS, 2026-12-21). The guide engine split accented Latin words
("São Paulo" drawn as "PauloãS o"), broke mixed Arabic / English flex rows into columns, and isolated half of a
bracket pair. Fixed in `bidi.py`; the `text_integrity` QA rule now detects the class (EDITORIAL_QA_RELEASE.md, 10).
**Status:** fixed for candidates and new guide documents. The approved Berea Brief, TGS and FLEX sources contain
split rows of their own (4, 6 and 1 findings, none critical). Their reproductions keep them to match the approved
PDFs; correcting them is an owner decision.

## 46. Number ranges and digit-led dates in Arabic text were drawn in reverse (fixed for new documents)
"15–17.5 سنة" is drawn "17.5–15", and "1 September 2009" is drawn "September 2009 1", because the engine isolates only
runs that start with a Latin letter. The owner decided (2026-12-22) that such values stay left to right in new
documents. COHERENT text layout now isolates semantic tokens (`semantic_tokens.py`), and the `text_integrity` signal
`token_order` reports any that are drawn out of order.
**Status:** fixed for candidates and new guide documents. Limits:
- The approved TGS, FLEX, Berea Brief and engine demo sources draw 9, 10, 1 and 1 such values in reverse. Their
  reproductions keep them to match the approved PDFs; correcting them is an owner decision.
- A value split over several inline elements in the source is detected by QA but not merged by the compiler. The same
  goes for DocPage content, which isolates its own runs.
- A text node with no Arabic is isolated only when one value is its whole content. A longer Latin phrase that opens
  with a digit needs `<span class="inline-en">`.

## 47. Gradient text is covered by solid boxes in Apple PDFKit (fixed for new documents)
Found in the Exeter candidate (2026-12-22), and present in AFS and in six approved references: Preview and other
PDFKit viewers draw a silver box over large gradient text and cut the glyphs. Cause, fix and the affected pages:
EDITORIAL_QA_RELEASE.md, 11. The earlier AFS review missed it because it used only Chromium and MuPDF rasters.
**Status:** fixed for candidates and new documents (solid silver). The approved references keep it to match their
approved bytes; correcting them is an owner decision. The `renderer_compatibility` rule runs only where PDFKit exists
(macOS), and never blocks.

## 48. Overfull pages silently cut text inside their boxes (fixed for new documents)
Found by the Culver Batten candidate (first pass, page 6: a row cut by 8.6 px while QA said PASS). `.facts`, `.checklist`,
`.important` and other boxes with `overflow:hidden` have no automatic minimum height in the page body's flex column, so
an overfull page squeezed them and hid their last lines. The page never overflowed, and `geometry.js` measured only what
could paint. Every renderer agreed, because Chromium's own layout was cut.
**Status:** fixed for candidates and new guide documents (`COHERENT_CSS` in `guide_document.py`: page blocks keep their
height, so the page overflows and `page_integrity` reports it). In every document, text cut by a clipping box is now a
`page_integrity` finding of its own (`hiddenText`). The approved references have none and keep their bytes. Limits:
- Only text is measured. A cut image or shape is not reported.
- A cut of 2 px or less is tolerated.
- AFS page 5 had been squeezed by 14 px without losing text. Its candidate was re-spaced to fit.

## 49. Autolab: the fee extractor improvement is a proposal, not adopted
**Evidence:** `docs/autolab/AUTOLAB_REPORT.md` §4. Six R1 programs (a deposit veto bound in the cue–candidate graph)
passed the protected gate: protected 0.9475–1.000 vs the incumbent's 0.870, expert 0.977–1.000 vs 0.930, zero
confident wrong answers.
**Status:** open, human decision. Adopting it means changing `apex_one/research/evidence/extractor.py` (production)
through normal review, with tests on real evidence packs. The lab never changes production.
**Update (Session 21): fails independent validation.** All six programs are REJECTED by gate v2 on fresh wording
(`docs/autolab/AUTOLAB_V2_REPORT.md` §7, E13). The best gains +0.10 accuracy but answers a fee in 25% of
target-absent cases, and flips under clause reordering 11.7% of the time. It never abstains, which was safe on v1
data only. Do not adopt as is.

## 50. Autolab gate has no value-order shortcut check
**Evidence:** both deadline programs that passed the gate select the earliest date. On counterfactual cases they
lose 0.18–0.20 (`limits.shortcut_reliance`).
**Status:** open, human decision. Proposal: add a counterfactual rule to `apex_one/lab/autolab/gate.py` (gate rules
stay outside autonomous modification). Until then, treat deadline gate passes as untrustworthy.
**Update (Session 21):** gate v2 (`apex_one/lab/autolab/gate_v2.py`, fresh families) adds value-permutation and
clause-order twin checks, both drop and two-sided flip rate, plus target-absent false-positive checks. Gate v1 is
unchanged.

## 51. Autolab research-cycle verdict depends on the search path
**Evidence:** an earlier, uncommitted runner build verified the fee augmented cycle; the shipped build (same design,
43 s instead of 643 s) rejects it (protected 0.897, below the +0.05 margin). The committed build is deterministic,
and an interrupted-and-resumed run matches an uninterrupted one (`tests/test_autolab.py`).
**Status:** open. Not claimed as a result; see AUTOLAB_REPORT.md §4 (E6) and §7.
**Root cause (Session 21):** cue mining reused group names (`MINED_POS_<task>_<round>`), so a later mined group
silently rebound an earlier name. The cases' `present` flags only ever grew. The pre-refactor runner re-featurised
every step and therefore followed the rebinding; the refactored runner reused cached features and kept stale
flags. The two diverged at cycle 3. **Fixed:** names are never rebound (`diagnostics.mine_groups`), and
re-featurising removes stale presence (`dsl.add_group`). After the fix, the fast path and a rebuild-after-every-step
runner are identical for 31,066 steps over 9 full-size cycles (CPU 30.5 s vs 846 s;
`docs/autolab/REPRODUCIBILITY_V2.json`). The earlier VERIFIED fee cycle came from the rebinding path and is not
reproduced: the fixed build's fee cycle reaches protected 1.000 but is REJECTED (expert wrong rate 0.047 >
incumbent 0.023). The fee proposal in #49 is unaffected: those programs were each judged by the gate on their own.

## 52. Production extractor misses all fresh deadline and decision wording (synthetic)
**Evidence:** gate v2 fresh families (`AUTOLAB_V2_REPORT.md` §7). The extractor recognises 0 of 262 deadline
phrasings ("the cut-off for applying is …", "entries will be accepted through …") and 0 of 114 decision
phrasings. No AutoLab program does better, because cue words are learned from training wording only.
**Status:** open. Synthetic wording, not real documents. Fixing it needs new cue knowledge from a person or from
real evidence packs. Any extractor change goes through normal review.

## 53. AutoLab limit cycle accepts visible gains that introduce new weaknesses
**Evidence:** E12 fee: the accepted intervention (`select min`, never abstain) left six genuine challenger
categories, and gate v2 rejected it (shuffle flip 0.20, absent FP 0.60).
**Status:** open. Proposed rule: accept only if re-detection finds no new genuine category. It was found with the
fresh gate, so validate it on a new fresh family (a gate v3) before relying on it.
**Update (Session 22):** gate v3 adds the rule as a gate check (no new material weakness on eight frozen
relations). In AutoLab the matching rule is the policy's value check: it kept the heuristic 8 times, and all 8 were
right by gate v3's criteria. Its decisions to evolve were mostly wrong (1 of 10 clearly paid), because visible data
understates fresh weaknesses (`AUTOLAB_V3_REPORT.md` §5).

## 54. AutoLab recursive mechanism search did not transfer
**Evidence:** E11. The meta-selected mechanism equals fixed evolution on unseen tasks (0.811) and is below adaptive
co-evolution (0.872). The meta-learned operator prior also hid order weaknesses on unseen tasks (E10).
**Status:** open, research. Likely cause: the meta-training tasks are dominated by lexical limits.
**Update (Session 22): root cause measured.** On v2 fresh data, deadline and decision (meta-train) had zero outcome
spread, and on fee the visible score was anti-correlated with fresh (ρ = −0.35). The v3 replacement, an operator
prior keyed by program structure and counting replicated weaknesses only, beat the v2-style prior on unseen tasks
but lost to a random challenger (1.6 vs 5.0 genuine weaknesses per CPU-second). No further meta layer was added.
Still open.
**Update (Session 23):** v4 tested transfer instead of a meta layer. Seeded transfer from the nearest families
reached the scratch learner's visible result with 78–87% less CPU on two held-out families. At equal CPU on fresh
data it gained only +0.0175 (n = 6, not established), and direct reuse lost 0.138. The self-selected transfer policy
equals the best fixed one, and its choice flipped between two runs under CPU-timing noise. Still open.

## 55. Production date parser cannot read the real CNCF LFX timeline (year-less dates)
**Evidence:** AutoLab v3 real-source probe (`AUTOLAB_V3_REPORT.md` §1). On the official term page
(`artifacts/real_sources/cncf-lfx-2027-term1/term-2027-01.md`), `find_dates` returns one date (`by January 27, 2027`).
It returns none of the year-less timeline rows ("Wed, Feb 3 … Tue, Feb 16"). So no extractor program can answer
deadline, decision or start from that page.
**Status:** open, production. Labels for the page are not confirmed by a person (the real job is AWAITING_HUMAN).
A fix (inferring the year from the term heading) is an extractor change for normal review; AutoLab must not make it.

## 56. AutoLab equal-CPU budgets are approximate; GA overran
**Evidence:** E18. The affine cost model under-predicts the genetic algorithm (mean 5.09 s against a 3.0 s budget,
12 of 18 runs over 3.3 s). The adaptive policy's probes overran by up to 1.0 s.
**Status:** open, research. GA still came last, so no conclusion changes. Fix the model (non-linear GA cost) before
any further equal-CPU claim.
**Update (Session 23): resolved.** Root cause measured: GA µs/eval falls with budget (fee: 16.7 → 1.5 µs from 18k
to 360k evaluations), so the affine extrapolation overshot. The model was replaced by a hard cap: `budget.Clock`,
one counter shared by the evaluator and the challenger meter. Under it, every search phase ended within budget
(max 0.085 s under 3.0 s). Total CPU including post-search scoring was at most 0.315 s over, and the GA mean was
2.96 s (v3: 5.09 s). Capped runs replay exactly from the recorded stop point (6/6). V3's conclusions hold under the
cap (`AUTOLAB_V4_REPORT.md` §2). Residual: capped runs vary between runs with machine load; only stop-point replays
are exact.

## 57. Production cycle-year detection reads ranges and some wording wrongly (synthetic)
**Evidence:** AutoLab v4 cycle_year family (`AUTOLAB_V4_REPORT.md` §4). `research.authority.detect_cycle_year`
always takes the second year of a range:
- for "academic year 2026/2027" APEX means 2026;
- for "application cycle 2026/2027" it means 2027.

It scores 0.37 on visible dev wording and 0.3375 on pinned fresh wording. On the repository fixtures it misses the
blog roundup (label 2027, answer None). It feeds `Source.cycle_year`, Verifier freshness and STALE_CYCLE.
**Status:** open, production. Synthetic wording; labels follow the convention above, which a person should confirm.
AutoLab's learned programs are worse on fresh wording (≤ 0.2575) and must not replace it. A fix is an extractor change
for normal review.

## 58. AutoLab ceiling is information, not search (R1 word ties, under-determined training signal)
**Evidence:** E22 (`AUTOLAB_V4_REPORT.md` §3).
- 4× CPU changed nothing in 7/7 families.
- The exhaustive best-training program was no better on fresh data in any family, and worse on fee (0.89 vs
  0.978).
- 12–1694 programs per family tie on training data, with dev spreads up to 0.21.
- R1 binds whole words, so "2024/2025" ties two candidates (26% of cycle_year dev cases).
- 37 of 400 fresh cycle answers are not candidates (short ranges such as "2026/27").

**Status:** open, research. More search or meta-layers will not help. What would: person-confirmed cue knowledge,
labelled real evidence, a sub-word candidate representation for ranges, and a selection rule among
training-equivalent programs that is validated on fresh data.

## 59. Hand-made blocks can be too tall for Letter
**Evidence:** the STAR guide recomposed on Letter: two worksheets need 898 and 912 px, the page body has 853 px.
**Current behavior:** the composition engine reports both blocks and returns `UNRESOLVED`; it never cuts or shrinks them. On A4 they fit. The same
content also sets 12.5 px text itself, which QA reports as critical; author-made blocks are kept as they are.
**Workaround:** use A4, or have the author divide the block. The approved STAR guide is not affected.
**Status:** by design.

## 60. Learning brings no measured benefit
**Evidence:** `scripts/composition_benchmark.py holdout`: the learned state chose the same components as the rules in 10 of 10 held-out documents.
**Current behavior:** the gate rejects it; no learned state is active.
**Expected behavior:** real use and human feedback may supply cases the rules decide badly. There is no such evidence yet.
**Status:** open (needs human feedback; none is recorded).

## 61. The balance score is a defect detector, not a judgement of design
**Evidence:** until engine 1.1.0 an AFS page only 49% full scored 100. Emptiness now lowers the score, but a full page is not thereby a good one.
**Current behavior:** report only.
**Status:** open; a person has to judge the pages.

## Owner-listed categories — what is known

| category | known in this repository |
|---|---|
| PDF page-boundary problems | Prevented by construction: fixed-height A4 sections with `overflow:hidden`. Geometry QA flags `qa.page_bounds`, `qa.overflow`, `qa.clipping`. No incident in the native engine's golden run. **Not yet compared against any reference PDF.** |
| robot/footer splitting | The footer is positioned inside each page section (DECISIONS.md), and no splitting was observed. Not verified against references. |
| font loading / reflow | Fonts are bundled and embedded (`print.fonts_embedded` QA). No reflow incident was recorded this session. Not investigated against Claude Design exports. |
| RTL / LTR | Arabic RTL with `<bdi dir="ltr">` for Latin and figures; RTL QA module. Model-written pages had RTL losses (#6); native passes. |
| page overflow | QA rule `qa.overflow`, critical severity. |
| Claude Design export quirks | **Not investigated**: no export was supplied. One related observation: `apex-certificates` `.dc.html` files embed marks inline as `<svg>` with gradients, not as standalone files. |
