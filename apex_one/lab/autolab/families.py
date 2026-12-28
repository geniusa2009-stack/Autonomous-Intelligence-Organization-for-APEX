"""AutoLab v4 problem families beyond date and money extraction.

Two real APEX ONE functions, each structurally different from the v1–v3 tasks:

cycle_year     Which admissions cycle does a page describe? Production: `research.authority.detect_cycle_year`,
               used by the swarm to set `Source.cycle_year`, which the Verifier (freshness) and the
               ContradictionHunter (STALE_CYCLE) consume. It needs a new input representation: candidates are bare
               years (`tasks.candidates(kind="year")`), not dates or amounts. Gold is the ENTRY year, the convention
               of the fixture corpus and `Mission.cycle_year` ("Fall 2027" -> 2027). A range needs context: "the
               2027–2028 academic year" starts in 2027 (first year), "the 2026–2027 application cycle" admits for
               2027 (second year). The production regex always takes the second year of a range.

fee_conflict   Do two sources agree on the application fee? Production: the ContradictionHunter's VALUE_CONFLICT
               path (RuleEvidenceExtractor claims grouped by `similarity.group_values`; more than one group of
               exact value keys = conflict). Input is a PAIR of texts; output is a relation label
               (AGREE / CONFLICT / UNDETERMINED), not a span. It shares the sentence generator with the fee task,
               so success here is evidence about COMPOSITION, not about cross-domain generalisation.

Cue groups (CYCLE, PRIOR_YEAR) are task definitions authored here, like the original tasks' cues. Development
templates differ between train and dev; the protected fresh templates live only in the v4 builder script.
Nothing here changes production code: production functions are called read-only, as incumbents.
"""

from __future__ import annotations

import copy
import random
import re
from pathlib import Path

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab import metamorphic as M
from apex_one.lab.autolab import scenario as SC
from apex_one.lab.autolab import search as S
from apex_one.lab.autolab.tasks import Case, Task, candidates

ROOT = Path(__file__).resolve().parents[3]

# ------------------------------------------------------------------------------------------- cycle_year
CYCLE_GROUPS = {
    "CYCLE": r"\b(?:intake|entry|cycle|cohort|academic year|admissions?|fall|autumn)\b|دفعة|العام الأكاديمي",
    "PRIOR_YEAR": r"\b(?:founded|established|since|copyright|updated|ranked|last year)\b|©|تأسست",
}
CYCLE_TASK = Task("cycle_year", "cycle_year", "year", "CYCLE", "PRIOR_YEAR", (CYCLE_GROUPS["CYCLE"],), "PRIOR_YEAR",
                  None, None)

