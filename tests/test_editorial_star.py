"""STAR Method Guide (Skills Guide family): content integrity, RTL/bidi engine, template-engine chrome, fonts,
Letter visual regression against the approved PDF, A4 reflow, and the draft editorial QA profile."""

import copy
import hashlib
import json
import re
import zipfile
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

from apex_one.document.editorial import reference_assets as ra
from apex_one.document.editorial.bidi import auto_isolate, inline_en, isolate_text, ltr_line, number
from apex_one.document.editorial.dom import equivalent, first_difference
from apex_one.document.editorial.guide_blocks import coverage, render_block, walk
from apex_one.document.editorial.guide_document import STYLES_DIR, load_guide
from apex_one.document.editorial.modes import ProductionBrandUnavailable, RenderMode
from apex_one.document.page_profiles import get_profile
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser

STAR_PDF = REPO_ROOT / "references" / "02-star-guide" / "reference.pdf"
SOURCE = "documents/star-method/STAR Method Guide.html"
MAX_CHANGED_PCT = 0.005         # per page, 100 dpi, pixels differing by > 32/255. All approved references measure 0.0;
# tightened 2026-12-20 from 0.05 after a one-line date change measured 0.038 % (Berea negative control). Never updated automatically.
REF_FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}


def _reference_bodies() -> list[str]:
    soup = BeautifulSoup(ra.read_member(SOURCE).decode("utf-8"), "html.parser")
    return [str(b) for b in soup.select("section.page > .page-body")]


# ------------------------------------------------------------------ content integrity

def test_star_content_reproduces_every_approved_page_body_exactly():
    doc = load_guide("star_method_guide")
    ref = _reference_bodies()
    assert len(doc["pages"]) == len(ref) == 38
    for i, (page, body) in enumerate(zip(doc["pages"], ref), 1):
        mine = '<div class="page-body">' + "".join(render_block(b) for b in page["blocks"]) + "</div>"
        assert equivalent(mine, body), f"page {i}: {first_difference(mine, body)}"


def test_star_words_are_never_edited():
    """Every Arabic/English character of the approved source is present, in order, in the structured content."""
    def words(html):
        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()
    doc = load_guide("star_method_guide")
    mine = " ".join(words("".join(render_block(b) for b in p["blocks"])) for p in doc["pages"])
    ref = " ".join(words(b) for b in _reference_bodies())
    assert mine == ref
    assert sum(1 for c in mine if "؀" <= c <= "ۿ") > 7000


def test_star_components_are_extracted_where_patterns_repeat():
    cov = coverage(load_guide("star_method_guide")["pages"])
    for t in ("example", "question_rows", "checklist", "keep_in_mind", "apex_take", "important", "panel",
              "worksheet", "story_bank", "comparison_strip", "chapter_kicker", "kicker", "title"):
        assert cov["by_type"].get(t, 0) >= 1, t
    assert cov["typed_pct"] >= 75


def test_engine_stylesheet_is_the_approved_one_without_font_faces():
    css = (STYLES_DIR / "engine.css").read_text(encoding="utf-8")
    body = css.split("*/\n", 1)[1]
    approved = re.sub(r"@font-face\{[^}]*\}\n?", "", ra.read_member("templates/apex-document/apex-document.css")
                      .decode("utf-8"))
    assert body == approved
    star_local = BeautifulSoup(ra.read_member(SOURCE).decode("utf-8"), "html.parser").find("style").string
    assert (STYLES_DIR / "star_method_guide.css").read_text(encoding="utf-8").endswith(star_local)


# ------------------------------------------------------------------ RTL / bidi engine

@pytest.mark.parametrize("text, runs", [
    ("عندك Host Family ودعم", ["Host Family"]),                                 # English words inside Arabic
    ("الـSTAR مش قاعدة", ["STAR"]),                                             # acronym glued to the Arabic article
    ("في الـInterviews. مش مطلوب", ["Interviews"]),                             # trailing period stays Arabic-side
    ("قول: Situation, Task, Action", ["Situation, Task, Action"]),              # comma-separated inline STAR labels
    ("اكتب حوالي 300 كلمة", []),                                                # Latin digits alone are not a run
    ('قالي "I changed how we divided the work." وبس', ["I changed how we divided the work"]),   # quoted sentence
    ("لو الـEssay فيه $94,050 مثلًا", ["Essay", "$94,050"]),                    # money
])
def test_isolate_text_matches_the_engine_rules(text, runs):
    assert [s for s, latin in isolate_text(text) if latin] == runs
    assert "".join(s for s, _ in isolate_text(text)) == text                    # nothing is added or lost


