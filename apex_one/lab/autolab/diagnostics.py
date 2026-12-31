"""Failure diagnostics (which counterexamples to repair next, and with which edits) and abstraction discovery.

Four diagnostics are compared on downstream outcomes only (how fast and how far the repair search gets on
tasks they were not built on), never on their own internal scores:

  D0 random    - a random handful of failing cases, edits in random order;
  D1 surface   - failing cases grouped by what the sentence contains (candidate count, cue groups present);
  D2 confusion - failing cases grouped by what the gold and the wrongly chosen candidate are BOUND to;
                 edits that mention those groups are tried first;
  D3 learned   - D2's clusters, edits ordered by how often that kind of edit fixed that kind of confusion
                 in earlier research cycles (read from the capability library), D2 order as tie-break.

`mine_groups` is abstraction discovery: it proposes new cue groups (words that reliably precede/follow the
gold or the distractors) from the training counterexamples only, and adds them to the lexicon as primitives.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab.tasks import Task

_LETTERS = re.compile(r"[^\W\d_]+", re.UNICODE)


def role(g: str, task: Task) -> str:
    if g in ("$TARGET", task.target):
        return "$TARGET"
    if g in ("$VETO", task.veto):
        return "$VETO"
    if g.startswith("MINED_POS"):
        return "MINED_POS"
    if g.startswith("MINED_NEG"):
        return "MINED_NEG"
    return g


def edit_kind(label: str, task: Task) -> str:
    if label.startswith("pair:"):
        return "pair"
    parts = label.split(":")
    if parts[0] == "subst":
        return f"subst:{role(parts[1], task)}:{role(parts[2], task)}"
    if parts[0] in ("add", "remove") or parts[:2] in (["select", "nearest"], ["abstain", "require"]):
        return ":".join(parts[:-1] + [role(parts[-1], task)])
    return label


def _roles(groups, task) -> str:
    return "+".join(sorted({role(g, task) for g in groups})) or "-"


class Diagnostic:
    name = "base"

    def __init__(self, prior: dict | None = None):
        self.prior = prior or {}

    # signatures -------------------------------------------------------------------------------------
    def signature(self, i: int, st, ev, lex) -> str:
        raise NotImplementedError

    def abstract(self, signature: str | None) -> str:
        return signature or "-"

    def edit_kind(self, label: str, task: Task) -> str:
        return edit_kind(label, task)

    def role(self, g: str, task: Task) -> str:
        return role(g, task)

    # choice -----------------------------------------------------------------------------------------
    def choose(self, fails, st, ev, lex, rng):
        groups: dict[str, list[int]] = defaultdict(list)
        for i in fails:
            groups[self.signature(i, st, ev, lex)].append(i)
        open_ = [(s, ix) for s, ix in groups.items() if s not in st.resistant]
        if not open_:
            return None
        sig, ix = max(open_, key=lambda x: (len(x[1]), x[0]))
        return sig, (rng.sample(ix, 30) if len(ix) > 30 else ix)

    def order(self, edits, st, ev, lex, rng):
        edits = list(edits)
        rng.shuffle(edits)
        return edits


class D0Random(Diagnostic):
    name = "D0_random"

    def choose(self, fails, st, ev, lex, rng):
        if len(st.resistant) > 40:
            return None
        ix = rng.sample(fails, min(8, len(fails)))
        return f"random:{len(st.resistant)}:{ix[0]}", ix


class D1Surface(Diagnostic):
    name = "D1_surface"

    def signature(self, i, st, ev, lex):
        f = ev.feats[i]
        return f"n{len(f.cands)}|{_roles(f.present, ev.task)}"


def confusion(i, prog, ev) -> str:
    f = ev.feats[i]
    out = ev.predict(prog, "R1", f)
    bs = dsl.bound_sets(f, prog["seg"], prog["bind"])
    gold = "none" if f.gold_idx is None else ("unparsed" if f.gold_idx == -1 else _roles(bs[f.gold_idx], ev.task))
    pred = "abstain" if out is None else _roles(bs[out], ev.task)
    rel = "-" if out is None or f.gold_idx in (None, -1) else ("gold_before" if f.gold_idx < out else "gold_after")
    return f"gold={gold}|pred={pred}|{rel}"


class D2Confusion(Diagnostic):
    name = "D2_confusion"

    def signature(self, i, st, ev, lex):
        return confusion(i, st.cur, ev)

    def targeted(self, label: str, sig: str, task: Task) -> int:
        parts = dict(p.split("=", 1) for p in sig.split("|") if "=" in p)
        gold, pred = set(parts.get("gold", "").split("+")), set(parts.get("pred", "").split("+"))
        lab = label.split(":")
        g = role(lab[-1], task) if len(lab) >= 3 else None
        positive = lab[0] == "add" and lab[1] in ("keep_bound", "keep_seg", "keep_prev")
        negative = lab[0] == "add" and lab[1] in ("drop_bound", "drop_seg", "drop_prev")
        if g and g in gold and (positive or lab[:2] == ["select", "nearest"] or lab[:2] == ["abstain", "require"]):
            return 2
        if g and g in pred and negative:
            return 2
        if lab[0] == "subst" and g and g in gold:
            return 2
        if "abstain" in pred and lab[0] in ("abstain", "remove"):
            return 1
        if "none" in gold and (lab[:2] == ["abstain", "require"] or negative):
            return 1
        if lab[0] == "select" or lab[0] == "set":
            return 1
        return 0

    def order(self, edits, st, ev, lex, rng):
        edits = list(edits)
        rng.shuffle(edits)
        return sorted(edits, key=lambda e: -self.targeted(e[0], st.signature or "", ev.task))


class D3Learned(D2Confusion):
    name = "D3_learned"

    def _rate(self, sig: str, kind: str) -> float:
        acc, tried = self.prior.get((sig, kind), (0, 0))
        m_acc, m_tried = self.prior.get(("*", kind), (0, 0))
        # Laplace-smoothed, backed off to the edit kind's overall success rate
        return (acc + 2 * (m_acc + 1) / (m_tried + 2)) / (tried + 2)

    def order(self, edits, st, ev, lex, rng):
        edits = list(edits)
        rng.shuffle(edits)
        sig = self.abstract(st.signature)
        return sorted(edits, key=lambda e: (-self._rate(sig, edit_kind(e[0], ev.task)),
                                            -self.targeted(e[0], st.signature or "", ev.task)))


def prior_from_logs(logs) -> dict:
    """Edit-success statistics from earlier cycles' CEGIS edit logs: {(signature, kind): (accepted, tried)}."""
    out: dict = {}
    for sig, kind, accepted in logs:
        for key in ((sig, kind), ("*", kind)):
            a, t = out.get(key, (0, 0))
            out[key] = (a + int(bool(accepted)), t + 1)
    return out


