# Local session handoff — read this first

Branch: `claude/charming-archimedes-2guzc9` · Repository: https://github.com/geniusa2009-stack/Autonomous-Intelligence-Organization-for-APEX
Prepared: 2026-11-30 at the end of the cloud session. Companion documents: `DECISIONS.md`, `KNOWN_ISSUES.md`,
`NEXT_STEPS.md`, `START_LOCAL.md` (this folder) and `references/README.md`.

## 0. The one thing to understand before anything else

**Next objective (stated by the owner).** Build the **APEX Editorial Design System / Publishing Engine** from about
9 approved Claude Design references. The aim: structured APEX content goes in, and a production-quality APEX PDF
document comes out, using reusable coded templates.

**What this repository is today.** It is **APEX ONE**, a Python system that already turns structured content into
A4 PDF guides through its *own* native design engine. That engine is the design genome in `config/apex_brand.yaml`
plus a compiler and a layout tournament. It was built and validated in earlier sessions.

**The references have not arrived yet.** No Claude Design reference, export or PDF was supplied in the cloud
session. As a result:
- no template in this repository was built from an approved reference;
- the "9 approved references" work has **not started**;
- **React + TypeScript was not adopted.** There is no JavaScript or TypeScript application here. The stack is Python 3.13 + HTML/CSS + Playwright/Chromium.

Whether the reference-driven templates are built inside the existing Python compiler or in a new stack is the
**first decision of the local session** (NEXT_STEPS.md, Phase 0). Reuse matters: the existing pipeline already
provides A4 pages, PDF output, print/geometry QA, fact locking, approval and release.

## 1. Current architecture (exact)

