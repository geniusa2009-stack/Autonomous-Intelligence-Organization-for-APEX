"""Composition engine: plan → measure → paginate → compile → check → repair, all bounded and deterministic.

`compose(doc)` returns a `Composition`: an ordinary guide document plus the record of every decision. It never prints; the
candidate workflow prints the result with the renderer every other document uses. Limits: `MAX_PASSES` measurement
passes per layout, `MAX_REPAIRS` repair attempts per document, and a layout that was already tried is never tried again."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from apex_one.document.composition.completeness import build_report
from apex_one.document.composition.measure import Session
from apex_one.document.composition.model import Item, Source, load_source
from apex_one.document.composition.pages import Part, continued, guide_doc, unit
from apex_one.document.composition.paginate import FIRST_MARGIN, Flow, Layout, air, paginate
from apex_one.document.composition.planner import Decision, plan, variant
from apex_one.document.composition.visual import balance, integrity
from apex_one.document.editorial.guide_blocks import MARK
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import build_guide_html
from apex_one.document.editorial.text_layout import TextLayout
from apex_one.document.page_profiles import PageProfile, get_profile

ENGINE_VERSION = "1.1.0"
MAX_PASSES = 4
MAX_REPAIRS = 3
GAPS = (None, 10, 8)                 # default 14 px, then the tighter steps a repair may use
IMAGE_MAX = 560                      # px: a taller image is fitted (whole, never cut) when it does not fit a page


@dataclass
class State:
    """What a repair may change. Content is not in it."""
    forced: dict[str, str] = field(default_factory=dict)
    heights: dict[str, int] = field(default_factory=dict)
    gap: int | None = None
    together: bool = True               # keep the "same page" wishes of the content

    def key(self) -> str:
        return hashlib.sha256(json.dumps(self.__dict__, sort_keys=True).encode()).hexdigest()[:16]

    def copy(self, **kw: Any) -> State:
        return State(**{"forced": dict(self.forced), "heights": dict(self.heights), "gap": self.gap, "together": self.together, **kw})


@dataclass
class Trial:
    state: State
    decisions: dict[str, Decision]
    layout: Layout
    doc: dict[str, Any]
    diagnostics: list[dict[str, Any]]
    passes: int
    audit: dict[str, Any] = field(default_factory=dict)
    completeness: dict[str, Any] = field(default_factory=dict)
    integrity: dict[str, Any] = field(default_factory=dict)
    balance: dict[str, Any] = field(default_factory=dict)
    flow: list[Flow] = field(default_factory=list)

    @property
    def lost(self) -> int:
        c = self.completeness
        return sum(len(c[k]) for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unidentified")) + len(c["lost_links"])

    @property
    def score(self) -> tuple[int, int, float, int]:
        """Lower is better, compared in this order: lost content, defects, balance penalty, pages."""
        return (self.lost + len(self.layout.oversize), len(self.integrity["findings"]), self.balance["penalty"], len(self.layout.pages))


@dataclass
class Composition:
    source: Source
    profile: PageProfile
    final: Trial
    first: Trial
    repairs: list[dict[str, Any]]
    status: str
    timing: dict[str, float]
    stats: dict[str, Any]
    memory_version: str | None

    @property
    def doc(self) -> dict[str, Any]:
        return self.final.doc


# ------------------------------------------------------------------ one layout

def _unmark(html: str) -> str:
    return MARK.sub(lambda m: m[3], html)


def _leads_in(it: Item) -> bool:
    """A text that ends in a colon announces what follows: “the scholarship covers:”."""
    return bool(it.atoms) and it.type in ("prose", "authored") and it.atoms[-1].text.rstrip().endswith((":", "："))


def _flow(src: Source, dec: dict[str, Decision], got: dict[str, dict[str, Any]], together: bool) -> list[Flow]:
    out: list[Flow] = []
    kind = {"prose": "prose", "table": "table"}
    groups = ([(src.cover, "cover")] if src.cover else []) + [(s, "section") for s in src.sections]
    for g, what in groups:
        first = True
        its = ([g.head] if g.head else []) + g.items
        for it in its:
            m = got[it.id]
            v = variant(it.type, dec[it.id].variant) if it.id in dec else None
            out.append(Flow(it.id, g.id, m["h"], m["before"], m["after"], keep_next=(lead := it is not its[-1] and _leads_in(it)) or it.type in ("head", "heading", "cover"),
                            announces=lead,
                            keep_prev=bool(together and it.data.get("with_previous")), starts_section=first,
                            break_before=bool((first and what == "section" and src.cover and g is src.sections[0]) or
                                              it.data.get("page_break")),
                            avoid_before=it.type in ("restriction", "note"), kind=kind.get(it.type, "list"),
                            keep=v.keep if v else 1, units=[tuple(u) for u in m["units"]] if v and v.split and
                            not it.data.get("keep_together") else []))
            first = False
    if src.closing:
        m = got[src.closing.id]
        out.append(Flow(src.closing.id, "closing", 1.0 if m["h"] < 700 else m["h"], starts_section=True, own_page=True))
    return out


def _relax(flow: list[Flow], capacity: float) -> list[dict[str, Any]]:
    """A chain of blocks that must stay together but is taller than a page cannot be kept together. Loosen it where it is
    weakest (a content wish before a heading rule) and say so, instead of overflowing."""
    notes = []
    i = 0
    while i < len(flow):
        j = i
        while j + 1 < len(flow) and (flow[j].keep_next or flow[j + 1].keep_prev) and not flow[j + 1].break_before:
            j += 1
        if j > i:
            need = sum(f.height + f.gap_after + f.gap_before for f in flow[i:j]) + (
                flow[j].part_height(0, flow[j].cuts[0]) if flow[j].cuts else flow[j].height)
            if need > capacity:
                k = next((x for x in range(j - 1, i - 1, -1) if flow[x].announces and flow[x].keep_next), None)
                if k is not None:                            # the wish that costs the reader least gives way first
                    flow[k].keep_next = False
                    notes.append({"kind": "lead_in_released", "block": flow[k].id, "height": round(need, 1),
                                  "capacity": round(capacity, 1)})
                    continue
                k = next((x for x in range(i + 1, j + 1) if flow[x].keep_prev), None)
                if k is not None:
                    flow[k].keep_prev = False
                    notes.append({"kind": "keep_together_released", "block": flow[k].id, "height": round(need, 1),
                                  "capacity": round(capacity, 1)})
                    continue
                if flow[j].height <= capacity:
                    flow[j - 1].keep_next = False
                    notes.append({"kind": "heading_separated", "block": flow[j].id, "height": round(need, 1),
                                  "capacity": round(capacity, 1)})
        i = j + 1
    return notes


def lay_out(src: Source, profile: PageProfile, session: Session, state: State, memory: Any = None) -> Trial:
    for it in src.items:
        if it.id in state.heights:
            it.data["height"] = state.heights[it.id]
        elif it.data.get("_fit"):
            it.data.pop("height", None)
        if it.id in state.heights:
            it.data["_fit"] = True
    dec = plan(src, memory, state.forced)
    items = src.items
    rtl = src.meta.get("dir", "rtl") == "rtl"
    lines = {}
    for s in src.sections:
        t = s.head.data.get("title") or s.head.data.get("kicker") if s.head else None
        if t:
            lines[s.id] = continued(s.id, _unmark(t), rtl)
    whole = [unit(it, dec.get(it.id), Part(it.id)) for it in items]
    splits = [variant(it.type, dec[it.id].variant).split if it.id in dec else None for it in items]
    res = session.measure(src, [*whole, *lines.values()], [*splits, *[None] * len(lines)], state.gap, profile)
    got = {it.id: r for it, r in zip(items, res)}
    more = {sid: r["h"] + r["after"] for sid, r in zip(lines, res[len(items):])}
    cap = profile.content_height_px(False) - FIRST_MARGIN
    first_cap = profile.content_height_px(True) if src.cover else None
    flow = _flow(src, dec, got, state.together)
    diagnostics = _relax(flow, cap - max(more.values(), default=0.0))
    by = {f.id: f for f in flow}
    of = {it.id: it for it in items}
    seen: set[str] = set()
    passes = 0
    layout = paginate(flow, cap, first_cap, continuation=more)
    while passes < MAX_PASSES:
        passes += 1
        want = [(bid, a, len(by[bid].units) if b is None else b) for page in layout.pages for bid, a, b in page if a or b is not None]
        want = [w for w in want if w[1:] not in by[w[0]].actual]
        if not want:
            break
        parts = [unit(of[bid], dec.get(bid), Part(bid, a, b)) for bid, a, b in want]
        real = session.measure(src, parts, [None] * len(parts), state.gap, profile)
        for (bid, a, b), r in zip(want, real):
            by[bid].actual[(a, b)] = r["h"]
        again = paginate(flow, cap, first_cap, continuation=more)
        sig = json.dumps(again.pages)
        if again.pages == layout.pages or sig in seen:
            layout = again
            break
        seen.add(sig)
        layout = again
    for o in layout.oversize:
        diagnostics.append({"kind": "does_not_fit", **o})
    pages = []
    counts: dict[str, int] = {}
    for page in layout.pages:
        for bid, a, b in page:
            counts[bid] = counts.get(bid, 0) + 1
    at: dict[str, int] = {}
    for no, page in enumerate(layout.pages):
        blocks = [lines[layout.continued[no]]] if layout.continued[no] in lines else []
        for bid, a, b in page:
            it = of[bid]
            blocks.append(unit(it, dec.get(bid), Part(bid, a, b), at.get(bid, 0), counts[bid]))
            at[bid] = at.get(bid, 0) + 1
        kind = "cover-page" if no == 0 and src.cover else "full-visual-page" if by[page[0][0]].own_page else "content-page"
        joints = [i for i in range(1, len(blocks)) if blocks[i - 1]["id"] in by and not by[blocks[i - 1]["id"]].keep_next]
        extra = air(len(joints), layout.used[no] + more.get(layout.continued[no] or "", 0.0), cap) if kind == "content-page" else 0
        for i in joints if extra else ():
            blocks[i] = {**blocks[i], "classes": [*blocks[i].get("classes", []), f"cb-air-{extra}"]}
        layout.air.append(extra)
        pages.append({"variant": kind, "blocks": blocks})
    return Trial(state, dec, layout, guide_doc(src, pages, gap=state.gap), diagnostics, passes, flow=flow)


def check(src: Source, t: Trial, profile: PageProfile, session: Session) -> Trial:
    """Compile the pages and look at them in the browser (no PDF yet)."""
    html = build_guide_html(f"trial-{t.state.key()}", session.work, profile=profile, mode=RenderMode.REFERENCE, doc=t.doc,
                            text_layout=TextLayout.COHERENT)
    t.audit = session.audit(html, profile)
    a = t.audit["composition"]
    t.completeness = build_report(src, pages=t.doc["pages"], html=html.read_text(encoding="utf-8"), audit=a)
    t.integrity, t.balance = integrity(a), balance(a)
    return t


# ------------------------------------------------------------------ repair

def _next_variant(d: Decision) -> str | None:
    ok = sorted((r for r in d.alternatives if not r["blocked"]), key=lambda r: -r["score"])
    return ok[0]["variant"] if ok else None


def proposals(src: Source, t: Trial) -> list[tuple[str, str, State]]:
    """(reason, action, new state), most important first. Every action is a layout change; none can reach the text."""
    of = {it.id: it for it in src.items}
    out: list[tuple[str, str, State]] = []

    def swap(bid: str | None, why: str) -> None:
        d = t.decisions.get(bid or "")
        alt = _next_variant(d) if d and not d.override else None
        if alt:
            out.append((why, f"use {alt} instead of {d.variant} for {bid}", t.state.copy(forced={**t.state.forced, bid: alt})))

    for o in t.layout.oversize:
        it = of[o["block"]]
        if it.type == "image" and it.id not in t.state.heights:
            limit = int(min(IMAGE_MAX, o["capacity"] - 60))
            out.append((f"{it.id} is {o['height']} px tall, the page holds {o['capacity']}", f"fit the whole image into {limit} px",
                        t.state.copy(heights={**t.state.heights, it.id: limit})))
        swap(o["block"], f"{o['block']} is {o['height']} px tall, the page holds {o['capacity']}")
    for f in t.integrity["findings"]:
        if f["kind"] in ("component_overflow", "text_cut", "text_covered", "overlap", "outside_page_body"):
            swap(f["block"], f"{f['kind']} on page {f['page']}: {f['detail']}")
    for f in t.balance["findings"]:
        why = f"{f['kind']} on page {f['page']}: {f['detail']}"
        if f["kind"] in ("lone_block", "sparse_page", "stranded_heading") and GAPS.index(t.state.gap) + 1 < len(GAPS):
            out.append((why, "tighten the space between components one step", t.state.copy(gap=GAPS[GAPS.index(t.state.gap) + 1])))
        if f["kind"] in ("uneven_columns", "monotony"):
            swap(f["block"], why)
        if f["kind"] in ("lone_block", "sparse_page"):
            here = [bid for bid, *_ in t.layout.pages[f["page"] - 1]]
            nxt = [bid for bid, *_ in t.layout.pages[f["page"]]] if f["page"] < len(t.layout.pages) else []
            for bid in (nxt[:1] + here[-1:]):
                swap(bid, why)
    return out


def finding_kind(why: str) -> str:
    return "does_not_fit" if " px tall" in why else why.split(" on page")[0]


def action_kind(action: str) -> str:
    return "tighten" if action.startswith("tighten") else "fit_image" if action.startswith("fit") else "swap_component"


def _ranked(found: list[tuple[str, str, State]], memory: Any) -> list[tuple[str, str, State]]:
    """Findings keep their order of importance. For the same finding, the action that helped more often goes first."""
    rate = getattr(memory, "repair_rate", None)
    if rate is None:
        return found
    first: dict[str, int] = {}
    for i, (why, _, _) in enumerate(found):
        first.setdefault(finding_kind(why), i)
    return sorted(found, key=lambda p: (first[finding_kind(p[0])], -(rate(finding_kind(p[0]), action_kind(p[1])) or 0.5)))


def compose(doc: dict[str, Any], *, profile_id: str = "A4", session: Session | None = None, memory: Any = None,
            max_repairs: int = MAX_REPAIRS, on_event: Callable[[str], None] | None = None) -> Composition:
    """Structured content → checked pages. A repair is kept only when it is strictly better and loses nothing."""
    t0 = time.perf_counter()
    src, prof = load_source(doc), get_profile(profile_id)
    own = session is None
    s = session or Session()
    say = on_event or (lambda m: None)
    try:
        t1 = time.perf_counter()
        first = best = lay_out(src, prof, s, State(), memory)
        t2 = time.perf_counter()
        check(src, first, prof, s)
        t3 = time.perf_counter()
        tried, repairs = {best.state.key()}, []
        while len(repairs) < max_repairs:
            nxt = next((p for p in _ranked(proposals(src, best), memory) if p[2].key() not in tried), None)
            if nxt is None:
                break
            why, action, state = nxt
            tried.add(state.key())
            trial = check(src, lay_out(src, prof, s, state, memory), prof, s)
            better = trial.score < best.score and trial.lost <= best.lost
            repairs.append({"attempt": len(repairs) + 1, "finding": why, "action": action, "state": state.key(),
                            "before": list(best.score), "after": list(trial.score), "accepted": better,
                            "result": "kept" if better else "rolled back"})
            say(f"repair {len(repairs)}: {action}: {'kept' if better else 'rolled back'}")
            if better:
                best = trial
        lay_out(src, prof, s, best.state, memory) if repairs else None      # leave item data as the chosen layout has it
        bad = best.lost or best.layout.oversize or best.integrity["findings"]
        status = "UNRESOLVED" if bad else "REPAIRED" if any(r["accepted"] for r in repairs) else "FIRST_PASS"
        t4 = time.perf_counter()
        return Composition(src, prof, best, first, repairs, status,
                           {"parse_s": round(t1 - t0, 3), "plan_and_paginate_s": round(t2 - t1, 3), "check_s": round(t3 - t2, 3),
                            "repair_s": round(t4 - t3, 3), "total_s": round(t4 - t0, 3)},
                           {k: round(v, 3) if isinstance(v, float) else v for k, v in s.stats.items()},
                           getattr(memory, "version", None))
    finally:
        if own:
            s.close()


# ------------------------------------------------------------------ records

def records(c: Composition) -> dict[str, dict[str, Any]]:
    """The machine-readable decision records (file name → content)."""
    head = {"schema_version": 1, "engine_version": ENGINE_VERSION, "document": c.source.id, "source_sha256": c.source.sha256,
            "profile": c.profile.id}
    where: dict[str, list[int]] = {}
    for no, page in enumerate(c.final.layout.pages, 1):
        for bid, *_ in page:
            where.setdefault(bid, []).append(no)
    sect = {it.id: it.section for it in c.source.items}
    return {
        "composition_plan.json": {"schema": "apex.composition_plan", **head, "status": c.status, "pages": [
            {"page": no, "continued_section": c.final.layout.continued[no - 1], "used_px": c.final.layout.used[no - 1], "blocks": [
                {"item": bid, "section": sect[bid], "component": c.final.decisions[bid].variant if bid in c.final.decisions else "structure",
                 "units": None if a == 0 and b is None else [a, b]} for bid, a, b in page]}
            for no, page in enumerate(c.final.layout.pages, 1)], "layout_state": c.final.state.__dict__},
        "component_decisions.json": {"schema": "apex.component_decisions", **head, "memory_version": c.memory_version,
                                     "decisions": [{**d.as_dict(), "pages": where.get(d.item, [])} for d in c.final.decisions.values()]},
        "pagination_decisions.json": {"schema": "apex.pagination_decisions", **head, "cost": c.final.layout.cost,
                                      "passes": c.final.passes, "added_space_px": c.final.layout.air, "breaks": [b.__dict__ for b in c.final.layout.breaks],
                                      "diagnostics": c.final.diagnostics},
        "repair_attempts.json": {"schema": "apex.repair_attempts", **head, "limit": MAX_REPAIRS, "status": c.status,
                                 "attempts": c.repairs, "first_pass_score": list(c.first.score), "final_score": list(c.final.score)},
        "visual_balance.json": {**head, **c.final.balance},
        "visual_integrity.json": {**head, **c.final.integrity},
    }


def verify(c: Composition, html: Path, pdf: Path, session: Session) -> dict[str, dict[str, Any]]:
    """Look again at the exact files that were printed: completeness (text layer and ink), integrity and balance."""
    audit = session.audit(html, c.profile)["composition"]
    text = html.read_text(encoding="utf-8")
    report = build_report(c.source, pages=c.doc["pages"], html=text, audit=audit, pdf=pdf, shot=session.shot)
    c.final.audit["composition"] = audit
    c.final.integrity, c.final.balance = integrity(audit, engines={"mupdf": "EVALUATED"}), balance(audit)
    return {"content_completeness.json": {**report, "engine_version": ENGINE_VERSION, "profile": c.profile.id}, **records(c)}


def usage(c: Composition) -> list[tuple[Item, Decision, float]]:
    """(item, decision, measured height) of every planned component: what the design memory learns from."""
    h = {f.id: f.height for f in c.first.flow}
    return [(it, c.first.decisions[it.id], h[it.id]) for it in c.source.items if it.id in c.first.decisions]


__all__ = ["Composition", "State", "compose", "records", "usage", "verify"]
