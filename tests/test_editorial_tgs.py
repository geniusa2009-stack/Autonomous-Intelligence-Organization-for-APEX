"""TGS 2027-28 Spotlight (Opportunity Spotlight, React / dc-runtime source): the static source reader, the migration
and its validation against the approved runtime, DocPage chrome, fonts, Letter visual parity against the approved PDF,
the A4 variant, and the separation of reference and production output."""

import copy
import re

import pytest

from apex_one.document.editorial import dc_source as dc
from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.components import PageAssets
from apex_one.document.editorial.docpage_blocks import SHARED_SPOTLIGHT, coverage, render_block
from apex_one.document.editorial.docpage_document import compose_docpage, load_docpage, validate_docpage
from apex_one.document.editorial.modes import RenderMode, html_mode, pdf_mode
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser
from tests.test_editorial_star import _chrome_checks

TGS_PDF = REPO_ROOT / "references" / "05-tgs-spotlight" / "reference.pdf"
SOURCE = "TGS 2027-28 Spotlight.dc.html"
MAX_CHANGED_PCT = 0.005         # the adopted editorial gate (per page, 100 dpi, pixels differing by > 32/255)
REF_FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}


def _doc():
    return load_docpage("tgs_spotlight")


def _src():
    return ra.read_member(SOURCE).decode("utf-8")


