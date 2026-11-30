# Known issues and discoveries

The first 11 entries were observed or verified in this repository. The last section covers categories the owner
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

## Owner-listed categories — what is known

| category | known in this repository |
|---|---|
| PDF page-boundary problems | Prevented by construction: fixed-height A4 sections with `overflow:hidden`. Geometry QA flags `qa.page_bounds`, `qa.overflow`, `qa.clipping`. No incident in the native engine's golden run. **Not yet compared against any reference PDF.** |
| robot/footer splitting | The footer is positioned inside each page section (DECISIONS.md), and no splitting was observed. Not verified against references. |
| font loading / reflow | Fonts are bundled and embedded (`print.fonts_embedded` QA). No reflow incident was recorded this session. Not investigated against Claude Design exports. |
| RTL / LTR | Arabic RTL with `<bdi dir="ltr">` for Latin and figures; RTL QA module. Model-written pages had RTL losses (#6); native passes. |
| page overflow | QA rule `qa.overflow`, critical severity. |
| Claude Design export quirks | **Not investigated**: no export was supplied. One related observation: `apex-certificates` `.dc.html` files embed marks inline as `<svg>` with gradients, not as standalone files. |