# event -> (role, how its value is drawn relative to the entry year Y)
#   {Y} entry year; {Y0} = Y-1 and {Y1} = Y+1 inside ranges; {V} the event's own (non-answer) year
CYCLE_TEMPLATES = {
    "train": {
        "CYCLE": {"en": ["applications are open for the Fall {Y} intake", "this page covers {Y} entry",
                         "admission for the {Y}–{Y1} academic year is open", "the {Y0}–{Y} application cycle is now open"],
                  "ar": ["التقديم مفتوح لدفعة خريف {Y}", "القبول للعام الأكاديمي {Y}–{Y1}"]},
        "DEADLINE": {"en": ["apply by November 30, {V}", "the priority deadline is 1 December {V}"],
                     "ar": ["آخر موعد للتقديم 30 نوفمبر {V}"]},
        "FOUNDED": {"en": ["the college was founded in {V}", "the programme was established in {V}"],
                    "ar": ["تأسست الكلية عام {V}"]},
        "COPYRIGHT": {"en": ["© {V} Example College"], "ar": ["© {V} الكلية"]},
        "PAST": {"en": ["in {V}, 312 students were admitted", "the {V} class had 41 scholars"],
                 "ar": ["في عام {V} قُبل 312 طالباً"]},
        "UPDATED": {"en": ["this page was last updated in {V}"], "ar": ["آخر تحديث للصفحة {V}"]},
        "FUTURE": {"en": ["the scholarship is renewable until {V}", "students graduate in {V}"],
                   "ar": ["المنحة قابلة للتجديد حتى {V}"]},
    },
    "dev": {
        "CYCLE": {"en": ["we are recruiting the {Y} cohort", "this information is for students starting in autumn {Y}",
                         "the {Y}/{Y1} academic year begins in September", "applications for the {Y0}/{Y} admissions round are being accepted",
                         "you may apply now for entry in {Y}"],
                  "ar": ["باب التقديم مفتوح لدفعة {Y}"]},
        "DEADLINE": {"en": ["the closing date is 15 December {V}", "files must arrive before January 10, {V}"],
                     "ar": ["يغلق التقديم في 15 ديسمبر {V}"]},
        "FOUNDED": {"en": ["the foundation has operated since {V}"], "ar": ["تعمل المؤسسة منذ {V}"]},
        "COPYRIGHT": {"en": ["copyright {V}, all rights reserved"], "ar": ["جميع الحقوق محفوظة {V}"]},
        "PAST": {"en": ["last year ({V}) the acceptance rate was 9%", "a record 900 people applied in {V}"],
                 "ar": ["تقدم 900 شخص في {V}"]},
        "UPDATED": {"en": ["content reviewed {V}"], "ar": ["تمت مراجعة المحتوى {V}"]},
        "FUTURE": {"en": ["graduates join the class of {V}", "funding is guaranteed through {V}"],
                   "ar": ["التمويل مضمون حتى {V}"]},
    },
}
CYCLE_CONNECTORS = {"train": {"en": [". ", "; ", ". Also, "], "ar": [". ", "، "]},
                    "dev": {"en": [". Note: ", " — ", ". In addition, "], "ar": [". ", " كما أن "]}}
DISTRACTORS = ("DEADLINE", "FOUNDED", "COPYRIGHT", "PAST", "UPDATED", "FUTURE")


def _distractor_year(ev: str, y: int, rng: random.Random) -> int:
    if ev == "DEADLINE":
        return y - 1                          # a deadline in the entry year would duplicate the answer's value
    if ev == "FOUNDED":
        return rng.randrange(2001, 2020)
    if ev in ("COPYRIGHT", "UPDATED"):
        return y - rng.randrange(1, 3)
    if ev == "PAST":
        return y - rng.randrange(1, 4)
    return y + rng.randrange(2, 6)            # FUTURE


def cycle_case(pool: str, rng: random.Random, templates=None, connectors=None, p_absent: float = 0.2) -> Case | None:
    """One page excerpt. Distractor years never equal the entry year (so the gold candidate is unique)."""
    templates = templates or CYCLE_TEMPLATES[pool]
    connectors = connectors or CYCLE_CONNECTORS[pool]
    lang = "ar" if rng.random() < 0.25 else "en"
    y = rng.randrange(2025, 2032)
    events = rng.sample(DISTRACTORS, rng.randrange(1, 4))
    if rng.random() >= p_absent:
        events.insert(rng.randrange(len(events) + 1), "CYCLE")
    parts = []
    for ev in events:
        opts = templates[ev].get(lang) or templates[ev]["en"]
        tpl = rng.choice(opts)
        if ev == "CYCLE":
            parts.append(tpl.replace("{Y0}", str(y - 1)).replace("{Y1}", str(y + 1)).replace("{Y}", str(y)))
        else:
            v = _distractor_year(ev, y, rng)
            if v == y:
                return None
            parts.append(tpl.replace("{V}", str(v)))
    cs = connectors[lang]
    text = parts[0]
    for p in parts[1:]:
        text += rng.choice(cs) + p
    text = (re.sub(r"\. ([a-z])", lambda m: ". " + m.group(1).upper(), text[0].upper() + text[1:])
            if lang == "en" else text) + "."
    gold = str(y) if "CYCLE" in events else None
    if gold is not None and [c.canonical for c in candidates(text, "year")].count(gold) != 1:
        return None
    return Case(text=text, gold={"cycle_year": gold}, family="+".join(events), split=pool, lang=lang,
                meta={"entry_year": y, "events": events})


