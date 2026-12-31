"""Structured scenarios: the sentence BEFORE it is written.

A scenario fixes every choice the generator in `tasks.py` makes at random (events, order, language,
template, value per event, date and money style, connectors, letter case). Rendering is deterministic, and
the gold answer of every field is known by construction, for every event the sentence contains. This is
what lets the Challenger (`metamorphic.py`, `challenger.py`) transform a case and still know the correct
answer, without asking any extractor (no circular labels).

It also adds three task families that earlier AutoLab work never used (deposit amount, start date, interview
date) to test transfer to unfamiliar problems. Their cue groups are task definitions, authored here like the
original tasks' cues.
"""

from __future__ import annotations

import copy
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from apex_one.lab.autolab import tasks as T
from apex_one.lab.autolab.tasks import EVENTS, Case, Task, candidates, fmt_date, fmt_money, money_canonical

# field -> events whose value is that field's answer
FIELDS: dict[str, tuple[str, ...]] = {"deadline": ("DEADLINE", "EXTENSION"), "decision": ("DECISION",),
                                      "fee": ("FEE",), "deposit": ("DEPOSIT",), "start": ("START",),
                                      "interview": ("INTERVIEW",)}

# cue groups for the new task families (added to a lexicon with `extend_lexicon`)
EXT_GROUPS = {"START": r"\b(?:start|starts|begin|begins|orientation|classes)\b|يبدأ|تبدأ",
              "INTERVIEW": r"\binterview\w*"}

NEW_TASKS = {
    "deposit": Task("deposit", "deposit", "money", "DEPOSIT", "FEE", (r"deposit",), "FEE", None, None),
    "start": Task("start", "start", "date", "START", "DEADLINE", (EXT_GROUPS["START"],), "DEADLINE", None, None),
    "interview": Task("interview", "interview", "date", "INTERVIEW", "NOTIFY", (r"interview",), "NOTIFY", None, None),
}
ALL_TASKS = {**T.TASKS, **NEW_TASKS}

POOLS = {"train": (T.TRAIN_TEMPLATES, T.TRAIN_PATTERNS, T.TRAIN_CONNECTORS),
         "dev": (T.DEV_TEMPLATES, T.DEV_PATTERNS, T.DEV_CONNECTORS)}


def extend_lexicon(lex) -> None:
    for g, pat in EXT_GROUPS.items():
        if g not in lex.groups:
            lex.add(g, pat)


@dataclass
class Scenario:
    events: list[str]
    lang: str
    tpl: list[int]                 # template index per event (taken modulo the pool's list length)
    values: list                   # per event: ISO date string or int amount
    d0: str | None                 # superseded date of an EXTENSION event
    dstyle: list[int]              # per event: 0..4 (English) / 0..1 Arabic digits
    mstyle: list[int]              # per event: 0..3
    conn: list[int]                # per gap between events
    case: str = "normal"           # normal | lower | upper
    pool: str = "train"
    meta: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return asdict(self)

    def clone(self) -> Scenario:
        """Same as Scenario.from_json(self.to_json()), without the generic deep copy (v3 efficiency)."""
        return Scenario(list(self.events), self.lang, list(self.tpl), list(self.values), self.d0, list(self.dstyle),
                        list(self.mstyle), list(self.conn), self.case, self.pool,
                        copy.deepcopy(self.meta) if self.meta else {})

    @classmethod
    def from_json(cls, d: dict) -> Scenario:
        return cls(**copy.deepcopy(d))

    def gold(self) -> dict[str, str | None]:
        out: dict[str, str | None] = {f: None for f in FIELDS}
        for ev, v in zip(self.events, self.values):
            for f, evs in FIELDS.items():
                if ev in evs:
                    out[f] = v if isinstance(v, str) else money_canonical(v)
        return out


class _Fixed:
    """Stands in for the generator's rng so the production formatting functions are reused verbatim."""

    def __init__(self, style: int):
        self.style = style

    def random(self) -> float:
        return 0.0 if self.style % 2 else 0.9          # Arabic: odd style = Arabic-Indic digits

    def randrange(self, n: int) -> int:
        return self.style % n

    def choice(self, seq):
        return seq[self.style % len(seq)]


