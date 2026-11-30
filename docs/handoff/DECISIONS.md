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

## Proposed by the owner, NOT yet adopted in this repository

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