def test_pure_arabic_or_pure_english_text_is_untouched():
    assert isolate_text("كله عربي من غير أي إنجليزي") == [("كله عربي من غير أي إنجليزي", False)]
    assert isolate_text("Applications & Interviews Guide") == [("Applications & Interviews Guide", False)]


def test_auto_isolate_skips_already_isolated_or_ltr_elements_and_keeps_text_nodes_apart():
    soup = BeautifulSoup('<div class="page-body"><p>شوف الـLeadership. كده</p><p class="latin">عربي Mixed</p>'
                         '<span class="inline-en">x عربي Word</span><div dir="ltr">نص Text</div>'
                         '<h2>عنوان Mixed Heading هنا</h2></div>', "html.parser")
    n = auto_isolate(soup.div)
    out = str(soup)
    assert n == 2
    assert "<bdi>Leadership</bdi>.<!---->" in out                               # "." stays its own text node
    assert "<bdi>Mixed Heading</bdi>" in out
    assert "عربي Mixed" in out and "x عربي Word" in out and "نص Text" in out    # skipped


def test_explicit_bidi_helpers_emit_engine_markup():
    assert inline_en("Context") == '<span class="inline-en">Context</span>'
    assert number("20") == '<span class="number">20</span>'
    assert ltr_line("THE MYTH") == '<div class="ltr">THE MYTH</div>'
    assert ltr_line("Quote", align_start=True) == '<div class="ltr align-start">Quote</div>'


# ------------------------------------------------------------------ separation

def test_star_production_render_is_refused_without_brand(tmp_path):
    from apex_one.document.editorial.render import build_guide_html

    with pytest.raises(ProductionBrandUnavailable):
        build_guide_html("star_method_guide", tmp_path, profile=get_profile("A4"), mode=RenderMode.PRODUCTION)


# ------------------------------------------------------------------ editorial QA profile (draft)

def test_editorial_qa_profile_is_a_draft_and_inactive():
    prof = yaml.safe_load((REPO_ROOT / "config" / "editorial_qa_profile.yaml").read_text(encoding="utf-8"))
    assert prof["status"] == "draft" and prof["active"] is False
    for path in ("apex_one/qa/deterministic.py", "apex_one/qa/brand/__init__.py"):
        assert "qa.editorial" not in (REPO_ROOT / path).read_text(encoding="utf-8"), path   # legacy QA untouched
    # since 2026-12-21 (release integration, REPORT_ONLY) the job pipeline imports only the evidence guard, which
    # returns nothing for a legacy job; the rules themselves (evaluate / findings) never run in the legacy pipeline
    runner = (REPO_ROOT / "apex_one/core/governor/runner.py").read_text(encoding="utf-8")
    assert [ln.strip() for ln in runner.splitlines() if "qa.editorial" in ln] == [
        "from apex_one.qa.editorial.report import editorial_qa_problems"]
    assert prof["operating_mode"] == "REPORT_ONLY"
    legacy = yaml.safe_load((REPO_ROOT / "config" / "apex_brand.yaml").read_text(encoding="utf-8"))
    assert legacy["invariants"]["forbidden"]["gradients"] is True                         # legacy rule unchanged
    assert legacy["invariants"]["forbidden"]["max_card_like_boxes_per_page"] == 2


def test_editorial_qa_profile_flags_real_violations():
    from apex_one.qa.editorial import evaluate

    bad = [{"index": 1, "colors": ["rgb(200, 167, 90)", "rgb(18, 38, 77)"],
            "gradients": ["linear-gradient(90deg, rgb(18, 38, 77) 0%, rgb(255, 204, 0) 100%)"],
            "radii": [{"cls": "card", "radius": "12px", "w": 300, "h": 120}, {"cls": "dot", "radius": "50%", "w": 44,
                                                                              "h": 44}],
            "shadows": ["rgba(0, 0, 0, 0.3) 0px 4px 12px 0px"], "smallBody": [{"cls": "body", "size": "12px"}],
            "cards": 30, "panels": 1}]
    geo = {"sheets": [{"index": 1, "footers": [{}], "robots": [{}, {}], "overflowing": [{"cls": "x"}]}]}
    checks = {i.check for i in evaluate(bad, geo, {"Helvetica": {"custom": False}}, REF_FONTS)}
    assert checks == {"editorial.colors", "editorial.gradients", "editorial.radius", "editorial.shadow",
                      "editorial.body_text", "editorial.card_density", "editorial.page_integrity", "editorial.fonts"}


