"""Berea College Fall 2027 Guide (Opportunity Spotlight family): content and migration integrity, data-field
bindings, template-engine chrome, fonts, bidi, Letter visual parity against the approved PDF, and the A4 reflow."""

import copy
import re
import zipfile

import pytest
from bs4 import BeautifulSoup

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.dom import equivalent, first_difference
from apex_one.document.editorial.fields import FieldBindingError, bind_fields
from apex_one.document.editorial.guide_blocks import coverage, render_block, walk
from apex_one.document.editorial.guide_document import compose_guide, load_guide
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser
from tests.test_editorial_star import _chrome_checks

BEREA_PDF = REPO_ROOT / "references" / "03-berea-guide" / "reference.pdf"
SOURCE = "documents/berea-2027/Berea College Fall 2027 Guide.html"
MAX_CHANGED_PCT = 0.005         # per page, 100 dpi, pixels differing by > 32/255. All approved references measure 0.0;
# tightened 2026-12-20 from 0.05 after a one-line date change measured 0.038 % (Berea negative control). Never updated automatically.
REF_FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}
# The approved engine config values, as window.APEX_CONFIG declares them in the approved source.
EXPECTED_BINDINGS = [
    ("documentTitle", "OPPORTUNITY SPOTLIGHT · UNDERGRADUATE · USA"),
    ("programName", "Berea College"),
    ("year", "Fall 2027"),
    ("documentSubtitle", "يا جيك، دي من الفرص اللي تخليك توقف كل حاجة وتقرأ للآخر"),
    ("programName", "Berea College"),
    ("year", "Fall 2027"),
    ("closingStatement.0", "لو Berea استثمرت أربع سنين فيا…"),
    ("closingStatement.1", "إيه اللي هيخلي الاستثمار ده يستاهل؟"),
    ("deadline", "آخر موعد: 30 نوفمبر 2026"),
]


def _source():
    return BeautifulSoup(ra.read_member(SOURCE).decode("utf-8"), "html.parser")


def _doc():
    return load_guide("berea_guide")


# ------------------------------------------------------------------ content and migration

def test_berea_content_reproduces_every_approved_page_body_exactly():
    doc = _doc()
    ref = [str(b) for b in _source().select("section.page > .page-body")]
    assert len(doc["pages"]) == len(ref) == 33
    assert [p["variant"] for p in doc["pages"]] == ["cover-page"] + ["content-page"] * 31 + ["full-visual-page"]
    for i, (page, body) in enumerate(zip(doc["pages"], ref), 1):
        mine = '<div class="page-body">' + "".join(render_block(b) for b in page["blocks"]) + "</div>"
        assert equivalent(mine, body), f"page {i}: {first_difference(mine, body)}"


def test_berea_words_are_never_edited():
    def words(html):
        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()
    mine = " ".join(words("".join(render_block(b) for b in p["blocks"])) for p in _doc()["pages"])
    ref = " ".join(words(str(b)) for b in _source().select("section.page > .page-body"))
    assert mine == ref and sum(1 for c in mine if "\u0600" <= c <= "\u06ff") > 7000


def test_berea_migration_coverage_is_sane():
    cov = coverage(_doc()["pages"])
    assert cov["blocks"] > 500 and 80 <= cov["typed_pct"] < 100          # typed where proven, verbatim elsewhere
    for t in ("comparison", "facts", "mistakes", "route", "closing_panel", "checklist", "keep_in_mind", "panel",
              "section_bar", "kicker", "title"):
        assert cov["by_type"].get(t, 0) >= 1, t
    assert cov["by_type"]["comparison"] == 4
    # Page 7's stat-style facts grid (label + large numeral + caption) is a one-off layout: kept verbatim.
    page7 = _doc()["pages"][6]["blocks"]
    stat_grid = [b for b in walk(page7) if b["type"] == "markup" and 'class="facts' in b["html"]]
    assert len(stat_grid) == 1 and "b-num" in stat_grid[0]["html"]


def test_berea_stylesheet_is_the_approved_one():
    path = REPO_ROOT / "apex_one" / "document" / "editorial" / "styles" / _doc()["document"]["stylesheet"]
    assert path.read_text(encoding="utf-8").endswith(_source().find("style").string)


# ------------------------------------------------------------------ data-field bindings

def test_berea_declares_exactly_the_engine_config_as_structured_fields():
    f = _doc()["document"]["fields"]
    script = _source().find("script", src=False).string
    for key, value in f.items():
        if isinstance(value, list):
            for item in value:
                assert f'"{item}"' in script
        else:
            assert f'{key}: "{value}"' in script
    assert _doc()["source"]["data_fields"] == [k for k, _ in EXPECTED_BINDINGS]


def test_berea_nine_bindings_resolve_to_the_exact_values_in_place():
    meta = _doc()["document"]
    html = compose_guide(_doc(), load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE, logo_src="x.png")
    soup = BeautifulSoup(html, "html.parser")
    bound = [(e["data-field"], e.get_text()) for e in soup.select("[data-field]")]
    assert bound == EXPECTED_BINDINGS
    # source positions: the same elements, in the same pages, as the approved markup
    src_pos = [(e.find_parent("section")["data-label"], e["data-field"]) for e in _source().select("[data-field]")]
    out_pos = [(e.find_parent("section")["data-label"], e["data-field"]) for e in soup.select("[data-field]")]
    assert src_pos == out_pos
    assert meta["fields"]["closingStatement"] == [v for k, v in EXPECTED_BINDINGS if k.startswith("closingStatement")]


