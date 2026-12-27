"""Composition engine without a browser: content identity, pagination rules, completeness logic, design memory."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from apex_one.document.composition import completeness as C
from apex_one.document.composition.engine import _flow as _flow_of
from apex_one.document.composition.memory import DesignMemory, Model
from apex_one.document.composition.model import (
    ContentError,
    _bind,
    critical_values,
    lift_guide,
    load_source,
    prose_pieces,
    visible_text,
)
from apex_one.document.composition.pages import Part, guide_doc, unit
from apex_one.document.composition.paginate import AIR, AIR_FILL, Flow, air, paginate
from apex_one.document.composition.planner import MAX_LEARNED, VARIANTS, decide, plan
from apex_one.document.editorial.guide_blocks import render_block
from apex_one.document.editorial.guide_document import load_guide
from tests import composition_corpus as corpus

FIX = Path(__file__).parent / "fixtures" / "composition"


# ---------------------------------------------------------------- corpus

def test_holdout_is_frozen_and_shares_no_family_with_training():
    frozen = json.loads((FIX / "holdout.json").read_text())["documents"]
    assert {d["id"]: corpus.fingerprint(d) for d in corpus.documents(corpus.HOLDOUT)} == frozen
    assert not {f for f, _ in corpus.TRAIN} & {f for f, _ in corpus.HOLDOUT}


# ---------------------------------------------------------------- identity

def _one(*items, **kw):
    return load_source({"schema_version": 1, "kind": "composition", "id": "t", "document": {"title": "t", "program_name": "t", **kw},
                        "sections": [{"id": "s", "title": "عنوان", "content": list(items)}]})


def test_ids_follow_the_words_and_not_the_position():
    a, b = {"type": "prose", "text": "أول فقرة"}, {"type": "prose", "text": "تاني فقرة"}
    first, second = _one(a, b), _one(b, a)
    assert {x.id for x in first.atoms} == {x.id for x in second.atoms}
    assert {x.id for x in _one({"type": "prose", "text": "فقرة اتغيرت"}).atoms}.isdisjoint({x.id for x in first.atoms if x.kind == "paragraph"})


def test_the_same_text_twice_gets_two_identities():
    p = {"type": "prose", "text": "نفس الكلام"}
    ids = [a.id for a in _one(p, p).atoms]
    assert len(ids) == len(set(ids)) == 3


@pytest.mark.parametrize("bad", [
    {"type": "table", "columns": ["a", "b"], "rows": [["1"]]}, {"type": "facts", "items": []}, {"type": "nope"},
    {"type": "image", "src": "x.png"}, {"type": "events", "items": [{"title": "no date"}]}])
def test_invalid_content_is_refused(bad):
    with pytest.raises(ContentError):
        _one(bad)


def test_critical_values_keep_ranges_money_and_percentages_whole():
    v = critical_values("من 12 يناير 2031 لحد $69,500 أو 100% و 2027–2028")
    assert {"12", "2031", "$69,500", "100%", "2027–2028"} <= set(v)


def test_paragraph_pieces_join_back_and_keep_a_qualification_with_its_claim():
    text = "The award covers full tuition and board for every admitted student in the programme each year. " * 4 + \
        "However, travel is not covered. Apply early."
    ps = prose_pieces(text)
    assert "".join(ps) == text and len(ps) > 2
    assert not any(p.startswith("However") for p in ps)
    assert len(prose_pieces("كلمة " * 300)) > 5                       # one endless sentence still has places to break
    link = "Short start. <a href='x'>One sentence. Two sentences. Three.</a> End of it all." + " Filler words here." * 20
    assert all(p.count("<a ") == p.count("</a>") for p in prose_pieces(link))


@pytest.mark.parametrize("name", ["star_method_guide", "berea_guide", "berea_brief", "engine_demo"])
def test_lifting_a_reference_loses_no_letter(name):
    """Every letter of every manual page is in the lifted content. The check is on the rendered blocks, so text in any
    field of any typed block counts. List numbers and default labels are drawn again by the component."""
    from collections import Counter

    doc = load_guide(name)
    fields = doc["document"].get("fields") or {}
    src = load_source(lift_guide(doc))
    got = Counter(c for a in src.atoms for c in a.text if c.isalpha())
    want = Counter()
    for p in doc["pages"]:
        for b in p["blocks"]:
            if b["type"] == "apex_take" or b["type"] == "important":
                want -= Counter("APEXTAKEIMPORTANT")
            want += Counter(c for c in visible_text(render_block(_bind(b, fields))) if c.isalpha())
    assert not want - got


def test_a_list_that_counts_on_keeps_its_numbers_as_content():
    from apex_one.document.composition.model import lift_block

    items = lift_block({"type": "checklist", "items": [{"n": "06", "html": "أ"}, {"n": "07", "html": "ب"}]})
    src = _one(*items)
    assert [a.text for a in src.atoms if a.kind == "number"] == ["06", "07"] and ">06<" in _html(_pages(src))
    assert "n" not in lift_block({"type": "checklist", "items": [{"n": "01", "html": "أ"}]})[0]["items"][0]


# ---------------------------------------------------------------- plan and completeness

def _pages(src, dec=None):
    dec = dec or plan(src)
    return [{"variant": "content-page", "blocks": [unit(i, dec.get(i.id), Part(i.id)) for i in src.items]}]


def _html(pages):
    return "".join(render_block(b) for p in pages for b in p["blocks"])


@pytest.mark.parametrize("make,seed", corpus.TRAIN + corpus.HOLDOUT)
def test_every_variant_of_every_component_carries_all_its_text(make, seed):
    src = load_source(make(seed))
    base = plan(src)
    for k in range(3):
        forced = {i: VARIANTS[d.type][k % len(VARIANTS[d.type])].name for i, d in base.items()
                  if not VARIANTS[d.type][k % len(VARIANTS[d.type])].check(d.features)}
        pages = _pages(src, plan(src, forced=forced))
        r = C.build_report(src, pages=pages, html=_html(pages), audit=None)
        assert not (r["missing"] or r["duplicated"] or r["changed"] or r["reordered"]), (k, r["missing"][:2], r["changed"][:2])
        assert r["status"] == "UNVERIFIED"                             # nothing was rendered: never "complete"


def _mutate(src, fn):
    pages = _pages(src)
    broken = copy.deepcopy(pages)
    fn(broken)
    return C.build_report(src, pages=broken, html=_html(broken), audit=None)


def test_completeness_names_each_kind_of_loss():
    src = _one({"type": "points", "items": ["نقطة أولى", "نقطة تانية", "نقطة تالتة"]}, {"type": "prose", "text": "آخر ميعاد 15 يناير 2031."},
               {"type": "prose", "text": "المنحة بتغطي $69,500."}, {"type": "restriction", "statement": "الطيران مش متغطي."})
    listing = next(i for i in src.items if i.type == "points").id

    def drop_bullet(p):
        b = next(b for b in p[0]["blocks"] if b["id"] == listing)["blocks"][0]
        b.get("items", b.get("blocks")).pop(1)
    r = _mutate(src, drop_bullet)
    assert r["status"] == "INCOMPLETE" and {m["text"] for m in r["missing"]} == {"نقطة تانية"}
    r = _mutate(src, lambda p: p[0]["blocks"].append(copy.deepcopy(p[0]["blocks"][2])))
    assert r["status"] == "INCOMPLETE" and r["duplicated"]
    r = _mutate(src, lambda p: p[0]["blocks"].insert(1, p[0]["blocks"].pop(3)))
    assert r["reordered"]

    def edit(old, new):
        def f(p):
            for b in p[0]["blocks"]:
                for k in b["blocks"]:
                    if isinstance(k.get("html"), str):
                        k["html"] = k["html"].replace(old, new)
        return f
    r = _mutate(src, edit("15 يناير", "51 يناير"))
    assert any("15" in x.get("values_lost", []) and "51" in x["values_new"] for x in r["changed"])
    r = _mutate(src, edit("$69,500", "69,500$"))
    assert any("$69,500" in x.get("values_lost", []) for x in r["changed"])
    r = _mutate(src, lambda p: p[0]["blocks"].pop())
    assert {m["kind"] for m in r["missing"]} == {"restriction"}


def test_a_document_with_no_html_is_never_complete():
    src = _one({"type": "prose", "text": "كلام"})
    r = C.build_report(src, pages=[], html="", audit=None)
    assert r["status"] == "INCOMPLETE" and len(r["missing"]) == 2 * len(src.atoms)


# ---------------------------------------------------------------- pagination

def _flow(*spec, sect="s"):
    return [Flow(f"b{i}", sect, h, starts_section=i == 0, **kw) for i, (h, kw) in enumerate(spec)]


def _rows(n, h=40.0, head=40.0):
    return {"units": [(head + i * h, head + (i + 1) * h) for i in range(n)]}


def test_pages_never_exceed_their_height_and_keep_order():
    flow = _flow(*[(120.0 + 37 * (i % 5), {}) for i in range(40)])
    lay = paginate(flow, 850)
    assert max(lay.used) <= 850 and not lay.oversize
    assert [b for p in lay.pages for b, *_ in p] == [f.id for f in flow]
    assert paginate(flow, 850).pages == lay.pages                    # same input, same pages


def test_a_heading_stays_with_what_follows():
    lay = paginate(_flow((780.0, {}), (50.0, {"keep_next": True}), (200.0, {})), 850)
    assert [[b for b, *_ in p] for p in lay.pages] == [["b0"], ["b1", "b2"]]


def test_a_long_table_is_divided_between_rows_with_its_head_counted_on_every_page():
    f = Flow("t", "s", 40 + 60 * 40.0, starts_section=True, kind="table", keep=2, **_rows(60))
    lay = paginate([f], 850)
    parts = [(a, b if b is not None else 60) for p in lay.pages for _, a, b in p]
    assert parts[0][0] == 0 and parts[-1][1] == 60 and all(x[1] == y[0] for x, y in zip(parts, parts[1:]))
    assert all(f.part_height(a, b) <= 850 and b - a >= 2 for a, b in parts)


def test_two_column_rows_are_never_cut_through_the_middle():
    f = Flow("g", "s", 400.0, units=[(80.0 * (i // 2), 80.0 * (i // 2) + 80) for i in range(10)])
    assert f.cuts == [2, 4, 6, 8]


def test_a_qualification_stays_on_the_page_of_its_claim():
    lay = paginate(_flow((500.0, {}), (300.0, {}), (150.0, {"keep_prev": True})), 850)
    assert [[b for b, *_ in p] for p in lay.pages] == [["b0"], ["b1", "b2"]]


def test_a_block_taller_than_a_page_is_reported_and_not_hidden():
    lay = paginate(_flow((100.0, {}), (1200.0, {}), (100.0, {})), 850)
    assert [o["block"] for o in lay.oversize] == ["b1"] and [b for p in lay.pages for b, *_ in p] == ["b0", "b1", "b2"]


def test_cover_and_closing_do_not_share_their_page():
    flow = [Flow("c", "cover", 300.0, starts_section=True), Flow("h", "s", 80.0, starts_section=True, break_before=True, keep_next=True),
            Flow("p", "s", 100.0), Flow("end", "closing", 1.0, starts_section=True, own_page=True)]
    assert [[b for b, *_ in p] for p in paginate(flow, 850, 776).pages] == [["c"], ["h", "p"], ["end"]]


def test_a_section_does_not_leave_half_a_page_empty_when_the_next_one_can_start_there():
    """The AFS case. Cheap space at the end of a section left a page 49% full."""
    def sect(name, *hs):
        return [Flow(f"{name}{i}", name, h, starts_section=i == 0, keep_next=i == 0, break_before=name == "a" and i == 0) for i, h in enumerate(hs)]
    flow = [Flow("c", "cover", 500.0, starts_section=True), *sect("a", 80, 580, 60, 150, 60, 100), *sect("b", 80, 130, 140, 180),
            *sect("z", 80, 180, 210), Flow("end", "closing", 1.0, starts_section=True, own_page=True)]
    used = paginate(flow, 850, 776).used[1:-1]
    assert min(used) > 0.7 * 850
    assert min(paginate(flow, 850, 776, cost={"sparse": 0.0}).used[1:-1]) < 0.56 * 850      # the rule is what does it


def test_a_line_that_ends_in_a_colon_announces_what_follows():
    src = load_source({"schema_version": 1, "kind": "composition", "id": "t", "document": {"title": "T", "program_name": "T", "lang": "en", "dir": "ltr"},
                       "sections": [{"title": "S", "content": [{"type": "prose", "text": "Plain text."}, {"type": "prose", "text": "It covers:"},
                                                               {"type": "points", "items": ["One", "Two"]}, {"type": "prose", "text": "Ends here:"}]}]})
    got = {i.id: {"h": 50.0, "before": 0.0, "after": 0.0, "units": []} for i in src.items}
    assert [f.announces for f in _flow_of(src, plan(src), got, True)] == [False, False, True, False, False]


def test_a_lead_in_is_kept_unless_that_overflows_or_empties_a_page():
    lead = {"announces": True}
    near = _flow((400.0, {}), (300.0, {}), (60.0, lead), (300.0, {}), (300.0, {}))
    assert [[b for b, *_ in p] for p in paginate(near, 850).pages][0] == ["b0", "b1"]        # the line moves to its list
    near[2].announces = False
    assert [[b for b, *_ in p] for p in paginate(near, 850).pages][0] == ["b0", "b1", "b2"]
    star = paginate(_flow((60.0, {"keep_next": True}), (400.0, lead), (800.0, {})), 850)      # a worksheet as tall as the page
    assert not star.oversize and len(star.pages) == 2
    afs = paginate(_flow((330.0, {}), (400.0, lead), (640.0, {})), 850)                     # keeping it would leave a page 39% full
    assert [[b for b, *_ in p] for p in afs.pages] == [["b0", "b1"], ["b2"]]


def test_a_short_section_keeps_its_own_page_when_the_page_is_reasonably_full():
    flow = [Flow(x, x, 680.0, starts_section=True) for x in "abc"]
    assert [[b for b, *_ in p] for p in paginate(flow, 850).pages] == [["a"], ["b"], ["c"]]


def test_added_space_is_bounded_and_never_fills_the_page():
    for joints in range(0, 14):
        for used in range(0, 860, 7):
            a = air(joints, used, 850)
            assert a in (0, *AIR) and (not a or used + a * joints <= AIR_FILL * 850)
    assert air(5, 400, 850) == max(AIR) and air(5, 800, 850) == 0 and air(0, 100, 850) == 0


# ---------------------------------------------------------------- component choice

def _dec(item, **kw):
    s = _one(item)
    return decide(next(i for i in s.items if i.type == item["type"]), **kw)


def test_meaning_chooses_the_component():
    ev = [{"when": f"{i} مارس", "title": "حدث"} for i in range(1, 4)]
    assert _dec({"type": "events", "items": ev}).variant == "timeline"
    assert _dec({"type": "events", "items": ev[:1]}).variant == "deadline"
    assert _dec({"type": "events", "items": ev * 4}).variant == "dated_rows"
    assert _dec({"type": "restriction", "statement": "ممنوع"}).variant == "important"
    assert _dec({"type": "steps", "items": [{"title": "أول"}, {"title": "تاني"}, {"title": "تالت"}]}).variant == "process_band"
    assert _dec({"type": "steps", "items": [{"title": "أول", "text": "شرح"}] * 3}).variant == "numbered_steps"
    wide = {"type": "table", "columns": ["عمود"] * 9, "rows": [["قيمة"] * 9] * 3}
    d = _dec(wide)
    assert d.variant == "records" and "columns" in next(a["blocked"] for a in d.alternatives if a["variant"] == "table")


def test_the_author_wins_and_an_unknown_component_is_refused():
    ev = {"type": "events", "items": [{"when": "1 مارس", "title": "أ"}, {"when": "2 مارس", "title": "ب"}]}
    assert (d := _dec({**ev, "component": "dated_rows"})).variant == "dated_rows" and d.override == "author"
    with pytest.raises(ValueError):
        _dec({**ev, "component": "hologram"})


class _Pushy:
    """A memory that wants an impossible component as strongly as it can."""
    version = "x"

    def adjustment(self, t, name, f):
        return (9.0 if name in ("timeline", "table") else -9.0), ["push"]


def test_learning_can_never_admit_a_blocked_component_or_exceed_its_limit():
    ev = {"type": "events", "items": [{"when": "1 مارس", "title": "أ"}] * 9}
    d = _dec(ev, memory=_Pushy())
    assert d.variant == "dated_rows" and abs(d.learned) <= MAX_LEARNED


# ---------------------------------------------------------------- design memory

def _uses(n, outcome):
    return {"uses": [[[1.0] * 7, outcome, f"doc{i}"] for i in range(n)]}


def test_adjustment_needs_evidence_from_several_documents():
    f = {k: 1.718281828 for k in ("n", "chars", "main_max", "main_mean", "side_max", "word_max", "columns")}
    base = {"scale": [1.0] * 7, "prior": 0.8, "height": {}, "repair": {}}
    assert Model("a", {**base, "success": {"facts": {"g": _uses(2, 0.0)}}}).adjustment("facts", "g", f) == (0.0, [])
    delta, why = Model("a", {**base, "success": {"facts": {"g": _uses(12, 0.0)}}}).adjustment("facts", "g", f)
    assert -MAX_LEARNED <= delta < -0.1 and "12 documents" in why[0]


def test_promotion_gate_and_rollback(tmp_path):
    with DesignMemory(tmp_path / "m.sqlite") as m:
        def put(v):
            m.db.execute("insert into states values (?,?,?,?,?,?,?)", (v, "shadow", m.active_version(), '{"success":{},"height":{},"repair":{},"scale":[],"prior":1}', "{}", None, "t"))
        row = {"lost": 0, "defects": 1, "repairs": 1, "penalty": 2.0, "pages": 10}
        put("a")
        assert m.active() is None                                      # shadow is never used
        assert not m.promote("a", [row] * 3, [row] * 3)["promoted"]    # equal is not better
        put("b")
        assert m.promote("b", [row] * 3, [{**row, "defects": 0}] * 3)["promoted"] and m.active_version() == "b"
        put("c")
        g = m.promote("c", [row] * 3, [{**row, "defects": 0, "pages": 11}] * 3)
        assert not g["promoted"] and g["worse"] == ["pages"] and m.active_version() == "b"
        put("d")
        m.promote("d", [row] * 3, [{**row, "repairs": 0}] * 3)
        assert m.rollback() == "b" and m.rollback() is None
        with pytest.raises(ValueError):
            m.promote("a", [row], [row])


def test_feedback_is_explicit_and_named(tmp_path):
    with DesignMemory(tmp_path / "m.sqlite") as m:
        assert m.status()["human_feedback"] == 0
        for bad in (("", "facts:x", "approve"), ("someone", "facts:x", "like")):
            with pytest.raises(ValueError):
                m.feedback(*bad)
        m.feedback("someone", "events:timeline", "approve")
        assert m.status()["human_feedback"] == 1


def test_guide_document_shape_is_the_one_the_compiler_validates():
    from apex_one.document.editorial.guide_document import validate_guide

    src = _one({"type": "prose", "text": "كلام"})
    validate_guide(guide_doc(src, _pages(src), gap=8))


def test_transparent_letters_do_not_vanish_when_their_gradient_is_replaced():
    """The gradient sits in the class, `color:transparent` on the element: with the first gone the second hides the text."""
    from apex_one.document.editorial.pdf_safe import pdf_safe_silver

    page = '<div class="silver-text" style="font-size:28px;color: transparent">Action</div><i style="border-color:transparent">x</i>'
    assert pdf_safe_silver(page) == page.replace(";color: transparent", "")


def test_ink_tolerates_a_rounded_position_but_not_a_missing_letter():
    import numpy as np

    from apex_one.document.composition.completeness import MIN_INK, ink_match

    page = np.full((60, 200), 255.0)
    for x in range(20, 160, 9):
        page[20:40, x:x + 4] = 0
    moved, holed = np.roll(page, 1, axis=1), page.copy()
    holed[20:40, 80:95] = 255
    line = [[10, 9, 82, 21]]
    assert ink_match((page, moved), line) >= MIN_INK > ink_match((page, holed), line)


def test_two_sessions_never_share_a_work_folder(tmp_path):
    from apex_one.compute.local.host import HostBusy
    from apex_one.document.composition.measure import Session

    with Session(tmp_path / "w"):
        with pytest.raises(HostBusy):
            Session(tmp_path / "w", slot_s=0)
    Session(tmp_path / "w", slot_s=0).close()


def test_no_character_of_the_source_is_rewritten():
    from apex_one.document.composition.completeness import _compare
    from apex_one.document.composition.model import normalize

    text = "STEM… 25 m² ½ ™ ﷺ"
    assert normalize(text) == text
    doc = {"schema_version": 1, "kind": "composition", "id": "exact", "document": {"title": "t", "lang": "ar", "dir": "rtl", "program_name": "p"},
           "sections": [{"kicker": "K", "title": "T", "content": [{"type": "prose", "text": text}]}]}
    src = load_source(doc)
    seen = [(a.id, "", a.text.replace("…", "..."), False) for a in src.atoms]
    assert [c["observed"] for c in _compare(src, seen, "html")["changed"]] == [text.replace("…", "...")]


def test_a_stalled_browser_is_restarted_once_and_then_reported(tmp_path, monkeypatch):
    from playwright.sync_api import TimeoutError as Stalled

    from apex_one.document.composition.measure import Session

    with Session(tmp_path) as s:
        calls = []

        def load(html, viewport, fail=1):
            calls.append(html)
            if len(calls) <= fail:
                raise Stalled("stalled")
            return "page"

        monkeypatch.setattr(s, "_load", load)
        assert s._open(tmp_path / "a", (1, 1)) == "page" and len(calls) == 2 and s.stats["restarts"] == 1
        calls.clear()
        monkeypatch.setattr(s, "_load", lambda h, v: load(h, v, fail=2))
        with pytest.raises(Stalled):
            s._open(tmp_path / "a", (1, 1))