def cycle_data(n_train: int = 300, n_dev: int = 300, seed: int = 0) -> dict:
    out = {}
    for name, n in (("train", n_train), ("dev", n_dev)):
        rng, cases = random.Random(f"cycle:{name}:{seed}"), []
        while len(cases) < n:
            c = cycle_case(name, rng)
            if c is not None:
                cases.append(c)
        out[name] = ([None] * len(cases), cases)
    return out


def cycle_incumbent(text: str) -> str | None:
    """Production `detect_cycle_year`, unchanged."""
    from apex_one.research.authority import detect_cycle_year

    y = detect_cycle_year(text)
    return None if y is None else str(y)


def fixture_documents() -> list[Case]:
    """Development evidence: the repository's SYNTHETIC Berea-style corpus (project-authored, cycle_year labels
    in its manifest). Text = what the swarm passes to detect_cycle_year: title + the first six parsed blocks."""
    import yaml

    from apex_one.research.documents.parsers import parse_any

    base = ROOT / "apex_one/research/fixtures/synthetic_berea_style"
    manifest = yaml.safe_load((base / "corpus.yaml").read_text(encoding="utf-8"))
    out = []
    for d in manifest["documents"]:
        raw = (base / d["file"]).read_bytes()
        if d.get("render_pdf_from_text"):       # production renders this text to a PDF first; use its lines
            lines = [x.strip() for x in raw.decode("utf-8").splitlines() if x.strip()]
            text = " ".join(lines[:7])
        else:
            doc = parse_any(raw, d.get("content_type", "text/html"))
            text = " ".join([doc.title] + [b.text for b in doc.blocks[:6]])
        y = d.get("cycle_year")
        out.append(Case(text=text, gold={"cycle_year": None if y is None else str(y)}, family="fixture:" + d["file"],
                        split="fixture", lang="en", meta={"synthetic": True}))
    return out


# ----------------------------------------------------------------------------------------- fee_conflict
LABELS = ("AGREE", "CONFLICT", "UNDETERMINED")
FEE_TASK = SC.ALL_TASKS["fee"]



def relation(a: str | None, b: str | None) -> str:
    if a is None or b is None:
        return "UNDETERMINED"
    return "AGREE" if a == b else "CONFLICT"


def _fee_patterns(pool: str, pools) -> list:
    pats = (pools or SC.POOLS)[pool][1]
    return [p for p in pats if "FEE" in p]


def conflict_pair(pool: str, rng: random.Random, i: int, pools=None) -> tuple[Case, Case, str] | None:
    """Source A states a fee. Source B is A rewritten (other templates, connectors, money style, an extra event):
    same fee (AGREE), a different fee (CONFLICT), or no fee (UNDETERMINED). Labels come from the scenarios."""
    a = SC.sample(pool, rng, _fee_patterns(pool, pools), pools)
    ca = SC.render(a, pools)
    if ca is None:
        return None
    want = rng.choice(LABELS)
    seed = f"conflict:{pool}:{i}"
    b = M.apply(["repick_templates", "change_connectors", "restyle_money", "add_distractor"], a, seed, "fee")
    if b is None:
        return None
    if want == "CONFLICT":
        k = b.events.index("FEE")
        other = b.values[k]
        while other == b.values[k] or other in b.values:
            other = rng.randrange(25, 151, 5)
        b.values[k] = other
    elif want == "UNDETERMINED":
        b = M.drop_target(b, random.Random(seed + ":drop"), "fee")
        if b is None:
            return None
    cb = SC.render(b, pools)
    if cb is None:
        return None
    gold = relation(ca.gold["fee"], cb.gold["fee"])
    return ca, cb, gold


def conflict_data(n_train: int = 200, n_dev: int = 200, seed: int = 0) -> dict:
    out = {}
    for name, n in (("train", n_train), ("dev", n_dev)):
        rng, pairs, i = random.Random(f"conflictdata:{name}:{seed}"), [], 0
        while len(pairs) < n:
            i += 1
            p = conflict_pair(name, rng, i)
            if p is not None:
                pairs.append(p)
        out[name] = pairs
    return out


