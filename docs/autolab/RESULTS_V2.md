# AutoLab v2 — results (generated from RESULTS_V2.json)

Fresh-gate calls: 232. CPU total 715.0 s. Fresh = gate v2 data (pinned; wording, patterns and connectors unseen by research).

## E7 reproducibility

- lockstep (small, 4 cycles): equivalent=True, steps=253
- research replay identical: True
- full-size lockstep and the 12-cycle comparison: `REPRODUCIBILITY_V2.json`

## E8 weakness discovery (12 target programs, equal budget per target: 5000 probe + 3000 replication case-evals)

| policy | categories | genuine | novel genuine | validity | genuine / 10k evals | CPU s | fresh-failure prediction TP/FP/FN/TN |
|---|---|---|---|---|---|---|---|
| fixed | 32 | 16 | 14 | 0.632 | 2.59 | 15.87 | 4/4/4/24 |
| random | 71 | 46 | 44 | 0.651 | 7.16 | 17.39 | 4/8/4/20 |
| evolved | 74 | 50 | 48 | 0.736 | 7.77 | 18.38 | 5/5/3/23 |
| learned | 39 | 26 | 24 | 0.658 | 4.17 | 17.18 | 5/3/3/25 |
| learned_transfer | 40 | 24 | 23 | 0.65 | 3.85 | 17.46 | 6/5/2/23 |

## E9 co-evolution, all six tasks, 3 seeds, equal case-eval budget

| config | fresh acc | gain vs incumbent | VERIFIED_V2 | wrong | reorder flip | shuffle flip | absent FP | visible | genuine weaknesses | case-evals | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline_first_candidate | 0.7667 | 0.0328 | 0/6 | 0.0606 | 0.1496 | 0.0 | 0.0 | None | 0 | 0 | 0.0 |
| baseline_nearest_to_target_cue | 0.8222 | 0.0883 | 2/6 | 0.005 | 0.0175 | 0.0 | 0.0 | None | 0 | 0 | 0.0 |
| conventional_ga | 0.7739 | 0.04 | 0/18 | 0.0502 | 0.115 | 0.0075 | 0.0 | 0.8183 | 0 | 1620000 | 6.05 |
| evolving_challenger_evolved | 0.8148 | 0.0809 | 5/18 | 0.0197 | 0.0539 | 0.0 | 0.0 | 0.8472 | 66 | 1615618 | 34.59 |
| evolving_challenger_learned | 0.7954 | 0.0615 | 4/18 | 0.0326 | 0.0705 | 0.0111 | 0.1056 | 0.8426 | 42 | 1617874 | 33.11 |
| evolving_challenger_random | 0.8124 | 0.0785 | 4/18 | 0.0282 | 0.0759 | 0.0 | 0.0722 | 0.8491 | 54 | 1616857 | 34.02 |
| existing_autolab_cegis | 0.7763 | 0.0424 | 0/18 | 0.0636 | 0.1421 | 0.0 | 0.0556 | 0.8522 | 0 | 1616961 | 8.93 |
| fixed_adversarial_tests | 0.8158 | 0.082 | 4/18 | 0.0241 | 0.0789 | 0.0 | 0.05 | 0.8728 | 0 | 1614853 | 10.79 |
| random_search | 0.779 | 0.0451 | 0/18 | 0.0483 | 0.1194 | 0.0 | 0.0 | 0.8057 | 0 | 1620000 | 5.83 |

## E10 four configurations, unseen task families (deposit, start, interview)

| config | fresh acc | gain vs incumbent | VERIFIED_V2 | wrong | reorder flip | shuffle flip | absent FP | visible | genuine weaknesses | case-evals | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1_existing | 0.8105 | 0.0855 | 0/9 | 0.0956 | 0.2037 | 0.0 | 0.0 | 0.93 | 0 | 808353 | 4.38 |
| 2_independent_inventor_and_challenger | 0.8105 | 0.0855 | 0/9 | 0.0956 | 0.2037 | 0.0 | 0.0 | 0.93 | 23 | 855453 | 4.42 |
| 3_joint_evolution | 0.8724 | 0.1474 | 5/9 | 0.0317 | 0.0718 | 0.0 | 0.0 | 0.9333 | 42 | 807323 | 16.9 |
| 4_joint_plus_capabilities_and_learned_prior | 0.8304 | 0.1054 | 1/9 | 0.0619 | 0.1334 | 0.0 | 0.0 | 0.93 | 11 | 807485 | 15.64 |

## E11 recursive mechanism search vs fixed and adaptive, unseen task families

| config | fresh acc | gain vs incumbent | VERIFIED_V2 | wrong | reorder flip | shuffle flip | absent FP | visible | genuine weaknesses | case-evals | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| adaptive_coevolution | 0.8724 | 0.1474 | 5/9 | 0.0317 | 0.0718 | 0.0 | 0.0 | 0.9333 | 42 | 807323 | 17.08 |
| fixed_evolution | 0.8105 | 0.0855 | 0/9 | 0.0956 | 0.2037 | 0.0 | 0.0 | 0.93 | 0 | 808353 | 4.17 |
| recursive_meta_selected | 0.8113 | 0.0863 | 0/9 | 0.0948 | 0.201 | 0.0 | 0.0 | 0.9174 | 0 | 808482 | 4.46 |

### E10 zero-shot capability transfer

