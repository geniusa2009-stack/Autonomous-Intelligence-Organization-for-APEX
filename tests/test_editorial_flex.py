"""FLEX Global 2027-28 (Opportunity Spotlight, the second React / dc-runtime source): the shared React-source migration
reused unchanged in its design, the FLEX page frame and logic, the shared Spotlight components proven on a second
document, Letter visual parity against the approved PDF, the A4 variant, and reference / production separation."""

import copy
import re

import pytest
import yaml

from apex_one.document.editorial import dc_source as dc
from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.components import PageAssets
from apex_one.document.editorial.docpage_blocks import (FLEX_VARIANTS, SHARED_SPOTLIGHT, coverage, render_block)
from apex_one.document.editorial.docpage_document import compose_docpage, load_docpage, validate_docpage
from apex_one.document.editorial.modes import RenderMode, html_mode, pdf_mode
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser
from tests.test_editorial_star import _chrome_checks
from tests.test_editorial_tgs import _flat_text, _migration

FLEX_PDF = REPO_ROOT / "references" / "06-flex-global" / "reference.pdf"
SOURCE = "FLEX Global 2027-28.dc.html"
MAX_CHANGED_PCT = 0.005         # the adopted editorial gate (per page, 100 dpi, pixels differing by > 32/255)
REF_FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}


def _doc():
    return load_docpage("flex_global")


def _src():
    return ra.read_member(SOURCE).decode("utf-8")


def _blocks(doc, kind):
    return [b for p in doc["pages"] for b in p["blocks"] if b["type"] == kind]


# ------------------------------------------------------------------ static reader, shared (no browser)

def test_flex_source_is_the_registered_pinned_file():
    import json

    man = {r["id"]: r for r in json.loads((REPO_ROOT / "references" / "reference-manifest.json").read_text())["references"]}
    assert man["flex-global"]["source_html_sha256"] == ra.PINNED[SOURCE] == _doc()["source"]["sha256"]
    assert man["flex-global"]["pdf_pages"] == 28
    assert _src().count('logo-src="./assets/apex-logo.png"') == 28


def test_logic_literals_are_read_as_data_including_tuples():
    arrays = dc.string_array_literals(dc.dc_logic(_src()))
    assert {k: len(v) for k, v in arrays.items()} == {"stories": 8, "questions": 8, "plan": 8, "items": 16}
    assert arrays["stories"][0] == ["LEADERSHIP", "مرة قدت فيها ناس."]
    assert arrays["items"][-1] == "مش مستني 31 أكتوبر الساعة 4:59."
    # mixed, numeric or object literals are not "data" and are never returned; brackets inside strings are skipped
    js = 'const a = ["x]", ["y", "z"]]; const b = [1, 2]; const c = [{"k": "v"}]; const d = ["ok"].map(f);'
    assert dc.string_array_literals(js) == {"a": ["x]", ["y", "z"]], "d": ["ok"]}
    with pytest.raises(dc.DcSourceError, match="unterminated"):
        dc.string_array_literals('const a = ["x", ["y"];')


@pytest.mark.parametrize("attrs, kids, match", [
    ([["data-document-role", "page"], ["data-label", "Page 2"], ["style", "width:816px;height:1056px"]], 1, "frame"),
    ([["data-document-role", "page"], ["data-label", "Page 1"], ["style", "width:816px;height:1100px"]], 1, "frame"),
    ([["data-document-role", "page"], ["data-label", "Page 1"], ["style", "width:816px;height:1056px"],
      ["class", "x"]], 1, "frame"),
    ([["data-document-role", "page"], ["data-label", "Page 1"], ["style", "width:816px;height:1056px"]], 2, "frame"),
])
def test_only_the_exact_layout_neutral_page_frame_is_accepted(attrs, kids, match):
    mod = _migration()
    page = {"t": "x-import", "a": [["component-from-global-scope", "NS.DocPage"]], "c": []}
    frame = {"t": "div", "a": attrs, "c": [page] * kids}
    with pytest.raises(dc.DcSourceError, match=match):
        mod.page_frame(frame, 1)
    ok = {"t": "div", "a": [["data-document-role", "page"], ["data-label", "Page 1"],
                            ["style", mod.PAGE_FRAME_STYLE]], "c": [{"x": "\n"}, page, {"x": "\n"}]}
    assert mod.page_frame(ok, 1) is page


