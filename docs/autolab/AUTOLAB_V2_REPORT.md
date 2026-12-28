> **Followed by `AUTOLAB_V3_REPORT.md` (Session 22): research cost, equal-CPU comparison, gate v3. The v2 results below are kept unchanged.**

# AutoLab v2: weakness discovery, co-evolution, recursive mechanisms, limit crossing

Continues from `ffda2f1` (AutoLab v1, `AUTOLAB_REPORT.md`). v1 results, files and the v1 gate are unchanged.
Every number below comes from `RESULTS_V2.json` (tables in `RESULTS_V2.md`) or `REPRODUCIBILITY_V2.json`.
Reproduce with `apex-one lab autolab-v2-experiments` (12 min CPU) and `apex-one lab autolab-lockstep` (15 min).
Zero model inference: every new module is pure Python over the production date and money parsers. The import
scan in `tests/test_autolab.py` covers the new modules.

## 1. What is verified, what is exploratory, what failed

| Claim | Status | Evidence |
|---|---|---|
| The refactor's behaviour change has a root cause, and it is fixed | VERIFIED | §2; lockstep equivalent for 31,066 steps |
| The fast path preserves behaviour (CPU 30.5 s vs 846 s) | VERIFIED | full-size lockstep vs rebuild-every-step |
| Two complete limit-crossing cycles (deposit, interview) | VERIFIED on fresh data | E12: REJECTED → VERIFIED_V2 |
| Co-evolution beats existing AutoLab at equal case-evals | VERIFIED on fresh data | E9 0.815 vs 0.776; E10 unseen tasks 0.872 vs 0.811 |
| Evolving challengers beat a fixed adversarial suite | NOT SHOWN | E9: 0.815 vs 0.816; the fixed suite costs ⅓ of the CPU |
| Any search beats the best deterministic baseline | NOT SHOWN | `nearest_to_target_cue` 0.822, the best mean in E9 |
| The recursive meta-level helps | NOT SHOWN | E11: meta-selected 0.811 = fixed 0.811 < adaptive 0.872 |
| The meta-learned operator prior helps both engines | REFUTED | E10: it hid the order weakness on two of three unseen tasks |
| The v1 fee proposal (KNOWN_ISSUES #49) | FAILS fresh validation | E13: all 6 v1 passes REJECTED by gate v2 |
| Fee visible crossing (E12) | FAILED on fresh | it was a new shortcut (`select min`); §6 |
| Deadline and decision on fresh wording | UNRESOLVED | no program and no incumbent recognises the wording (§7) |

## 2. Reproducibility: root cause of the refactor discrepancy

**Symptom (v1, KNOWN_ISSUES #51).** A pre-refactor build verified the fee cycle; the shipped build did not.

**Method.**
- Reconstructed the pre-refactor runner from the session transcript.
- Added `replay.lockstep`: it steps the fast path and a runner that rebuilds from persisted state after every
  step side by side. A per-step signature is compared every step, and full state plus library every 250 steps.
- The full-size lockstep diverged at step 18,014 (cycle 6), on `MINED_POS_decision_2`.

**Cause.**
- Mined cue groups are named `MINED_<kind>_<task>_<round>`, with `round = len(known)//2 + 1`. A later mining
  round could therefore reuse an existing name and rebind it to a new pattern.
- `dsl.add_group` only added to each case's `present` set and never removed from it.
- The pre-refactor runner re-featurised every step, so it followed the rebinding. The refactored runner reused
  cached features, so it kept stale flags.

**Fix.**
- Names are never rebound: `diagnostics.mine_groups` picks the next free name.
- Re-featurising clears stale presence (`dsl.add_group`).

**After the fix.**
- The fast path equals rebuild-every-step for 31,066 steps over 9 full-size cycles (all objectives done):
  library fingerprint `f0999547f0863640`, CPU 30.5 s vs 846.4 s.
- Small lockstep (4 cycles) and research replay are identical in E7.
- Resume equivalence is still covered by the v1 test.

**Consequence.**
- The pre-refactor 12-cycle run is reproduced: fee cycle 8 VERIFIED, 411 s.
- The fixed build follows a different and now consistent path (48 s). Its fee cycle 8 reaches protected 1.000
  but is REJECTED: expert wrong rate 0.047 against the incumbent's 0.023.
- The earlier VERIFIED verdict came from the rebinding path. It is a property of a defect, not of the method.

## 3. The Challenger

- **`scenario.py`.** Cases are rendered from structured scenarios (events, values, templates, styles,
  connectors), so ground truth is a property of the events, not of the text. It adds three task families v1
  never had:
  - deposit: target DEPOSIT, veto FEE;
  - start: veto DEADLINE;
  - interview: veto NOTIFY.
- **`metamorphic.py`.** 13 operators: value shuffle and reverse, clause reorder, language swap, date and money
  restyle, connectors, templates, letter case, distractor event, target removal (maps the answer to "none"),
  extreme values, and a deliberately degenerate duplicate value.
  - `classify` labels each test VALID, INVALID (not writable, parser disagreement, or contradictory: two events
    answer the field) or MEANINGLESS (unchanged, or the gold value is duplicated).
  - Tests check truth preservation for every operator × field.
- **`challenger.py`.**
  - Generators are 1–3-operator pipelines.
  - Only induced failures on VALID tests count: right before, wrong after.
  - Each failure is minimised by delta debugging to a category (minimal operators + WRONG / MISS /
    FALSE_POSITIVE).
  - A category is GENUINE only if it replicates on dev wording as a metamorphic violation (correctness changes
    under the transformation, in either direction).
  - Four proposal policies: fixed suite, random, evolved (population with novelty fitness), and learned
    (Thompson prior over operators, optionally carried across targets).
  - `attribute` ranks competing explanations by intervening on one program component at a time.

**E8, 12 target programs, equal budget.**

| policy | genuine | novel genuine | validity | genuine / 10k evals | predicts fresh failures TP/FP/FN |
|---|---|---|---|---|---|
| fixed | 16 | 14 | 0.632 | 2.59 | 4/4/4 |
| random | 46 | 44 | 0.651 | 7.16 | 4/8/4 |
| evolved | **50** | **48** | **0.736** | **7.77** | 5/5/3 |
| learned | 26 | 24 | 0.658 | 4.17 | **5/3/3** |
| learned, prior carried across targets | 24 | 23 | 0.650 | 3.85 | **6**/5/**2** |

- The evolved policy finds 3× the genuine weaknesses of a fixed suite per case-evaluation, with the highest
  validity.
- The learned policies predict fresh-gate twin failures best. Prediction here means the 3 twin checks of gate v2
  on unseen wording.
- No policy predicts well: the best has recall 6/8 and precision 6/11.
- "Novel" means not in v1's known value-order category. Most genuine categories are distractor, template,
  reorder and absent-answer failures that v1 never tested.

## 4. Co-evolution at equal budget (E9, E10)

- Every configuration spends the same case-evaluation budget: 150 full passes over a 600-case pool.
- Inventor, challenger and selection are all charged to it. The challenger's share is reserved from it, never
  added.
- CPU is not equal. Case-evaluations of transformed scenarios cost more, so co-evolution uses 3.9× the CPU of
  CEGIS for the same budget.

**E9, six tasks × 3 seeds (fresh data).**

| config | fresh acc | VERIFIED_V2 | wrong | reorder flip | CPU s |
|---|---|---|---|---|---|
| existing AutoLab (CEGIS) | 0.776 | 0/18 | 0.064 | 0.142 | 8.9 |
| random search | 0.779 | 0/18 | 0.048 | 0.119 | 5.8 |
| conventional GA | 0.774 | 0/18 | 0.050 | 0.115 | 6.1 |
| fixed adversarial tests | **0.816** | 4/18 | 0.024 | 0.079 | 10.8 |
| evolving challenger (random) | 0.812 | 4/18 | 0.028 | 0.076 | 34.0 |
| evolving challenger (evolved) | 0.815 | **5/18** | **0.020** | **0.054** | 34.6 |
| evolving challenger (learned) | 0.795 | 4/18 | 0.033 | 0.071 | 33.1 |
| deterministic: first candidate | 0.767 | 0/6 | 0.061 | 0.150 | 0 |
| deterministic: nearest target cue | **0.822** | 2/6 | **0.005** | **0.018** | 0 |

- Adversarial feedback beats ordinary evolution at equal case-evaluations: +0.04 fresh accuracy, a third of the
  confident wrong answers, and 0 → 4–5 gate passes.
- It does not beat a fixed adversarial augmentation, which costs a third of the CPU. It does not beat the
  simplest structural baseline either.
- The visible robustness score did not rank configurations by fresh accuracy: CEGIS visible 0.852 vs evolved
  0.847.

**E10, the four configurations on unseen task families** (deposit, start, interview; 3 seeds).

| configuration | fresh acc | VERIFIED_V2 | genuine weaknesses reported |
|---|---|---|---|
| 1 existing | 0.811 | 0/9 | 0 |
| 2 inventor and challenger, independent (no feedback) | 0.811 | 0/9 | 23 |
| 3 joint evolution | **0.872** | **5/9** | 42 |
| 4 joint + capability reuse + meta-learned prior | 0.830 | 1/9 | 11 |

- Joint evolution wins, at the same case-evaluations, because the challenger supplies the evidence the training
  pool lacks (§5).
- Adding capability reuse and the prior learned on deadline/decision/fee made things worse.
- **A mechanism that benefits both engines: refuted.** The operator prior learned on the meta-training tasks
  concentrates on template and distractor operators.
  - On unseen deposit and interview, the fresh prior found `reorder_events|WRONG`; the meta-learned prior found
    nothing.
  - That is negative transfer for detection. Joint invention also got worse (row 4).

**Capability transfer.** `capgraph.py` is a versioned graph (`capability_graph.json`): role-abstract
capabilities, required groups, per-task results, challenger limitations, history, and automatically derived
opportunities (untested transfers and compositions).
- One capability transferred zero-shot: `clause / nearest $TARGET / drop FROM / drop DEPOSIT`, synthesised on
  deadline. On interview it is VERIFIED_V2 at 0.915 with no search.
- It failed on deposit (0.683) and start (order and confident-wrong checks).
- It matches the deterministic `nearest_to_target_cue` baseline on interview, so the transfer is real but not
  better than a hand-written rule.

## 5. One complete limit-crossing cycle (E12, `limitcycle.py`)

**Detect.** Fixed evolution on interview reaches train 1.000 with `select first`: a plateau, with no training
error left to learn from. Visible robustness is only 0.917. The Challenger reports `reorder_events|WRONG` and
`add_distractor+reorder_events|WRONG`, both genuine on dev wording.

**Competing explanations, and the discriminating experiment for each.**

| explanation | experiment | result |
|---|---|---|
| search | same mechanism, 2× budget | +0.000: rejected |
| representation | exhaustive scan of the bounded R1 space (48,240 programs, ≤ 1 filter) | a better program exists: rejected |
| evidence | the scan's train-equivalent set: 1,742 programs that training cannot tell apart | they differ by 0.083 on visible data: supported |
| evaluation | robust selection over the run's archive | +0.083: supported |

**Intervene.** The first supported intervention was the evidence fix: a co-evolving challenger manufactures
reordered counterexamples. The new program is `select nearest MINED_POS_interview_1`.
- Visible 0.917 → 1.000.
- Both genuine categories are gone, and re-detection finds no new ones.

**Independent check (fresh gate v2, once).**
- interview: 0.753 → **0.915**; wrong 0.162 → 0.000; reorder flip 0.259 → 0.000. REJECTED → **VERIFIED_V2**.
- deposit (same diagnosis, same intervention): 0.835 → **0.930**; wrong 0.095 → 0.000; REJECTED →
  **VERIFIED_V2**.

**Reproducible.** E12 is deterministic. One CPU-minute per task (`cpu_s` in RESULTS_V2.json).

**The cycle also concludes "unresolved" and pauses.**
- On deadline, the evidence headroom exists (0.083), but neither challenger intervention reached it: −0.037 and
  −0.133 visible. The verdict is UNRESOLVED_PAUSED.
- On start, no limit was detected and nothing was run.

## 6. Failures and limitations (all kept)

1. **Fee "crossing" was a new shortcut.**
   - The learned-challenger intervention raised visible robustness by 0.077 using `select min, abstain never`.
   - The re-detection step listed six remaining genuine weaknesses (`shuffle_values|WRONG`,
     `drop_target|FALSE_POSITIVE`, …). The acceptance rule ignored them, because it looks only at visible gain.
   - Gate v2 rejected the program: shuffle flip 0.200, absent FP 0.600.
   - The rule should also require "no new genuine categories". That change is not made: it was found using the
     fresh gate, so validating it needs a new fresh family (a gate v3).
2. **Decision "crossing"** (+0.023 visible) has no effect on fresh data (0.810 → 0.810).
3. **The recursive meta-level did not help.**
   - Meta-search over mechanisms (MAP-Elites over 8 cells, mutation and crossover, 13 mechanisms, 39 runs,
     2.3 M case-evals, 41.5 s) chose `cegis, no challenger, reuse` on the meta-training tasks.
   - It paused after 2 generations without progress (PAUSED_NO_PROGRESS).
   - On unseen tasks it equals fixed evolution (0.811) and is below adaptive co-evolution (0.872).
   - Likely cause: the meta-training signal is dominated by deadline and decision, whose fresh limit is lexical.
     No mechanism changes that, so the meta-score rewarded the cheapest mechanism.
   - The mechanism layer is inspectable data and the same operator is reused across levels, but it is not
     shown to be useful.
4. **Equal case-evaluations is not equal compute.** Co-evolution costs 3.9× the CPU of CEGIS.
   - Per CPU-second, the fixed adversarial suite is the most efficient of the search configurations.
   - Per case-evaluation, the fixed suite and the evolved challenger tie: 0.91 and 0.90 fresh-gain points per
     million.
5. **Deterministic baselines.** No search configuration beats `nearest_to_target_cue` on mean fresh accuracy.
   Search is worth it for specific tasks (fee 0.898–0.914 vs 0.872), not overall.

## 7. Independent validation and the fresh gate

**What gate v2 is** (`gate_v2.py`, data `protected/fresh_v2.json`, built by `scripts/autolab_build_fresh_v2.py`,
sha256-pinned).
- Its wording, patterns and connectors are new. v1's protected cases were inspected during v1 work and are not
  used as fresh evidence.
- It adds frozen twins: value-shuffled and clause-reordered twins, and a target-absent twin per field.
- Its checks, all module constants:
  - gain ≥ 0.05 with a bootstrap lower bound > 0;
  - confident-wrong rate ≤ max(incumbent, 0.01);
  - twin accuracy drop ≤ 0.02 and twin flip rate ≤ 0.02;
  - absent false-positive rate ≤ max(incumbent, 0.02).
- Only `experiments_v2.py` calls it, through a ledger: 232 calls in RESULTS_V2.json, plus 6 calls of a
  discarded E13 attempt (a collection bug; identical numbers).
- Tests assert that no autonomous module imports gate_v2 or names the fresh file, and that the build reproduces
  the pin.

**Disclosure.**
- While writing the gate, I ran 12 aggregate baseline evaluations (first and nearest × 6 tasks).
- Its own unit test then showed the order check was one-sided: a program that is right only *after* reordering
  passed. I added the two-sided flip-rate check before any v2 research result was judged. No program was ever
  selected on fresh data.

**E13: the v1 fee proposal fails independent validation.**
- All six fee programs that passed gate v1 are REJECTED by gate v2.
- The best one (`drop_prev $VETO, drop_bound $VETO, first, never abstain`) gains +0.10 fresh accuracy (0.957 vs
  0.855). But it answers a fee in 25% of target-absent cases, has 0.043 confident-wrong answers (incumbent
  0.017), and flips under clause reordering 11.7% of the time.
- Its "never abstain" was safe on v1 data only because v1 always had a recognisable fee or deposit cue. It
  stays a candidate and is not production-approved. KNOWN_ISSUES #49 is updated.

**Deadline and decision on fresh wording.**
- The production extractor recognises none of the 262 fresh deadline phrasings or the 114 decision phrasings.
  Examples: "the cut-off for applying is …", "outcomes are emailed on …".
- Neither does any program, because the cue lexicon is learned from training wording only.
- This is an evidence limit (the training data does not contain these cues), not a search or representation
  limit. It stays UNRESOLVED. Only new cue knowledge from a person or real documents can fix it.
- The v1 deadline gate passes (`select min`) score exactly the incumbent's 0.563 on fresh data.

## 8. Boundaries

- **No production change.** The extractor, routing, memory policy, acceptance config, baseline and references
  are untouched.
- **No gate modification by research.** The gates are written by the engineering workflow, pinned, and called
  only by the experiment script.
- **APEX CV engine: not located.**
  - No computer folder is connected to this cloud session, so the local handover and worktrees are not reachable.
  - Among the repositories accessible here, none is a CV engine; `apex-backend`'s Gemini CV builders are a
    different, model-based system.
  - That does not establish that the engine does not exist.
- **Reuse for the CV engine.** `metamorphic`/`challenger`/`coevo`/`meta`/`capgraph` depend only on
  scenario → case rendering, a featuriser and a program interpreter. A CV task needs its own scenario renderer
  and interpreter.

## 9. Files

New:
- `scenario.py`, `metamorphic.py`, `challenger.py`, `coevo.py`, `meta.py`, `limitcycle.py`, `capgraph.py`;
- `replay.py`, `gate_v2.py`, `experiments_v2.py`, `protected/fresh_v2.json`;
- `scripts/autolab_build_fresh_v2.py`;
- `tests/test_autolab_v2.py`;
- `docs/autolab/{AUTOLAB_V2_REPORT.md, RESULTS_V2.md, RESULTS_V2.json, REPRODUCIBILITY_V2.json, capability_graph.json}`.

Changed:
- `runner.py`: the fast path and `advance()`;
- `diagnostics.py`: no name rebinding;
- `dsl.py`: clear stale presence;
- the CLI: `autolab-v2-experiments`, `autolab-lockstep`.