DIAGNOSTICS = {c.name: c for c in (D0Random, D1Surface, D2Confusion, D3Learned)}


# ------------------------------------------------------------------------------- abstraction discovery
def _context_ngrams(f, c) -> set[str]:
    """1-3 word n-grams directly before / after a candidate, inside its clause, never across a number."""
    t = f._t
    seg_lo = max([b for b in f._bounds if b <= c.start], default=0)
    seg_hi = min([b for b in f._bounds if b >= c.end], default=len(t))

    def words(chunk: str, reverse: bool) -> list[str]:
        toks = chunk.split()
        toks = toks[::-1] if reverse else toks
        out = []
        for tok in toks[:3]:
            if any(ch.isdigit() for ch in tok):
                break
            w = " ".join(_LETTERS.findall(tok))
            if not w:
                break
            out.append(w)
        return out[::-1] if reverse else out

    before, after = words(t[seg_lo:c.start], True), words(t[c.end:seg_hi], False)
    grams = set()
    for n in (1, 2, 3):
        if len(before) >= n:
            grams.add(" ".join(before[-n:]))
        if len(after) >= n:
            grams.add(" ".join(after[:n]))
    return grams


def _pattern(grams: list[str]) -> str:
    return "|".join(rf"(?<!\w){re.escape(g)}(?!\w)" for g in sorted(grams, key=len, reverse=True))


def mine_groups(ev, lex, st, min_support: int = 4, pos_precision: float = 0.9, neg_precision: float = 0.97,
                cap: int = 12) -> int:
    """Propose MINED_POS / MINED_NEG cue groups from training counterexamples. Charged one pass."""
    ev.charge(len(ev.feats))
    pos, neg = Counter(), Counter()
    fail_gold, fail_pred = Counter(), Counter()
    for f in ev.feats:
        out = ev.predict(st.cur, "R1", f)
        failing = out != f.gold_idx
        for i, c in enumerate(f.cands):
            grams = _context_ngrams(f, c)
            (pos if i == f.gold_idx else neg).update(grams)
            if failing and i == f.gold_idx:
                fail_gold.update(grams)
            if failing and out is not None and i == out:
                fail_pred.update(grams)
    target_rx = lex.regex(ev.task.target)
    known = {g for g, p in lex.groups.items() if g.startswith("MINED")}

    def select(counter, other, prec, fail_counter):
        chosen = []
        for g, k in counter.items():
            tot = k + other[g]
            if (k >= min_support and k / tot >= prec and fail_counter[g] >= 2 and not target_rx.search(g)
                    and (" " in g or len(g) >= 3)):          # single function words ("is") are not cues
                chosen.append(g)
        chosen.sort(key=lambda g: (-fail_counter[g], len(g), g))
        minimal = []
        for g in chosen:
            if not any(re.search(rf"(?<!\w){re.escape(m)}(?!\w)", g) for m in minimal):
                minimal.append(g)
        return minimal[:cap]

    added = 0
    rnd = len(known) // 2 + 1
    for kind, grams in (("POS", select(pos, neg, pos_precision, fail_gold)),
                        ("NEG", select(neg, pos, neg_precision, fail_pred))):
        if grams and grams not in lex.mined_terms.values():
            # a mined group EXTENDS a concept: target cues + new positive words, veto cues + new distractor words
            base = lex.groups[ev.task.target if kind == "POS" else ev.task.veto]
            name, k = f"MINED_{kind}_{ev.task.name}_{rnd}", rnd
            while name in lex.groups:          # never rebind an existing group name to a new pattern
                k += 1
                name = f"MINED_{kind}_{ev.task.name}_{k}"
            lex.add(name, f"(?:{base})|{_pattern(grams)}")
            lex.mined_terms[name] = grams
            for f in ev.feats:
                dsl.add_group(f, name, lex)
            added += 1
    return added