# ------------------------------------------------------------------ content model (no browser)

def test_flex_content_is_28_framed_rtl_docpages_in_the_approved_order():
    doc = _doc()
    validate_docpage(doc)
    assert len(doc["pages"]) == 28
    assert [p["variant"] for p in doc["pages"]] == ["first"] + ["continuation"] * 27
    assert {p["dir"] for p in doc["pages"]} == {"rtl"}
    assert doc["document"]["program_name"] == "FLEX Global" and doc["document"]["signature"] == "dome"
    assert doc["source"]["page_frame"] == "width:816px;height:1056px"
    assert "page_frame" not in load_docpage("tgs_spotlight")["source"]        # TGS pages are not framed


def test_shared_spotlight_components_are_proven_on_flex():
    cov = coverage(_doc()["pages"])
    assert cov["total"] == 190 and cov["typed"] == 114 and cov["verbatim"] == 76
    tgs = coverage(load_docpage("tgs_spotlight")["pages"])
    for t in SHARED_SPOTLIGHT:                                        # every shared component, in both documents
        assert cov["by_type"].get(t, 0) >= 1 and tgs["by_type"].get(t, 0) >= 1, t
    assert {k: cov["by_type"][k] for k in ("section_bar", "kicker", "page_title", "apex_take", "callout",
                                           "trait_card", "closing_panel")} == {
        "section_bar": 12, "kicker": 21, "page_title": 21, "apex_take": 3, "callout": 6, "trait_card": 4,
        "closing_panel": 1}
    for t in FLEX_VARIANTS:                                           # FLEX-only variants: none in TGS
        assert cov["by_type"][t] == 1 and t not in tgs["by_type"], t
    assert "checklist" not in cov["by_type"]                          # the TGS checklist is a different structure


def test_flex_documented_variants_carry_their_differences_as_data():
    doc = _doc()
    closing = _blocks(doc, "closing_panel")[0]
    assert closing["scale"] == {"line1_size": 44, "line2_size": 36, "line2_leading": 1.65}
    assert "scale" not in _blocks(load_docpage("tgs_spotlight"), "closing_panel")[0]     # TGS uses the defaults
    assert [b.get("label") for b in _blocks(doc, "apex_take")] == [None, "APEX TAKE — الإنجليزي", None]
    assert sum(b.get("variant") == "muted" for b in _blocks(doc, "paragraph")) == 3
    assert not any(b.get("variant") == "muted" for b in _blocks(load_docpage("tgs_spotlight"), "paragraph"))


def test_flex_lists_are_the_logic_arrays_verbatim():
    doc, arrays = _doc(), dc.string_array_literals(dc.dc_logic(_src()))
    assert [[i["tag"], i["t"]] for i in _blocks(doc, "story_bank")[0]["items"]] == arrays["stories"]
    assert [i["t"] for i in _blocks(doc, "question_list")[0]["items"]] == arrays["questions"]
    assert [[i["t"], i["d"]] for i in _blocks(doc, "plan_steps")[0]["items"]] == arrays["plan"]
    assert [i["t"] for i in _blocks(doc, "checklist_rows")[0]["items"]] == arrays["items"]
    plan = render_block(_blocks(doc, "plan_steps")[0])
    assert re.findall(r'color:#12264d">(\d+)</div>', plan) == [str(i) for i in range(1, 9)]   # plain, not padded
    rows = render_block(_blocks(doc, "checklist_rows")[0])
    assert re.findall(r'color:#a7adb6">(\d+)</span>', rows) == [f"{i:02d}" for i in range(1, 17)]


