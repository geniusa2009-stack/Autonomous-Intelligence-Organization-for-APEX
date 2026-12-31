"""Two program representations and one fixed interpreter for each. Programs are JSON data, never code.

R0 - the incumbent's own parametric family: which of its cue alternatives are active, how a refusal cue
     acts, which candidate to pick (first/last/min/max), the window rule, the kind veto. Finite (<= 512 x 96
     points), so its best possible score can be computed exactly (`r0_ceiling`), not estimated.

R1 - a structural selection language. A sentence is a small graph: cue occurrences and candidate spans are
     nodes; each candidate is BOUND to the nearest cue (in words, optionally within its clause). A program
     segments the sentence, filters candidates by what they are bound to / what precedes them / what their
     clause contains, then selects one (first/last/min/max/nearest-to-a-group) or abstains.

Cue groups (the lexicon) start from the incumbent's own regexes and can grow: `diagnostics.mine_groups`
adds groups discovered from counterexamples (abstraction discovery). Groups are referred to by role where
possible ($TARGET / $VETO) so a program found on one task can be re-instantiated on another.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field

from apex_one.lab.autolab.tasks import Case, Task, candidates
from apex_one.research.evidence.extractor import DEADLINE_KW, NOTIFY_KW, WINDOW_KW
from apex_one.research.evidence.normalize import to_ascii_digits

# The incumbent's own cue regexes are reused verbatim; FEE/DEPOSIT/TUITION mirror the incumbent's money
# rules; FROM/TO are generic function words (authored primitives, documented as such).
BASE_GROUPS: dict[str, str] = {
    "DEADLINE": DEADLINE_KW.pattern, "WINDOW": WINDOW_KW.pattern, "NOTIFY": NOTIFY_KW.pattern,
    "FEE": r"application fee|\bfee\b", "DEPOSIT": r"deposit", "TUITION": r"tuition",
    "FROM": r"\bfrom\b|(?:^|\s)من\s", "TO": r"\b(?:to|until|through)\b|إلى|حتى",
}
SEG_SPLIT = re.compile(r"[;,،:—–]|\s(?:and|but|while)\s|\sو(?=\S)")
FILTER_KINDS = ("keep_bound", "drop_bound", "keep_seg", "drop_seg", "keep_prev", "drop_prev")
SELECTORS = ("first", "last", "min", "max")


_LATIN_WORD = re.compile(r"[a-z]{4,}")


def stem_pattern(surface: list[str]) -> str | None:
    """Morphological abstraction of a cue group from the strings it actually matched: every Latin word of
    4+ letters becomes a prefix stem (`closes` -> `clos\\w*`, `notified` -> `notifi\\w*`), so unseen
    inflections of known cue words match. None when there is no such word."""
    words = sorted({w for s in surface for w in _LATIN_WORD.findall(s.lower())})
    stems = sorted({w[:max(4, len(w) - 2)] for w in words})
    return r"\b(?:" + "|".join(stems) + r")\w*" if stems else None


def add_stem_groups(lex: "Lexicon", texts: list[str], names: list[str]) -> list[str]:
    added = []
    for g in names:
        surface = [m.group(0) for t in texts for m in lex.regex(g).finditer(to_ascii_digits(t).lower())]
        pat = stem_pattern(surface)
        if pat and f"STEM_{g}" not in lex.groups:
            lex.add(f"STEM_{g}", pat)
            added.append(f"STEM_{g}")
    return added


class Lexicon:
    def __init__(self, groups: dict[str, str] | None = None):
        self.groups: dict[str, str] = dict(groups or BASE_GROUPS)
        self._re = {k: re.compile(v, re.I) for k, v in self.groups.items()}
        self.mined_terms: dict[str, list[str]] = {}
        self.version = 0                   # bumped on every change (memo keys depend on it)

    def add(self, name: str, pattern: str) -> None:
        self.version += 1
        self.groups[name] = pattern
        self._re[name] = re.compile(pattern, re.I)

    def regex(self, name: str) -> re.Pattern:
        return self._re[name]

    def names(self) -> list[str]:
        return list(self.groups)


# ------------------------------------------------------------------------------------------- features
@dataclass
class Feat:
    """Everything the interpreters need about one case, computed once per lexicon state."""
    cands: list
    gold_idx: int | None                   # gold candidate index; None = answer is "none"; -1 = unparsed
    gold: str | None
    present: set = field(default_factory=set)                 # groups with an occurrence in the sentence
    dist: dict = field(default_factory=dict)  # (seg, G) -> list per cand of (words before, words after)
    seg_has: dict = field(default_factory=dict)               # (seg, G) -> list[bool] per cand
    prev: dict = field(default_factory=dict)                  # G -> list[bool]: G in 3 words before cand
    bound: dict = field(default_factory=dict)                 # (seg, bind) -> list[frozenset] per cand
    r0_atoms: int = 0
    r0_veto: bool = False
    r0_range: bool = False
    r0_kind: bool = False


INF = 10 ** 6


def featurize(case: Case, task: Task, lex: Lexicon) -> Feat:
    t = to_ascii_digits(case.text).lower()
    cands = candidates(case.text, task.kind)
    gold = case.gold[task.field]
    gi = next((i for i, c in enumerate(cands) if c.canonical == gold), None)
    if gold is not None and gi is None:
        gi = -1                            # gold not among the parsed candidates: never counted correct
    f = Feat(cands=cands, gold_idx=gi, gold=gold)
    f._t = t  # type: ignore[attr-defined]
    f._words = [m.start() for m in re.finditer(r"\S+", t)]  # type: ignore[attr-defined]
    spans = [(c.start, c.end) for c in cands]
    f._bounds = [m.start() for m in SEG_SPLIT.finditer(t)  # type: ignore[attr-defined]
                 if not any(a <= m.start() < b for a, b in spans)]
    for g in lex.names():
        add_group(f, g, lex)
    for i, rx in enumerate(task.r0_atoms):
        if re.search(rx, t, re.I):
            f.r0_atoms |= 1 << i
    f.r0_veto = bool(lex.regex(task.r0_veto).search(t))
    f.r0_range = bool(task.r0_range and lex.regex(task.r0_range).search(t))
    f.r0_kind = bool(task.r0_kind and re.search(task.r0_kind, t, re.I))
    return f


def _widx(f: Feat, pos: int) -> int:
    return bisect.bisect_right(f._words, pos) - 1  # type: ignore[attr-defined]


def _seg(f: Feat, pos: int) -> int:
    return bisect.bisect_right(f._bounds, pos)  # type: ignore[attr-defined]


def add_group(f: Feat, g: str, lex: Lexicon) -> None:
    t = f._t  # type: ignore[attr-defined]
    occ = [(m.start(), m.end()) for m in lex.regex(g).finditer(t)
           if m.end() > m.start() and not any(c.start <= m.start() < c.end for c in f.cands)]
    if occ:
        f.present.add(g)
    else:
        f.present.discard(g)           # a group re-featurised with fewer matches must not stay "present"
    for seg in ("none", "clause"):
        dl, has = [], []
        for c in f.cands:
            cs = _seg(f, c.start)
            before, after, inseg = INF, INF, False
            for a, b in occ:
                if seg == "clause" and _seg(f, a) != cs:
                    continue
                inseg = True
                if b <= c.start:
                    before = min(before, _widx(f, c.start) - _widx(f, b - 1) - 1)
                elif a >= c.end:
                    after = min(after, _widx(f, a) - _widx(f, c.end - 1) - 1)
            dl.append((max(before, 0), max(after, 0)))
            has.append(inseg)
        f.dist[(seg, g)] = dl
        f.seg_has[(seg, g)] = has
    prev = []
    for c in f.cands:
        wi = _widx(f, c.start)
        lo = f._words[max(0, wi - 3)] if wi >= 0 else 0  # type: ignore[attr-defined]
        window = t[lo:c.start]
        prev.append(bool(lex.regex(g).search(window)))
    f.prev[g] = prev
    f.bound.clear()


def bound_sets(f: Feat, seg: str, bind: str) -> list[frozenset]:
    key = (seg, bind)
    if key not in f.bound:
        groups = [g for (s, g) in f.dist if s == seg]
        out = []
        for i in range(len(f.cands)):
            best, which = INF, set()
            for g in groups:
                b, a = f.dist[(seg, g)][i]
                d = b if bind == "preceding" else min(b, a + 0.5)
                if d < best:
                    best, which = d, {g}
                elif d == best and d < INF:
                    which.add(g)
            out.append(frozenset(which) if best < INF else frozenset())
        f.bound[key] = out
    return f.bound[key]


# --------------------------------------------------------------------------------------- R1 interpreter
def resolve(name: str, task: Task) -> str:
    return {"$TARGET": task.target, "$VETO": task.veto}.get(name, name)


def validate_program(p: dict, lex: Lexicon, task: Task) -> None:
    """Trusted execution: only known primitives and known groups are accepted."""
    if p.get("seg") not in ("none", "clause") or p.get("bind") not in ("nearest", "preceding"):
        raise ValueError("bad seg/bind")
    for kind, g in p.get("filters", []):
        if kind not in FILTER_KINDS or resolve(g, task) not in lex.groups:
            raise ValueError(f"bad filter {kind} {g}")
    sel = p.get("select", [])
    if not sel or not (sel[0] in SELECTORS or (sel[0] == "nearest" and resolve(sel[1], task) in lex.groups)):
        raise ValueError(f"bad selector {sel}")
    ab = p.get("abstain", [])
    if not ab or not (ab[0] == "never" or (ab[0] == "require" and resolve(ab[1], task) in lex.groups)):
        raise ValueError(f"bad abstain {ab}")


def run_r1(p: dict, f: Feat, task: Task) -> int | None:
    """Index of the selected candidate, or None (abstain)."""
    if not f.cands:
        return None
    ab = p["abstain"]
    if ab[0] == "require" and resolve(ab[1], task) not in f.present:
        return None
    seg, bind = p["seg"], p["bind"]
    idx = list(range(len(f.cands)))
    for kind, g in p["filters"]:
        g = resolve(g, task)
        if kind in ("keep_bound", "drop_bound"):
            bs = bound_sets(f, seg, bind)
            keep = kind == "keep_bound"
            idx = [i for i in idx if (g in bs[i]) == keep]
        elif kind in ("keep_seg", "drop_seg"):
            has = f.seg_has[(seg, g)]
            keep = kind == "keep_seg"
            idx = [i for i in idx if has[i] == keep]
        else:
            pv = f.prev[g]
            keep = kind == "keep_prev"
            idx = [i for i in idx if pv[i] == keep]
        if not idx:
            return None
    sel = p["select"]
    if sel[0] == "first":
        return idx[0]
    if sel[0] == "last":
        return idx[-1]
    if sel[0] in ("min", "max"):
        key = (lambda i: f.cands[i].order)
        return min(idx, key=key) if sel[0] == "min" else max(idx, key=key)
    g = resolve(sel[1], task)
    dl = f.dist[(seg, g)]
    best = min(idx, key=lambda i: (min(dl[i][0], dl[i][1] + 0.5) if bind == "nearest" else dl[i][0], i))
    d = dl[best]
    return best if min(d) < INF else None


def program_size(p: dict) -> int:
    return 2 + len(p["filters"]) + (1 if p["select"][0] == "nearest" else 0) + (1 if p["abstain"][0] == "require" else 0)


def simplest_program() -> dict:
    """The incumbent's shape expressed in R1: require a target cue, take the first candidate."""
    return {"seg": "none", "bind": "nearest", "filters": [], "select": ["first"], "abstain": ["require", "$TARGET"]}


