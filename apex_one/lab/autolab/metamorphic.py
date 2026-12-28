"""Ground-truth-preserving transformations of scenarios (the Challenger's primitives).

Each operator rewrites a Scenario. Because the gold answer is a property of the scenario's events (not of the
text), the answer after the transformation is known by construction. Most operators PRESERVE the answer;
`drop_target` MAPS it (the target event is removed, so the correct answer becomes "none"); this probes unsafe
confident predictions.

`classify` separates legitimate tests from invalid ones (the scenario cannot be written, or contradicts
itself: two events answer the same field) and meaningless ones (nothing changed, or the gold value appears
twice so any confusion between the two events cannot be detected).
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from apex_one.lab.autolab.scenario import FIELDS, Scenario, render
from apex_one.lab.autolab.tasks import EVENTS

DISTRACTORS = ("OPEN", "INTERVIEW", "DECISION", "DEPOSIT_DUE", "START", "DEADLINE", "FEE", "DEPOSIT")


def _perm(s: Scenario, order: list[int]) -> Scenario:
    t = Scenario.from_json(s.to_json())
    for name in ("events", "tpl", "values", "dstyle", "mstyle"):
        setattr(t, name, [getattr(s, name)[i] for i in order])
    return t


def shuffle_values(s, rng, field):
    t = Scenario.from_json(s.to_json())
    for kind in ("date", "money"):
        idx = [i for i, e in enumerate(t.events) if EVENTS[e][0] == kind]
        vals = [t.values[i] for i in idx]
        rng.shuffle(vals)
        for i, v in zip(idx, vals):
            t.values[i] = v
    return t


def reverse_values(s, rng, field):
    t = Scenario.from_json(s.to_json())
    for kind in ("date", "money"):
        idx = [i for i, e in enumerate(t.events) if EVENTS[e][0] == kind]
        vals = sorted((t.values[i] for i in idx), key=str if kind == "date" else int, reverse=True)
        ranked = sorted(idx, key=lambda i: str(s.values[i]) if kind == "date" else int(s.values[i]))
        for i, v in zip(ranked, vals):
            t.values[i] = v
    return t


def reorder_events(s, rng, field):
    order = list(range(len(s.events)))
    rng.shuffle(order)
    return _perm(s, order)


def swap_lang(s, rng, field):
    t = Scenario.from_json(s.to_json())
    t.lang = "en" if s.lang == "ar" else "ar"
    return t


def restyle_dates(s, rng, field):
    t = Scenario.from_json(s.to_json())
    k = rng.randrange(5)
    t.dstyle = [k] * len(t.events)
    return t


def restyle_money(s, rng, field):
    t = Scenario.from_json(s.to_json())
    k = rng.randrange(4)
    t.mstyle = [k] * len(t.events)
    return t


def change_connectors(s, rng, field):
    t = Scenario.from_json(s.to_json())
    t.conn = [rng.randrange(4) for _ in t.conn]
    return t


def repick_templates(s, rng, field):
    t = Scenario.from_json(s.to_json())
    t.tpl = [x + 1 + rng.randrange(3) for x in t.tpl]
    return t


def change_case(s, rng, field):
    t = Scenario.from_json(s.to_json())
    t.case = rng.choice(["lower", "upper"])
    return t


def add_distractor(s, rng, field):
    t = Scenario.from_json(s.to_json())
    pool = [e for e in DISTRACTORS if e not in FIELDS[field] and not (field == "deadline" and e == "EXTENSION")]
    ev = rng.choice(pool)
    if EVENTS[ev][0] == "date":
        dates = [date.fromisoformat(v) for v, e in zip(t.values, t.events) if EVENTS[e][0] == "date"] or [date(2026, 11, 1)]
        v = (rng.choice(dates) + timedelta(days=rng.choice([-1, 1]) * rng.randrange(3, 90))).isoformat()
    else:
        v = rng.randrange(25, 1001, 5)
    pos = rng.randrange(len(t.events) + 1)
    t.events.insert(pos, ev)
    t.values.insert(pos, v)
    t.tpl.insert(pos, rng.randrange(8))
    t.dstyle.insert(pos, rng.randrange(5))
    t.mstyle.insert(pos, rng.randrange(4))
    t.conn.insert(min(pos, len(t.conn)), rng.randrange(4))
    return t


def drop_target(s, rng, field):
    keep = [i for i, e in enumerate(s.events) if e not in FIELDS[field]]
    if not keep or len(keep) == len(s.events):
        return None
    t = _perm(s, keep)
    t.conn = t.conn[:max(0, len(keep) - 1)]
    return t


def extreme_values(s, rng, field):
    t = Scenario.from_json(s.to_json())
    for i, e in enumerate(t.events):
        if EVENTS[e][0] == "money":
            t.values[i] = rng.choice([5, 9995, 12500, 49000]) + 5 * i
        elif rng.random() < 0.5:
            d = date.fromisoformat(t.values[i])
            t.values[i] = d.replace(year=2031).isoformat() if not (d.month == 2 and d.day == 29) else t.values[i]
    return t


def duplicate_value(s, rng, field):
    """Deliberately degenerate: another event gets the gold value. Kept so the validity filter has
    something to reject; the challenger must learn not to spend budget on it."""
    t = Scenario.from_json(s.to_json())
    gi = [i for i, e in enumerate(t.events) if e in FIELDS[field]]
    other = [i for i, e in enumerate(t.events) if e not in FIELDS[field] and
             gi and EVENTS[e][0] == EVENTS[t.events[gi[0]]][0]]
    if not gi or not other:
        return None
    t.values[rng.choice(other)] = t.values[gi[0]]
    return t


OPS = {f.__name__: f for f in (shuffle_values, reverse_values, reorder_events, swap_lang, restyle_dates, restyle_money,
                               change_connectors, repick_templates, change_case, add_distractor, drop_target,
                               extreme_values, duplicate_value)}
KNOWN_BEFORE = {("shuffle_values",), ("reverse_values",)}     # the value-order dependence found by AutoLab v1


def apply(ops: list[str], s: Scenario, seed: str, field: str) -> Scenario | None:
    """Apply a pipeline. Each operator draws from its own seeded stream, so dropping an operator from the
    pipeline (minimisation) leaves the others' choices unchanged."""
    t, seen = s, {}
    for name in ops:
        k = seen[name] = seen.get(name, -1) + 1
        t = OPS[name](t, random.Random(f"{seed}:{name}:{k}"), field)
        if t is None:
            return None
    return t


def classify(base: Scenario, new: Scenario | None, field: str):
    """('VALID', case) | ('INVALID', reason) | ('MEANINGLESS', reason)."""
    if new is None:
        return "INVALID", "operator not applicable"
    if sum(1 for e in new.events if e in FIELDS[field]) > 1:
        return "INVALID", "contradictory: two events answer the field"
    case = render(new)
    if case is None:
        return "INVALID", "cannot be written (no template) or parsers disagree"
    gold = case.gold[field]
    if gold is not None:
        same = [v for v, e in zip(new.values, new.events) if (v if isinstance(v, str) else f"USD {v}") == gold]
        if len(same) > 1:
            return "MEANINGLESS", "gold value appears for two events"
    b = render(base)
    if b is not None and b.text == case.text:
        return "MEANINGLESS", "no change"
    return "VALID", case
