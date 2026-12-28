# AutoLab protected-gate access audit (v1, v2, v3)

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