def render(s: Scenario, pools: dict | None = None) -> Case | None:
    """The sentence, or None when the scenario cannot be written (no template for the language) or the
    production parsers do not recover exactly the placed values."""
    templates, _, connectors = (pools or POOLS)[s.pool]
    if any(s.lang not in templates.get(ev, {}) for ev in s.events):
        return None
    parts, placed = [], []
    for i, ev in enumerate(s.events):
        opts = templates[ev][s.lang]
        tpl = opts[s.tpl[i] % len(opts)]
        v = s.values[i]
        if EVENTS[ev][0] == "date":
            d = date.fromisoformat(v)
            filled = tpl.replace("{D}", fmt_date(d, s.lang, _Fixed(s.dstyle[i])))
            placed.append(v)
            if "{D0}" in filled:
                if not s.d0:
                    return None
                filled = filled.replace("{D0}", fmt_date(date.fromisoformat(s.d0), s.lang, _Fixed(s.dstyle[i])))
                placed.append(s.d0)
        else:
            filled = tpl.replace("{M}", fmt_money(int(v), s.lang, _Fixed(s.mstyle[i])))
            placed.append(money_canonical(int(v)))
        parts.append(filled)
    conns = connectors[s.lang]
    text = parts[0]
    for i, p in enumerate(parts[1:]):
        text += conns[s.conn[i] % len(conns)] + p
    text = (text[0].upper() + text[1:]) if s.lang == "en" else text
    text += "."
    if s.case == "lower":
        text = text.lower()
    elif s.case == "upper":
        text = text.upper()
    found = sorted({c.canonical for c in candidates(text, "date")} | {c.canonical for c in candidates(text, "money")})
    if found != sorted(set(placed)):
        return None
    return Case(text=text, gold=s.gold(), family="+".join(s.events), split=s.pool, lang=s.lang,
                meta={"scenario": s.to_json()})


def sample(pool: str, rng: random.Random, patterns: list | None = None, pools: dict | None = None,
           realistic: bool = True) -> Scenario:
    """A scenario drawn like `tasks.assemble` draws a sentence: chronological dates and realistic price
    ranges unless realistic=False."""
    templates, pats, connectors = (pools or POOLS)[pool]
    events = list(rng.choice(patterns or pats))
    lang = "ar" if rng.random() < 0.25 else "en"
    base = date(2026, 9, 1) + timedelta(days=rng.randrange(150))
    ranks = sorted({EVENTS[ev][2] for ev in events if EVENTS[ev][0] == "date"} | ({1} if "EXTENSION" in events else set()))
    when, cur = {}, base
    for r in ranks:
        cur = cur + timedelta(days=rng.randrange(5, 45))
        when[r] = cur.isoformat()
    if not realistic:
        vals = list(when.values())
        rng.shuffle(vals)
        when = dict(zip(when, vals))
    values, used = [], set()
    for ev in events:
        if EVENTS[ev][0] == "date":
            values.append(when[EVENTS[ev][2]])
        else:
            lo, hi = (25, 1000) if not realistic else ((25, 150) if ev == "FEE" else (100, 1000))
            n = rng.randrange(lo, hi + 1, 5)
            while n in used:
                n = rng.randrange(lo, hi + 1, 5)
            used.add(n)
            values.append(n)
    k = len(events)
    return Scenario(events=events, lang=lang, tpl=[rng.randrange(8) for _ in range(k)], values=values,
                    d0=when.get(1), dstyle=[rng.randrange(5) for _ in range(k)], mstyle=[rng.randrange(4) for _ in range(k)],
                    conn=[rng.randrange(4) for _ in range(max(0, k - 1))], pool=pool)


def generate(pool: str, n: int, seed: int, patterns: list | None = None, pools: dict | None = None,
             realistic: bool = True) -> list[Case]:
    rng = random.Random(f"scenario:{pool}:{seed}:{realistic}")
    out, tries = [], 0
    while len(out) < n and tries < n * 50:
        tries += 1
        c = render(sample(pool, rng, patterns, pools, realistic), pools)
        if c is not None:
            out.append(c)
    return out