# ------------------------------------------------------------------ rendered STAR (Chromium)

@pytest.fixture(scope="module")
def letter(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("star_method_guide", tmp_path_factory.mktemp("star-letter"), profile_id="LETTER")


@pytest.fixture(scope="module")
def a4(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_guide

    return render_reference_guide("star_method_guide", tmp_path_factory.mktemp("star-a4"), profile_id="A4")


def _chrome_checks(res, profile_id, n=38):
    """Template-engine chrome on every page: numbering, one footer/robot/watermark, header, page isolation."""
    import pymupdf

    g = res.geometry
    assert len(g["sheets"]) == n and g["allFooters"] == g["allRobots"] == n
    sheets = [s["sheet"] for s in g["sheets"]]
    for k, sh in enumerate(g["sheets"]):
        s = sh["sheet"]
        assert [p["text"] for p in sh["pageNumbers"]] == [f"{k + 1:02d} / {n:02d}"]
        assert len(sh["footers"]) == len(sh["robots"]) == len(sh["watermarks"]) == 1
        assert len(sh["headers"]) == (0 if k == 0 else 1)                       # running header on pages 2..n
        for box in (sh["footers"][0], sh["robots"][0], sh["pageNumbers"][0]):
            assert s["x"] - 0.5 <= box["x"] and box["r"] <= s["r"] + 0.5 and s["y"] - 0.5 <= box["y"]
            assert box["b"] <= s["b"] + 0.5
            for j, other in enumerate(sheets):
                if j != k:
                    assert box["b"] <= other["y"] + 0.5 or box["y"] >= other["b"] - 0.5
        assert sh["overflowing"] == []
    doc = pymupdf.open(str(res.pdf_path))
    assert doc.page_count == n
    pp = get_profile(profile_id)
    for p in doc:
        assert pp.matches_pdf_page(p.rect.width, p.rect.height)
        h = p.rect.height
        w = p.rect.width            # robot glow fragments: small images on the page's vertical axis (the dome)
        centred = [i["bbox"] for i in p.get_image_info() if i["width"] < 120 and i["height"] < 70
                   and abs((i["bbox"][0] + i["bbox"][2]) / 2 - w / 2) < 12]
        assert [b for b in centred if b[1] > h - 70]                             # the robot is at the page bottom
        assert not [b for b in centred if b[3] < 120]                            # no robot fragment at a page top
        assert not [d for d in p.get_drawings() if d["rect"].y1 < 120 and d["rect"].width > p.rect.width * 0.9
                    and d["rect"].height > 5]                                   # no footer band at a page top


@requires_browser
@pytest.mark.browser
def test_star_letter_chrome_fonts_and_integrity(letter):
    import pymupdf

    _chrome_checks(letter, "LETTER")
    assert letter.blocked_requests == []
    assert sorted(letter.fonts_loaded) == ["DejaVu Sans:400", "DejaVu Sans:700", "Noto Naskh Arabic:400 700"]
    assert set(letter.rendered_fonts) == REF_FONTS and all(r["custom"] for r in letter.rendered_fonts.values())
    doc, ref = pymupdf.open(str(letter.pdf_path)), pymupdf.open(str(STAR_PDF))
    assert "".join(p.get_text() for p in doc) == "".join(p.get_text() for p in ref)  # Type3 Arabic stays extractable
    fonts = {(f[3].split("+")[-1], f[2]) for p in doc for f in p.get_fonts(full=True)}
    assert fonts == {("DejaVuSans", "Type0"), ("DejaVuSans-Bold", "Type0"), ("", "Type3")}


@requires_browser
@pytest.mark.browser
def test_star_letter_matches_the_approved_pdf(letter, tmp_path):
    from apex_one.document.editorial.visual_diff import compare_pdfs

    rep = compare_pdfs(STAR_PDF, letter.pdf_path, dpi=100, diff_dir=tmp_path / "diff")
    assert rep.pages_ref == rep.pages_cand == 38
    assert rep.fonts_ref == rep.fonts_cand and rep.images_ref == rep.images_cand
    for page, text in zip(rep.pages, rep.text):
        assert page.changed_pct_t32 <= MAX_CHANGED_PCT, page
        assert text.text_equal and text.line_breaks_equal and text.max_shift_px <= 0.5, (page.page, text)


@requires_browser
@pytest.mark.browser
def test_star_negative_control_catches_a_changed_word(tmp_path):
    from apex_one.document.editorial.render import build_guide_html, render_html_to_pdf
    from apex_one.document.editorial.visual_diff import compare_pdfs

    doc = copy.deepcopy(load_guide("star_method_guide"))
    title = next(b for b in doc["pages"][6]["blocks"] if b["type"] == "title")       # page 7
    title["html"] = title["html"].replace("Situation", "Situations")
    html = build_guide_html("star_method_guide", tmp_path, profile=get_profile("LETTER"), mode=RenderMode.REFERENCE,
                            doc=doc)
    r = render_html_to_pdf(html, tmp_path / "bad.pdf", get_profile("LETTER"), method="zoom", mode=RenderMode.REFERENCE)
    rep = compare_pdfs(STAR_PDF, r.pdf_path, dpi=100)
    changed = [p.page for p in rep.pages if p.changed_pct_t32 > MAX_CHANGED_PCT]
    assert changed == [7] and not rep.text[6].text_equal


@requires_browser
@pytest.mark.browser
def test_python_bidi_equals_the_engine_javascript_on_every_page(letter, tmp_path):
    """Run the approved HTML with its own JS (offline) and compare every page body with the compiled one."""
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    with zipfile.ZipFile(REPO_ROOT / "references" / "00-claude-design-project" / "project.zip") as z:
        for m in z.namelist():
            if m.startswith(("documents/star-method/", "templates/apex-document/")):
                z.extract(m, tmp_path)
    exe = find_chromium()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        pg.goto((tmp_path / SOURCE).resolve().as_uri())
        pg.wait_for_function("document.querySelectorAll('.page[data-apex-built]').length === 38")
        engine = pg.evaluate("[...document.querySelectorAll('.page .page-body')].map(b => b.outerHTML)")
        b.close()
    mine = [str(x).replace(' data-ed-body=""', "") for x in
            BeautifulSoup(letter.html_path.read_text(encoding="utf-8"), "html.parser").select(".page .page-body")]
    assert len(engine) == len(mine) == 38
    for i, (a, c) in enumerate(zip(engine, mine), 1):
        assert equivalent(a, c), f"page {i}: {first_difference(a, c)}"


@requires_browser
@pytest.mark.browser
def test_star_a4_reflow_geometry(a4):
    _chrome_checks(a4, "A4")
    assert set(a4.rendered_fonts) == REF_FONTS
    scale = get_profile("A4").render_scale
    fs_body = float(re.search(r"--fs-body:([\d.]+)px", (STYLES_DIR / "engine.css").read_text()).group(1))
    assert fs_body == 15 and fs_body * scale >= 14                              # body prints >= 14 px on A4
    for pg in a4.style_audit:
        assert pg["smallBody"] == []                                             # no .body/.body-sm under 14 px


@requires_browser
@pytest.mark.browser
def test_editorial_qa_profile_passes_the_approved_designs(letter, a4):
    from apex_one.qa.editorial import evaluate

    for res in (letter, a4):
        assert evaluate(res.style_audit, res.geometry, res.rendered_fonts, REF_FONTS) == []
    assert max(p["cards"] for p in letter.style_audit) > 2                       # legacy limit would reject STAR
    assert len({g for p in letter.style_audit for g in p["gradients"]}) >= 5      # legacy "no gradients" would reject


@requires_browser
@pytest.mark.browser
def test_text_integrity_on_the_approved_reference(letter, a4):
    """The approved mixed Arabic / English text of STAR has no text-integrity finding (Letter = A4)."""
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    expected = []
    rule = load_profile()["rules"]["text_integrity"]
    for res in (letter, a4):
        assert sum(p["chars"] for p in res.text_integrity) > 1000
        found = text_integrity_findings(res.text_integrity, rule)
        assert sorted((f["page"], f["measured"]["signal"], f["severity"]) for f in found) == expected
