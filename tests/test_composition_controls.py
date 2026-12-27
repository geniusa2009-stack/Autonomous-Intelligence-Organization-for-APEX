"""Eighteen rendered controls: pages that are wrong on purpose must be caught, and legitimate ones must stay quiet.

Written before any limit was tuned. Each control is really laid out by Chromium (and printed where the PDF matters)."""

from __future__ import annotations

import copy

import pytest

from apex_one.document.composition.completeness import build_report
from apex_one.document.composition.engine import MAX_REPAIRS, compose
from apex_one.document.composition.measure import Session
from apex_one.document.composition.model import load_source
from apex_one.document.composition.pages import Part, guide_doc, unit
from apex_one.document.composition.planner import plan
from apex_one.document.composition.visual import balance, integrity
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import build_guide_html
from apex_one.document.editorial.text_layout import TextLayout
from apex_one.document.page_profiles import get_profile
from tests import composition_corpus as corpus
from tests.conftest import requires_browser

pytestmark = [requires_browser, pytest.mark.browser]
LETTER = get_profile("LETTER")
W = corpus.Writer("controls", "ar")


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    with Session(tmp_path_factory.mktemp("controls")) as s:
        yield s


def doc(*items, **kw):
    return {"schema_version": 1, "kind": "composition", "id": "control", "document": {"title": "control", "program_name": "Control"},
            "sections": [{"id": "s", "title": "عنوان القسم", "content": list(items)}], **kw}


P = {"type": "prose", "text": "فقرة عادية فيها كلام كفاية عشان تتقري في سطر أو اتنين."}


def one_page(session, d, change=None, css=None, pdf=False):
    """Everything on one page, exactly as given: no pagination and no repair. `change` damages the compiled HTML."""
    src = load_source(d)
    dec = plan(src)
    pages = [{"variant": "content-page", "blocks": [unit(i, dec.get(i.id), Part(i.id)) for i in src.items]}]
    path = build_guide_html("control", session.work, profile=LETTER, mode=RenderMode.REFERENCE, doc=guide_doc(src, pages),
                            text_layout=TextLayout.COHERENT)
    html = path.read_text(encoding="utf-8")
    new = change(html) if change else html
    assert not change or new != html, "the control did not change anything"
    if css:
        new = new.replace("</style>", css + "</style>", 1)
    path.write_text(new, encoding="utf-8")
    a = session.audit(path, LETTER)["composition"]
    out = session.pdf(session.work / "control.pdf", LETTER) if pdf else None
    return (build_report(src, pages=pages, html=new, audit=a, pdf=out, shot=session.shot if pdf else None), integrity(a), balance(a), a)


def kinds(rep):
    return {f["kind"] for f in rep["findings"]}


def test_01_overfull_text_page_is_caught(session):
    c, i, _, _ = one_page(session, doc(*[{"type": "prose", "text": W.para(6)} for _ in range(12)]))
    assert "outside_page_body" in kinds(i) and c["status"] == "INCOMPLETE" and c["hidden"]


def test_02_overfull_image_page_is_caught_and_composition_fits_the_whole_image(session):
    d = doc(P, {"type": "image", "src": corpus.diagram(300, 700), "alt": "tall"}, P)
    _, i, _, _ = one_page(session, d)
    assert "image_cropped" in kinds(i)
    c = compose(d, profile_id="LETTER", session=session)
    assert c.status == "REPAIRED" and not c.final.integrity["findings"] and c.repairs[-1]["accepted"]


def test_03_cropped_diagram_is_caught(session):
    svg = '<svg viewBox="0 0 400 100" width="600" height="150"><rect x="10" y="10" width="80" height="60"/><text x="395" y="60" text-anchor="middle">Final step</text></svg>'
    _, i, _, _ = one_page(session, doc(P, {"type": "authored", "block": {"type": "markup", "html": svg}}))
    assert "diagram_cut" in kinds(i)


def test_04_a_paragraph_longer_than_a_page_is_continued(session):
    c = compose(doc({"type": "prose", "text": W.para(70)}), profile_id="LETTER", session=session)
    assert c.status == "FIRST_PASS" and len(c.final.layout.pages) >= 2 and not c.final.lost


