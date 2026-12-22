"""Berea 2027 Brief (Opportunity Spotlight, template-engine path): approved WITHOUT a PDF.

The approved HTML is the authority, so there is no pixel baseline here. Instead the native document is compared with
the approved engine source run in the same Chromium (apex_one.document.editorial.engine_snapshot): DOM, element and
text-run geometry, computed styles, images, chrome, bidi and bound fields. Its page 19 broke the 16-card count, which
the semantic density count (engine demo phase) replaced."""

import copy
import importlib.util
import json
import re
import shutil
import statistics

import pytest
from bs4 import BeautifulSoup

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.dom import equivalent, first_difference
from apex_one.document.editorial.fields import FieldBindingError
from apex_one.document.editorial.guide_blocks import coverage, render_block, walk
from apex_one.document.editorial.guide_document import compose_guide, load_guide
from apex_one.document.editorial.modes import ProductionBrandUnavailable, RenderMode, html_mode, pdf_mode
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser
from tests.test_editorial_star import _chrome_checks

SOURCE = "documents/berea-2027/Berea 2027 Brief.html"
PAGES = 27
REF_FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}
EXPECTED_BINDINGS = [                                   # (key, value, page) in source order
    ("documentTitle", "OPPORTUNITY SPOTLIGHT · UNDERGRADUATE", 1),
    ("programName", "Berea College", 1),
    ("year", "Fall 2027", 1),
    ("documentSubtitle", "يا جيك، دي من الفرص اللي تخليك توقف كل حاجة وتقرأ للآخر", 1),
    ("programName", "Berea College", 27),
    ("year", "Fall 2027", 27),
    ("closingStatement.0", "لو Berea استثمرت أربع سنين فيا…", 27),
    ("closingStatement.1", "إيه اللي هيخلي الاستثمار ده يستاهل؟", 27),
    ("deadline", "آخر موعد: 30 نوفمبر 2026", 27),
]
# measured on the approved design (Letter = A4): class-based count and class-independent geometry count per page
CLASS_CARDS = [7, 4, 10, 3, 1, 3, 1, 4, 4, 4, 8, 3, 1, 7, 10, 5, 0, 9, 17, 10, 1, 7, 2, 8, 0, 13, 1]
GEOMETRY_BOXES = [7, 8, 5, 3, 2, 10, 3, 6, 9, 10, 16, 4, 11, 14, 11, 9, 2, 15, 18, 13, 4, 7, 3, 8, 1, 13, 1]
# semantic density units (engine demo phase): a repeated structure counts once, headings and chips not at all
SEMANTIC = [4, 7, 4, 3, 2, 4, 3, 5, 5, 7, 4, 4, 2, 4, 6, 8, 2, 6, 3, 8, 3, 1, 3, 1, 1, 6, 1]


def _source():
    return BeautifulSoup(ra.read_member(SOURCE).decode("utf-8"), "html.parser")


def _doc():
    return load_guide("berea_brief")


# ------------------------------------------------------------------ registration and content

def test_brief_is_registered_pinned_and_has_no_approved_pdf():
    manifest = json.loads((REPO_ROOT / "references" / "reference-manifest.json").read_text(encoding="utf-8"))
    entry = next(r for r in manifest["references"] if r["id"] == "berea-brief")
    assert entry["status"] == "approved_no_pdf" and entry["pdf"] is None
    assert ra.PINNED[SOURCE] == entry["source_html_sha256"] == _doc()["source"]["sha256"]
    assert not (REPO_ROOT / "references" / "04-berea-brief" / "reference.pdf").exists()   # no pixel baseline possible
    assert _doc()["source"]["reference"] == "references/04-berea-brief/"
    assert _doc()["document"]["stylesheet"] is None          # the source has no <style>: engine stylesheet only
    assert _source().find("style") is None


def test_brief_has_27_pages_and_reproduces_every_page_body():
    doc = _doc()
    ref = [str(b) for b in _source().select("section.page > .page-body")]
    assert len(doc["pages"]) == len(ref) == PAGES
    assert [p["variant"] for p in doc["pages"]] == ["cover-page"] + ["content-page"] * 25 + ["full-visual-page"]
    assert not any("label" in p for p in doc["pages"])      # unlabelled in the source: labelled at build, as the engine
    for i, (page, body) in enumerate(zip(doc["pages"], ref), 1):
        mine = '<div class="page-body">' + "".join(render_block(b) for b in page["blocks"]) + "</div>"
        assert equivalent(mine, body), f"page {i}: {first_difference(mine, body)}"