| layer | what | path |
|---|---|---|
| language / packaging | Python ≥ 3.12 (developed on 3.13); setuptools; console script `apex-one` | `pyproject.toml` |
| CLI | Typer; every command listed by `apex-one --help` | `apex_one/apps/cli/main.py` |
| API / UI | FastAPI on 127.0.0.1 (`apex-one api`); a minimal studio page | `apex_one/apps/api/main.py`, `apex_one/apps/studio/static/index.html` |
| job pipeline | state machine: research → editorial → design → render → QA → release candidate → human approval → FINAL | `apex_one/core/state_machine/`, `apex_one/core/governor/runner.py` |
| content model | Document AST (pages → semantic nodes → blocks → text runs; facts reference Fact Locks) | `apex_one/document/ast/builder.py`, `apex_one/document/ast/runs.py` |
| facts | evidence extraction, claim verification, Fact Lock (≥ 2 sources or human confirmation) | `apex_one/research/`, `apex_one/research/verification/` |
| design tokens | **design genome**: palette, fonts, typography, A4 page, forbidden effects (invariants) + evolvable gene space (archetype, columns, type scale, …) | `config/apex_brand.yaml`, loader `apex_one/design/genome/genome.py` |
| layout | candidate generation + tournament over genes; repair; similarity / anti-copy | `apex_one/design/tournament/tournament.py`, `apex_one/design/repair/`, `apex_one/design/similarity.py` |
| HTML compiler | AST + genes → HTML/CSS; **one `<section class="page">` per A4 page**; footer (robot + page number) inside each page | `apex_one/document/compiler/compiler.py` (`compile_page` line ~198, footer ~237), CSS `apex_one/document/compiler/styles.py` (`.page` 210 × 297 mm, line ~42) |
| PDF | Playwright Chromium `page.pdf(format="A4", print_background=True, prefer_css_page_size=True)` — vector, not raster | `apex_one/vision/render/renderer.py` (line ~101); DOM metrics `apex_one/vision/render/dom_metrics.js` |
| fonts | bundled OFL fonts embedded in the PDF: IBM Plex Sans Arabic, Readex Pro, IBM Plex Mono | `apex_one/assets/fonts/`, CSS `font_css()` in `styles.py` |
| QA | print (page count, A4 size, embedded fonts, extractable text), geometry (overflow, clipping, margins, page bounds, collisions, line length), RTL, typography, accessibility/contrast, brand, hierarchy, facts in DOM | `apex_one/qa/print/`, `apex_one/qa/geometry/`, `apex_one/qa/rtl/`, `apex_one/qa/typography/`, `apex_one/qa/accessibility/`, `apex_one/qa/brand/`, `apex_one/qa/deterministic.py` |
| page types (templates) | 15 semantic page types: Cover, Opening, OpportunitySnapshot, HeroFact, Timeline, ApplicationJourney, EligibilityChapter, FundingChapter, Comparison, Checklist, ApexTake, ProfileStory, Warning, Breath, Closing. Layout archetypes: hero-number, split-asymmetric, editorial-column, timeline-rail, ledger, manifesto, checklist-sheet, quiet-breath, cover-monument | `apex_one/document/ast/builder.py`, `config/apex_brand.yaml` (`gene_space`) |
| brand package | intake contract, `brand checksums / doctor / import / validate` | `apex_one/release/assets.py`, `config/asset_contract.yaml`, `BRAND_PACKAGE_INTAKE.md`, `docs/brand-intake/` |
| release | gates, authenticated approval bound to artifact SHA-256, hash-chained ledger, FINAL export, verify | `apex_one/release/__init__.py`, `apex_one/core/auth.py` |
| acceptance | machine-readable rule + live probes; `apex-one release check` | `config/production_acceptance.yaml`, `config/production_blockers.yaml`, `apex_one/lab/blockers.py` |
| baseline | `APEX_ONE_OFFLINE_VALIDATED_BASELINE` (routing / memory / acceptance hashes + contract versions) | `apex_one/release/baseline.py`, `docs/evidence/APEX_ONE_OFFLINE_VALIDATED_BASELINE.json` |
| compute (not needed for design work) | $0 model broker, local llama.cpp scheduler and supervisor, task routing | `apex_one/compute/`, `config/task_routing.yaml`, `config/local_models.yaml` |
| persistence | SQLite via SQLAlchemy + Alembic | `apex_one/persistence/`, `migrations/` |
| tests | pytest, 264 tests in `tests/` (browser tests need Chromium) | `tests/` |
| build | `pip install -e ".[dev,pdf-fallback]"`; `make test`, `make test-fast`, `make golden`, `make doctor` | `Makefile` |

## 2. What is implemented (status as of HEAD)

