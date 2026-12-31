# APEX ONE ULTRA — Progress log

Last updated: 2026-11-29 (session 7: brand-intake readiness)

**Overall maturity: ARCHITECTURE_COMPLETE + OFFLINE_PIPELINE_VALIDATED; LOCAL_MODEL_ROUTING_VALIDATED (evaluation
scope); DESIGN_MODEL_VALIDATION and VISION_GATE PARTIAL; remote compute, real opportunity and production NOT
validated.** See ULTRA_QUALITY_REPORT.md for the per-level reasons.

## Session 1 (foundation) — phases 0–13: DONE (111 tests) — see git history up to 7th commit.

## Session 2 — phases 14–30

| Phase | Status | Evidence |
|---|---|---|
| 14 Live providers | DONE (honest statuses) | LIVE_PROVIDER_REPORT.md; `apex-one providers live-test`; 5 cloud providers NETWORK_BLOCKED, Gemini CREDENTIALS_REQUIRED, local llama.cpp LIVE_TESTED per model (stored in artifacts/live/local_live_results.json) |
| 14b Local inference | DONE | llama.cpp built from source; 4 GGUF models acquired from Docker Hub `ai/` (sha256 verified): Gemma 3 4B, Qwen3-VL 4B, Nemotron 3 Nano 4B, gpt-oss 20B; `apex-one local status|acquire|serve|stop` |
| 15 General council benchmark | DONE (6 local models; see FINAL_MODEL_MATRIX.md) | apex_one/compute/benchmark/council.py, scripts/run_local_council.py; results → artifacts/bench/council_scores.json → registry overlay (`capability_source: apex-benchmark`) |
| 16 Design arsenal activation | DONE (evidence per system) | DESIGN_MODEL_ACTIVATION.md, config/design_activation.yaml — 30 systems; none of the specialist checkpoints is reachable (HF denied) |
| 17 APEX design bench (15 page types) | DONE (native + 6 model page writers; KEEP NATIVE everywhere) | APEX_DESIGN_BENCH.md, apex_one/lab/benchmarks/apex_design_bench.py; native baseline vs tournament measured on all 15 types; local LLM page writers queued (5 key types each) |
| 18 Vision Council | WIRED; calibration DONE: no robust judge (absolute quality NOT_MEASURED) | apex_one/vision/council.py; VISION_QA runs only calibrated-reliable judges (stamped by model digest), else NOT_MEASURED; weak pages → MUTATION |
| 19 PosterReward | PROTOCOL_REIMPLEMENTED (weights unreachable) | apex_one/vision/pairwise.py: order-swapped, consistency-required, strict-majority pairwise; disagreements + failures stored |
| 20 Comprehension ≥ 95, rhythm ≥ 93 | DONE | golden ULTRA J-9aee654ead70: comprehension 98.9, rhythm 94.0, all 10 targets PASS (incl. new arabic_typography 100) |
| 21 Genome extraction | DONE (no approved APEX documents supplied yet) | apex_one/design/genome_extraction.py, `apex-one genome ingest|principles`; tested on our own PDF only |
| 22 Anti-copy / anti-repetition | DONE | apex_one/design/similarity.py; tournament novelty; per-job qa/anti_copy.json (brand vs layout similarity separate) |
| 23 Ultra evolution | DONE | ULTRA = 64 seeded candidates for important pages (APEX_ULTRA_CANDIDATES ≤ 256), 844 candidates in golden ULTRA; pairwise finalists when reliable judges exist |
| 24 Mixture of design experts | DONE | apex_one/design/models/moe.py: semantic gate (type → reading family → default), measured evidence, margin rule, licence-gated |
| 25 A/B/C preference dataset | DONE (no human labels yet) | `apex-one preference sheet|record`; winner, ranking, reason, controlled tags; never auto-trained |
| 26 GraphicDesignBench | DONE offline (6/39 tasks, n=2); full dataset unreachable | lica-gdb 0.2.1; apex_one/lab/benchmarks/gdb_provider.py via the $0 broker; full dataset on HF is unreachable → smoke bundle only |
| 27 Asset contracts | DONE; ASSETS MISSING | assets/apex/, config/asset_contract.yaml, `apex-one assets validate`; compiler embeds what validates; Brand Production Gate blocks real jobs (currently 4 assets MISSING) |
| 28 Arabic typography | DONE (deterministic) + council TypographyJudge when calibrated | qa/typography: letter-spacing, italics, leading, punctuation, tatweel; rendered detect cases 4/4 |
| 29 Real opportunity job | BLOCKED (environment) | `create-guide "Berea College Fall 2027"` → BLOCKED at SOURCE_DISCOVERY; berea.edu, educationusa, studyinthestates, commonapp, travel.state.gov all denied by egress proxy (403) |
| 30 Adversarial audit | DONE; 12 of 13 findings fixed, 1 partial | independent audit → commit "Phase 30 adversarial audit fixes"; partial: approval now needs a named approver, but the local API still has no authentication (bind to 127.0.0.1 only) |

Test status: `.venv/bin/python -m pytest` → 146 passed.
Push status: pushed to origin/claude/charming-archimedes-2guzc9.


## Session 3 — real intelligence validation (2026-10-12)

