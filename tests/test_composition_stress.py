"""Documents at the edges of what a layout has to survive, printed and checked for completeness, on both papers."""

from __future__ import annotations

import functools

import pytest

from apex_one.document.composition import engine
from apex_one.document.composition.engine import MAX_PASSES, MAX_REPAIRS, compose, verify
from apex_one.document.composition.measure import Session
from apex_one.document.composition.model import lift_guide, load_source
from apex_one.document.composition.planner import plan
from apex_one.document.editorial.guide_document import load_guide
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import build_guide_html
from apex_one.document.editorial.text_layout import TextLayout
from tests import composition_corpus as corpus
from tests.conftest import requires_browser

pytestmark = [requires_browser, pytest.mark.browser]


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    d = tmp_path_factory.mktemp("stress")
    with Session(d / "work", d / "cache.sqlite") as s:
        yield s


def printed(doc, profile, s):
    c = compose(doc, profile_id=profile, session=s)
    html = build_guide_html("final", s.work, profile=c.profile, mode=RenderMode.REFERENCE, doc=c.doc, text_layout=TextLayout.COHERENT)
    s.audit(html, c.profile)
    pdf = s.pdf(s.work / "final.pdf", c.profile)
    return c, verify(c, html, pdf, s)


CASES = {"tiny": corpus.tiny, "extremes": corpus.extremes, "english": lambda: corpus.handbook(7), "tables_images_lists": lambda: corpus.mixed(7),
         "many_dates": lambda: corpus.deadlines(7), "comparison": lambda: corpus.comparison(7)}


@pytest.mark.parametrize("profile", ["LETTER", "A4"])
@pytest.mark.parametrize("name", CASES)
def test_nothing_is_lost_and_the_work_is_bounded(session, name, profile):
    c, rec = printed(CASES[name](), profile, session)
    r = rec["content_completeness.json"]
    assert r["status"] == "COMPLETE", {k: r[k][:3] for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unidentified", "unverified")}
    assert c.status != "UNRESOLVED", (c.final.integrity["findings"][:3], c.final.diagnostics)
    small = [(p["index"], p["smallBody"]) for p in c.final.audit["style"] if p["smallBody"]]
    assert not small, "the engine's own components must respect the minimum text size of the editorial QA"
    assert c.final.passes <= MAX_PASSES and len(c.repairs) <= MAX_REPAIRS
    n = len(c.final.layout.pages)
    assert [p["label"] for p in c.final.audit["composition"]["pages"]] == [f"{i:02d} / {n:02d}" for i in range(1, n + 1)]


@pytest.mark.parametrize("rank", [0, 1, 2])
@pytest.mark.parametrize("family", ["mixed", "scholarship", "instructions", "finance"])
def test_every_component_the_planner_may_choose_keeps_the_content(session, monkeypatch, family, rank):
    """An alternative nobody picks today can be picked by a repair, an author or a learned state tomorrow."""
    doc = getattr(corpus, family)(7)
    for sec in doc["sections"]:
        for it in sec["content"]:
            if it["type"] == "restriction":
                it["label"] = "شرط"
    options = {i: [a["variant"] for a in d.alternatives if not a["blocked"]] for i, d in plan(load_source(doc)).items()}
    forced = {i: v[rank] for i, v in options.items() if len(v) > rank}
    monkeypatch.setattr(engine, "State", functools.partial(engine.State, forced=forced))
    c = compose(doc, session=session, max_repairs=0)
    assert c.final.lost == 0, {k: v[:3] for k, v in c.final.completeness.items() if isinstance(v, list) and v}


@pytest.mark.parametrize("profile", ["LETTER", "A4"])
def test_a_real_instructional_guide_is_recomposed_without_loss(session, profile):
    """The approved STAR guide as structured content: a different, larger family. The reference itself is only read.
    Two of its hand-drawn worksheets are taller than a Letter page body and cannot be divided: on Letter that must be
    said, block by block, and never solved by cutting or shrinking; on A4 they fit."""
    c, rec = printed(lift_guide(load_guide("star_method_guide")), profile, session)
    r = rec["content_completeness.json"]
    assert not any(r[k] for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unidentified")), {
        k: r[k][:3] for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unidentified")}
    over = {o["block"] for o in c.final.layout.oversize}
    assert {f["block"] for f in c.final.integrity["findings"]} == over
    if profile == "A4":
        assert not over and c.status != "UNRESOLVED"
    else:
        assert len(over) == 2 and all("/authored-" in x for x in over) and c.status == "UNRESOLVED"


def test_the_same_content_gives_the_same_pages(session):
    a, b = (compose(corpus.scholarship(7), session=session) for _ in range(2))
    assert a.doc == b.doc and a.final.score == b.final.score
