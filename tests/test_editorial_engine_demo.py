"""APEX Document Engine component demo (`07-template-engine`, approved WITH a PDF), on the template-engine path.

Two independent gates are required and neither alone is accepted: engine-runtime equivalence (the approved HTML run
by its own engine in the same Chromium: DOM, order, boxes, text runs, styles, images, bidi, bindings) AND approved-PDF
parity at 72 / 150 / 300 dpi (page count, text, line breaks, fonts, images, vector paths, pixels). Also the semantic
card-density model of the draft QA profile, which replaces the 16-card count that the approved Berea Brief broke."""

import copy
import importlib.util
import json
import re
import shutil

import pytest
from bs4 import BeautifulSoup

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.dom import equivalent, first_difference
from apex_one.document.editorial.fields import FieldBindingError
from apex_one.document.editorial.guide_blocks import coverage, render_block
from apex_one.document.editorial.guide_document import compose_guide, load_guide
from apex_one.document.editorial.modes import (ProductionBrandUnavailable, RenderMode, html_mode, pdf_mode,
                                               render_mode_problems)
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser
from tests.test_editorial_star import MAX_CHANGED_PCT, _chrome_checks

SOURCE = "templates/apex-document/demo.html"
DEMO_PDF = REPO_ROOT / "references" / "07-template-engine" / "reference.pdf"
PAGES = 10
REF_FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}
EXPECTED_BINDINGS = [
    ("documentTitle", "OPPORTUNITY SPOTLIGHT · CATEGORY", 1), ("programName", "Program Name", 1),
    ("year", "2030–2031", 1), ("documentSubtitle", "عنوان فرعي قصير بالعربي يلخص الفرصة", 1),
    ("programName", "Program Name", 10), ("year", "2030–2031", 10),
    ("closingStatement.0", "السطر الأول من الجملة الختامية.", 10),
    ("closingStatement.1", "السطر الثاني اللي بيفضل في دماغ القارئ.", 10),
    ("deadline", "آخر موعد للتقديم: 00 الشهر 0000", 10),
]
SEMANTIC = [4, 2, 5, 3, 2, 2, 5, 3, 2, 1]          # semantic density units per page (Letter = A4)


def _source():
    return BeautifulSoup(ra.read_member(SOURCE).decode("utf-8"), "html.parser")


def _doc():
    return load_guide("engine_demo")


# ------------------------------------------------------------------ registration and content

def test_demo_is_registered_pinned_and_has_an_approved_pdf():
    manifest = json.loads((REPO_ROOT / "references" / "reference-manifest.json").read_text(encoding="utf-8"))
    entry = next(r for r in manifest["references"] if r["id"] == "template-engine")
    assert entry["status"] == "approved" and entry["pdf_pages"] == PAGES and entry["page_profile"] == "LETTER"
    assert ra.PINNED[SOURCE] == entry["source_html_sha256"] == _doc()["source"]["sha256"]
    import hashlib
    assert hashlib.sha256(DEMO_PDF.read_bytes()).hexdigest() == entry["pdf_sha256"]
    assert _doc()["source"]["reference"] == "references/07-template-engine/"
    assert _doc()["document"]["stylesheet"] is None and _source().find("style") is None


def test_demo_has_10_labelled_rtl_pages_and_reproduces_every_page_body():
    doc = _doc()
    src = _source().select("section.page")
    assert len(doc["pages"]) == len(src) == PAGES
    assert [p["variant"] for p in doc["pages"]] == ["cover-page"] + ["content-page"] * 8 + ["full-visual-page"]
    assert [p["label"] for p in doc["pages"]] == [s["data-label"] for s in src] == [f"Page {i}" for i in range(1, 11)]
    assert {s["dir"] for s in src} == {"rtl"}
    for i, (page, sec) in enumerate(zip(doc["pages"], src), 1):
        mine = '<div class="page-body">' + "".join(render_block(b) for b in page["blocks"]) + "</div>"
        body = str(sec.select_one(".page-body"))
        assert equivalent(mine, body), f"page {i}: {first_difference(mine, body)}"


def test_demo_words_are_never_edited():
    def words(html):
        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()
    mine = " ".join(words("".join(render_block(b) for b in p["blocks"])) for p in _doc()["pages"])
    assert mine == " ".join(words(str(b)) for b in _source().select("section.page > .page-body"))


