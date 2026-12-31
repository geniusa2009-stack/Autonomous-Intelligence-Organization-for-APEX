# AutoLab protected-gate access audit (v1, v2, v3, v4)

Computed by `experiments_v3.e20_audit` from `RESULTS.json` (v1), `RESULTS_V2.json` (v2) and the v3 ledger. Kinds:

- **independent evaluation**: one pre-declared final program per research run, judged once; nothing flows back;
- **repeated candidate evaluation**: several candidates from the same run judged on the same protected data; no
  choice was made from the result inside AutoLab, but a reader comparing them is selecting;
- **repeated candidate selection**: gate results fed back into research (they chose or steered candidates);
- **report-only / development**: fixed programs, prediction targets, gate construction and tests.

## v1 gate (protected 400 + expert 43; one fixed set)

| access | n | kind |
|---|---|---|
| E1 final program + validation-selected program (2 per run, 93 runs) | 186 | independent evaluation (both choices were made on dev before the gate) |
| E3 capability reuse | 20 | independent evaluation |
| E5 four selection policies per run | 120 | repeated candidate evaluation |
| E6 runner research cycles | 9 | **repeated candidate selection**: the runner read which gate checks failed to choose the next paradigm, and seeded its library with VERIFIED programs |
| development and tests | not logged | unknown |

Consequence: v1's deadline gate passes came from about 100 accesses to one set with no multiple-comparison
correction (KNOWN_ISSUES #51). The v1 fee programs that passed were later REJECTED by fresh gate v2.

## v2 fresh gate

| access | n | kind |
|---|---|---|
| E9, E10, E11, E12, E13 final programs | 220 | independent evaluation |
| E8 prediction targets | 12 | report-only (the target the challenger's predictions were scored against) |
| E13 calls before the candidate-loading fix | 6 | discarded |
| baseline evaluations while building the gate | 12 | development (the one-sided order check was found and fixed then, before any research result) |

E13's candidates had been selected by gate v1 on v1's protected set. Their v2 evaluation is independent of that
selection. The v2 fresh data was inspected during v2 analysis and is now treated as development data.

## v3 fresh gate

| access | n | kind |
|---|---|---|
| E18 final programs (8 configs × 6 tasks × 3 seeds = 144 requests) | 86 | independent evaluation |
| identical content requested again (same task, program and lexicon) | 58 | served from the ledger record; no new access |
| smoke test on the first, superseded build | 1 | development (no rule changed afterwards) |
| `tests/test_autolab_v3.py::test_gate_v3_output_is_aggregate_only` | 1 per test run | development (one fixed heuristic) |
| real-source probe (one official page, report-only) | 3 | report-only; not in any verdict |

The first v3 build shared two template fragments with train/dev wording. A test found them; the templates were
reworded and the file was rebuilt and re-pinned before any v3 research ran.

Gate code is outside autonomous modification: `tests/test_autolab_v3.py::test_autonomous_modules_never_touch_a_gate`
and `tests/test_autolab.py::test_only_the_gate_reads_protected_data`.

## v4 session (Session 23): gate v3 fresh data reused, and the new gate v4

Each ledger is single-use per run and deduplicates identical requests (same family, program and lexicon). One run
has two ledgers: one for gate v3 (the six development families) and one for gate v4 (`cycle_year`,
`fee_conflict`). Two full runs accessed the gates. The first was inspected; then analysis code changed (E21 replay
moved outside the timing, E22 search-hypothesis test added, E24 median reach rule and fixed policies added). No
research-selection code, policy space, gate or threshold changed between the runs.

| run | gate | requests | accesses | served from record | accesses by experiment |
|---|---|---|---|---|---|
| first full run (superseded) | v3 | 303 | 129 | 174 | E21 65, E26 38, E27 26 |
| first full run (superseded) | v4 | 48 | 24 | 24 | E26 16, E27 8 |
| reported run (`RESULTS_V4.json`) | v3 | 315 | 144 | 171 | E21 66, E22 8, E26 41, E27 29 |
| reported run (`RESULTS_V4.json`) | v4 | 50 | 26 | 24 | E22 2, E26 16, E27 8 |

Kinds:
- E21, E26 and E27 final programs: **independent evaluation**. One final program per research run, judged once;
  nothing flows back into research.
- E22 (search hypothesis): **repeated candidate evaluation**. Each family's found program and the exhaustive
  best-training program are judged on the same data. No choice depends on the result; both were fixed on training
  data before the gate.
- Gate v4 development: one smoke evaluation of `gate_v3.SIMPLE_HEURISTIC` plus `real_source_probe` after pinning;
  no research choice depends on it. `tests/test_autolab_v4.py` evaluates one fixed heuristic per test run.
- Real-source probe (two CNCF pages): **report-only**; not part of any verdict.
- Quick dry runs used stub gates (no protected access).

The first v4 build was checked for template-fragment overlap with train/dev wording before pinning; none was found.
Gate v4 has no metamorphic or material-weakness check, so its verdicts are weaker evidence than gate v3's. The gate
v3 fresh data has now been reused across v3 and v4 (273 more accesses in this session: 129 + 144) and should be treated as development
data from here on.

Isolation: `tests/test_autolab.py::test_only_the_gate_reads_protected_data` (now covering `gate_v4.py`) and
`tests/test_autolab_v4.py` (budget, families, transfer and ceiling never import a gate; only gate v4 reads its fresh
file).