| feature | path | status | tests | known limitations |
|---|---|---|---|---|
| Real A4 page containers + per-page footer | `apex_one/document/compiler/` | done | `tests/test_render_qa.py`, `tests/test_design.py` | the footer uses the **placeholder** robot until the official brand is imported |
| HTML → vector PDF (Chromium) | `apex_one/vision/render/renderer.py` | done | `tests/test_render_qa.py`, `tests/test_pipeline.py` | needs a Chromium binary (`python -m playwright install chromium` locally) |
| Print + geometry + RTL + typography QA | `apex_one/qa/` | done | `tests/test_render_qa.py`, `tests/test_design.py` | no pixel comparison against reference PDFs yet (references not supplied) |
| Native design engine (genome + tournament) | `apex_one/design/` | done; primary on every page type | `tests/test_design.py`, `tests/test_pipeline.py` (golden ULTRA: comprehension 98.9, rhythm 94.0, Arabic typography 100) | the genome palette and fonts are **candidates**, not confirmed APEX brand values |
| Fact Lock + deterministic dates | `apex_one/research/`, `apex_one/core/dates.py` | done | `tests/test_research.py`, `tests/test_ultra.py` | — |
| Evidence packs (offline real-opportunity validation) | `apex_one/research/evidence_pack.py`; `apex-one evidence init/check/run` | done | `tests/test_evidence_pack.py`, `tests/test_brand_intake_and_pilot.py` | no real pilot run yet: it needs owner-supplied evidence |
| Brand intake (checksums, doctor, import, validate) | `apex_one/release/assets.py` | done | `tests/test_release_closure.py`, `tests/test_brand_intake_and_pilot.py`, `tests/test_ultra.py` | no official APEX assets supplied, so `brand validate` = INCOMPLETE |
| Approval bound to artifact hash + audit ledger | `apex_one/core/auth.py`, `apex_one/core/governor/runner.py` | done | `tests/test_auth.py`, `tests/test_release_closure.py` | no real approver created (owner action) |
| Release check / verify / export / baseline | `apex_one/apps/cli/main.py`, `apex_one/release/` | done | `tests/test_release_closure.py` | — |
| Report consistency audit | `tests/test_report_consistency.py` | done | itself | reports regeneration is pending (KNOWN_ISSUES.md #2) |
| Local-model routing, scheduler, load test | `apex_one/compute/`, `apex_one/lab/load_test.py` | done (evaluation) | `tests/test_server_reliability.py`, `tests/test_load_test.py` | model weights are not in git; not needed for design-system work |
| **Reference-driven APEX templates (9 Claude Design references)** | — | **not started** | — | references not supplied yet |

## 3. Brand state

- **APEX ≠ APEX MUN.** These are separate visual identities. No APEX MUN asset may enter the APEX package. The MUN
  repository (`geniusa2009-stack/apex-mun`) was excluded from the brand search.
- **No official APEX master-brand asset exists in any accessible repository.** The audit is in
  `docs/brand-intake/ASSET_INVENTORY.md` and covers both this repository and the cross-repository search.
- **Candidates only, in `geniusa2009-stack/apex-certificates` @ `a1003a1`:**
  - `APEX Certificate.dc.html`, lines 23–33: an inline polygon mark (viewBox `170 205 670 445`) and a stroked "APEX"
    wordmark (viewBox `0 0 250 46`);
  - line ~108: an inline "APEX robot mark" (viewBox `0 -2 172 162`, gradients);
  - the certificate colours: #1C366F, #0A1530, #142A5C, #7B7E84, #C4C6CA, #F2F3F5, #CFE0FF.
- **These candidates are not verified:**
  - there is no owner confirmation;
  - they exist only inline inside HTML templates;
  - the mark may be a trace of the Gemini-generated logo image that `PROJECT-MANIFEST.md` lists (the image itself is not in the repository);
  - Source Serif 4, the certificate font, is **not** assumed to be an APEX font.
- **`BRAND_ASSETS_VALIDATED = NO`.**

## 4. Production acceptance state

`apex-one release check` → **BLOCKED** on exactly three human inputs: BRAND_ASSETS_VALIDATED,
AUTHORIZED_APPROVER_CONFIGURED and REAL_OPPORTUNITY_VALIDATED. PRODUCTION_READY = NO.

Baseline: UNCHANGED. Its routing, memory-policy and acceptance-rule hashes match.
`docs/evidence/REPORT_REGENERATION_PENDING.json` is in place (KNOWN_ISSUES.md #2).

## 5. Validation run (2026-11-30, cloud container, Python 3.13.18)

| check | command | result |
|---|---|---|
| tests | `.venv/bin/python -m pytest -q -rfs` | **264 passed, 0 failed, 0 skipped** (1 deprecation warning: Starlette/httpx) |
| compile | `python -m compileall -q apex_one scripts` | OK |
| build | `pip wheel . --no-deps` | OK: `apex_one-*.whl` built |
| lint | `ruff check apex_one tests scripts` | **367 findings, all pre-existing style rules.** The repository has no ruff configuration and no lint gate in CI or `Makefile` (`lint` is declared in `.PHONY` but has no recipe). Not a regression of this session. |
| typecheck | — | **not configured:** no mypy/pyright config. Not run. |
| baseline | `apex-one release baseline` | UNCHANGED |
| acceptance | `apex-one release check` | BLOCKED (the 3 human inputs above) |