| Item | Status | Evidence |
|---|---|---|
| 1 Background evaluations | DONE (queue ALL DONE; Q8_K_XL / gpt-oss RESOURCE_BLOCKED) | scripts/validation_queue.py, artifacts/bench/queue_state.json; restarted after a container move (native llama.cpp build died with SIGILL → portable rebuild) |
| 2 No blind overall ranking | DONE | MODEL_COMPARISON_MATRIX.md (per task, same-task winners only); router has no "overall" fallback |
| 3 Qwen3-VL contradiction | DONE (VISION_CALIBRATION_ANALYSIS.md; position bias / judgement, not perception) | VISION_CALIBRATION_ANALYSIS.md; experiments E0–E4 in the queue |
| 4 Stronger vision judge | DONE in session 4: none found | remote vision routes all blocked/keyless; Qwen3-VL 8B ended CANONICAL_640_ONLY (advisory 640 px finalist judge only), Gemma 3 12B UNQUALIFIED |
| 5 Design activation states | DONE | DESIGN_MODEL_ACTIVATION.md: one final_state per system (LIVE_TESTED 1, ADAPTER_TESTED_ONLY 1, NETWORK_BLOCKED 6, HARDWARE_BLOCKED 7, DEPENDENCY_MISSING 6, RESEARCH_ONLY 8, NOT_IMPLEMENTED 1) |
| 6 Licence verification | DONE | config/license_verifications.yaml (`apex-one license verify-local`): Qwen3-VL 4B Apache-2.0 allowed; others blocked with reasons |
| 7 Authentication | DONE | apex_one/core/auth.py, tests/test_auth.py; token identity, forged-name rejection, hash-chained ledger |
| 8 Brand asset gate | DONE (assets still missing → FAIL) | `apex-one brand import`, brand fingerprint |
| 9 Model writing vs native | DONE (KEEP NATIVE on every page type) | apex_one/lab/benchmarks/page_compare.py, APEX_DESIGN_BENCH.md |
| 10 Date reasoning | DONE | apex_one/core/dates.py; firewall blocks date.* for models; regression test |
| 11 Task-specific routing | DONE | config/task_routing.yaml |
| 12 GraphicDesignBench | DONE (n=2 smoke) | 6/39 tasks runnable offline; 33 skipped (HF dataset) — not scored as zero |
| 13 Real opportunity job | PARTIAL (research stage) | CNCF LFX Mentorship 2027 Term 1 from CNCF's repository: deadline 2027-02-16 extracted; AWAITING_HUMAN |
| 14 Maturity | DONE | ULTRA_QUALITY_REPORT.md |
| 15 Regression guard | DONE | tests/test_pipeline.py::test_golden_ultra_quality_never_regresses |


## Session 4 — model validation, supervision, resource scheduler (2026-10-30 → 31)

| Item | Status | Evidence |
|---|---|---|
| Gemma 3 12B full evaluation | DONE | Text: 100 on 7 tasks; Egyptian Arabic 25; date reasoning 0 (QUALITY_ZERO). GDB: 6 tasks measured, 0 failures. Pages: 5/5 produced. Vision: UNQUALIFIED (position bias 1.0). See FINAL_MODEL_MATRIX.md and VISION_JUDGE_ROBUSTNESS.md. |
| Normalized 6-model comparison | DONE (no overall winner) | FINAL_MODEL_MATRIX.md |
| Frozen production routing policy | DONE | PRODUCTION_ROUTING_MATRIX.md, docs/evidence/production_routing_policy.json |
| Server supervision + failure taxonomy | DONE | apex_one/compute/local/supervisor.py. 12 failure kinds, 4 outcome classes, 5 result states. The 14-mode fake-server drill passes. See MODEL_SERVER_RELIABILITY.md. |
| Resource scheduler | DONE | apex_one/compute/local/resources.py. EVALUATION and PRODUCTION modes, stage profiles, ADMIT/DEFER/RESOURCE_BLOCKED, memory lifecycle, recovery ratio, estimation correction. See LOCAL_MODEL_RESOURCE_MATRIX.md. |
| PAIRWISE_POSITION_BIAS gate + FailureMemory | DONE | apex_one/vision/pairwise.py, apex_one/vision/judge_failures.py |
| Provider health cache (bounded backoff) | DONE | apex_one/compute/health_cache.py |
| Stronger judge search | DONE: none found | Q8_K_XL RESOURCE_BLOCKED before download. Remote routes egress-denied or keyless. See VISION_JUDGE_ROBUSTNESS.md. |
| Native vs model pages | DONE | KEEP NATIVE on every page type (APEX_DESIGN_BENCH.md). A tie is not a win. |
| Queue concurrency incident (01:04) | FIXED | bdc6bce: queue lock + same-port DEFER. Recorded in artifacts/bench/server_reliability/queue_incidents.json. |

Test status: `.venv/bin/python -m pytest` → 197 passed, 0 failed (code identical to 65e962f).

## Session 5 — shortest path to a production candidate (2026-11-01 → 02)

| Item | Status | Evidence |
|---|---|---|
| Memory headroom from measured error | DONE | Evaluation 1.4 GB = ceil(1.06 GB miss + 0.30 GB spread); production 2.02 GB; tests/test_server_reliability.py::test_evaluation_headroom_exceeds_the_measured_prediction_error_bound |
| Routing freeze v2 | DONE | Full route records with EVALUATION_ONLY; 4B vs 8B on identical measurements (4B re-measured under the 8B contract); see PRODUCTION_ROUTING_MATRIX.md |
| Authoritative blockers + maturity | DONE | config/production_blockers.yaml with live probes; PRODUCTION_BLOCKERS.md, HUMAN_ACTIONS_REQUIRED.md, docs/evidence/maturity.json; PRODUCTION_READY computed |
| Gemini validation path | DONE (blocked on key) | `apex-one vision validate-gemini`: exact-model pin, all calibration steps, resumable; tests/test_gemini_validation.py |
| Approval binding | DONE | identity + job + time + artifact hash + decision + comment; refuses unreviewed bytes; FINAL refuses post-approval changes |
| Brand validation | DONE (assets missing) | `apex-one brand validate` → INCOMPLETE; contract adds font licences, usage, checksums |
| Offline real-opportunity harness | DONE | `apex-one evidence init/check/run`; a test pack runs the whole pipeline and stops only at the brand gate |
| Production load test | DONE: 10/10 PASS | apex_one/lab/load_test.py, real Qwen3-VL 4B + Chromium; MODEL_SERVER_RELIABILITY.md |
| Bugs found and fixed | DONE | supervisor double restart under concurrency; SIGKILL mislabelled OOM; render admission race; tie counted as win; vacuous routing validation |
| Report consistency audit | DONE | tests/test_report_consistency.py |