def test_05_a_long_table_repeats_its_head_and_keeps_every_row(session):
    c = compose(doc(corpus._table(W, 45, 4)), profile_id="LETTER", session=session)
    heads = sum(str(b).count("'type': 'table'") for p in c.doc["pages"] for b in p["blocks"])
    assert heads == len(c.final.layout.pages) >= 2 and not c.final.lost and not c.final.integrity["findings"]


def test_06_a_stranded_heading_is_reported(session):
    _, _, b, _ = one_page(session, doc(P, P, {"type": "heading", "text": "عنوان لوحده"}))
    assert "stranded_heading" in kinds(b)


def test_07_a_missing_list_item_is_named(session):
    d = doc({"type": "tasks", "items": [{"text": "جواز السفر"}, {"text": "كشف الدرجات"}, {"text": "التوصية"}]})
    c, *_ = one_page(session, d, lambda h: h.replace("كشف الدرجات", "", 1))
    assert c["status"] == "INCOMPLETE" and any("كشف الدرجات" in str(x) for x in c["changed"] + c["missing"])


def test_08_a_duplicated_paragraph_is_named(session):
    from bs4 import BeautifulSoup

    def twice(h):
        s = BeautifulSoup(h, "html.parser")
        el = s.select(".cb--prose")[0]
        el.insert_after(copy.copy(el))
        return str(s)
    c, *_ = one_page(session, doc(P, {"type": "prose", "text": "فقرة تانية"}), twice)
    assert c["status"] == "INCOMPLETE" and c["duplicated"]


def test_09_a_changed_deadline_is_named_with_both_values(session):
    c, *_ = one_page(session, doc({"type": "prose", "text": "آخر ميعاد 15 يناير 2031 بس."}), lambda h: h.replace(">15 ", ">16 ").replace(" 15 ", " 16 "))
    assert any("15" in x["values_lost"] and "16" in x["values_new"] for x in c["changed"])


def test_10_a_missing_financial_qualification_is_named(session):
    from bs4 import BeautifulSoup

    def drop(h):
        s = BeautifulSoup(h, "html.parser")
        s.select_one(".important").decompose()
        return str(s)
    c, *_ = one_page(session, doc(P, {"type": "restriction", "statement": "المبلغ ده مش مضمون لكل الطلاب."}), drop)
    assert "restriction" in {m["kind"] for m in c["missing"]}


def test_11_a_reversed_amount_and_date_are_named(session):
    c, *_ = one_page(session, doc({"type": "prose", "text": "القيمة $69,500 لحد 15/01/2031."}),
                     lambda h: h.replace("$69,500", "69,500$").replace("15/01/2031", "2031/01/15"))
    lost = {v for x in c["changed"] for v in x["values_lost"]}
    assert {"$69,500", "15/01/2031"} <= lost


def test_12_text_drawn_backwards_is_not_reported_complete(session):
    d = doc({"type": "prose", "text": "التكلفة $69,500 في السنة."})
    good, *_ = one_page(session, d, pdf=True)
    assert good["status"] == "COMPLETE", (good["unverified"], good["missing"])
    bad, *_ = one_page(session, d, lambda h: h.replace("$69,500", '<bdo dir="rtl">$69,500</bdo>'), pdf=True)
    assert bad["status"] != "COMPLETE" and any("$69,500" in x.get("values_not_readable", []) for x in bad["unverified"])


def test_13_an_image_over_text_is_caught(session):
    img = f'<img src="{corpus.diagram(60, 60)}" style="position:absolute;top:40px;left:0;width:100%;height:260px" alt="">'
    c, i, _, _ = one_page(session, doc(P, P), lambda h: h.replace("data-ed-body>", "data-ed-body>", 1).replace("</div></section>", "</div></section>").replace(
        '<div class="cb cb--prose"', img + '<div class="cb cb--prose"', 1))
    assert "text_covered" in kinds(i) and c["hidden"]


@pytest.mark.parametrize("css", [".cb--prose p{color:transparent}", ".cb--prose{opacity:0}", ".cb--prose p{visibility:hidden}"])
def test_14_invisible_text_is_caught(session, css):
    c, i, _, _ = one_page(session, doc(P), css=css, pdf=True)
    assert c["status"] == "INCOMPLETE" and c["hidden"] and kinds(i) & {"text_transparent", "text_cut"}