def conflict_incumbent(a: Case, b: Case) -> str:
    """Production path: RuleEvidenceExtractor fee claims, then exact value-key comparison (group_values)."""
    return relation(T_incumbent(a.text), T_incumbent(b.text))


def T_incumbent(text: str) -> str | None:
    from apex_one.lab.autolab.tasks import incumbent_predict

    return incumbent_predict(text, FEE_TASK)


class PairFeats:
    __slots__ = ("a", "b", "label")

    def __init__(self, a, b, label):
        self.a, self.b, self.label = a, b, label


def pair_feats(pairs, lex) -> list[PairFeats]:
    return [PairFeats(dsl.featurize(a, FEE_TASK, lex), dsl.featurize(b, FEE_TASK, lex), g) for a, b, g in pairs]


def _value(p: dict, f) -> str | None:
    i = dsl.run_r1(p, f, FEE_TASK)
    return None if i is None else f.cands[i].canonical


def predict_relation(p: dict, pf: PairFeats) -> str:
    """Composition: one extraction program applied to both sources, then the equality adapter."""
    return relation(_value(p, pf.a), _value(p, pf.b))


class RelEvaluator(S.Evaluator):
    """Scores an extraction program only by the relation it induces (relational labels, no span gold):
    the from-scratch learner for fee_conflict. Charged two case evaluations per pair."""

    def fitness(self, p: dict, rep: str, idx=None) -> tuple:
        self.charge(2 * len(self.feats))
        correct = wrong = 0
        for pf in self.feats:
            out = predict_relation(p, pf)
            if out == pf.label:
                correct += 1
            elif out != "UNDETERMINED":
                wrong += 1
        fit = (correct, -wrong, -dsl.program_size(p))
        self.proposals += 1
        self.archive.append((fit, rep, copy.deepcopy(p)))
        if self.best is None or fit > self.best:
            self.best, self.best_prog, self.best_rep = fit, copy.deepcopy(p), rep
            self.trace.append((self.used, fit[0] / len(self.feats)))
        return fit


def rel_acc(p: dict, pfs: list[PairFeats]) -> float:
    return sum(predict_relation(p, pf) == pf.label for pf in pfs) / max(1, len(pfs))


def value_acc(p: dict, cases: list[Case], task: Task, lex) -> float:
    """Value-level accuracy (a different candidate with the gold value counts as correct)."""
    ok = 0
    for c in cases:
        f = dsl.featurize(c, task, lex)
        i = dsl.run_r1(p, f, task)
        ok += (None if i is None else f.cands[i].canonical) == c.gold[task.field]
    return ok / max(1, len(cases))


def recall(cases: list[Case], task: Task, kind: str | None = None) -> float:
    """Share of answered cases whose gold value is among the candidates of `kind` (default: the task's)."""
    xs = [c for c in cases if c.gold[task.field] is not None]
    k = kind or task.kind
    return sum(any(x.canonical == c.gold[task.field] for x in candidates(c.text, k)) for c in xs) / max(1, len(xs))


KINDS = ("date", "money", "year")


def discover_adapter(cases: list[Case], task: Task) -> dict:
    """Automatic adapter discovery: the candidate representation whose candidates contain the visible gold most
    often (ties -> fewer candidates per case). Visible training data only."""
    rows = {}
    for k in KINDS:
        n_c = sum(len(candidates(c.text, k)) for c in cases) / max(1, len(cases))
        rows[k] = {"recall": round(recall(cases, task, k), 4), "cands_per_case": round(n_c, 2)}
    best = max(KINDS, key=lambda k: (rows[k]["recall"], -rows[k]["cands_per_case"]))
    return {"chosen": best, "by_kind": rows}


def with_kind(task: Task, kind: str) -> Task:
    return Task(task.name, task.field, kind, task.target, task.veto, task.r0_atoms, task.r0_veto, task.r0_range,
                task.r0_kind)