def _migration():
    import importlib.util

    spec = importlib.util.spec_from_file_location("migrate_react_reference",
                                                  REPO_ROOT / "scripts" / "migrate_react_reference.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ static reader (no browser)

def test_dc_runtime_rules_the_reader_reproduces_are_in_the_pinned_runtime():
    rt = ra.read_member("support.js").decode("utf-8")
    assert 'if (!txt.trim() && !txt.includes(" ")) return null;' in rt                  # walkText
    assert 'className: "sc-host-x"' in rt and "style: hostStyle || { display: \"contents\" }" in rt   # x-import wrapper
    assert 'FULL_PAGE_CSS = "html,body{height:100%;margin:0}' in rt                     # reproduced page frame
    assert "const template = src.slice(openMatch.index + openMatch[0].length, close);" in rt
    ds = ra.read_member("_ds/apex-design-system-81f55ba4-1964-4be5-bb72-4c288369ec80/_ds_bundle.js").decode("utf-8")
    # DocPage geometry the shared editorial chrome (components.editorial_page + tokens) reproduces
    for snippet in ("const top = cont ? 96 : runningHead ? 196 : 192;", "bottom: contact ? 104 : 88,",
                    "left: 139.2,\n      top: 293.38,\n      width: 537.6,\n      height: 469.23,\n      opacity: .04,",
                    "fontSize: 8,\n      letterSpacing: \".2em\",\n      color: \"rgba(255,255,255,.75)\"",
                    'fontFamily: dir === "rtl" ? "var(--font-doc-arabic)" : "var(--font-doc)"',
                    # SectionBar values ported in docpage_blocks.r_section_bar
                    'margin: l2 ? "14px 0 10px" : "26px 0 14px"', 'padding: l2 ? "8px 18px" : "11px 18px"',
                    "minHeight: l2 ? 38 : 46,", "fontSize: l2 ? 14 : 16,", 'marginInlineStart: 8'):
        assert snippet in ds, snippet


def test_dc_text_rule_drops_only_newline_whitespace():
    assert not dc.keep_text("\n") and not dc.keep_text("\n\t\n")
    assert dc.keep_text(" ") and dc.keep_text("\n  ") and dc.keep_text("x")


@pytest.mark.parametrize("node, match", [
    ({"t": "table", "a": [], "c": []}, "not supported"),
    ({"t": "sc-if", "a": [["value", "{{ x }}"]], "c": []}, "not supported"),
    ({"x": "hello {{ name }}"}, "outside a loop"),
    ({"t": "div", "a": [["title", "{{ name }}"]], "c": []}, "template value in attribute"),
    ({"t": "sc-for", "a": [["list", "{{ missing }}"], ["as", "c"]], "c": []}, "unresolved"),
])
def test_dc_reader_refuses_constructs_it_cannot_reproduce(node, match):
    with pytest.raises(dc.DcSourceError, match=match):
        dc.expand([node], {})


def test_dc_reader_expands_loops_and_reads_logic_without_executing_it():
    src = _src()
    assert dc.dc_props(src) == {"signature": "dome"}
    items = dc.string_array_literals(dc.dc_logic(src))["items"]
    assert len(items) == 11 and items[0] == "أنا مؤهل في السن والصف."
    loop = {"t": "sc-for", "a": [["list", "{{ rows }}"], ["as", "c"]],
            "c": [{"x": "\n"}, {"t": "span", "a": [], "c": [{"x": "{{ c.n }}"}]}, {"x": "\n"}]}
    out = dc.expand([loop], {"rows": [{"n": "01"}, {"n": "02"}]})
    assert dc.serialize(out) == "<span>01</span><span>02</span>"
    with pytest.raises(dc.DcSourceError, match="host styles"):
        dc.ximport({"t": "x-import", "a": [["component-from-global-scope", "NS.SectionBar"], ["style", "x:1"]],
                    "c": []}, {})


def test_tgs_source_and_logo_are_the_registered_pinned_files():
    import json

    man = {r["id"]: r for r in json.loads((REPO_ROOT / "references" / "reference-manifest.json").read_text())["references"]}
    assert man["tgs-spotlight"]["source_html_sha256"] == ra.PINNED[SOURCE] == _doc()["source"]["sha256"]
    assert man["tgs-spotlight"]["pdf_pages"] == 23
    # every DocPage refers to the archive's assets/apex-logo.png: the pinned reference logo (reference mode only)
    assert _src().count('logo-src="./assets/apex-logo.png"') == 23 and ra.LOGO == "assets/apex-logo.png"


# ------------------------------------------------------------------ content model (no browser)

def test_tgs_content_is_23_rtl_docpages_in_the_approved_order():
    doc = _doc()
    validate_docpage(doc)
    assert len(doc["pages"]) == 23
    assert [p["variant"] for p in doc["pages"]] == ["first"] + ["continuation"] * 22
    assert {p["dir"] for p in doc["pages"]} == {"rtl"}
    assert doc["document"]["program_name"] == "THINK Global School" and doc["document"]["signature"] == "dome"
    assert "lang" not in doc["document"]                                  # the approved source sets no lang


@pytest.mark.parametrize("mutate, match", [
    (lambda d: d["pages"][3].__setitem__("variant", "cover"), "unknown variant"),
    (lambda d: d["pages"][1].__setitem__("variant", "first"), "exactly the first page"),
    (lambda d: d["pages"][5].__setitem__("blocks", []), "no blocks"),
    (lambda d: d["document"].__setitem__("program_name", ""), "program_name required"),
    (lambda d: d["pages"][2].__setitem__("dir", "auto"), "dir must be"),
])
def test_tgs_invalid_content_is_refused(mutate, match):
    doc = copy.deepcopy(_doc())
    mutate(doc)
    with pytest.raises(ValueError, match=match):
        validate_docpage(doc)


def test_tgs_coverage_promotes_only_reused_components():
    cov = coverage(_doc()["pages"])
    assert cov["total"] == 146 and 50 <= cov["typed_pct"] < 100       # typed where reuse is proven, verbatim elsewhere
    for t in SHARED_SPOTLIGHT + ("checklist", "statement"):
        assert cov["by_type"].get(t, 0) >= 1, t
    assert (cov["by_type"]["section_bar"], cov["by_type"]["apex_take"], cov["by_type"]["trait_card"],
            cov["by_type"]["kicker"]) == (11, 4, 4, 17)
    checklist = [b for p in _doc()["pages"] for b in p["blocks"] if b["type"] == "checklist"]
    assert len(checklist) == 1 and len(checklist[0]["items"]) == 11
    # one-off compositions stay verbatim: the cover hero and the $94,050 money hero
    assert _doc()["pages"][0]["blocks"][0]["type"] == "markup"
    assert any(b["type"] == "markup" and "$94,050" in b["html"] for b in _doc()["pages"][11]["blocks"])


def test_tgs_output_needs_no_react_runtime_and_no_network():
    assets = PageAssets(logo_src="assets/reference-logo.png", robot_svg_for=ra.robot_svg)
    html = compose_docpage(_doc(), load_tokens(), get_profile("LETTER"), assets, mode=RenderMode.REFERENCE)
    for banned in ("<script", "unpkg", "react", "babel", "x-import", "sc-for", "{{", "support.js", "https:", "<iframe"):
        assert banned not in html.lower(), banned
    assert re.findall(r'src="([^"]+)"', html) == ["assets/reference-logo.png"] * 24     # 23 watermarks + 1 cover logo
    assert html_mode(html) == "reference"


# ------------------------------------------------------------------ migration validation against the source (Chromium parse)

@pytest.fixture(scope="module")
def source_pages():
    mod = _migration()
    src = _src()
    vals = mod.logic_values("tgs_spotlight", src)
    return mod, vals, mod.doc_pages(src, vals)


@requires_browser
@pytest.mark.browser
def test_tgs_migration_is_deterministic(source_pages):
    mod, _, _ = source_pages
    assert mod.migrate("tgs_spotlight") == {k: v for k, v in _doc().items()}


@requires_browser
@pytest.mark.browser
def test_tgs_page_bodies_reproduce_the_static_source_exactly(source_pages):
    """Structure, text order, inline style values: every page body equals the source's DocPage children after the
    dc-runtime rules (SectionBar rendered by its port), byte for byte."""
    mod, vals, pages = source_pages
    doc = _doc()
    assert len(pages) == len(doc["pages"]) == 23
    for i, (x, page) in enumerate(zip(pages, doc["pages"]), 1):
        ref = "".join(render_block(mod.body_block(n, vals)) if n.get("t") == "x-import" else
                      dc.serialize(dc.expand([n], vals))
                      for n in x.children if not ("x" in n and not dc.keep_text(n["x"])))
        mine = "".join(render_block(b) for b in page["blocks"])
        assert mine == ref, f"page {i}"
        assert mine.count('style="') == ref.count('style="')
        assert x.props["pageLabel"] == f"{i:02d} / 23" and x.props["dir"] == page["dir"]


@requires_browser
@pytest.mark.browser
def test_tgs_words_are_never_edited(source_pages):
    _, vals, pages = source_pages
    from bs4 import BeautifulSoup

    def words(html):
        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()
    mine = " ".join(words("".join(render_block(b) for b in p["blocks"])) for p in _doc()["pages"])
    ref = " ".join(_flat_text(x.children, vals) for x in pages)
    assert re.sub(r"\s+", "", mine) == re.sub(r"\s+", "", ref)
    assert sum(1 for c in mine if "\u0600" <= c <= "\u06ff") == 8421          # measured Arabic letters


def _flat_text(nodes, vals):
    out = []
    for n in nodes:
        if "x" in n:
            if dc.keep_text(n["x"]):
                out.append(n["x"])
        elif n["t"] == "x-import":                     # SectionBar: its words, then its `accent` prop (an attribute)
            out.append(_flat_text(n["c"], vals) + " " + dc.attrs(n).get("accent", ""))
        else:
            out.append(dc.text_of(dc.expand([n], vals)))
    return " ".join(out)


@requires_browser
@pytest.mark.browser
def test_tgs_logic_port_equals_the_source_logic_script():
    """The migration rebuilds renderVals() in Python. Check it against the approved logic class itself, evaluated in a
    blank offline page with a stub base class (no React, no runtime, no network)."""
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
    assert js_vals == _migration().logic_values("tgs_spotlight", src)


# ------------------------------------------------------------------ rendered (Chromium)

@pytest.fixture(scope="module")
def letter(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_docpage

    return render_reference_docpage("tgs_spotlight", tmp_path_factory.mktemp("tgs-letter"), profile_id="LETTER")


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_docpage

    return render_reference_docpage("tgs_spotlight", tmp_path_factory.mktemp("tgs-a4"), profile_id="A4")


@requires_browser
@pytest.mark.browser
def test_tgs_letter_chrome_fonts_network_and_text(letter):
    import pymupdf

    _chrome_checks(letter, "LETTER", n=23)              # numbering, 1 footer/robot/watermark, no spill, no overflow
    assert letter.blocked_requests == []
    assert set(letter.rendered_fonts) == REF_FONTS and all(r["custom"] for r in letter.rendered_fonts.values())
    doc, ref = pymupdf.open(str(letter.pdf_path)), pymupdf.open(str(TGS_PDF))
    assert "".join(p.get_text() for p in doc) == "".join(p.get_text() for p in ref)
    assert [s["headers"] != [] for s in letter.geometry["sheets"]] == [False] + [True] * 22


@requires_browser
@pytest.mark.browser
def test_tgs_letter_matches_the_approved_pdf(letter, tmp_path):
    from apex_one.document.editorial.visual_diff import compare_pdfs

    rep = compare_pdfs(TGS_PDF, letter.pdf_path, dpi=100, diff_dir=tmp_path / "diff")
    assert rep.pages_ref == rep.pages_cand == 23
    assert rep.fonts_ref == rep.fonts_cand and rep.images_ref == rep.images_cand
    assert rep.vector_paths_ref == rep.vector_paths_cand
    for page, text in zip(rep.pages, rep.text):
        assert page.changed_pct_t32 <= MAX_CHANGED_PCT, page
        assert text.text_equal and text.line_breaks_equal and text.max_shift_px <= 0.5, (page.page, text)


@requires_browser
@pytest.mark.browser
@pytest.mark.parametrize("page, mutate", [
    # a swapped pair of checklist items: a visible change, caught by pixels and text on page 21 only
    (21, lambda d: d["pages"][20]["blocks"][3]["items"].__setitem__(slice(3, 5),
                                                                    d["pages"][20]["blocks"][3]["items"][4:2:-1])),
    # one digit of the closing deadline (12.5 px on navy): 0.003 % of pixels, under the pixel gate, caught by text
    (23, lambda d: d["pages"][22]["blocks"][0].__setitem__("foot", d["pages"][22]["blocks"][0]["foot"]
                                                          .replace("1 ديسمبر", "2 ديسمبر"))),
])
def test_tgs_negative_control_catches_a_real_change_on_its_page_only(tmp_path, page, mutate):
    from apex_one.document.editorial.render import build_docpage_html, render_html_to_pdf
    from apex_one.document.editorial.visual_diff import compare_pdfs

    doc = copy.deepcopy(_doc())
    mutate(doc)
    html = build_docpage_html("tgs_spotlight", tmp_path, profile=get_profile("LETTER"), mode=RenderMode.REFERENCE,
                              doc=doc)
    r = render_html_to_pdf(html, tmp_path / "bad.pdf", get_profile("LETTER"), method="zoom", mode=RenderMode.REFERENCE)
    rep = compare_pdfs(TGS_PDF, r.pdf_path, dpi=100)
    assert [p.page for p in rep.pages if p.changed_pct_any > 0] == [page]
    assert [i + 1 for i, t in enumerate(rep.text) if not t.text_equal] == [page]


@requires_browser
@pytest.mark.browser
def test_tgs_a4_variant_geometry_and_fonts(a4):
    _chrome_checks(a4, "A4", n=23)                     # same 23 pages: every page fits the taller A4 canvas
    assert a4.blocked_requests == [] and set(a4.rendered_fonts) == REF_FONTS
    assert all(pg["smallBody"] == [] for pg in a4.style_audit)          # no running text below 14 px


@requires_browser
@pytest.mark.browser
def test_editorial_qa_profile_passes_tgs(letter, a4):
    from apex_one.qa.editorial import evaluate

    for res in (letter, a4):
        assert evaluate(res.style_audit, res.geometry, res.rendered_fonts, REF_FONTS) == []


@requires_browser
@pytest.mark.browser
def test_tgs_reference_output_is_stamped_and_production_is_refused(letter, tmp_path):
    from apex_one.document.editorial.modes import ProductionBrandUnavailable
    from apex_one.document.editorial.render import build_docpage_html

    assert html_mode(letter.html_path.read_text(encoding="utf-8")) == "reference"
    assert pdf_mode(letter.pdf_path) == "reference"
    with pytest.raises(ProductionBrandUnavailable):
        build_docpage_html("tgs_spotlight", tmp_path, profile=get_profile("A4"), mode=RenderMode.PRODUCTION)


@requires_browser
@pytest.mark.browser
def test_text_integrity_on_the_approved_reference(letter, a4):
    """The approved TGS source itself has flex rows whose text is split into several items (visible as wide gaps) and
    values drawn in reverse ("28–2027", "%90", "94,050$"). The reproduction keeps them, and QA reports exactly
    those: nothing else, Letter = A4."""
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    expected = [("page-01", "token_order", "major"),
                ("page-01", "token_order", "major"),
                ("page-02", "token_order", "major"),
                ("page-03", "token_order", "major"),
                ("page-04", "split_row", "minor"),
                ("page-05", "split_row", "minor"),
                ("page-08", "token_order", "major"),
                ("page-08", "token_order", "major"),
                ("page-11", "token_order", "major"),
                ("page-12", "detached_punctuation", "major"),
                ("page-12", "split_row", "minor"),
                ("page-14", "split_row", "minor"),
                ("page-14", "token_order", "major"),
                ("page-19", "split_row", "major"),
                ("page-20", "token_order", "major")]
    rule = load_profile()["rules"]["text_integrity"]
    for res in (letter, a4):
        assert sum(p["chars"] for p in res.text_integrity) > 1000
        found = text_integrity_findings(res.text_integrity, rule)
        assert sorted((f["page"], f["measured"]["signal"], f["severity"]) for f in found) == expected