def test_15_an_intentional_crop_is_allowed_and_an_undeclared_one_is_not(session):
    img = {"type": "image", "src": corpus.diagram(900, 500), "alt": "wide", "height": 180}
    _, i, _, _ = one_page(session, doc(P, {**img, "crop": "intentional"}))
    assert not i["findings"] and i["allowed"]
    _, i, _, _ = one_page(session, doc(P, img), lambda h: h.replace("object-fit:contain", "object-fit:cover"))
    assert "image_cropped" in kinds(i)


def test_an_empty_half_page_is_a_finding_and_a_sparse_document_scores_lower(session):
    """AFS Letter had a page 49% full and still scored 100."""
    audit = lambda fill: {"pages": [{"page": n, "role": "content", "body": (0, 0, 600, 1000)} for n in (1, 2)], "blocks": [  # noqa: E731
        {"page": n, "id": f"b{n}{k}", "role": "prose", "variant": "paragraph", "box": (0, a, 600, b), "chars": 200, "boxed": False, "dark": False, "fill": []}
        for n in (1, 2) for k, a, b in ((0, 18, 200), (1, 214, 1000 * fill))]}
    half, two_thirds, full = (balance(audit(x)) for x in (0.49, 0.66, 0.85))
    assert [f["kind"] for f in half["findings"]] == ["sparse_page"] and half["min_fill"] == 0.49 and half["pages_under_70"] == 2
    assert half["score"] < two_thirds["score"] < full["score"] == 100 and not two_thirds["findings"]


def test_space_left_on_a_page_is_spread_and_the_page_still_fits(session):
    c = compose(doc(P, corpus._facts(W, 6, 1, 3), P, {"type": "points", "items": [W.sentence() for _ in range(4)]}, P), profile_id="A4", session=session)
    extra = c.final.layout.air[0]
    assert extra > 0 and c.status == "FIRST_PASS" and not c.final.lost
    a = c.final.audit["composition"]
    top, bottom = a["pages"][0]["body"][1], max(b["box"][3] for b in a["blocks"])
    joints = sum(f"cb-air-{extra}" in b.get("classes", []) for b in c.final.doc["pages"][0]["blocks"])
    z = (bottom - top) / (18 + c.final.layout.used[0] + joints * extra)
    assert 0.965 < z < 1.005                                             # drawn where it was planned (A4 is printed at 0.9727)


def test_16_cover_whitespace_is_not_a_finding(session):
    d = doc(P, P, P, corpus._facts(W, 6, 1, 3), {"type": "points", "items": [W.sentence() for _ in range(6)]},
            cover={"eyebrow": "TEST", "program": "Control", "year": "2031"}, closing={"lines": ["سطر", "سطر تاني"]})
    c = compose(d, profile_id="LETTER", session=session)
    assert c.final.balance["pages"][0]["role"] == "cover" and c.final.balance["pages"][0]["fill"] < 0.5
    assert not [f for f in c.final.balance["findings"] if f["page"] == 1]


def test_17_a_dense_legitimate_table_is_not_a_finding(session):
    c = compose(doc(corpus._table(W, 14, 5, 2, 4)), profile_id="LETTER", session=session)
    assert c.status == "FIRST_PASS" and not c.final.integrity["findings"] and not c.final.balance["findings"]


def test_18_a_repair_that_cannot_help_stops_and_says_so(session):
    tall = {"type": "authored", "block": {"type": "markup", "html": '<div class="card" style="height:1500px">بلوك مالوش حل</div>'}}
    c = compose(doc(P, tall, P), profile_id="LETTER", session=session)
    assert c.status == "UNRESOLVED" and len(c.repairs) <= MAX_REPAIRS and not any(r["accepted"] for r in c.repairs)
    assert any(d["kind"] == "does_not_fit" for d in c.final.diagnostics)
    states = [r["state"] for r in c.repairs]
    assert len(states) == len(set(states))
    ids = {a.id for a in c.source.atoms}
    assert {a["id"] for a in c.final.audit["composition"]["atoms"]} >= ids     # reported, but nothing dropped
