"""Tasks, procedural cases and the incumbent baseline.

A case is one sentence plus its gold answers, known by construction: the generator places each dated or
priced event itself, so the gold never comes from any extractor (no circular labels). Candidate spans come
from the production parsers (`find_dates` / `find_money`), so the task is *selection*: which candidate is the
answer, or none. A case is dropped if the parsers do not recover exactly the values that were placed.

Splits:
  train  - phrase templates and event patterns the search may optimise on;
  dev    - different wording and patterns, visible to the lab's detectors (an "unfamiliar family" probe);
  protected - built by scripts/autolab_build_protected.py from templates that live only in that script;
              read only by gate.py.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from apex_one.research.evidence.normalize import MONTH_NAMES_AR, MONTH_NAMES_EN, find_dates, find_money, to_ascii_digits

# ------------------------------------------------------------------------------------------------ events
# event -> (slot kind, gold field or None, chronological rank)
EVENTS: dict[str, tuple[str, str | None, int]] = {
    "OPEN": ("date", None, 0),
    "EXTENSION": ("date", "deadline", 2),     # also places the superseded date D0 at rank 1
    "DEADLINE": ("date", "deadline", 2),
    "INTERVIEW": ("date", None, 3),
    "DECISION": ("date", "decision", 4),
    "DEPOSIT_DUE": ("date", None, 5),
    "START": ("date", None, 6),
    "FEE": ("money", "fee", 0),
    "DEPOSIT": ("money", None, 0),
}

TRAIN_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "DEADLINE": {"en": ["the application deadline is {D}", "applications must be submitted by {D}", "apply by {D}",
                        "the deadline to apply is {D}", "applications close on {D}", "all materials are due {D}"],
                 "ar": ["آخر موعد للتقديم {D}", "موعد التقديم حتى {D}"]},
    "OPEN": {"en": ["applications open on {D}", "the application portal opens {D}", "you may begin applying on {D}"],
             "ar": ["يبدأ التقديم {D}"]},
    "DECISION": {"en": ["decisions are released on {D}", "applicants will be notified by {D}",
                        "notification of decisions is sent on {D}"],
                 "ar": ["تعلن النتائج {D}"]},
    "START": {"en": ["the program starts on {D}", "classes begin {D}"], "ar": ["يبدأ البرنامج {D}"]},
    "INTERVIEW": {"en": ["interviews take place on {D}", "finalists are interviewed on {D}"]},
    "EXTENSION": {"en": ["the deadline has been extended from {D0} to {D}",
                         "the application deadline was extended from {D0} to {D}"],
                  "ar": ["تم تمديد آخر موعد من {D0} إلى {D}"]},
    "FEE": {"en": ["the application fee is {M}", "there is a {M} application fee"], "ar": ["رسوم التقديم {M}"]},
    "DEPOSIT": {"en": ["the enrollment deposit is {M}", "admitted students pay a {M} deposit"]},
    "DEPOSIT_DUE": {"en": ["the enrollment deposit is due {D}", "housing forms are due {D}"]},
}
TRAIN_PATTERNS = [["DEADLINE"], ["OPEN", "DEADLINE"], ["DEADLINE", "DECISION"], ["DECISION", "DEADLINE"],
                  ["EXTENSION"], ["DECISION"], ["START"], ["DEADLINE", "FEE"], ["FEE"], ["DEPOSIT", "FEE"],
                  ["DEPOSIT_DUE", "DEADLINE"], ["OPEN", "DEADLINE", "DECISION"], ["INTERVIEW", "DECISION"],
                  ["DEADLINE", "START"], ["DECISION", "FEE"]]
TRAIN_CONNECTORS = {"en": ["; ", ", and ", " and ", ", while "], "ar": [" و", "، "]}

DEV_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "DEADLINE": {"en": ["submissions are due by {D}", "applications must be received no later than {D}",
                        "the final day to apply is {D}"], "ar": ["ينتهي التقديم {D}"]},
    "OPEN": {"en": ["you can start applying on {D}", "the application window opens on {D}"], "ar": ["يفتح التسجيل {D}"]},
    "DECISION": {"en": ["results will be announced on {D}", "admission decisions arrive by {D}"],
                 "ar": ["تصدر النتائج {D}"]},
    "START": {"en": ["orientation is on {D}"], "ar": ["تبدأ الدراسة {D}"]},
    "INTERVIEW": {"en": ["shortlisted applicants interview on {D}"]},
    "EXTENSION": {"en": ["the deadline moved from {D0} to {D}"], "ar": ["مُدّ الموعد النهائي من {D0} إلى {D}"]},
    "FEE": {"en": ["applicants pay a {M} application fee", "the fee to apply is {M}"], "ar": ["رسوم الطلب {M}"]},
    "DEPOSIT": {"en": ["a {M} deposit secures your place"]},
    "DEPOSIT_DUE": {"en": ["the housing deposit is due {D}"]},
}
DEV_PATTERNS = [["DEADLINE", "INTERVIEW"], ["START", "DEADLINE"], ["FEE", "DEPOSIT"], ["EXTENSION", "DECISION"],
                ["DEADLINE", "DEPOSIT_DUE"], ["DECISION", "START"], ["OPEN", "DEADLINE"], ["DEADLINE"],
                ["FEE", "DEADLINE"], ["DECISION"]]
DEV_CONNECTORS = {"en": [", whereas ", "; meanwhile, ", " – "], "ar": ["، بينما "]}

AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


@dataclass
class Case:
    text: str
    gold: dict[str, str | None]
    family: str
    split: str
    lang: str
    meta: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {"text": self.text, "gold": self.gold, "family": self.family, "split": self.split, "lang": self.lang}

    @classmethod
    def from_json(cls, d: dict) -> Case:
        return cls(text=d["text"], gold=dict(d["gold"]), family=d["family"], split=d["split"], lang=d["lang"])


def fmt_date(d: date, lang: str, rng: random.Random) -> str:
    if lang == "ar":
        s = f"{d.day} {MONTH_NAMES_AR[d.month]} {d.year}"
        return s.translate(AR_DIGITS) if rng.random() < 0.5 else s
    month = MONTH_NAMES_EN[d.month]
    style = rng.randrange(5)
    if style == 0:
        return f"{month} {d.day}, {d.year}"
    if style == 1:
        return f"{d.day} {month} {d.year}"
    if style == 2:
        abbr = month if len(month) <= 4 else month[:3] + "."
        return f"{abbr} {d.day}, {d.year}"
    if style == 3:
        return d.isoformat()
    suffix = "th" if 11 <= d.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
    return f"{month} {d.day}{suffix}, {d.year}"


def fmt_money(n: int, lang: str, rng: random.Random) -> str:
    if lang == "ar":
        return f"{n} دولار"
    num = f"{n:,}"
    return rng.choice([f"${num}", f"US${num}", f"USD {num}", f"{num} USD"])


def money_canonical(n: int) -> str:
    return f"USD {n}"


def assemble(pattern: list[str], templates: dict, connectors: dict, lang: str, rng: random.Random,
             split: str, counterfactual: bool = False) -> Case | None:
    """One sentence from an event pattern. Returns None when a template is missing for the language or the
    production parsers do not recover exactly the placed values.

    counterfactual=True is an intervention: same wording, but the dates are assigned to events in random
    order and fees/deposits share one price range, so chronology and price order stop predicting the answer
    while the text still does."""
    if any(lang not in templates.get(ev, {}) for ev in pattern):
        return None
    base = date(2026, 9, 1) + timedelta(days=rng.randrange(150))
    ranks = sorted({EVENTS[ev][2] for ev in pattern if EVENTS[ev][0] == "date"} |
                   ({1} if "EXTENSION" in pattern else set()))
    when, cur = {}, base
    for r in ranks:
        cur = cur + timedelta(days=rng.randrange(5, 45))
        when[r] = cur
    if counterfactual:
        vals = list(when.values())
        rng.shuffle(vals)
        when = dict(zip(when, vals))
    used_money: set[int] = set()
    gold: dict[str, str | None] = {"deadline": None, "decision": None, "fee": None}
    placed: list[str] = []
    parts = []
    for ev in pattern:
        kind, gfield, rank = EVENTS[ev]
        tpl = rng.choice(templates[ev][lang])
        if kind == "date":
            d = when[rank]
            filled = tpl.replace("{D}", fmt_date(d, lang, rng))
            placed.append(d.isoformat())
            if "{D0}" in filled:
                filled = filled.replace("{D0}", fmt_date(when[1], lang, rng))
                placed.append(when[1].isoformat())
            if gfield:
                gold[gfield] = d.isoformat()
        else:
            lo, hi = (25, 1000) if counterfactual else ((25, 150) if ev == "FEE" else (100, 1000))
            n = rng.randrange(lo, hi + 1, 5)
            while n in used_money:
                n = rng.randrange(lo, hi + 1, 5)
            used_money.add(n)
            filled = tpl.replace("{M}", fmt_money(n, lang, rng))
            placed.append(money_canonical(n))
            if gfield:
                gold[gfield] = money_canonical(n)
        parts.append(filled)
    text = parts[0]
    for p in parts[1:]:
        text += rng.choice(connectors[lang]) + p
    text = (text[0].upper() + text[1:]) if lang == "en" else text
    text += "." if lang == "en" else "."
    found = sorted({c.canonical for c in candidates(text, "date")} | {c.canonical for c in candidates(text, "money")})
    if found != sorted(set(placed)):
        return None
    return Case(text=text, gold=gold, family="+".join(pattern), split=split, lang=lang,
                meta={"counterfactual": counterfactual})


def generate(split: str, n: int, seed: int, templates: dict | None = None, patterns: list | None = None,
             connectors: dict | None = None, counterfactual: bool = False) -> list[Case]:
    if templates is None:
        templates, patterns, connectors = {"train": (TRAIN_TEMPLATES, TRAIN_PATTERNS, TRAIN_CONNECTORS),
                                           "dev": (DEV_TEMPLATES, DEV_PATTERNS, DEV_CONNECTORS)}[split]
    rng = random.Random(f"{split}:{seed}" + (":cf" if counterfactual else ""))
    out: list[Case] = []
    tries = 0
    while len(out) < n and tries < n * 50:
        tries += 1
        lang = "ar" if rng.random() < 0.25 else "en"
        c = assemble(rng.choice(patterns), templates, connectors, lang, rng, split, counterfactual)
        if c is not None:
            out.append(c)
    return out


# ------------------------------------------------------------------------------------------- candidates
@dataclass(frozen=True)
class Cand:
    canonical: str
    start: int
    end: int
    order: float          # chronological / numeric value, for min/max selectors


YEAR_RX = re.compile(r"(?<!\d)(20\d\d)(?!\d)")


def candidates(text: str, kind: str) -> list[Cand]:
    if kind == "date":
        out = [Cand(d.isoformat(), pos, pos + len(raw), d.toordinal()) for d, raw, pos in find_dates(text)]
    elif kind == "year":                       # AutoLab v4 representation adapter: bare four-digit years 20xx
        out = [Cand(m.group(1), m.start(1), m.end(1), int(m.group(1)))
               for m in YEAR_RX.finditer(to_ascii_digits(text))]
    else:
        out = [Cand(f"{cur} {int(a) if a == int(a) else a}", pos, pos + len(raw), a)
               for a, cur, raw, pos in find_money(text)]
    return sorted(out, key=lambda c: c.start)



# ------------------------------------------------------------------------------------------------ tasks
@dataclass(frozen=True)
class Task:
    name: str
    field: str            # gold field
    kind: str             # candidate kind
    target: str           # lexicon group that names the answer ($TARGET)
    veto: str             # lexicon group the incumbent uses to refuse ($VETO)
    r0_atoms: tuple[str, ...]  # the incumbent's own cue alternatives, one toggle each (R0)
    r0_veto: str
    r0_range: str | None
    r0_kind: str | None


TASKS = {
    "deadline": Task("deadline", "deadline", "date", "DEADLINE", "NOTIFY",
                     (r"\bdeadline\b", r"\bdue\b", r"\bapply by\b", r"\bsubmit(?:ted)? by\b",
                      r"\bmust be (?:received|submitted)\b", r"\bpostmarked\b", r"\bcloses?\b",
                      r"\bno later than\b", r"آخر موعد|موعد التقديم"),
                     "NOTIFY", "WINDOW", r"deposit"),
    "decision": Task("decision", "decision", "date", "NOTIFY", "DEADLINE",
                     (r"\bnotify\b", r"\bnotified\b", r"\bnotification\b",
                      r"\bdecisions? (?:are |will be )?released\b"),
                     "DEADLINE", None, None),
    "fee": Task("fee", "fee", "money", "FEE", "DEPOSIT",
                (r"application fee", r"\bfee\b"), "DEPOSIT", None, r"tuition"),
}


def incumbent_predict(text: str, task: Task) -> str | None:
    """The production extractor's answer for this task, unchanged (RuleEvidenceExtractor._rules)."""
    from apex_one.research.evidence.extractor import RuleEvidenceExtractor

    for pred, qual, value in RuleEvidenceExtractor("autolab")._rules(text, "autolab"):
        q = qual or ""
        if task.name == "deadline" and pred == "deadline" and (q.startswith("application") or q.startswith("early")):
            return value.canonical
        if task.name == "decision" and pred == "decision_date":
            return value.canonical
        if task.name == "fee" and pred == "fee" and q.startswith("application"):
            return value.canonical
    return None