def test_demo_coverage_uses_proven_components_only():
    cov = coverage(_doc()["pages"])
    assert (cov["blocks"], cov["typed"], cov["markup"]) == (89, 65, 24)
    assert cov["by_type"]["card"] == 10 and cov["by_type"]["stat"] == 3
    # one-off catalogue compositions stay verbatim (no new component was invented for a single instance)
    verbatim = " ".join(b["html"][:40] for p in _doc()["pages"] for b in p["blocks"] if b["type"] == "markup")
    for one_off in ("timeline", "process", "hero-deep", "aid-bars", "profile", "stage-head", "compare-table"):
        assert one_off in verbatim, one_off


def test_engine_migration_is_deterministic_and_leaves_previous_content_unchanged(tmp_path):
    spec = importlib.util.spec_from_file_location("mig", REPO_ROOT / "scripts" / "migrate_engine_reference.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    pkg = REPO_ROOT / "apex_one" / "document" / "editorial"
    shutil.copytree(pkg / "styles", tmp_path / "styles")
    (tmp_path / "content").mkdir()
    mig.PKG = tmp_path
    for name in ("star_method_guide", "berea_guide", "berea_brief", "engine_demo"):
        mig.migrate(name)
        assert (tmp_path / "content" / f"{name}.yaml").read_bytes() == (pkg / "content" / f"{name}.yaml").read_bytes()
    assert sorted(p.name for p in (tmp_path / "styles").iterdir()) == sorted(p.name for p in (pkg / "styles").iterdir())


def test_demo_bindings_resolve_exactly_and_broken_bindings_fail():
    html = compose_guide(_doc(), load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE, logo_src="x.png")
    soup = BeautifulSoup(html, "html.parser")
    pages = soup.select("section.page")
    assert [(e["data-field"], e.get_text(), pages.index(e.find_parent("section")) + 1)
            for e in soup.select("[data-field]")] == EXPECTED_BINDINGS
    for mutate, match in ((lambda f: f.pop("year"), "missing"), (lambda f: f.__setitem__("x", "y"), "unknown field"),
                          (lambda f: f.__setitem__("programName", ""), "empty")):
        doc = copy.deepcopy(_doc())
        mutate(doc["document"]["fields"])
        with pytest.raises(FieldBindingError, match=match):
            compose_guide(doc, load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE, logo_src="x.png")


# ------------------------------------------------------------------ reference / production separation

@pytest.mark.parametrize("order", ["name-first", "content-first"])
def test_reference_demo_output_is_never_accepted_as_production(order, tmp_path):
    from apex_one.document.editorial.render import build_guide_html

    html = build_guide_html("engine_demo", tmp_path / "build", profile=get_profile("LETTER"), mode=RenderMode.REFERENCE)
    text = html.read_text(encoding="utf-8")
    metas = re.findall(r"<meta[^>]*apex-render-mode[^>]*>", text)
    assert len(metas) == 1
    meta = ('<meta name="apex-render-mode" content="reference">' if order == "name-first"
            else '<meta content="reference" name="apex-render-mode"/>')
    job = tmp_path / "job"
    job.mkdir()
    (job / "final.html").write_text(text.replace(metas[0], meta), encoding="utf-8")
    assert html_mode((job / "final.html").read_text(encoding="utf-8")) == "reference"
    assert any("final.html" in p for p in render_mode_problems(job))
    with pytest.raises(ProductionBrandUnavailable):
        build_guide_html("engine_demo", tmp_path / "prod", profile=get_profile("A4"), mode=RenderMode.PRODUCTION)


# ------------------------------------------------------------------ rendered (Chromium)

@pytest.fixture(scope="module")
def letter(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("engine_demo", tmp_path_factory.mktemp("demo-letter"), profile_id="LETTER")


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("engine_demo", tmp_path_factory.mktemp("demo-a4"), profile_id="A4")


@pytest.fixture(scope="module")
def engine_snap(tmp_path_factory):
    from apex_one.document.editorial import engine_snapshot as es

    return es.snapshot(es.extract_engine_source(SOURCE, tmp_path_factory.mktemp("demo-engine")), pages=PAGES,
                       engine=True)


@requires_browser
@pytest.mark.browser
def test_gate_a_native_equals_the_engine_runtime(letter, engine_snap):
    from apex_one.document.editorial import engine_snapshot as es

    native = es.snapshot(letter.html_path, pages=PAGES)
    assert engine_snap["blocked"] == native["blocked"] == [] and engine_snap["console"] == []
    cmp = es.compare(engine_snap, native)
    assert cmp["equivalent"] and cmp["pages"] == (PAGES, PAGES)
    for d in cmp["per_page"]:
        assert d["dom_equal"] and d["element_order_equal"] and d["text_equal"] and d["styles_equal"], d
        assert d["images_equal"] and d["max_element_shift_px"] == 0.0 and d["max_text_shift_px"] == 0.0, d
    bdi = [sum(p["html"].count("<bdi>") for p in s["pages"]) for s in (engine_snap, native)]
    assert bdi[0] == bdi[1] == 2                       # the engine's autoIsolate output, reproduced at compile time


@requires_browser
@pytest.mark.browser
@pytest.mark.parametrize("dpi", [72, 150, 300])
def test_gate_b_native_matches_the_approved_pdf(letter, dpi):
    from apex_one.document.editorial.visual_diff import compare_pdfs

    rep = compare_pdfs(DEMO_PDF, letter.pdf_path, dpi=dpi)
    assert rep.pages_ref == rep.pages_cand == PAGES and rep.size_ref_pt == rep.size_cand_pt == [612.0, 792.0]
    assert rep.fonts_ref == rep.fonts_cand and rep.images_ref == rep.images_cand
    assert rep.vector_paths_ref == rep.vector_paths_cand
    for page, text in zip(rep.pages, rep.text):
        assert page.changed_pct_any == 0.0 and page.max_abs == 0, page           # measured: pixel-identical
        assert text.text_equal and text.line_breaks_equal and text.max_shift_px == 0.0, (page.page, text)


@requires_browser
@pytest.mark.browser
def test_negative_controls_are_caught_by_both_gates(engine_snap, tmp_path):
    """Three independent mutations: one character on page 2 (text), two blocks swapped on page 7 (structure) and a
    12 px margin on a page-3 section bar (geometry). Each is caught on its page only, by the text / DOM gates even
    where the pixel change is small."""
    from apex_one.document.editorial import engine_snapshot as es
    from apex_one.document.editorial.render import build_guide_html, render_html_to_pdf
    from apex_one.document.editorial.visual_diff import compare_pdfs

    doc = copy.deepcopy(_doc())
    p2 = next(b for b in doc["pages"][1]["blocks"] if b["type"] == "text")
    assert "15px" in p2["html"]
    p2["html"] = p2["html"].replace("15px", "16px", 1)                            # one digit
    p7 = doc["pages"][6]["blocks"]
    p7[2], p7[3] = p7[3], p7[2]                                                   # the two checklists
    bar = next(b for b in doc["pages"][2]["blocks"] if b["type"] == "section_bar")
    bar["layout"] = {"root": "margin-top:12px"}
    html = build_guide_html("engine_demo", tmp_path, profile=get_profile("LETTER"), mode=RenderMode.REFERENCE, doc=doc)
    pdf = render_html_to_pdf(html, tmp_path / "bad.pdf", get_profile("LETTER"), method="zoom",
                             mode=RenderMode.REFERENCE).pdf_path
    cmp = es.compare(engine_snap, es.snapshot(html, pages=PAGES))
    bad = {d["page"]: d for d in cmp["per_page"] if not d["equivalent"]}
    assert set(bad) == {2, 3, 7}
    assert not bad[2]["text_equal"]
    assert not bad[7]["dom_equal"] and not bad[7]["element_order_equal"]
    assert not bad[3]["dom_equal"] and bad[3]["max_element_shift_px"] >= 11
    rep = compare_pdfs(DEMO_PDF, pdf, dpi=100)
    assert [i + 1 for i, t in enumerate(rep.text) if not t.text_equal] == [2, 7]  # p3 moves the text, not its words
    assert [p.page for p in rep.pages if p.changed_pct_any > 0] == [2, 3, 7]
    assert all(rep.pages[i - 1].changed_pct_t32 > MAX_CHANGED_PCT for i in (3, 7))


@requires_browser
@pytest.mark.browser
def test_demo_letter_chrome_fonts_typography_and_overflow(letter):
    _chrome_checks(letter, "LETTER", n=PAGES)
    assert letter.blocked_requests == []
    assert set(letter.rendered_fonts) == REF_FONTS and all(r["custom"] for r in letter.rendered_fonts.values())
    assert all(pg["smallBody"] == [] for pg in letter.style_audit)               # no running text below 14 px
    assert html_mode(letter.html_path.read_text(encoding="utf-8")) == "reference"
    assert pdf_mode(letter.pdf_path) == "reference"


@requires_browser
@pytest.mark.browser
def test_demo_semantic_density_and_draft_qa_profile(letter, a4):
    from apex_one.qa.editorial import evaluate

    for res in (letter, a4):
        assert [p["semantic"] for p in res.style_audit] == SEMANTIC
        assert evaluate(res.style_audit, res.geometry, res.rendered_fonts, REF_FONTS) == []
    assert max(p["density"]["largest_repeated"] for p in letter.style_audit) == 4


@requires_browser
@pytest.mark.browser
def test_demo_a4_geometry_fonts_and_qa(a4):
    _chrome_checks(a4, "A4", n=PAGES)
    assert a4.blocked_requests == [] and set(a4.rendered_fonts) == REF_FONTS
    assert all(pg["smallBody"] == [] for pg in a4.style_audit)
    assert len(a4.geometry["sheets"]) == PAGES


# ------------------------------------------------------------------ semantic density model (synthetic pages)

def _card(i):
    return (f'<div style="background:#f3f5f8;border:1px solid #cfd6e4;width:{90 + 23 * i}px;padding:{6 + i % 5 * 4}px '
            f'8px;margin:4px;display:inline-block;vertical-align:top">Card {i}<br>a second line</div>')


def _grid(n):
    return ('<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:6px 0">' + "".join(
        f'<div style="background:#f3f5f8;border:1px solid #cfd6e4;height:40px;padding:4px">Tile {i}</div>'
        for i in range(n)) + "</div>")


def _heading(i):
    return f'<h2 style="background:#12264d;color:#fff;height:36px;margin:4px 0">Heading {i}</h2>'


def _chips(n):
    return "<div>" + "".join(f'<span style="display:inline-block;background:#e4e6ea;border:1px solid #cfd6e4;'
                             f'height:32px;width:{70 + i * 3}px;margin:2px">chip</span>' for i in range(n)) + "</div>"


@requires_browser
@pytest.mark.browser
@pytest.mark.parametrize("body, semantic, flagged", [
    ("".join(_card(i) for i in range(17)), 17, True),                               # 17 distinct cards: clutter
    ("".join(_card(i) for i in range(16)) + "".join(_heading(i) for i in range(5)) + _chips(6), 16, False),
    (_grid(40), 1, False),                                                         # one repeated structure
    ("".join(_heading(i) for i in range(20)), 0, False),                           # headings are not cards
    (_chips(20), 0, False),                                                        # labels are not cards
    (_grid(8) + _grid(6) + _grid(5) + "".join(_card(i) for i in range(14)), 17, True),
    (_card(1).replace("width:113px", "width:300px") * 2, 2, False),                # a pair is two cards
])
def test_semantic_density_distinguishes_cards_structures_headings_and_chips(body, semantic, flagged):
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium
    from apex_one.document.editorial.render import STYLE_AUDIT_JS
    from apex_one.qa.editorial import evaluate

    with sync_playwright() as p:
        exe = find_chromium()
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": 816, "height": 3000})
        pg.set_content('<html><body style="margin:0;font:14px sans-serif"><section class="page" data-ed-sheet="1" '
                       'style="width:816px;padding:72px;box-sizing:border-box"><div class="page-body" data-ed-body '
                       f'style="width:672px">{body}</div></section></body></html>')
        audit = pg.evaluate(STYLE_AUDIT_JS)
        b.close()
    assert audit[0]["semantic"] == semantic, audit[0]["density"]
    geo = {"sheets": [{"index": 1, "footers": [1], "robots": [1], "overflowing": []}]}
    checks = [i.check for i in evaluate(audit, geo, {"DejaVu Sans": {"custom": True}}, {"DejaVu Sans"})]
    assert checks == (["editorial.card_density"] if flagged else [])


@requires_browser
@pytest.mark.browser
def test_text_integrity_on_the_approved_reference(letter, a4):
    """The approved engine demo draws one value in reverse ("15px" as "px15", page 2). The reproduction keeps it, and
    QA reports exactly that: nothing else, Letter = A4."""
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    expected = [("page-02", "token_order", "major")]
    rule = load_profile()["rules"]["text_integrity"]
    for res in (letter, a4):
        assert sum(p["chars"] for p in res.text_integrity) > 1000
        found = text_integrity_findings(res.text_integrity, rule)
        assert sorted((f["page"], f["measured"]["signal"], f["severity"]) for f in found) == expected