# --------------------------------------------------------------------------------------- R0 interpreter
R0_VETO = ("off", "if_inactive", "always")


def r0_incumbent(task: Task) -> dict:
    """The point of R0 that corresponds to the production extractor."""
    return {"atoms": (1 << len(task.r0_atoms)) - 1, "veto": "if_inactive" if task.name == "deadline" else "always",
            "pick": "first", "range": task.r0_range is not None, "require": True, "kind": task.r0_kind is not None}


def r0_outcome(p: dict, f: Feat, active: bool) -> int | None:
    n = len(f.cands)
    if n == 0:
        return None
    if p["range"] and n >= 2 and f.r0_range and not active:
        return n - 1
    if p["require"] and not active:
        return None
    if p["veto"] == "always" and f.r0_veto:
        return None
    if p["veto"] == "if_inactive" and f.r0_veto and not active:
        return None
    if p["kind"] and f.r0_kind:
        return None
    if p["pick"] == "first":
        return 0
    if p["pick"] == "last":
        return n - 1
    key = (lambda i: f.cands[i].order)
    return min(range(n), key=key) if p["pick"] == "min" else max(range(n), key=key)


def run_r0(p: dict, f: Feat) -> int | None:
    return r0_outcome(p, f, bool(f.r0_atoms & p["atoms"]))