Test status: `.venv/bin/python -m pytest` → 230 passed, 0 failed (code identical to the final commit of 2026-11-02).

## Session 6 — production closure (2026-11-03)

| Item | Status | Evidence |
|---|---|---|
| Repository consistency | DONE | 7 reports carried a commit-less stamp; every report is now stamped with the generating commit and the test enforces it |
| Validated baseline | DONE | docs/evidence/APEX_ONE_OFFLINE_VALIDATED_BASELINE.json; `apex-one release baseline`; drift fails the tests |
| Routing freeze | DONE | routing-decision hash in the baseline; changes need evidence, contract, licence, tests, regeneration, a reasoned baseline update |
| Acceptance rule (machine-readable) | DONE | config/production_acceptance.yaml; PRODUCTION_ACCEPTANCE.md; `apex-one release check` |
| Release vs experimental blockers | DONE | every blocker categorised; experimental never shown by `release check` |
| Brand intake | DONE | BRAND_PACKAGE_INTAKE.md; structured package; licence evidence; corrupted-font, unlisted-file, symlink and traversal rejection; staged install; `apex-one brand checksums` |
| Approver setup | DONE | APPROVER_SETUP.md; `apex-one auth history` |
| Real opportunity pilot | DONE | REAL_OPPORTUNITY_PILOT.md |
| FINAL export and release verification | DONE | `apex-one release export` (refused unless FINAL with intact binding) and `apex-one release verify` |
| First production runbook | DONE | FIRST_PRODUCTION_RUNBOOK.md, with recovery steps |
| `apex-one local serve` | FIXED | now refused unless PRODUCTION_MODE admits the model beside a renderer |

Test status: `.venv/bin/python -m pytest` → 248 passed, 0 failed (code identical to the final commit of 2026-11-03).

## Session 7 — brand-intake readiness (2026-11-29)

| Item | Status | Evidence |
|---|---|---|
| Brand asset audit | DONE | docs/brand-intake/ASSET_INVENTORY.md: both SVGs are placeholders; 8 OFL fonts are technically fine but lack the full licence text; the palette is a design-genome candidate, not confirmed |
| Intake workspace | DONE | docs/brand-intake/ (README, manifest.example.yaml, usage_rules.example.md, checklists); holds no importable asset |
| `apex-one brand doctor` | DONE | runs the importer's own dry run; importer now also rejects duplicate keys, unsupported manifest version, template markers, one file serving two roles, unsupported file types, unknown backgrounds and unfinished usage rules |
| Checksum workflow | VERIFIED | deterministic; generate → paste → doctor/dry-run pass → one changed byte fails → an unlisted file fails |
| Approver preflight | VERIFIED | in a throwaway auth folder: token shown once, store holds hashes only (mode 600), revocation re-blocks the release check, ledger intact |
| Pilot preflight | VERIFIED | test brand + test pack: release candidate → approval bound to the artifact hash → FINAL → release verify → export; a test pack never counts as real |
| Bug: `evidence run` reported release_candidate = False at a real release candidate | FIXED | the flag reads the job status |
| Bug: acceptance evidence lived only in gitignored artifacts | FIXED | probes fall back to committed docs/evidence; the load-test record is a labelled transcription of the committed report; `apex-one reports` now keeps a copy |
| Reports | NOT regenerated (deliberate) | docs/evidence/REPORT_REGENERATION_PENDING.json |

Test status: `.venv/bin/python -m pytest` → 264 passed, 0 failed (code identical to the final commit of 2026-11-29).

## Session 8: local session, reference registration and visual audit (2026-12-01)