def test_brief_words_are_never_edited():
    def words(html):
        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()
    mine = " ".join(words("".join(render_block(b) for b in p["blocks"])) for p in _doc()["pages"])
    ref = " ".join(words(str(b)) for b in _source().select("section.page > .page-body"))
    assert mine == ref and sum(1 for c in mine if "\u0600" <= c <= "\u06ff") > 5000


def test_brief_typed_coverage_and_opt_in_components():
    cov = coverage(_doc()["pages"])
    assert (cov["blocks"], cov["typed"], cov["markup"]) == (353, 300, 53)
    # 81 cards in the source: 80 typed, 1 inside the verbatim page-12 RULE callout (`important` with a nested card)
    assert len(_source().select(".page .card")) == 81
    assert cov["by_type"]["card"] == 80 and cov["by_type"]["stat"] == 16 and cov["by_type"]["banner"] == 7
    # card / stat / banner are opt-in for the Brief only: STAR and Berea Guide keep their committed content
    for name in ("star_method_guide", "berea_guide"):
        assert not {"card", "stat", "banner"} & {b["type"] for p in load_guide(name)["pages"] for b in walk(p["blocks"])}


def test_engine_migration_is_deterministic_and_leaves_star_and_berea_unchanged(tmp_path):
    spec = importlib.util.spec_from_file_location("mig", REPO_ROOT / "scripts" / "migrate_engine_reference.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    pkg = REPO_ROOT / "apex_one" / "document" / "editorial"
    shutil.copytree(pkg / "styles", tmp_path / "styles")
    (tmp_path / "content").mkdir()
    mig.PKG = tmp_path
    for name in ("star_method_guide", "berea_guide", "berea_brief"):
        mig.migrate(name)
        assert (tmp_path / "content" / f"{name}.yaml").read_bytes() == (pkg / "content" / f"{name}.yaml").read_bytes()
    assert sorted(p.name for p in (tmp_path / "styles").iterdir()) == sorted(p.name for p in (pkg / "styles").iterdir())


# ------------------------------------------------------------------ data-field bindings

def test_brief_nine_bindings_resolve_to_the_exact_values_in_place():
    html = compose_guide(_doc(), load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE, logo_src="x.png")
    soup = BeautifulSoup(html, "html.parser")
    pages = soup.select("section.page")
    bound = [(e["data-field"], e.get_text(), pages.index(e.find_parent("section")) + 1)
             for e in soup.select("[data-field]")]
    assert bound == EXPECTED_BINDINGS
    src_pages = _source().select("section.page")
    assert [(e["data-field"], src_pages.index(e.find_parent("section")) + 1) for e in _source().select("[data-field]")] \
        == [(k, p) for k, _, p in EXPECTED_BINDINGS]
    script = _source().find("script", src=False).string
    for key, value in _doc()["document"]["fields"].items():
        for v in (value if isinstance(value, list) else [value]):
            assert f'"{v}"' in script, key
    assert "runningHeader" not in _doc()["document"]["fields"]   # the header falls back to programName, as the engine


@pytest.mark.parametrize("mutate, match", [
    (lambda f: f.pop("deadline"), "required field 'deadline' is missing"),
    (lambda f: f.__setitem__("sponsor", "x"), "unknown field"),
    (lambda f: f.__setitem__("documentTitle", " "), "value is empty"),
    (lambda f: f.__setitem__("closingStatement", ["only one"]), "out of range"),
])
def test_brief_broken_bindings_fail_instead_of_rendering_empty(mutate, match):
    doc = copy.deepcopy(_doc())
    mutate(doc["document"]["fields"])
    with pytest.raises(FieldBindingError, match=match):
        compose_guide(doc, load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE, logo_src="x.png")


def test_brief_production_render_is_refused_without_brand(tmp_path):
    from apex_one.document.editorial.render import build_guide_html

    with pytest.raises(ProductionBrandUnavailable):
        build_guide_html("berea_brief", tmp_path, profile=get_profile("A4"), mode=RenderMode.PRODUCTION)


# ------------------------------------------------------------------ rendered (Chromium)

@pytest.fixture(scope="module")
def letter(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("berea_brief", tmp_path_factory.mktemp("brief-letter"), profile_id="LETTER")


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("berea_brief", tmp_path_factory.mktemp("brief-a4"), profile_id="A4")


@pytest.fixture(scope="module")
def engine_snap(tmp_path_factory):
    from apex_one.document.editorial import engine_snapshot as es

    return es.snapshot(es.extract_engine_source(SOURCE, tmp_path_factory.mktemp("brief-engine")), pages=PAGES,
                       engine=True)


@pytest.fixture(scope="module")
def native_snap(letter):
    from apex_one.document.editorial import engine_snapshot as es

    return es.snapshot(letter.html_path, pages=PAGES)


@requires_browser
@pytest.mark.browser
def test_brief_native_equals_the_engine_runtime_dom_and_geometry(engine_snap, native_snap):
    from apex_one.document.editorial import engine_snapshot as es

    assert engine_snap["blocked"] == native_snap["blocked"] == [] and engine_snap["console"] == []
    cmp = es.compare(engine_snap, native_snap)
    assert cmp["pages"] == (PAGES, PAGES)
    for d in cmp["per_page"]:
        assert d["equivalent"], d
        assert d["max_element_shift_px"] == 0.0 and d["max_text_shift_px"] == 0.0
    assert sum(d["elements"][0] for d in cmp["per_page"]) > 3000
    assert all(p["box"] == [816, 1056] for p in native_snap["pages"])                # fixed Letter pages


@requires_browser
@pytest.mark.browser
def test_brief_equivalence_gate_catches_text_order_and_style_mutations(engine_snap, tmp_path):
    """Negative controls: one changed word (p3), two swapped blocks (p6), one changed inline style (p10)."""
    from apex_one.document.editorial import engine_snapshot as es
    from apex_one.document.editorial.render import build_guide_html

    doc = copy.deepcopy(_doc())
    p3 = doc["pages"][2]["blocks"]
    title = next(b for b in p3 if b["type"] == "title")
    title["html"] = title["html"].replace("Berea", "Bereaa", 1) if "Berea" in title["html"] else title["html"] + "."
    p6 = doc["pages"][5]["blocks"]
    p6[1], p6[2] = p6[2], p6[1]
    p10 = doc["pages"][9]["blocks"]
    kick = next(b for b in p10 if b["type"] == "kicker")
    kick["layout"] = {"root": "margin-top:12px"}
    html = build_guide_html("berea_brief", tmp_path, profile=get_profile("LETTER"), mode=RenderMode.REFERENCE, doc=doc)
    cmp = es.compare(engine_snap, es.snapshot(html, pages=PAGES))
    bad = {d["page"]: d for d in cmp["per_page"] if not d["equivalent"]}
    assert set(bad) == {3, 6, 10}
    assert not bad[3]["text_equal"]
    assert not bad[6]["dom_equal"] and not bad[6]["element_order_equal"]
    assert not bad[10]["dom_equal"] and bad[10]["max_element_shift_px"] > 1


@requires_browser
@pytest.mark.browser
def test_brief_bidi_and_data_tokens_equal_the_engine_runtime(engine_snap, native_snap):
    def runs(snap):
        return " ".join(t[0] for p in snap["pages"] for t in p["texts"])
    e, n = runs(engine_snap), runs(native_snap)
    assert e == n
    for pattern, count in ((r"\$2,[02]00", 5), (r"\d+\s?%", 12), (r"30 نوفمبر", 10), (r"\b20\d\d\b", 15)):
        assert len(re.findall(pattern, n)) == len(re.findall(pattern, e)) >= count, pattern
    bdi = [sum(p["html"].count("<bdi>") for p in s["pages"]) for s in (engine_snap, native_snap)]
    assert bdi[0] == bdi[1] == 177                      # compile-time isolation == the engine's autoIsolate
    assert _source().find("bdi") is None                # the source has none: all isolation is the engine's


@requires_browser
@pytest.mark.browser
def test_brief_letter_chrome_fonts_and_network(letter):
    _chrome_checks(letter, "LETTER", n=PAGES)          # numbering, 1 footer/robot/watermark, header, no overflow
    assert letter.blocked_requests == []
    assert set(letter.rendered_fonts) == REF_FONTS and all(r["custom"] for r in letter.rendered_fonts.values())
    assert sum(len(s["headers"]) for s in letter.geometry["sheets"]) == PAGES - 1
    soup = BeautifulSoup(letter.html_path.read_text(encoding="utf-8"), "html.parser")
    # no runningHeader in the source config: the engine (and the port) fall back to programName
    assert {h.get_text() for h in soup.select(".running-header__program")} == {"Berea College"}
    assert [s["data-label"] for s in soup.select("section.page")] == [f"Page {i}" for i in range(1, PAGES + 1)]
    assert html_mode(letter.html_path.read_text(encoding="utf-8")) == "reference"
    assert pdf_mode(letter.pdf_path) == "reference"


@requires_browser
@pytest.mark.browser
def test_brief_page_19_broke_the_16_card_count_and_the_semantic_count_resolves_it(letter):
    """The approved Brief page 19 (15 one-line major tiles in one grid, a banner, a keep-in-mind and a section bar)
    counts 17 by class and 18 by geometry: it invalidated the 16-card count. The semantic count (engine demo phase)
    sees one repeated structure, one banner and one card, and does not count the heading. The limit stays 16."""
    from apex_one.qa.editorial import evaluate, load_profile

    assert [p["cards"] for p in letter.style_audit] == CLASS_CARDS                 # legacy measurements, kept
    assert [p["boxes"] for p in letter.style_audit] == GEOMETRY_BOXES
    rule = [max(c, b) for c, b in zip(CLASS_CARDS, GEOMETRY_BOXES)]
    assert (min(rule), statistics.median(rule), max(rule)) == (1, 8, 18) and [i + 1 for i, n in enumerate(rule)
                                                                             if n > 16] == [19]
    p19 = letter.style_audit[18]
    assert p19["semantic"] == 3 and p19["density"]["repeated_items"] == 15 and p19["density"]["heading"] == 1
    assert [p["semantic"] for p in letter.style_audit] == SEMANTIC and max(SEMANTIC) == 8
    assert load_profile()["rules"]["card_density"]["max_cards_per_page"] == 16
    assert evaluate(letter.style_audit, letter.geometry, letter.rendered_fonts, REF_FONTS) == []


@requires_browser
@pytest.mark.browser
def test_brief_a4_geometry_fonts_and_qa(a4):
    from apex_one.qa.editorial import evaluate

    _chrome_checks(a4, "A4", n=PAGES)
    assert a4.blocked_requests == [] and set(a4.rendered_fonts) == REF_FONTS
    assert all(pg["smallBody"] == [] for pg in a4.style_audit)          # no running text below 14 px
    assert [p["boxes"] for p in a4.style_audit] == GEOMETRY_BOXES      # density is profile-independent
    assert [p["semantic"] for p in a4.style_audit] == SEMANTIC
    assert evaluate(a4.style_audit, a4.geometry, a4.rendered_fonts, REF_FONTS) == []


@pytest.mark.parametrize("meta", ['<meta name="apex-render-mode" content="reference">',
                                  '<meta content="reference" name="apex-render-mode"/>',
                                  '<META CONTENT="Reference" NAME="apex-render-mode">'])
def test_reference_marker_is_detected_in_any_attribute_order(meta, tmp_path):
    """The template-engine path serializes through BeautifulSoup (`content` before `name`). The release guard must
    see the REFERENCE stamp regardless of attribute order (found in this phase; the PDF stamp also guarded)."""
    from apex_one.document.editorial.modes import render_mode_problems

    assert html_mode(f"<html><head>{meta}</head></html>") == "reference"
    (tmp_path / "final.html").write_text(f"<html><head>{meta}</head></html>", encoding="utf-8")
    assert any("final.html" in p for p in render_mode_problems(tmp_path))
    assert html_mode('<meta name="viewport" content="x">') is None


@requires_browser
@pytest.mark.browser
def test_text_integrity_on_the_approved_reference(letter, a4):
    """The approved Berea Brief source itself has flex rows whose text is split into several items (visible as wide
    gaps) and one percentage drawn "%100" (page 1). The reproduction keeps them, and QA reports exactly
    those: nothing else, Letter = A4."""
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    expected = [("page-01", "token_order", "major"),
                ("page-07", "split_row", "minor"),
                ("page-08", "split_row", "minor"),
                ("page-11", "split_row", "minor"),
                ("page-11", "split_row", "minor")]
    rule = load_profile()["rules"]["text_integrity"]
    for res in (letter, a4):
        assert sum(p["chars"] for p in res.text_integrity) > 1000
        found = text_integrity_findings(res.text_integrity, rule)
        assert sorted((f["page"], f["measured"]["signal"], f["severity"]) for f in found) == expected