def r0_configs(task: Task):
    for veto in R0_VETO:
        for pick in SELECTORS:
            for rng_ in ((False, True) if task.r0_range else (False,)):
                for req in (False, True):
                    for kind in ((False, True) if task.r0_kind else (False,)):
                        yield {"veto": veto, "pick": pick, "range": rng_, "require": req, "kind": kind}


def r0_ceiling(feats: list[Feat], task: Task) -> tuple[float, dict, int]:
    """Exact best accuracy reachable anywhere in R0 on these cases, the program that reaches it, and the
    number of R0 points covered. Cases are grouped by which cue atoms they contain, so every point is
    scored exactly without evaluating each point case by case."""
    groups: dict[int, list[Feat]] = {}
    for f in feats:
        groups.setdefault(f.r0_atoms, []).append(f)
    best, best_p, points = -1.0, None, 0
    n_atoms = len(task.r0_atoms)
    for cfg in r0_configs(task):
        on, off = {}, {}
        for m, fs in groups.items():
            on[m] = sum(1 for f in fs if r0_outcome(cfg, f, True) == f.gold_idx)
            off[m] = sum(1 for f in fs if r0_outcome(cfg, f, False) == f.gold_idx)
        for mask in range(1 << n_atoms):
            points += 1
            score = sum(on[m] if m & mask else off[m] for m in groups)
            if score > best:
                best, best_p = score, {**cfg, "atoms": mask}
    return best / max(len(feats), 1), best_p, points
