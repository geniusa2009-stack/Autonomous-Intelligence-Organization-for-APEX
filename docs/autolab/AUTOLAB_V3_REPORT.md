# AutoLab v3: research efficiency, when not to evolve, and learning from failure

Session 22, 2026-12-28, cloud container. Base commit `151d28b` (AutoLab v2). Zero tokens: no hosted or local
model inference, no network. Production code, references, routing, memory policy and the acceptance config are
unchanged. Numbers come from `RESULTS_V3.json` (generated: `apex-one lab autolab-v3-experiments`). Replay checks and
confidence intervals are in `REPRODUCIBILITY_V3.json`, and the gate-access audit is in `GATE_ACCESS_AUDIT.md`.

## 1. Summary

| question | answer (evidence) |
|---|---|
| Why does co-evolution cost 3.9× the CPU at equal evaluation counts? | A challenger case-evaluation costs **714–823 µs**; an inventor case-evaluation costs **6–10 µs** (E14). Each challenger test renders, classifies and featurises a new sentence; inventor evaluations reuse cached features. The evaluation count was the wrong unit of cost. |
| How much of that work is repeated? | In one interview run, 66% of renders and 49% of memoisable featurisations repeat earlier work, and 75% of pool featurisations re-featurise cases already featurised in an earlier round (E14). |
| Can the waste be removed without changing results? | Yes. Memoisation plus pool-feature reuse give **identical outputs in 120 of 120 runs** (E15), cutting a full co-evolution run's CPU by 40–48% (4.75 → 2.88 s, 4.76 → 2.46 s). |
| Does the saving buy quality at equal CPU? | Only a little. Efficient v2 co-evolution scores fresh accuracy **+0.009** over v2 co-evolution (95% CI −0.000 to +0.021) and leaves 0.22 fewer material weaknesses (CI −0.61 to +0.06). The direction is consistent, but the difference is **not significant**. |
| Which research mechanism is best at equal CPU? | **Fixed adversarial testing**, as in v2. It has the best fresh accuracy among research configs (0.798), the fewest material weaknesses (0.61 per run; significantly fewer than v2 co-evolution, −0.78, CI −1.33 to −0.22), 5/18 verified, and it used the least CPU (2.46 s against a 3.0 s budget). |
| Is a simple heuristic enough? | **On the unseen tasks, yes.** The visible-data heuristic screen has the best mean fresh accuracy (0.823 against ≤ 0.811) and the fewest material weaknesses, at 0.03 s CPU, about 1/100 of the budget. The lead is significant against CEGIS (+0.025, CI +0.013 to +0.036) and the adaptive policy (+0.016, CI +0.001 to +0.044), but not against fixed adversarial (+0.012, CI −0.006 to +0.040). No configuration made a USEFUL discovery on an unseen task. |
| Can AutoLab learn when not to evolve? | **Partly.** The synthesised policy's 8 decisions to keep the heuristic were all right by the gate's own criteria; only 1 of its 10 decisions to evolve clearly paid. It left significantly fewer material weaknesses than its own engine (−0.33, CI −0.56 to −0.11) but did not beat fixed adversarial testing or, on unseen tasks, the heuristic. |
| Why did v2 meta-learning fail? | On two of the three meta-train tasks (deadline, decision), v2 fresh outcomes had **zero spread**, so there was no signal to learn from. On the third (fee), the visible score was **anti-correlated** with the fresh outcome (ρ = −0.35; dev alone ρ = −0.50). The meta-objective rewarded noise or shortcuts (E19). |
| Does the v3 learning-from-failure mechanism transfer? | **No.** The structure-conditioned prior beats the v2-style flat prior on unseen tasks (1.60 vs 0.93 genuine weaknesses per CPU-s; recall of fresh material weaknesses 0.29 vs 0.13). It loses to uninformed exploration: random challenger 5.00 per CPU-s, recall 0.40. Downstream, conditioned co-evolution made the most USEFUL discoveries (3 of 18), but all three were on a meta-train task (decision). As instructed, no further recursive layer was added. |
| Real source material? | The production date parser reads **1 date** from the official CNCF LFX 2027 timeline page (`by January 27, 2027`). It does not read the year-less timeline rows ("Tue, Feb 16"), so no program can answer deadline, decision or start from that page. This is report-only: the labels are not confirmed by a person (new KNOWN_ISSUES #55). |

## 2. Lessons from V2 that were kept

These are treated as evidence, not as things to defend:
- adversarial co-evolution improves on plain evolution (E18 repeats this only in part: on meta-train tasks the efficient and conditioned variants beat CEGIS, 0.774 and 0.782 vs 0.766, but v2 co-evolution at equal CPU does not, 0.758);
- limit crossing on two tasks;
- fixed adversarial tests and a simple heuristic remain competitive (E18 confirms both, more strongly);
- the 3.9× CPU cost (explained in §3);
- no measured value from recursive meta-learning (explained in §6);
- the fee discoveries failing fresh validation (fee is a meta-train task in v3; its research programs are all REJECTED by gate v3, see §5).

## 3. Why research was expensive (E14, E15)

`costmodel.profile` attributes CPU to phases with cProfile cumulative times (shares overlap where phases nest):

| run (150 evals × 600 cases) | CPU s | inventor µs/eval | challenger µs/eval | featurize share | render share |
|---|---|---|---|---|---|
| interview, CEGIS only | 1.39 | 9.3 | — | 0.35 | 0.10 |
| interview, v2 co-evolution | 4.75 | 8.9 | 714 | 0.56 | 0.21 |
| interview, co-evolution + efficiency switches | 2.88 | 8.8 | 447 | 0.38 | 0.13 |
| fee, v2 co-evolution | 4.76 | 9.6 | 823 | 0.49 | 0.25 |
| fee, co-evolution + efficiency switches | 2.46 | 8.2 | 392 | 0.36 | 0.14 |

Root causes:
1. The challenger is charged one case-evaluation per featurisation, but each one also renders a scenario through the production parsers and classifies it. That makes it about 80 times dearer than an inventor evaluation over cached features.
2. Most of that work repeats: bases are re-rendered for every generator, delta-debugging re-renders the same pipelines, and the pool is re-featurised from scratch every round.

Mechanisms. The switches are opt-in, so the v2 defaults are unchanged:
- `memo.Memo` caches render and featurise per run, keyed by scenario, text, gold, task and lexicon version;
- `Lexicon.version` is bumped by every `add`;
- `Scenario.clone` replaces the generic deep copy;
- `reuse_pool_features` featurises only cases new to the pool, because mining updates earlier features in place.

Budget accounting is unchanged.

**E15: 120 runs** (6 tasks × 5 mechanisms × 4 switch settings) have identical outputs; every field except CPU matches. Total CPU: 10.25 s off, 8.73 s with memo, 8.52 s with reuse, 7.04 s with both. These runs are small, so fixed costs dominate; the saving is larger at full size (table above).

## 4. Equal-CPU comparison (E18)

Design:
- 8 configurations × 6 tasks × 3 seeds;
- budget **3.0 s CPU per research run**;
- case-evaluation budgets come from an affine cost model (`cpu = fixed + per_eval × evals`), calibrated on meta-train tasks only;
- each final program is judged once by gate v3; identical content is served from the record (58 of 144 requests).

Measured CPU is reported beside each result. The budgets were met roughly, with one exception:
- **standard evolution (GA) overran**: mean 5.09 s, 12 of 18 runs over 3.3 s, because the linear model under-predicts GA. It received about 1.7× the budget and was still the weakest research config;
- conditioned co-evolution and the adaptive policy averaged 3.02 and 3.05 s, with peaks of 3.9 and 4.0 s;
- the other configs used 2.46–2.86 s.

| config (all 18 runs) | fresh acc | wrong | material / run | VERIFIED | USEFUL | CPU s mean | gain vs incumbent / CPU-h | USEFUL / CPU-h |
|---|---|---|---|---|---|---|---|---|
| simple heuristic (visible screen) | 0.784 | 0.011 | 0.17 | 6 | 0 | 0.03 | 5232 | 0 |
| standard evolution (GA) | 0.779 | 0.036 | 1.33 | 0 | 0 | 5.09 | 24 | 0 |
| CEGIS | 0.783 | 0.032 | 1.17 | 2 | 2 | 2.77 | 49 | 144 |
| fixed adversarial | **0.798** | 0.013 | **0.61** | 5 | 2 | 2.46 | **79** | 163 |
| v2 co-evolution | 0.780 | 0.018 | 1.39 | 1 | 1 | 2.86 | 45 | 70 |
| v2 co-evolution, efficient | 0.789 | 0.017 | 1.17 | 1 | 1 | 2.52 | 63 | 80 |
| conditioned co-evolution, efficient | 0.794 | 0.022 | 0.83 | 4 | **3** | 3.02 | 58 | **199** |
| adaptive policy (synthesised) | 0.786 | 0.014 | 0.83 | 3 | 1 | 3.05 | 49 | 66 |

Unseen tasks only (deposit, start, interview; 9 runs each):

| config | fresh acc | material / run | VERIFIED | USEFUL |
|---|---|---|---|---|
| simple heuristic | **0.823** | **0.33** | 3 | 0 |
| fixed adversarial | 0.811 | 0.67 | 3 | 0 |
| standard evolution (GA) | 0.808 | 2.00 | 0 | 0 |
| adaptive policy | 0.808 | 1.00 | 0 | 0 |
| conditioned co-evolution, efficient | 0.806 | 1.11 | 1 | 0 |
| v2 co-evolution, efficient | 0.804 | 1.44 | 0 | 0 |
| v2 co-evolution | 0.802 | 1.78 | 0 | 0 |
| CEGIS | 0.799 | 1.56 | 0 | 0 |

Per-task fresh accuracy (mean of 3 seeds; `*` = one VERIFIED or USEFUL run):

| config | deadline | decision | fee | deposit | start | interview |
|---|---|---|---|---|---|---|
| incumbent | 0.564 | 0.752 | 0.768 | 0.978 | 0.738 | 0.668 |
| simple heuristic | 0.606 | 0.752 | 0.874*** | 0.978 | 0.696 | 0.796*** |
| fixed adversarial | 0.606 | 0.813** | 0.938 | 0.931 | 0.707 | 0.796*** |
| conditioned co-evolution, efficient | 0.584 | 0.816*** | 0.945 | 0.953 | 0.696 | 0.768* |
| adaptive policy | 0.584 | 0.809* | 0.902** | 0.978 | 0.696 | 0.749 |

All 10 USEFUL discoveries (verified, and better than the simple heuristic by ≥ 0.02 with a positive bootstrap bound) are on **decision**. There, the incumbent and the heuristic both score 0.752 and research reaches about 0.81 with no material weakness.

The high fee accuracies (0.94–0.95) are all REJECTED: every researched fee program has a material weakness. This is the v2 fee lesson again, now on a third wording.

No config beats the heuristic on deadline (the lexical gap, #52) or on start; the incumbent beats every config on start.

## 5. When not to evolve (E17, E18)

**Policy space** (`efficiency.py`). A research policy is a structure of six stages:
1. a heuristic screen;
2. a sufficiency probe: stop if the challenger finds no genuine weakness in the heuristic;
3. an engine: CEGIS, co-evolution with the evolved challenger, or co-evolution with the conditioned challenger;
4. staged stopping, triggered when a round's visible gain is at most ε;
5. Occam simplification;
6. a value check: keep the researched program only if its visible score is at least the heuristic's + δ and it has no more genuine weaknesses than the heuristic.

That gives 84 distinct structures. Each was evaluated exhaustively on meta-train traces using visible data only. The objective is visible robustness, minus 0.01 per genuine weakness left, minus a stated price of 0.01 accuracy per CPU-second. Staged stopping is evaluated offline by truncating a trace. That is exact: `test_staged_stopping_is_a_prefix_of_the_full_run` checks a truncated real run against its trace.

**Chosen structure:** co-evolution (evolved challenger) with a value check at δ = 0, no sufficiency stop, no staged stopping, no simplification. Its visible objective is 0.810, against 0.769 for always running co-evolution and 0.756 for always running CEGIS.

**What it did on fresh data.** It kept the heuristic in 8 runs and evolved in 10. Counterfactuals come from the other configs' results for the same (task, seed), so no extra gate access was needed:
- the **8 keep decisions were all right** by the gate's criteria: each time, the engine's program had either no higher accuracy or a new material weakness;
- of the **10 evolve decisions, 1 clearly paid** (decision seed 1: +0.064, no weakness);
- 3 raised accuracy but added material weaknesses;
- 6 were neutral or worse (interview: −0.006 to −0.128 with up to 3 new weaknesses).

The visible value check is optimistic: visible wording does not show the fresh weaknesses.

**The sufficiency stop would have been wrong**, and synthesis correctly left it out. The challenger found no genuine weakness in the heuristic on decision, the only task where research produced USEFUL discoveries. A robustness probe cannot tell whether accuracy can still be improved.

## 6. Meta-learning: why v2 failed, and the v3 alternative (E19, E16)

**Diagnosis from v2's published aggregates** (E19):

| task | v2 role | fresh spread | ρ(visible, fresh) |
|---|---|---|---|
| deadline | meta-train | 0.000 | none (no variance) |
| decision | meta-train | 0.000 | none |
| fee | meta-train | 0.430 | **−0.35** |
| interview | unseen | 0.323 | 0.99 |
| start | unseen | 0.168 | 0.55 |
| deposit | unseen | 0.228 | 0.35 |

v2's meta-search optimised a visible objective that was uninformative on two meta-train tasks and misleading on the third. Its outcome therefore reflected noise and the fee shortcut, not transferable knowledge. A second cause: the v2 prior counted any induced failure per operator, pooled over programs.

**v3 mechanism** (`metalearn.py`). An operator prior keyed by **program structure** (selector, abstention, segmentation, filters) instead of by task, with success counted only for **replicated** weaknesses. It was learned on meta-train tasks from 54 exploring probes. The control is a flat prior with the same evidence pooled.

**Evaluation on unseen tasks only** (36 distinct final programs from E18):
- probe budget 1500 featurisations, plus half that again for replication;
- precision and recall are measured against the material weaknesses gate v3 reported for the same programs; no new gate access was made.

| challenger policy | genuine weaknesses | genuine / CPU-s | precision | recall |
|---|---|---|---|---|
| fixed (one operator each) | 22 | 2.60 | 0.86 | 0.32 |
| random | **51** | **5.00** | 0.71 | **0.40** |
| evolved (v2) | 46 | 4.20 | 0.86 | 0.32 |
| learned, flat (v2-style) | 12 | 0.93 | 0.71 | 0.13 |
| learned, conditioned (v3) | 18 | 1.60 | 0.85 | 0.29 |

The conditioned prior improves on the flat one, so structure carries some information. Both learned priors lose to uninformed exploration, for three reasons visible in `RESULTS_V3.json` E16_prior:
- **Thin evidence.** Replicated success rates are 1–9% per operator; most structures have under 200 tries per operator, and CEGIS-produced structures under 110.
- **Lost diversity.** Thompson sampling then concentrates on a few operators (add_distractor, swap_lang, repick_templates) and finds fewer distinct categories.
- **Off-target operators.** Two of the three favoured operators (swap_lang, repick_templates) expose wording gaps that no gate relation tests.

In-sample (meta-train tasks) the learned priors are even weaker (flat: 0 genuine weaknesses), so they did not simply fit earlier experiments. They did not help at all.

**Downstream:** conditioned co-evolution against v2-style efficient co-evolution at equal CPU gives fresh accuracy +0.005 (CI −0.009 to +0.023) and material weaknesses −0.33 (CI −0.83 to +0.17). It did make 3 USEFUL discoveries against 1, but all on decision, a meta-train task. **No measurable transfer**, so no further recursive layer was introduced.

## 7. Independent validation: gate v3 and the access audit

**Gate v3** (`gate_v3.py`, pinned before any v3 research; gates v1 and v2 unchanged):
- third independent wording: 500 cases, in `scripts/autolab_build_fresh_v3.py`;
- a test checks that no template fragment of 7 or more characters occurs in the train or dev wording, the v1 protected or expert sets, or the v2 fresh set;
- this test found two shared fragments in the first build; both were reworded and the file rebuilt and re-pinned before any research;
- frozen twins for 8 relations (value shuffle, clause reorder, date restyle, money restyle, letter case, connectors, added distractor, answer absent);
- verdicts: REJECTED / VERIFIED_V3 / **USEFUL_DISCOVERY_V3** (also beats the simple heuristic by ≥ 0.02 with a positive bootstrap bound).

**No-new-material-weakness rule:** on every relation with at least 10 pairs, the candidate may flip correctness on at most max(0.02, incumbent's flip rate + 0.01) of the pairs.

**Ledger:** one evaluation per run id; re-requests for identical content are served from the record. Only the experiment driver calls the gate. A test enforces that no autonomous module (efficiency, metalearn, costmodel, memo, coevo, challenger, metamorphic, scenario) mentions a gate or the protected data.

**Audit** (`GATE_ACCESS_AUDIT.md`):

| gate | accesses | independent final-program evaluation | repeated evaluation or selection |
|---|---|---|---|
| v1 (one fixed protected set) | 335 recorded | 206 | 120 (E5: four candidates per run) + **9 in the research loop** (E6 runner: failed-check names steered the next cycle, and VERIFIED programs seeded the library) |
| v2 fresh | 250 | 220 | 12 report-only prediction targets, 6 discarded before a fix, 12 made while the gate was built |
| v3 fresh | 86 (+58 duplicates served from the record) | 86 | 0; development accesses listed (1 smoke test on the superseded build, plus one fixed heuristic per test run) |

v1's deadline "passes" (KNOWN_ISSUES #51) came from about 100 accesses to one protected set, which is repeated candidate selection.

## 8. Failures and limits (honest list)

- **Equal CPU is approximate.** GA received about 1.7× the budget. The adaptive policy's probes made it overrun by up to 1.0 s. Fixed adversarial ran under budget and still won.
- **Small counts.** 10 USEFUL discoveries in 144 runs, all on one task; most accuracy differences between research configs are inside their confidence intervals.
- **The designer has seen v2's unseen tasks.** v3 reuses v2's six task types, and I designed v3 knowing v2's results on deposit, start and interview. The wording is new; the task definitions are not.
- **Visible proxies remain the bottleneck.** The value check, the staged-stop signal and the synthesis objective all read visible data, and visible data overstated research benefit on interview and understated weaknesses on fee.
- **Real-source probe: n = 1 document**, labels not confirmed by a person. It shows a parser gap, not a model-quality result.
- **Research CPU is still dominated by rendering and the production parsers** inside the challenger (E14: about 0.4 ms per challenger test after the fixes).

## 9. What would most improve discovery per CPU-hour next

1. Run **fixed adversarial augmentation plus a heuristic screen** as the default research mechanism. It is the cheapest and the most robust config here.
2. Make the decision to evolve depend on a **held-out visible wording**: a third template pool kept from research, not dev. The v3 failure was optimism on visible data.
3. Drop the learned operator priors. Use random or evolved challengers until a prior beats random exploration on unseen tasks.
4. Fix the cost model for GA (non-linear evaluation cost) before any further equal-CPU claim.
5. The year-less date gap on the real CNCF page is a production parser issue (#55). It needs a reviewed extractor change, with a human-confirmed label set; it is not something AutoLab can fix.