@pytest.mark.parametrize("mutate, match", [
    (lambda f: f.pop("deadline"), "required field 'deadline' is missing"),
    (lambda f: f.__setitem__("sponsor", "x"), "unknown field"),
    (lambda f: f.__setitem__("year", ""), "value is empty"),
    (lambda f: f.__setitem__("closingStatement", ["only one"]), "out of range"),
])
def test_berea_broken_bindings_fail_instead_of_rendering_empty(mutate, match):
    doc = copy.deepcopy(_doc())
    mutate(doc["document"]["fields"])
    with pytest.raises(FieldBindingError, match=match):
        compose_guide(doc, load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE, logo_src="x.png")
    soup = BeautifulSoup('<div data-field="programName"></div>', "html.parser")
    with pytest.raises(FieldBindingError):
        bind_fields(soup, {})


# ------------------------------------------------------------------ rendered (Chromium)

@pytest.fixture(scope="module")
def letter(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("berea_guide", tmp_path_factory.mktemp("berea-letter"), profile_id="LETTER")


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("berea_guide", tmp_path_factory.mktemp("berea-a4"), profile_id="A4")


@requires_browser
@pytest.mark.browser
def test_berea_letter_chrome_fonts_network_and_text(letter):
    import pymupdf

    _chrome_checks(letter, "LETTER", n=33)              # numbering, 1 footer/robot/watermark, no spill, no overflow
    assert letter.blocked_requests == []
    assert set(letter.rendered_fonts) == REF_FONTS and all(r["custom"] for r in letter.rendered_fonts.values())
    doc, ref = pymupdf.open(str(letter.pdf_path)), pymupdf.open(str(BEREA_PDF))
    assert "".join(p.get_text() for p in doc) == "".join(p.get_text() for p in ref)


@requires_browser
@pytest.mark.browser
def test_berea_letter_matches_the_approved_pdf(letter, tmp_path):
    from apex_one.document.editorial.visual_diff import compare_pdfs

    rep = compare_pdfs(BEREA_PDF, letter.pdf_path, dpi=100, diff_dir=tmp_path / "diff")
    assert rep.pages_ref == rep.pages_cand == 33
    assert rep.fonts_ref == rep.fonts_cand and rep.images_ref == rep.images_cand
    assert rep.vector_paths_ref == rep.vector_paths_cand
    for page, text in zip(rep.pages, rep.text):
        assert page.changed_pct_t32 <= MAX_CHANGED_PCT, page
        assert text.text_equal and text.line_breaks_equal and text.max_shift_px <= 0.5, (page.page, text)


@requires_browser
@pytest.mark.browser
def test_berea_negative_control_catches_a_changed_binding(tmp_path):
    from apex_one.document.editorial.render import build_guide_html, render_html_to_pdf
    from apex_one.document.editorial.visual_diff import compare_pdfs

    doc = copy.deepcopy(_doc())
    doc["document"]["fields"]["deadline"] = "آخر موعد: 1 ديسمبر 2026"            # only the closing page shows it
    html = build_guide_html("berea_guide", tmp_path, profile=get_profile("LETTER"), mode=RenderMode.REFERENCE, doc=doc)
    r = render_html_to_pdf(html, tmp_path / "bad.pdf", get_profile("LETTER"), method="zoom", mode=RenderMode.REFERENCE)
    rep = compare_pdfs(BEREA_PDF, r.pdf_path, dpi=100)
    assert [p.page for p in rep.pages if p.changed_pct_t32 > MAX_CHANGED_PCT] == [33]
    assert not rep.text[32].text_equal


@requires_browser
@pytest.mark.browser
def test_berea_bidi_and_bindings_equal_the_engine_javascript(letter, tmp_path):
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    with zipfile.ZipFile(REPO_ROOT / "references" / "00-claude-design-project" / "project.zip") as z:
        for m in z.namelist():
            if m.startswith(("documents/berea-2027/", "templates/apex-document/")):
                z.extract(m, tmp_path)
    exe = find_chromium()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        pg.goto((tmp_path / SOURCE).resolve().as_uri())
        pg.wait_for_function("document.querySelectorAll('.page[data-apex-built]').length === 33")
        engine = pg.evaluate("[...document.querySelectorAll('.page .page-body')].map(b => b.outerHTML)")
        b.close()
    mine = [str(x).replace(' data-ed-body=""', "") for x in
            BeautifulSoup(letter.html_path.read_text(encoding="utf-8"), "html.parser").select(".page .page-body")]
    assert len(engine) == len(mine) == 33
    for i, (a, c) in enumerate(zip(engine, mine), 1):
        assert equivalent(a, c), f"page {i}: {first_difference(a, c)}"
    assert sum(x.count("<bdi>") for x in mine) == sum(x.count("<bdi>") for x in engine) > 0


@requires_browser
@pytest.mark.browser
def test_berea_a4_reflow_geometry_and_fonts(a4):
    _chrome_checks(a4, "A4", n=33)
    assert a4.blocked_requests == [] and set(a4.rendered_fonts) == REF_FONTS
    assert all(pg["smallBody"] == [] for pg in a4.style_audit)          # no running text below 14 px


@requires_browser
@pytest.mark.browser
def test_editorial_qa_profile_passes_berea(letter, a4):
    from apex_one.qa.editorial import evaluate

    for res in (letter, a4):
        assert evaluate(res.style_audit, res.geometry, res.rendered_fonts, REF_FONTS) == []


@requires_browser
@pytest.mark.browser
def test_text_integrity_on_the_approved_reference(letter, a4):
    """The approved mixed Arabic / English text of the Berea Guide has no text-integrity finding (Letter = A4)."""
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    expected = []
    rule = load_profile()["rules"]["text_integrity"]
    for res in (letter, a4):
        assert sum(p["chars"] for p in res.text_integrity) > 1000
        found = text_integrity_findings(res.text_integrity, rule)
        assert sorted((f["page"], f["measured"]["signal"], f["severity"]) for f in found) == expected