def test_flex_output_needs_no_react_runtime_and_no_network():
    assets = PageAssets(logo_src="assets/reference-logo.png", robot_svg_for=ra.robot_svg)
    html = compose_docpage(_doc(), load_tokens(), get_profile("LETTER"), assets, mode=RenderMode.REFERENCE)
    for banned in ("<script", "unpkg", "react", "babel", "x-import", "sc-for", "{{", "support.js", "https:", "<iframe"):
        assert banned not in html.lower(), banned
    assert re.findall(r'src="([^"]+)"', html) == ["assets/reference-logo.png"] * 29     # 28 watermarks + cover logo
    assert html_mode(html) == "reference"


# ------------------------------------------------------------------ migration validation against the source (Chromium parse)

@pytest.fixture(scope="module")
def source_pages():
    mod = _migration()
    src = _src()
    vals = mod.logic_values("flex_global", src)
    return mod, vals, mod.doc_pages(src, vals)


@requires_browser
@pytest.mark.browser
def test_flex_and_tgs_migrations_are_deterministic(source_pages):
    mod, _, _ = source_pages
    assert mod.migrate("flex_global") == _doc()
    assert mod.migrate("tgs_spotlight") == load_docpage("tgs_spotlight")       # the shared changes left TGS as is


@requires_browser
@pytest.mark.browser
def test_flex_page_bodies_reproduce_the_static_source_exactly(source_pages):
    mod, vals, pages = source_pages
    doc = _doc()
    assert len(pages) == len(doc["pages"]) == 28
    for i, (x, page) in enumerate(zip(pages, doc["pages"]), 1):
        ref = "".join(render_block(mod.body_block(n, vals)) if n.get("t") == "x-import" else
                      dc.serialize(dc.expand([n], vals))
                      for n in x.children if not ("x" in n and not dc.keep_text(n["x"])))
        mine = "".join(render_block(b) for b in page["blocks"])
        assert mine == ref, f"page {i}"
        assert x.props["pageLabel"] == f"{i:02d} / 28" and x.props["dir"] == page["dir"]


@requires_browser
@pytest.mark.browser
def test_flex_words_are_never_edited(source_pages):
    _, vals, pages = source_pages
    from bs4 import BeautifulSoup

    def words(html):
        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()
    mine = " ".join(words("".join(render_block(b) for b in p["blocks"])) for p in _doc()["pages"])
    ref = " ".join(_flat_text(x.children, vals) for x in pages)
    assert re.sub(r"\s+", "", mine) == re.sub(r"\s+", "", ref)


@requires_browser
@pytest.mark.browser
def test_flex_mixed_frames_are_refused():
    mod = _migration()
    page = '<x-import component-from-global-scope="NS.DocPage" page-label="0{i} / 02"></x-import>'
    src = ('<x-dc><div id="doc"><div data-document-role="page" data-label="Page 1" style="width:816px;height:1056px">'
           + page.format(i=1) + "</div>" + page.format(i=2) + "</div></x-dc>")
    with pytest.raises(dc.DcSourceError, match="framed"):
        mod.doc_pages(src, {})


@requires_browser
@pytest.mark.browser
def test_flex_logic_port_equals_the_source_logic_script():
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    src = _src()
    exe = find_chromium()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        pg.route("**/*", lambda r: r.abort())
        pg.set_content("<html></html>")
        js_vals = pg.evaluate("""(code) => {
            class DCLogic { constructor(props) { this.props = props || {}; } }
            const C = new Function('DCLogic', code + '\\n;return Component;')(DCLogic);
            return new C({}).renderVals();
        }""", dc.dc_logic(src))
        b.close()
    assert js_vals == _migration().logic_values("flex_global", src)


# ------------------------------------------------------------------ rendered (Chromium)