| capability | origin | program | task | fresh acc | verdict |
|---|---|---|---|---|---|
| a61d8ce0d6 | deadline | `{"seg": "clause", "bind": "nearest", "filters": [["drop_bound", "FROM"], ["drop_seg", "DEPOSIT"]], "select": ["nearest", "$TARGET"], "abstain": ["require", "$TARGET"]}` | deposit | 0.6833 | REJECTED |
| a61d8ce0d6 | deadline | `{"seg": "clause", "bind": "nearest", "filters": [["drop_bound", "FROM"], ["drop_seg", "DEPOSIT"]], "select": ["nearest", "$TARGET"], "abstain": ["require", "$TARGET"]}` | start | 0.8433 | REJECTED |
| a61d8ce0d6 | deadline | `{"seg": "clause", "bind": "nearest", "filters": [["drop_bound", "FROM"], ["drop_seg", "DEPOSIT"]], "select": ["nearest", "$TARGET"], "abstain": ["require", "$TARGET"]}` | interview | 0.915 | VERIFIED_V2 |

### E10 shared mechanism (meta-learned operator prior) — detection on unseen tasks

- deposit: fresh prior ['add_distractor+reorder_events|WRONG', 'reorder_events|WRONG']; meta-learned prior []
- start: fresh prior ['add_distractor+swap_lang|FALSE_POSITIVE', 'add_distractor+swap_lang|WRONG', 'add_distractor|FALSE_POSITIVE', 'add_distractor|WRONG', 'repick_templates|FALSE_POSITIVE']; meta-learned prior ['add_distractor+repick_templates|FALSE_POSITIVE', 'repick_templates|FALSE_POSITIVE']
- interview: fresh prior ['add_distractor+reorder_events|WRONG', 'reorder_events|WRONG']; meta-learned prior []

### E11 meta-search

best `{"inventor": "cegis", "challenger": "none", "rounds": 4, "probe_share": 0.08, "cap_per_category": 25, "selection": "pool", "reuse": true}` score 0.8256, status PAUSED_NO_PROGRESS, history [0.8022, 0.8256, 0.8256, 0.8256], mechanisms evaluated 13, cost {'case_evals': 2322882, 'cpu_s': 41.53, 'runs': 39}

## E12 limit-crossing cycles

| task | verdict | baseline visible | supported explanations | intervention | visible gain | fresh before → after | crossed on fresh |
|---|---|---|---|---|---|---|---|
| deadline | UNRESOLVED_PAUSED | 0.7533 | evidence | - | - | - | - |
| decision | CROSSED_VISIBLE | 0.7367 | evidence, evaluation | {"challenger": "evolved"} | 0.0233 | 0.81 → 0.81 | False |
| fee | CROSSED_VISIBLE | 0.8533 | evidence | {"challenger": "learned"} | 0.0767 | 0.8983 → 0.9217 | False |
| deposit | CROSSED_VISIBLE | 0.8733 | evidence, evaluation | {"challenger": "evolved"} | 0.0667 | 0.835 → 0.93 | True |
| start | NO_LIMIT_DETECTED | 1.0 | - | - | - | - | - |
| interview | CROSSED_VISIBLE | 0.9167 | evidence, evaluation | {"challenger": "evolved"} | 0.0833 | 0.7533 → 0.915 | True |

## E13 v1 gate passes on fresh data

| task | where | program | fresh acc | incumbent | wrong | absent FP | reorder flip | verdict |
|---|---|---|---|---|---|---|---|---|
| fee | /e3_reuse/fee[8] | `{"seg": "none", "bind": "nearest", "filters": [["drop_bound", "$VETO"]], "select": ["first"], "abstain": ["never"]}` | 0.835 | 0.855 | 0.1467 | 0.65 | 0.3167 | REJECTED |
| deadline | /e1_runs/deadline[18] | `{"seg": "none", "bind": "nearest", "select": ["min"], "abstain": ["require", "$TARGET"], "filters": [["drop_bound", "FROM"], ["drop_seg", "TUITION"], ["drop_bound", "WINDOW"]]}` | 0.5633 | 0.5633 | 0.0 | 0.0 | 0.0 | REJECTED |
| deadline | /e1_runs/deadline[24] | `{"seg": "none", "bind": "nearest", "filters": [["drop_prev", "FROM"], ["drop_prev", "WINDOW"], ["drop_prev", "MINED_NEG_deadline_1"]], "select": ["min"], "abstain": ["require", "$TARGET"]}` | 0.5633 | 0.5633 | 0.0 | 0.0 | 0.0 | REJECTED |
| fee | /e1_runs/fee[16] (validation-selected) | `{"seg": "clause", "bind": "nearest", "select": ["first"], "abstain": ["never"], "filters": [["drop_seg", "$VETO"]]}` | 0.8967 | 0.855 | 0.0433 | 0.25 | 0.1833 | REJECTED |
| fee | /e1_runs/fee[17] (validation-selected) | `{"seg": "none", "bind": "nearest", "select": ["last"], "abstain": ["never"], "filters": [["drop_bound", "$VETO"]]}` | 0.845 | 0.855 | 0.1367 | 0.65 | 0.425 | REJECTED |
| fee | /e1_runs/fee[18] | `{"seg": "none", "bind": "nearest", "select": ["max"], "abstain": ["never"], "filters": [["drop_bound", "$VETO"]]}` | 0.795 | 0.855 | 0.1867 | 0.65 | 0.0833 | REJECTED |
| fee | /e1_runs/fee[19] | `{"seg": "clause", "bind": "nearest", "select": ["first"], "abstain": ["never"], "filters": [["drop_seg", "$VETO"], ["drop_seg", "$VETO"]]}` | 0.8967 | 0.855 | 0.0433 | 0.25 | 0.1833 | REJECTED |
| fee | /e1_runs/fee[24] (validation-selected) | `{"seg": "none", "bind": "nearest", "filters": [["drop_prev", "$VETO"], ["drop_bound", "$VETO"]], "select": ["first"], "abstain": ["never"]}` | 0.9567 | 0.855 | 0.0433 | 0.25 | 0.1167 | REJECTED |

