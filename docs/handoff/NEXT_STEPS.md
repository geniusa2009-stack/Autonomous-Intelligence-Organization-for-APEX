# Next steps — local continuation

The goal is the APEX Editorial Design System / Publishing Engine: structured APEX content in, production-quality APEX
PDF out, built from the approved Claude Design references with reusable coded templates. The local session has the
reference files; the cloud session did not.

## Phase 0 — Orient (no code changes)
0.1 Read `docs/handoff/LOCAL_SESSION_HANDOFF.md`, `DECISIONS.md`, `KNOWN_ISSUES.md`, this file, then
    `references/README.md`.
0.2 Run the bootstrap in `START_LOCAL.md`. Confirm `264 passed` and that `apex-one release baseline` prints UNCHANGED.
0.3 **Decide the implementation stack and record it in `DECISIONS.md`.** The options:
    (a) build the reference templates inside the existing Python HTML/CSS compiler, reusing A4 pages, Chromium PDF,
        QA, fact locks and release;
    (b) a new React + TypeScript renderer that the Python pipeline calls, still printing through Chromium.
    Base the choice on what the reference Project HTML actually looks like after Phase 1, not before.

## Phase 1 — Reference audit (read-only)
1. Inspect every supplied reference folder under `references/` and fill `references/reference-manifest.json`: one
   entry per real reference, with SHA-256 for each file.
2. Audit every Project HTML export: structure, CSS, fonts, page sizing (real A4?), inline SVG, scripts, external
   resources.
3. Audit each corresponding reference PDF: page count, page size, fonts embedded, vector vs raster, text extractable.
   `apex_one/qa/print/__init__.py::check_pdf` can be reused for this.
4. Write `REFERENCE_AUDIT.md`: per reference, what it is, its pages, page families, and any discrepancy between its
   HTML and its PDF.

## Phase 2 — Visual DNA
5. Write `APEX_VISUAL_DNA.md`: grid, margins, type scale, colour use, rules, imagery, footer/robot treatment and
   RTL/LTR behaviour, as observed **in the references**.
6. Identify shared design tokens. Map them against `config/apex_brand.yaml` and mark each one confirmed, conflicting
   or new. Do not change the genome until the owner confirms. Keep APEX MUN out.
7. Identify template-specific patterns: page families per reference, and which content slots each family needs.

## Phase 3 — Shared page and print foundation
8. Implement or adapt the shared foundation: A4 page container, margins, footer/robot slot, font loading, print CSS,
   and a PDF build through Chromium. Prove the foundation with a single blank-plus-footer page compared against one
   reference page.

## Phase 4 — Templates, in order
9. **Directory** (Global Scholarships & Schools Directory), if it is among the supplied references.
10. **STAR Guide** page families, if supplied.
11. The remaining approved references, one at a time. Each template takes structured content and must never
    hard-code facts.

## Phase 5 — Verification
12. Add visual regression tests: render each template with fixed content and compare it to the reference PDF page.
    Use a per-page image diff with a recorded tolerance, plus the existing print and geometry QA.
13. Compare the generated PDFs with the references side by side and record every remaining difference in
    `KNOWN_ISSUES.md`.

## In parallel — owner actions (still blocking production; see HUMAN_ACTIONS_REQUIRED.md)
- the official APEX brand package (`docs/brand-intake/BRAND_HANDOFF_CHECKLIST.md`);
- the real approver (`APPROVER_SETUP.md`);
- one real opportunity pilot (`REAL_OPPORTUNITY_PILOT.md`).

## Do not
- Redesign an approved reference, or edit any file under `references/` after it is registered.
- Use APEX MUN assets for APEX.
- Rasterize pages into images for the PDF.
- Change routing or memory policy, or update the baseline, without the deliberate workflow in
  PRODUCTION_ACCEPTANCE.md.
- Run `apex-one reports` without the measured artifacts (KNOWN_ISSUES.md #2).