| Item | Status | Evidence |
|---|---|---|
| Approved references 1–7 registered (immutable, read-only) | DONE | references/reference-manifest.json (schema 2): 1 shared project archive + 6 PDFs; Berea Brief has no PDF |
| Reference audit, visual DNA, template families, page-profile proposal | DONE | docs/design-system/ |
| Plain-HTML references reproduce their approved PDFs | VERIFIED | STAR, Berea Guide and demo: 0 changed pixels at 150 dpi, offline Chromium |
| Stack, page-profile, typography, token, logo and registry decisions | ADOPTED | docs/handoff/DECISIONS.md |
| macOS Chromium discovery | FIXED | apex_one/compute/hardware.py; tests/test_hardware_portability.py (7 tests) |
| WeasyPrint fallback without Pango/GObject | FIXED (clean skip) | tests/conftest.py, tests/test_render_qa.py |
| Server-reliability tests in the agent sandbox | ENVIRONMENT | os.killpg PermissionError (KNOWN_ISSUES #12) |

Test status: `.venv/bin/python -m pytest` → 267 passed, 3 failed, 1 skipped of 271 collected (inside the Claude Code sandbox; 2 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 8b: page-profile spike, Directory reproduction (2026-12-01)

| Item | Status | Evidence |
|---|---|---|
| Validated page profiles (A4 default, LETTER) | DONE | config/page_profiles.yaml, apex_one/document/page_profiles.py |
| Legacy A4 output unchanged | VERIFIED | 13-page golden fixture: identical normalised HTML and DOM geometry, 0 differing pixels |
| Editorial token layer (reference palette, no gold) | DONE | config/editorial_tokens.yaml |
| Directory reproduced from structured data | VERIFIED | 0 differing pixels vs references/01-directory at 72/150/300 dpi (zoom) |
| Zoom vs transform | MEASURED, zoom chosen | docs/design-system/PAGE_PROFILE_SPIKE.md |
| Reference vs production separation | DONE | reference output stamped; refused at RC / approve / FINAL / export; production refuses without a VALID brand |

Test status: `.venv/bin/python -m pytest` → 290 passed, 3 failed, 1 skipped of 294 collected (inside the Claude Code sandbox; 2 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 8c: STAR Method Guide, Letter reproduction and A4 reflow (2026-12-01)

| Item | Status | Evidence |
|---|---|---|
| STAR Letter reproduction (38 pages) | VERIFIED | 0 differing pixels at 150/300 dpi; page 38 at 72 dpi 0.0217 % (rendering engine); text, glyphs, images, paths identical |
| Compile-time engine chrome + bidi | DONE | equals the engine JS on all 38 pages |
| Components (repeat-driven) | DONE | 519/572 blocks typed (90.7 %) |
| Fonts / Type3 | VERIFIED | reference faces only (Chromium audit); Type3 glyphs identical; Arabic extraction identical |
| STAR A4 reflow | DONE (human review pending) | 38 pages, no overflow, 38 footers/robots/page numbers |
| Editorial QA profile | DRAFT (inactive) | config/editorial_qa_profile.yaml; 0 issues on Directory and STAR |

Test status: `.venv/bin/python -m pytest` → 312 passed, 4 failed, 1 skipped of 317 collected (inside the Claude Code sandbox; 3 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 9: Berea College Fall 2027 Guide and the generalized Spotlight pipeline (2026-12-20)

| Item | Status | Evidence |
|---|---|---|
| Environment pinned (Playwright 1.65.2, Chromium 1255) | DONE | find_chromium prefers the installed Playwright's declared build; Directory and STAR re-verified first |
| Generalized template-engine migration + per-document stylesheets | DONE | scripts/migrate_engine_reference.py (STAR, Berea) |
| `data-field` binding layer | DONE | apex_one/document/editorial/fields.py; 11 unit tests; 9 Berea bindings equal the engine's |
| Berea Letter reproduction (33 pages) | VERIFIED | 0 differing pixels at 72/150/300 dpi; DOM equals the engine JS on all 33 pages |
| Spotlight components | DONE | comparison, facts, mistakes, route, closing_panel; 524/587 Berea blocks typed |
| Berea A4 reflow | DONE (human review pending) | 33 pages, no overflow, chrome intact |
| Editorial QA profile (draft) | REFINED, still inactive | running-text rule extended; contrast recorded as a candidate |
| Regression gate | TIGHTENED | 0.005 % per page (was 0.05 %) |

Test status: `.venv/bin/python -m pytest` → 342 passed, 3 failed, 1 skipped of 346 collected (inside the Claude Code sandbox; 2 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 10: TGS 2027-28 Spotlight and the React-source migration path (2026-12-21)

| Item | Status | Evidence |
|---|---|---|
| TGS source audit (React / dc-runtime) | DONE | REFERENCE_AUDIT.md §3.5: 23 DocPages, 885 inline styles, 146 blocks, runtime rules |
| React-source migration path | DONE | dc_source.py static reader + scripts/migrate_react_reference.py; no React, Babel, CDN or script in the output |
| TGS Letter reproduction (23 pages) | VERIFIED | 0 differing pixels at 72/150/300 dpi; text, fonts, images, paths identical |
| Source validation | DONE | page bodies byte-equal to the expanded source; logic port equals the source logic |
| DocPage components | DONE | 85/146 blocks typed (58.2 %); 8 shared Spotlight components |
| TGS A4 variant | DONE (human review pending) | 23 pages, no overflow, chrome intact |
| Negative controls | DONE | checklist swap: page 21 only; one deadline digit: 0.003 % (under the gate), caught by text |
| Editorial QA profile (draft) | MEASURED on 7 outputs, still inactive | 0 issues; class-less sources noted as a gap |
| Regressions | VERIFIED | Directory 0 px; STAR unchanged (known p38 72 dpi); Berea 0 px; legacy A4 identical |

Test status: `.venv/bin/python -m pytest` → 370 passed, 3 failed, 1 skipped of 374 collected (inside the Claude Code sandbox; 2 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 11: FLEX Global 2027-28 and the shared React-source migration (2026-12-21)

| Item | Status | Evidence |
|---|---|---|
| FLEX source audit + TGS comparison | DONE | REFERENCE_AUDIT.md §3.6; FLEX_REPRODUCTION.md architecture table |
| Shared React-source path reused | VERIFIED | same reader, migration, components, chrome, renderer; TGS YAML re-migrates byte-identical |
| FLEX Letter reproduction (28 pages) | VERIFIED | text, fonts, images, paths identical; 0 pages differ at 100 dpi; ≤ 2 pages per dpi of float noise (≤ 0.001 %) |
| Shared Spotlight components | PROVEN on two documents | all 8 byte-exact in TGS and FLEX; FLEX 114/190 typed (60.0 %) |
| FLEX-only variants | DONE | story_bank, question_list, plan_steps, checklist_rows, muted paragraph |
| Negative controls | DONE | plan swap caught by pixels; one deadline digit (0.0047 %) caught by text only |
| FLEX A4 variant | DONE (human review pending) | 28 pages, no overflow, chrome intact |
| Editorial QA profile (draft) | REFINED, still inactive | geometry card count; 0 issues on 9 outputs; FLEX p19 at the limit |
| Regressions | VERIFIED | Directory 0 px; STAR unchanged (known p38 72 dpi); Berea 0 px; TGS 0 px; legacy A4 identical |

Test status: `.venv/bin/python -m pytest` → 395 passed, 4 failed, 1 skipped of 400 collected (inside the Claude Code sandbox; 3 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 12: editorial stabilization (2026-12-21)

| Item | Status | Evidence |
|---|---|---|
| Two migration paths frozen and documented | DONE | EDITORIAL_ARCHITECTURE.md; tests/test_editorial_architecture.py |
| Cross-document matrix (Directory, STAR, Berea, TGS, FLEX) | DONE | EDITORIAL_ARCHITECTURE.md, from recorded measurements |
| Silver divider and `text-wrap:pretty` paragraph | DECIDED: kept verbatim | not identical; TGS copies are inside the cover |
| Card-density rule (≤ 16 pass, > 16 fail; max of class and geometry) | CONFIRMED, draft | 7 rule cases tested; profile draft and inactive |
| Contrast | candidate only | five requirements in the profile and the QA doc |
| A4 review package | DONE (gitignored) | artifacts/lab/a4-review/ (4 PDFs + contact sheets) |
| Regression | VERIFIED | 147 editorial tests passed; 8 recompiled HTML builds byte-identical to the stored builds; legacy A4 hashes equal |
| QA activation | KEEP DRAFT | two approved references not yet evaluated (KNOWN_ISSUES #35) |

Test status: editorial tests only (`tests/test_editorial*.py`): 147 passed, 0 failed (the new architecture test file then 4 passed). The full suite was not re-run this session; the last full result stays the FLEX-phase record in CURRENT_STATE.json.

## Session 13: Berea 2027 Brief, structural reproduction and QA stress test (2026-12-21)

| Item | Status | Evidence |
|---|---|---|
| Source audit (verified from the pinned source) | DONE | REFERENCE_AUDIT.md §3.4; BEREA_BRIEF_REPRODUCTION.md |
| Template-engine path reused, extended narrowly | DONE | optional stylesheet and label; opt-in card/stat/banner; STAR and Berea YAML re-migrate byte-identical |
| Brief Letter reproduction (27 pages) | VERIFIED (structural) | engine-runtime equivalence: DOM 27/27, 3,226 elements and 1,030 text runs at 0.00 px, styles and images equal; no pixel parity claimed (no PDF) |
| data-field bindings | VERIFIED | 9 bindings, exact values and positions; missing / unknown / empty / out-of-range fail |
| Typed coverage | 300 / 353 (85.0 %) | 53 verbatim |
| Fonts, bidi, network | VERIFIED | 2 custom faces, no fallback; 177 `<bdi>` equal to the engine; 0 requests |
| Card density | MEASURED: 16 fails | p19: 17 by class, 18 by geometry (KNOWN_ISSUES #36, #37); limit not raised |
| Brief A4 | DONE (human review pending) | 27 pages, no overflow, chrome intact, no running text < 14 px |
| QA profile on 11 outputs | KEEP DRAFT | 0 issues on the 9 earlier outputs; 1 on Brief Letter and A4 (p19) |
| Reference-mode marker | FIXED | `html_mode` independent of attribute order (KNOWN_ISSUES #39) |
| Regressions | VERIFIED | 8 recompiled HTML builds byte-identical; legacy A4 hashes equal |

Test status: editorial tests (`tests/test_editorial*.py`): 171 passed, 0 failed. Full suite `.venv/bin/python -m pytest` → 425 passed, 4 failed, 1 skipped of 430 collected (inside the Claude Code sandbox; the same 3 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 14: engine component demo and the final editorial QA evaluation (2026-12-21)

| Item | Status | Evidence |
|---|---|---|
| Demo source + PDF audit | DONE | ENGINE_DEMO_REPRODUCTION.md; REFERENCE_AUDIT.md §3.7 |
| Template-engine path reused | DONE | registry entry + pin only; opt-in card/stat/banner; previous content re-migrates byte-identical |
| Gate A: engine-runtime equivalence | VERIFIED | 10/10 pages; 1,115 elements, 239 text runs at 0.00 px; styles, images, 2 `<bdi>`, 9 bindings equal |
| Gate B: approved-PDF parity | VERIFIED | pixel-identical at 72 / 150 / 300 dpi; text, line breaks, fonts, 286 images, vector paths equal |
| Negative controls | DONE | one digit (0.0046 % pixels, below tolerance: caught by text), block swap, 12 px margin: each caught on its page only |
| Coverage | 65 / 89 (73.0 %) | 24 verbatim one-offs / near-misses (KNOWN_ISSUES #41) |
| Density model | REPLACED (draft) | semantic units, limit 16 unchanged; approved max 10; 13/13 outputs 0 issues; Letter = A4 per page |
| Demo A4 | DONE (human review pending) | 10 pages, no overflow, chrome intact; artifacts/lab/a4-review/ |
| Regressions | VERIFIED | 10 recompiled HTML builds byte-identical; legacy A4 hashes equal |
| QA activation verdict | READY TO ACTIVATE (not activated) | owner decisions + wiring remain (EDITORIAL_QA_PROFILE.md) |

Test status: editorial tests (`tests/test_editorial*.py`): 194 passed, 0 failed. Full suite `.venv/bin/python -m pytest` → 449 passed, 3 failed, 1 skipped of 453 collected (inside the Claude Code sandbox; 2 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 15: editorial QA in the release pipeline, REPORT_ONLY (2026-12-21)

| Item | Status | Evidence |
|---|---|---|
| Release path | INTEGRATED | editorial candidate flow (8 stages, fixed order) + `editorial_qa_problems` in `h_release_candidate` and `approval_binding_problems`; EDITORIAL_QA_RELEASE.md |
| Operating modes | DONE | OFF / REPORT_ONLY / BLOCKING; default REPORT_ONLY; BLOCKING tested, not enabled |
| QA report + summary | DONE | `editorial_qa_report.json` (schema v1, deterministic except the PDF hash) + `editorial_qa_summary.md` |
| Identity binding | DONE | content / HTML / PDF / profile sha256 + mode + self digest; stale, missing, copied, edited reports detected |
| Gates | UNCHANGED | brand / approver / real opportunity reported separately, all NO; reference candidates unreleasable |
| Profile | UNCHANGED rules | thresholds and severities as in 50edf25; `status: draft`; contrast candidate only |
| Entry point | DONE | `apex-one editorial candidate <content.yaml> --out <dir>`; `apex-one release check --candidate <dir>` |
| Regressions | VERIFIED | 11 reference HTML builds + Directory byte-identical; legacy A4 hashes equal |

Test status: editorial tests (`tests/test_editorial*.py`, inside the full run): 224 passed, 0 failed. Full suite `.venv/bin/python -m pytest` → 478 passed, 4 failed, 1 skipped of 483 collected (inside the Claude Code sandbox; 3 sandbox-blocked server-reliability tests and the stale test-count check; not green).

## Session 16: mixed-script text integrity (2026-12-22)

| Item | Status | Evidence |
|---|---|---|
| Accented Latin split by isolation | FIXED | Unicode Latin script class in `bidi.py`; "São Paulo" is one run |
| Mixed Arabic / English rows split into columns | FIXED for new documents | COHERENT text layout; approved reproductions keep APPROVED_ENGINE |
| Bracket pairs split across directions | FIXED for new documents | COHERENT runs never take half of a pair |
| `text_integrity` QA rule | ADDED (REPORT_ONLY) | 5 signals; 26 findings on the first AFS render, 0 on the rerun; synthetic failing and legitimate controls |
| References | UNCHANGED | 13 builds byte- and pixel-identical to 32bafe9; legacy A4 hashes equal |
| Known remainder | OPEN | number ranges and digit-led dates (KNOWN_ISSUES #46, fixed in Session 17); split rows in approved sources (#45) |

Test status: editorial tests (`tests/test_editorial*.py`, inside the full run): 327 passed, 0 failed. Full suite `python -m pytest` → 581 passed, 4 failed, 1 skipped of 586 collected (inside the Claude Code sandbox; 3 sandbox-blocked server-reliability tests and the stale test-count check; not green).

---

## Session 17: semantic left-to-right tokens (2026-12-22)

| Item | Status | Evidence |
|---|---|---|
| Ranges, dates, times, percentages, amounts drawn in reverse | FIXED for new documents | `semantic_tokens.py`, isolated whole in the COHERENT text layout |
| Plain numbers | NOT ISOLATED | negative tests, plus a render that measures 11 plain numbers in correct order |
| `token_order` QA signal | ADDED (REPORT_ONLY, major) | the previous AFS render gives 4 findings, the rerun of the same YAML 0 |
| References | UNCHANGED | 13 builds byte- and pixel-identical to 1c3d622; legacy A4 hashes equal |
| Report provenance record | CORRECTED | `text_integrity.js` was missing from REPORT_REGENERATION_PENDING.json since 1c3d622 |
| Known remainder | OPEN | reversed values and split rows in approved sources (KNOWN_ISSUES #45, #46) |

Test status: editorial tests (`tests/test_editorial*.py`, inside the full run): 497 passed, 0 failed. Full suite `python -m pytest` → 752 passed, 3 failed, 1 skipped of 756 collected (inside the Claude Code sandbox; 2 environment-blocked server-reliability tests and the stale test-count check; not green).

---

## Session 18: the same PDF in every viewer (2026-12-22)

| Item | Status | Evidence |
|---|---|---|
| Silver boxes over gradient text in Apple PDFKit | FIXED for new documents | `pdf_safe.py`: solid palette silver, 0 soft masks; Exeter pages 1, 6, 14, 18 and AFS pages 1, 7, 14 are clean |
| Silver chip without its dark band in PDFKit | FIXED for new documents | the background colour hidden under an opaque gradient is dropped |
| Compatibility boundary | MOVED | `text_layout.py`, shared by the guide and DocPage compilers |
| `renderer_compatibility` QA rule | ADDED (REPORT_ONLY by itself) | Chromium against PDFKit and MuPDF; 12 negative and 7 legitimate controls in both engines; evidence goes stale if the report is missing or changed |
| Real candidates | RERUN | Exeter and AFS content unchanged; 0 findings in every engine |
| References | UNCHANGED | 13 builds byte- and pixel-identical to 6a81355; legacy A4 hashes equal |
| Known remainder | OPEN | the approved references keep the PDFKit defect (KNOWN_ISSUES #47) |

Test status: editorial tests (`tests/test_editorial*.py`, inside the full run): 558 passed, 0 failed. Full suite `python -m pytest` → 813 passed, 3 failed, 1 skipped of 817 collected (inside the Claude Code sandbox; 2 environment-blocked server-reliability tests and the stale test-count check; not green).

---

## Session 19: no silently cut content (2026-12-26)

| Item | Status | Evidence |
|---|---|---|
| Overfull pages squeezed boxes and hid their last lines | FIXED for new documents | `COHERENT_CSS` in `guide_document.py`: page blocks keep their height, so the page overflows and QA reports it |
| Hidden text in QA | ADDED to `page_integrity` (REPORT_ONLY) | `hiddenText` in `geometry.js`; `tests/test_editorial_hidden_content.py` (15 tests); QA profile unchanged |
| Real candidates | RERUN | the first Culver Batten pass now fails on pages 6 and 16; the final Culver and Exeter pages are pixel-identical; AFS page 5 was re-spaced to fit |
| References | UNCHANGED | files and builds as before; no hidden text in the six template-engine references (159 pages) |
| Known remainder | OPEN | only text is measured, and cuts of 2 px or less are tolerated (KNOWN_ISSUES #48) |

Test status: editorial tests (`tests/test_editorial*.py`): 573 passed, 0 failed, after one test was updated for the new rule and its file rerun. Full suite `python -m pytest` → 827 passed, 4 failed, 1 skipped of 832 collected (inside the Claude Code sandbox; 3 environment-blocked server-reliability tests and the stale test-count check; not green).

---

## Session 20 (local Mac): intelligent composition engine (2026-12-27)

| Item | Status | Evidence |
|---|---|---|
| Structured content → paginated document, no manual pages | ADDED (`kind: composition`) | `docs/EDITORIAL_COMPOSITION.md`; `apex-one editorial compose / lift / explain` |
| Culver, AFS, Exeter on Letter and A4 | COMPLETE, 0 editorial QA findings | `scripts/composition_validate.py`; same words as the manual pages (independent word count) |
| Completeness, integrity, balance, bounded repair | ADDED (REPORT_ONLY) | 18 rendered negative controls (`tests/test_composition_controls.py`), stress tests on both papers |
| Held-out comparison | engine 10/10 right on the first pass, fixed layout 6/10 | `scripts/composition_benchmark.py holdout` |
| Learning | NO MEASURED BENEFIT, rejected by its gate, inactive | KNOWN_ISSUES #60 |
| Transparent text in new documents | FIXED | an inline `color:transparent` hid text once its class lost the gradient (`pdf_safe.py`) |
| References | UNCHANGED | files equal; 14 reference compiles byte-identical to 137c3d5; their pixel tests pass |
| Known remainder | OPEN | KNOWN_ISSUES #59 (hand-made blocks too tall for Letter), #61 (balance is not a design judgement) |

Test status: every test file, run in parts because of the machine's memory: 939 passed, 3 failed, 1 skipped of 943 collected (2 server-reliability tests that need more free memory and also fail on 137c3d5, and the stale test-count check; not green).

### Sparse pages (engine 1.1.0, 2026-12-27)

| Item | Status | Evidence |
|---|---|---|
| Half-empty pages in composed documents | FIXED for Culver, AFS, Exeter | emptiest content page 49% → 68%; Letter 73% or more; Culver Letter 18 → 17 pages; same words as before |
| Balance score blind to empty pages | FIXED | an AFS page 49% full scored 100; limits checked against all 7 references, none is flagged |
| Text ending in a colon separated from its list | REDUCED | new page-break cost; still parted on AFS Letter page 7, where keeping it leaves page 6 half empty |
| References | UNCHANGED | 14 reference compiles byte-identical; their pixel tests pass |
| STAR on Letter | still UNRESOLVED | 39 → 41 pages around two worksheets taller than the page |

Test status: every test file, run in parts: 946 passed, 3 failed, 1 skipped of 950 collected (the same 3 as above; not green).

---

## Session 20: autolab, zero-token limit discovery (2026-12-27, cloud container)

| Item | Status | Evidence |
|---|---|---|
| Measured weakness | CHOSEN | rule extractor takes the first date or amount in multi-value sentences (deadline 0.343, decision 0.583, fee 0.870 on protected) |
| Limit detection | DONE | plateau, then exact R0 ceiling (deadline 0.800 overall, 0.623 multi-candidate, target 0.95), then switch; a counterfactual shortcut test |
| Alternative algorithm | FOUND for fee | deposit veto in the cue–candidate graph; gate VERIFIED in 6 runs; not adopted (KNOWN_ISSUES #49) |
| Deadline / decision | NOT IMPROVED | deadline passes rely on a date-order shortcut (#50); decision limited by unseen cue wording |
| Reuse and policy learning | MEASURED | exact-check policy: 110.5 → 28.6 evaluations; warm start from other tasks and the learned diagnostic did NOT help |
| Production code | UNCHANGED | `apex_one/lab/autolab/` only; CLI `apex-one lab autolab-*`; `docs/autolab/` |

Test status: `tests/test_autolab.py` 14 passed. Full suite `python -m pytest` in the cloud container: 802 passed, 20 failed,
24 skipped of 846 collected (not green). 19 editorial pixel-parity tests fail on this container's Chromium 1243;
the pinned build is 1255 (KNOWN_ISSUES #26). One was confirmed failing without this session's changes. The 20th
failure is the stale test-count check (#13). The skips are environment-dependent server tests.

## Session 21: AutoLab v2, weakness discovery, co-evolution, limit crossing (2026-12-28, cloud container)

| Item | Status | Evidence |
|---|---|---|
| Refactor discrepancy (#51) | ROOT-CAUSED, FIXED | mined-group name rebinding + stale features; fast path = rebuild for 31,066 steps (30.5 s vs 846 s CPU) |
| Challenger (metamorphic, 13 operators, validity classes, minimisation) | BUILT | evolved policy: 50 genuine weaknesses, 7.8 per 10k evals vs 2.6 for a fixed suite |
| Co-evolution vs existing AutoLab, equal case-evals | BETTER on fresh | 0.815 vs 0.776 (6 tasks); unseen tasks 0.872 vs 0.811; costs 3.9× the CPU |
| vs fixed adversarial suite / best deterministic rule | NOT BETTER | 0.816 / 0.822 |
| Limit-crossing cycle | 2 VERIFIED on fresh | interview 0.753 → 0.915, deposit 0.835 → 0.930 (REJECTED → VERIFIED_V2); deadline UNRESOLVED_PAUSED |
| Recursive mechanism search, meta-learned prior | NO BENEFIT | #54 |
| v1 fee proposal (#49) | FAILS fresh validation | gate v2 E13 |
| Gate v2 (fresh families, permutation twins, confident-error and absent-answer checks) | ADDED | pinned; only `experiments_v2.py` calls it |
| APEX CV engine | NOT LOCATED | no computer folder connected; no accessible repo; not concluded absent |
| Production code | UNCHANGED | |

Report: `docs/autolab/AUTOLAB_V2_REPORT.md`. Tests: `tests/test_autolab.py` + `tests/test_autolab_v2.py`, 36 passed.
Full suite (868 collected, cloud container, not green) has 20 failures:
- 19 editorial pixel-parity tests (Chromium 1243 here; the pins are 1255, #26);
- the stale test-count check (#13).

`test_generated_reports_come_from_one_commit_with_the_current_code` failed after `ffda2f1` because the lab files
were not in `docs/evidence/REPORT_REGENERATION_PENDING.json`. They are now listed there: no report reads them,
and `apex-one reports` was not run.

## Session 22: AutoLab v3, research efficiency and learning when not to evolve (2026-12-28, cloud container)

| Item | Status | Evidence |
|---|---|---|
| Why co-evolution cost 3.9× CPU | ROOT-CAUSED | challenger case-eval 714–823 µs vs inventor 6–10 µs; 66% of renders, 49% of featurisations, 75% of pool featurisations repeated |
| Memoisation + pool-feature reuse | BUILT, VERIFIED | identical outputs in 120/120 runs; full co-evolution run CPU −40–48% |
| Equal-CPU comparison (8 configs × 6 tasks × 3 seeds, gate v3) | DONE | fixed adversarial best research config (0.798, fewest material weaknesses); simple heuristic best on unseen tasks (0.823) |
| Synthesised "when not to evolve" policy | PARTIAL | keep-heuristic decisions 8/8 right; evolve decisions 1/10 clearly paid; fewer weaknesses than its engine, not better than fixed adversarial |
| v2 meta-learning failure | ROOT-CAUSED | zero fresh spread on 2 of 3 meta-train tasks; visible score anti-correlated on fee |
| Structure-conditioned learning from failure | NO TRANSFER | beats v2-style prior, loses to a random challenger on unseen tasks; no new recursive layer |
| Gate v3 (no new material weakness, beats-simple-heuristic) + access audit | BUILT | 86 accesses + 58 duplicates served from record; v1 had 9 in-loop selection accesses |
| Real source (CNCF page) | REPORT-ONLY | production parser reads 1 date; year-less rows unread (#55) |

Details: `docs/autolab/AUTOLAB_V3_REPORT.md`, `RESULTS_V3.json`, `REPRODUCIBILITY_V3.json`, `GATE_ACCESS_AUDIT.md`.
New KNOWN_ISSUES #55, #56; #53 and #54 updated. Production code unchanged; `apex-one reports` not run (new lab files are
listed in `docs/evidence/REPORT_REGENERATION_PENDING.json`).

## Session 23: AutoLab v4, capability ceiling, new APEX families and cross-domain transfer (2026-12-28, cloud container)

| Item | Status | Evidence |
|---|---|---|
| Exact CPU cap (V3 imbalance) | FIXED, VERIFIED | `budget.Clock`; search phases ≤ budget (max 0.085 s under), GA mean 2.96 s (v3 5.09 s); stop-point replays 6/6 identical; V3 outputs unchanged (16/16 fingerprints) |
| V3 conclusions under the exact cap | CONFIRMED | fixed adversarial best research config (0.804); simple heuristic best on unseen tasks (0.823) |
| Capability ceiling (7 families, competing hypotheses) | ROOT-CAUSED | not search (4× CPU and exhaustive search give no fresh gain); training signal under-determines (12–1694 tied programs); cue knowledge and candidate representation bind on fresh wording (#58) |
| New genuine families: cycle_year (production `detect_cycle_year`), fee_conflict (ContradictionHunter VALUE_CONFLICT) | BUILT | gate v4 with its own pinned fresh file; production cycle_year 0.3375 fresh (#57) |
| Transfer: less CPU than scratch on an unfamiliar family | YES, VISIBLE ONLY | 78% (cycle_year) and 87% (fee_conflict) less CPU to reach the scratch result |
| Transfer at equal CPU on fresh data | NOT ESTABLISHED | best policy +0.0175 vs independent (n = 6); direct reuse −0.138; no VERIFIED/USEFUL verdict on held-out families |
| Self-improving transfer policy | NO GAIN | selected policy equals the best fixed one; choice flipped between two runs under timing noise |
| Autonomous curriculum | NO GAIN | fresh 0.709 vs fixed order 0.709 vs independent 0.713; random 0.581 (coverage) |
| Capability records | BUILT | 30: 10 general principles, 3 family-specific, 17 shortcuts (refused outside origin) |
| Downstream product improvement | NONE | CNCF real-source probe: every program and the incumbent answer None |

Details: `docs/autolab/AUTOLAB_V4_REPORT.md`, `RESULTS_V4.json`, `REPRODUCIBILITY_V4.json`, `GATE_ACCESS_AUDIT.md`.
New KNOWN_ISSUES #57 and #58; #56 resolved; #54 updated. Production code unchanged (the lab's candidate generator
gained a lab-only "year" kind); `apex-one reports` not run (new lab files are listed in
`docs/evidence/REPORT_REGENERATION_PENDING.json`).

---

## Session 24: composition engine and AutoLab merged (2026-12-31, local Mac)

| Item | Status | Evidence |
|---|---|---|
| `claude/intelligent-composition-engine` + `claude/charming-archimedes-2guzc9` | MERGED on `claude/merge-composition-autolab` (local) | engine, QA and lab files byte-identical to their own branch |
| Issue numbers used twice | RENUMBERED | AutoLab keeps #49 to #58 (its code cites them); the composition issues #49, #50, #51 are now #59, #60, #61 |

Test status: `python -m pytest`, one process per file → 1013 passed, 3 failed, 1 skipped of 1017 collected (2 server-reliability tests that need more free memory, and the test-count check; not green).