@pytest.fixture(scope="module")
def letter(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_docpage

    return render_reference_docpage("flex_global", tmp_path_factory.mktemp("flex-letter"), profile_id="LETTER")


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_docpage

    return render_reference_docpage("flex_global", tmp_path_factory.mktemp("flex-a4"), profile_id="A4")


@requires_browser
@pytest.mark.browser
def test_flex_letter_chrome_fonts_network_and_text(letter):
    import pymupdf

    _chrome_checks(letter, "LETTER", n=28)
    assert letter.blocked_requests == []
    assert set(letter.rendered_fonts) == REF_FONTS and all(r["custom"] for r in letter.rendered_fonts.values())
    doc, ref = pymupdf.open(str(letter.pdf_path)), pymupdf.open(str(FLEX_PDF))
    assert [p.get_text() for p in doc] == [p.get_text() for p in ref]
    assert [s["headers"] != [] for s in letter.geometry["sheets"]] == [False] + [True] * 27


@requires_browser
@pytest.mark.browser
def test_flex_letter_matches_the_approved_pdf(letter, tmp_path):
    from apex_one.document.editorial.visual_diff import compare_pdfs

    rep = compare_pdfs(FLEX_PDF, letter.pdf_path, dpi=100, diff_dir=tmp_path / "diff")
    assert rep.pages_ref == rep.pages_cand == 28
    assert rep.fonts_ref == rep.fonts_cand and rep.images_ref == rep.images_cand
    assert rep.vector_paths_ref == rep.vector_paths_cand
    for page, text in zip(rep.pages, rep.text):
        assert page.changed_pct_t32 <= MAX_CHANGED_PCT, page
        assert text.text_equal and text.line_breaks_equal and text.max_shift_px <= 0.5, (page.page, text)


@requires_browser
@pytest.mark.browser
@pytest.mark.parametrize("page, below_pixel_gate, mutate", [
    # two plan steps swapped: a layout / order change the pixel gate catches on page 25 only
    (25, False, lambda d: d["pages"][24]["blocks"][2]["items"].__setitem__(slice(2, 4),
                                                                         d["pages"][24]["blocks"][2]["items"][3:1:-1])),
    # one digit of the closing deadline: under the pixel gate (0.0047 %), caught by the text comparison
    (28, True, lambda d: d["pages"][27]["blocks"][0].__setitem__("foot", d["pages"][27]["blocks"][0]["foot"]
                                                                 .replace("31 أكتوبر", "30 أكتوبر"))),
])
def test_flex_negative_controls(tmp_path, page, below_pixel_gate, mutate):
    from apex_one.document.editorial.render import build_docpage_html, render_html_to_pdf
    from apex_one.document.editorial.visual_diff import compare_pdfs

    doc = copy.deepcopy(_doc())
    mutate(doc)
    html = build_docpage_html("flex_global", tmp_path, profile=get_profile("LETTER"), mode=RenderMode.REFERENCE,
                              doc=doc)
    r = render_html_to_pdf(html, tmp_path / "bad.pdf", get_profile("LETTER"), method="zoom", mode=RenderMode.REFERENCE)
    rep = compare_pdfs(FLEX_PDF, r.pdf_path, dpi=100)
    assert [p.page for p in rep.pages if p.changed_pct_any > 0] == [page]
    assert [i + 1 for i, t in enumerate(rep.text) if not t.text_equal] == [page]
    worst = max(p.changed_pct_t32 for p in rep.pages)
    assert (worst <= MAX_CHANGED_PCT) is below_pixel_gate, worst     # documents what each check alone catches


@requires_browser
@pytest.mark.browser
def test_flex_a4_variant_geometry_and_fonts(a4):
    _chrome_checks(a4, "A4", n=28)
    assert a4.blocked_requests == [] and set(a4.rendered_fonts) == REF_FONTS
    assert all(pg["smallBody"] == [] for pg in a4.style_audit)


@requires_browser
@pytest.mark.browser
def test_editorial_qa_profile_passes_flex(letter, a4):
    from apex_one.qa.editorial import evaluate

    for res in (letter, a4):
        assert evaluate(res.style_audit, res.geometry, res.rendered_fonts, REF_FONTS) == []


@requires_browser
@pytest.mark.browser
def test_flex_reference_output_is_stamped_and_production_is_refused(letter, tmp_path):
    from apex_one.document.editorial.modes import ProductionBrandUnavailable
    from apex_one.document.editorial.render import build_docpage_html

    assert html_mode(letter.html_path.read_text(encoding="utf-8")) == "reference"
    assert pdf_mode(letter.pdf_path) == "reference"
    with pytest.raises(ProductionBrandUnavailable):
        build_docpage_html("flex_global", tmp_path, profile=get_profile("A4"), mode=RenderMode.PRODUCTION)


@requires_browser
@pytest.mark.browser
def test_geometry_card_count_sees_class_less_cards(letter):
    """TGS and FLEX carry no classes, so the class-based card count is 0 there. The class-independent geometry count
    finds FLEX's densest page (19: the 8-question grid) at exactly the unchanged limit of 16."""
    assert max(p["cards"] for p in letter.style_audit) == 0
    boxes = [p["boxes"] for p in letter.style_audit]
    assert max(boxes) == 16 and boxes.index(16) + 1 == 19


@pytest.mark.parametrize("cards, boxes, flagged", [(0, 16, False), (0, 17, True), (16, 0, False), (17, 0, True),
                                                   (16, 16, False), (10, 17, True), (17, 10, True)])
def test_card_density_counts_geometry_boxes_without_classes(cards, boxes, flagged):
    """Stabilization 2026-12-21: <= 16 passes, > 16 fails, on the larger of the class and geometry counts. Since the
    engine demo phase this is the fallback for an audit without a semantic measurement (the stricter count)."""
    from apex_one.qa.editorial import evaluate

    page = {"index": 1, "colors": [], "gradients": [], "radii": [], "shadows": [], "smallBody": [], "cards": cards,
            "panels": 0, "boxes": boxes}
    geo = {"sheets": [{"index": 1, "footers": [1], "robots": [1], "overflowing": []}]}
    checks = [i.check for i in evaluate([page], geo, {"DejaVu Sans": {"custom": True}}, {"DejaVu Sans"})]
    assert checks == (["editorial.card_density"] if flagged else [])


def test_editorial_qa_profile_stays_draft_with_unchanged_density_and_candidate_contrast():
    """Stabilization 2026-12-21: the profile is not activated, the density limit is not raised for headroom, and
    contrast stays a candidate rule that evaluate() never reads."""
    prof = yaml.safe_load((REPO_ROOT / "config" / "editorial_qa_profile.yaml").read_text(encoding="utf-8"))
    assert prof["status"] == "draft" and prof["active"] is False
    assert prof["rules"]["card_density"]["max_cards_per_page"] == 16
    assert "contrast" not in prof["rules"] and "contrast" in prof["candidate_rules"]
    assert len(prof["candidate_rules"]["contrast"]["requires"]) == 5


@requires_browser
@pytest.mark.browser
def test_text_integrity_on_the_approved_reference(letter, a4):
    """The approved FLEX source itself has a flex row whose text is split into several items (a wide gap) and values
    drawn in reverse ("%80", "8–6"). The reproduction keeps them, and QA reports exactly
    those: nothing else, Letter = A4."""
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    expected = [("page-03", "token_order", "major"),
                ("page-04", "token_order", "major"),
                ("page-04", "token_order", "major"),
                ("page-04", "token_order", "major"),
                ("page-05", "token_order", "major"),
                ("page-07", "split_row", "minor"),
                ("page-18", "token_order", "major"),
                ("page-26", "token_order", "major"),
                ("page-26", "token_order", "major"),
                ("page-27", "token_order", "major"),
                ("page-27", "token_order", "major")]
    rule = load_profile()["rules"]["text_integrity"]
    for res in (letter, a4):
        assert sum(p["chars"] for p in res.text_integrity) > 1000
        found = text_integrity_findings(res.text_integrity, rule)
        assert sorted((f["page"], f["measured"]["signal"], f["severity"]) for f in found) == expected
