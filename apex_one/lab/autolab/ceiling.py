"""Capability-ceiling diagnostics (AutoLab v4): competing explanations, measured on VISIBLE data only.

For one task, a found program and its lexicon, every dev error of the found program is put in exactly one class:

  no_candidate      the gold value is not among the candidates        -> representation / semantic information
  unsolvable        no program of the bounded R1 space answers it      -> synthesis-language limit (or information)
  other_program     some bounded program answers it, but not the best  -> one program cannot cover the distribution
                    single program on dev (the dev oracle)                (composition / conditional needed)
  oracle_solves     the dev oracle answers it                          -> search or training signal, split by:
      search          a program with HIGHER train fitness than the found one exists in the space
      signal          the dev oracle's train accuracy is <= the found program's: training data does not prefer it

Also: candidate recall and cue presence (semantic information in the input), train-equivalent programs and their
dev spread (under-determination: how many programs the training signal cannot tell apart), and token ties (two
candidates in one whitespace word: a representation defect, detectable without labels).
The dev oracle is NOT a method: it is chosen on dev and only bounds what a single program could do.
"""

from __future__ import annotations

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.limitcycle import bounded_space


def _mask(p, feats, task) -> int:
    m = 0
    for i, f in enumerate(feats):
        if dsl.run_r1(p, f, task) == f.gold_idx:
            m |= 1 << i
    return m


def token_ties(feats) -> float:
    """Share of cases where two candidates fall in the same whitespace word (word distance cannot separate them)."""
    n = 0
    for f in feats:
        ws = [dsl._widx(f, c.start) for c in f.cands]
        n += len(ws) != len(set(ws))
    return n / max(1, len(feats))


def diagnose(task, lex, train_cases, dev_cases, found: dict, max_programs: int | None = None) -> dict:
    tr = [dsl.featurize(c, task, lex) for c in train_cases]
    dv = [dsl.featurize(c, task, lex) for c in dev_cases]
    answered = [f for f in dv if f.gold is not None]
    cue = sum(task.target in f.present for f in answered) / max(1, len(answered))
    rec = sum(f.gold_idx is not None and f.gold_idx >= 0 for f in answered) / max(1, len(answered))
    found_tr, found_dv = _mask(found, tr, task), _mask(found, dv, task)
    union, best, n = 0, (-1, None, 0), 0
    max_tr, best_tr = -1, (-1, 0, None)        # best TRAINING program of the space (exhaustive search)
    equiv = []                                   # dev accuracies of programs as good as `found` on train
    ftr = bin(found_tr).count("1")
    for p in bounded_space(task, lex):
        n += 1
        mt, md = _mask(p, tr, task), _mask(p, dv, task)
        union |= md
        kd, kt = bin(md).count("1"), bin(mt).count("1")
        max_tr = max(max_tr, kt)
        if (kt, -dsl.program_size(p)) > best_tr[:2]:
            best_tr = (kt, -dsl.program_size(p), p)
        if kd > best[0]:
            best = (kd, p, kt)
        if kt >= ftr:
            equiv.append(kd)
        if max_programs and n >= max_programs:
            break
    oracle = _mask(best[1], dv, task)
    cls = {"no_candidate": 0, "unsolvable": 0, "other_program": 0, "oracle_solves": 0}
    for i, f in enumerate(dv):
        if found_dv >> i & 1:
            continue
        if f.gold is not None and (f.gold_idx is None or f.gold_idx < 0):
            cls["no_candidate"] += 1
        elif not union >> i & 1:
            cls["unsolvable"] += 1
        elif not oracle >> i & 1:
            cls["other_program"] += 1
        else:
            cls["oracle_solves"] += 1
    split = "search" if max_tr > ftr else "signal"
    nd = len(dv)
    return {"programs_scanned": n, "dev_n": nd, "found_dev": round(bin(found_dv).count("1") / nd, 4),
            "found_train": round(ftr / len(tr), 4), "max_train_in_space": round(max_tr / len(tr), 4),
            "dev_oracle": round(best[0] / nd, 4), "dev_oracle_train": round(best[2] / len(tr), 4),
            "dev_oracle_program": best[1], "best_train_program": best_tr[2],
            "best_train_program_dev": round(bin(_mask(best_tr[2], dv, task)).count("1") / nd, 4), "union_coverage": round(bin(union).count("1") / nd, 4),
            "candidate_recall": round(rec, 4), "cue_presence": round(cue, 4),
            "token_ties_dev": round(token_ties(dv), 4), "token_ties_train": round(token_ties(tr), 4),
            "train_equivalent_programs": len(equiv),
            "train_equivalent_dev_range": [round(min(equiv) / nd, 4), round(max(equiv) / nd, 4)] if equiv else None,
            "errors": {k: round(v / nd, 4) for k, v in cls.items()},
            "oracle_gap_cause": split if cls["oracle_solves"] else None}
