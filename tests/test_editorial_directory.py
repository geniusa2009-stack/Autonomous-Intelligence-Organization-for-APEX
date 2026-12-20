"""Page profiles, editorial tokens, the data-driven Directory, robot/footer safety, reference-vs-production separation,
and visual regression of the coded Directory against the approved reference PDF (references/01-directory)."""

import html
import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml

from apex_one.document.page_profiles import (PageProfileError, get_profile, load_profiles, parse_profiles,
                                             production_profile)
from apex_one.document.editorial.directory import CONTENT_DIR, DirectoryContent, load_directory, paginate
from apex_one.document.editorial.modes import ProductionBrandUnavailable, RenderMode, render_mode_problems
from apex_one.document.editorial.tokens import EditorialTokenError, load_tokens, parse_tokens
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser

REF = REPO_ROOT / "references"
DIRECTORY_PDF = REF / "01-directory" / "reference.pdf"
SOURCE = "Global Scholarships - Schools Directory-print.dc.html"
# visual-regression tolerance: share of pixels (per page, 100 dpi) differing by more than 32/255. Never updated
# automatically; measured 0.0 (docs/design-system/PAGE_PROFILE_SPIKE.md). Tightened 2026-12-20 from 0.05: a one-line
# date change measures only 0.038 % (Berea negative control).
MAX_CHANGED_PCT = 0.005


def _reference_entries() -> list[tuple[int, str, int, str | None]]:
    """(number, name, name font size, expansion) straight from the approved reference source in the archive."""
    with zipfile.ZipFile(REF / "00-claude-design-project" / "project.zip") as z:
        src = z.read(SOURCE).decode("utf-8")
    out = []
    for m in re.finditer(r'letter-spacing:\.12em;color:#7d8593">(\d+)</div>.*?font-size:(\d+)px[^>]*text-wrap:balance">'
                         r'(.*?)</div>(?:\s*<div style="[^"]*color:#4a505a[^"]*">(.*?)</div>)?', src, re.S):
        out.append((int(m.group(1)), html.unescape(m.group(3)), int(m.group(2)),
                    html.unescape(m.group(4)) if m.group(4) else None))
    return out


# ------------------------------------------------------------------ page profiles

def test_profiles_are_validated_and_a4_is_the_production_default():
    profiles = load_profiles()
    assert set(profiles) == {"A4", "LETTER"}
    a4, letter = profiles["A4"], profiles["LETTER"]
    assert get_profile().id == "A4" and production_profile().id == "A4"
    assert a4.paper_mm == (210.0, 297.0) and letter.paper_mm == (215.9, 279.4)
    assert a4.viewport_px == (794, 1123)                       # the legacy renderer's viewport, unchanged
    assert a4.design_canvas_px == (816, 1154) and letter.design_canvas_px == (816, 1056)
    assert abs(a4.render_scale - 0.97267) < 1e-6 and letter.render_scale == 1.0
    assert round(a4.aspect_ratio, 4) == 1.4143 and round(letter.aspect_ratio, 4) == 1.2941
    assert a4.content_height_px() == 970 and letter.content_height_px() == 872
    with pytest.raises(PageProfileError):
        production_profile("LETTER")                            # needs an explicit, approved request
    assert production_profile("LETTER", approved_request=True).id == "LETTER"
    with pytest.raises(PageProfileError):
        get_profile("A3")


@pytest.mark.parametrize("mutate, needle", [
    (lambda d: d["profiles"]["A4"].__setitem__("render_scale", 1.0), "render_scale"),
    (lambda d: d["profiles"]["A4"].__setitem__("css_px", [800, 1122.5197]), "css_px"),
    (lambda d: d["profiles"]["A4"].__setitem__("design_canvas_px", [816, 1300]), "design canvas height"),
    (lambda d: d["profiles"]["A4"].__setitem__("viewport_px", [790, 1123]), "viewport_px"),
    (lambda d: d.__setitem__("default_profile", "LETTER"), "default_profile"),
    (lambda d: d["profiles"].__setitem__("A5", d["profiles"]["A4"]), "unknown page profile"),
])
def test_profile_validation_rejects_inconsistent_config(mutate, needle):
    doc = yaml.safe_load((REPO_ROOT / "config" / "page_profiles.yaml").read_text(encoding="utf-8"))
    mutate(doc)
    with pytest.raises(PageProfileError, match=needle):
        parse_profiles(doc)


def test_legacy_css_is_still_exactly_a4():
    from apex_one.design.genome import load_genome
    from apex_one.document.compiler.styles import base_css

    css = base_css(load_genome())
    assert "@page{size:A4;margin:0}" in css
    assert ".page{position:relative;width:210mm;height:297mm;overflow:hidden;" in css


def test_print_qa_checks_the_requested_profile():
    from apex_one.qa.print import check_pdf

    letter_pdf = REF / "02-star-guide" / "reference.pdf"
    issues, _ = check_pdf(letter_pdf, 38, [], profile=get_profile("LETTER"))
    assert not [i for i in issues if i.check == "print.page_dimensions"]
    issues, _ = check_pdf(letter_pdf, 38, [])                                        # default: A4
    assert [i for i in issues if i.check == "print.page_dimensions" and "non-A4" in i.message]
    issues, _ = check_pdf(DIRECTORY_PDF, 4, [])
    assert not [i for i in issues if i.check == "print.page_dimensions"]


# ------------------------------------------------------------------ editorial tokens

def test_editorial_tokens_are_reference_palette_only_and_separate_from_legacy():
    t = load_tokens()
    for name, hexv in {"navy": "#12264D", "navy_mid": "#142A5C", "navy_deep": "#0B1838", "navy_ink": "#070F26",
                       "silver": "#A7ADB6", "silver_light": "#C4C6CA", "silver_mid": "#8B929D",
                       "text_primary": "#3A3F47", "text_secondary": "#7D8593", "border": "#E4E6EA",
                       "surface_muted": "#F3F5F8", "white": "#FFFFFF"}.items():
        assert t.colors[name] == hexv
    css = t.css_variables().lower()
    assert "#c8a75a" not in css and "#b2452f" not in css
    legacy = yaml.safe_load((REPO_ROOT / "config" / "apex_brand.yaml").read_text(encoding="utf-8"))
    assert legacy["invariants"]["palette"]["signal"] == "#C8A75A"         # legacy genome untouched
    doc = yaml.safe_load((REPO_ROOT / "config" / "editorial_tokens.yaml").read_text(encoding="utf-8"))
    doc["colors"]["accent"] = "#C8A75A"
    with pytest.raises(EditorialTokenError, match="outside the navy/silver/white"):
        parse_tokens(doc)
    doc = yaml.safe_load((REPO_ROOT / "config" / "editorial_tokens.yaml").read_text(encoding="utf-8"))
    doc["gradients"]["warm"] = "linear-gradient(90deg,#12264d 0%,#ffcc00 100%)"
    with pytest.raises(EditorialTokenError, match="gradients.warm"):
        parse_tokens(doc)


# ------------------------------------------------------------------ directory content and pagination

def test_directory_content_matches_the_approved_reference_exactly():
    content = load_directory()
    ref = _reference_entries()
    assert len(content.entries) == 47 == len(ref)
    assert [n for n, *_ in ref] == list(range(1, 48))
    assert [e.name for e in content.entries] == [r[1] for r in ref]                 # same order, same text
    assert [e.expansion for e in content.entries] == [r[3] for r in ref]
    assert len({e.name for e in content.entries}) == 47                            # no duplicates


def test_long_and_acronym_names_keep_the_approved_type_sizing():
    content = load_directory()
    approved = {name: size for _, name, size, _ in _reference_entries()}
    for e in content.entries:
        assert (26 if e.style == "acronym" else 20) == approved[e.name], e.name
    assert {e.name for e in content.entries if e.style == "acronym"} == {"UWC", "ALA", "FLEX", "HMC", "ASSIST", "YES",
                                                                         "AFS"}


def test_pagination_is_four_pages_with_correct_ranges_and_no_split():
    pages = paginate(load_directory(), load_tokens())
    assert [(p.first, p.last) for p in pages] == [(1, 10), (11, 24), (25, 38), (39, 47)]
    flat = [e.name for p in pages for e in p.entries]
    assert flat == [e.name for e in load_directory().entries]                       # every entry once, in order


def test_duplicate_entries_are_rejected():
    raw = yaml.safe_load((CONTENT_DIR / "global_scholarships_directory.yaml").read_text(encoding="utf-8"))
    raw["entries"].append({"name": "uwc"})
    with pytest.raises(ValueError, match="duplicate"):
        DirectoryContent.model_validate(raw)


# ------------------------------------------------------------------ reference vs production separation

def test_production_mode_refuses_without_validated_brand(tmp_path):
    from apex_one.document.editorial.render import build_directory_html

    with pytest.raises(ProductionBrandUnavailable, match="BRAND_ASSETS_VALIDATED = NO"):
        build_directory_html(tmp_path, profile=get_profile("A4"), method="zoom", mode=RenderMode.PRODUCTION)
    assert not (tmp_path / "assets").exists() and not (tmp_path / "directory.html").exists()


def _job_dir(tmp_path: Path, html_text: str, pdf: Path | None) -> Path:
    job = tmp_path / "job"
    job.mkdir(parents=True)
    (job / "final.html").write_text(html_text, encoding="utf-8")
    if pdf:
        shutil.copy(pdf, job / "final.pdf")
    return job


def test_reference_marked_artifacts_can_never_be_released(tmp_path):
    from apex_one.release import approval_binding_problems, export_final

    job = _job_dir(tmp_path, '<html><head><meta name="apex-render-mode" content="reference"></head></html>', None)
    assert render_mode_problems(job)
    (job / "job.json").write_text(json.dumps({"status": "FINAL"}), encoding="utf-8")
    (job / "human_approval.json").write_text(json.dumps({"decision": "APPROVED"}), encoding="utf-8")
    probs = approval_binding_problems(job)
    assert any("REFERENCE mode" in p for p in probs)
    with pytest.raises(RuntimeError, match="REFERENCE mode"):
        export_final(job, tmp_path / "out.zip")
    clean = _job_dir(tmp_path / "c", "<html><head><title>x</title></head></html>", None)
    assert render_mode_problems(clean) == []


# ------------------------------------------------------------------ rendered Directory (Chromium)

@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    from apex_one.document.editorial.render import render_reference_directory

    out = tmp_path_factory.mktemp("directory")
    brand_dir = REPO_ROOT / "assets" / "apex"
    before = sorted(p.name for p in brand_dir.glob("*")) if brand_dir.exists() else None
    res = render_reference_directory(out, profile_id="A4", method="zoom")
    after = sorted(p.name for p in brand_dir.glob("*")) if brand_dir.exists() else None
    return res, out, (before, after)


@requires_browser
@pytest.mark.browser
def test_directory_pdf_structure_fonts_and_text(rendered):
    import pymupdf

    res, out, _ = rendered
    assert res.blocked_requests == []                                              # offline
    assert sorted(res.fonts_loaded) == ["APEX Ref DejaVu Sans:400", "APEX Ref DejaVu Sans:700"]
    doc = pymupdf.open(str(res.pdf_path))
    assert doc.page_count == 4
    assert all(get_profile("A4").matches_pdf_page(p.rect.width, p.rect.height) for p in doc)
    fonts = {f[3].split("+")[-1] for p in doc for f in p.get_fonts(full=True)}
    assert fonts == {"DejaVuSans", "DejaVuSans-Bold"}                              # no fallback font in the PDF
    text = " ".join(p.get_text() for p in doc)
    for e in load_directory().entries:
        assert " ".join(e.name.split()) in " ".join(text.split()), e.name          # selectable text
    for p in doc:   # no image covers the page: the page itself is vector
        assert not [i for i in p.get_image_info() if i["width"] >= 1500 and i["height"] >= 2000]


@requires_browser
@pytest.mark.browser
def test_directory_geometry_every_entry_once_no_overflow_no_split(rendered):
    res, _, _ = rendered
    g = res.geometry
    assert len(g["sheets"]) == 4
    seen = []
    for sh in g["sheets"]:
        assert sh["overflowing"] == [] and sh["clipped"] == []
        assert sh["bodyScroll"]["sh"] <= sh["bodyScroll"]["ch"] and sh["bodyScroll"]["sw"] <= sh["bodyScroll"]["cw"]
        body, sheet = sh["body"], sh["sheet"]
        for e in sh["entries"]:
            seen.append(e["n"])
            assert body["y"] - 0.5 <= e["y"] and e["b"] <= body["b"] + 0.5, e   # inside the content area
            assert sheet["y"] <= e["y"] and e["b"] <= sheet["b"], e             # never split across sheets
        r = sh["range"]
        assert (r["first"], r["last"], r["total"]) == (sh["entries"][0]["n"], sh["entries"][-1]["n"], 47)
    assert seen == list(range(1, 48))


@requires_browser
@pytest.mark.browser
def test_every_page_has_exactly_one_footer_and_robot_inside_it(rendered):
    """The historical failure (ApexDocument.pdf): the footer/robot spilled to the top of the next page."""
    import pymupdf

    res, _, _ = rendered
    g = res.geometry
    assert g["allFooters"] == g["allRobots"] == len(g["sheets"]) == 4
    sheets = [s["sheet"] for s in g["sheets"]]
    for k, sh in enumerate(g["sheets"]):
        s = sh["sheet"]
        assert len(sh["footers"]) == 1 and len(sh["robots"]) == 1
        for box in (sh["footers"][0], sh["robots"][0]):
            assert s["x"] - 0.5 <= box["x"] and box["r"] <= s["r"] + 0.5
            assert s["y"] - 0.5 <= box["y"] and box["b"] <= s["b"] + 0.5         # fully inside the owning page
            for j, other in enumerate(sheets):                                 # no overlap with any other page
                if j != k:
                    assert box["b"] <= other["y"] + 0.5 or box["y"] >= other["b"] - 0.5
        assert abs(sh["footers"][0]["b"] - s["b"]) <= 0.6                       # anchored to the page bottom
    # and in the printed PDF: every robot/footer image sits in the bottom band, nothing at a page top
    doc = pymupdf.open(str(res.pdf_path))
    for p in doc:
        h = p.rect.height
        small = [i["bbox"] for i in p.get_image_info() if i["width"] < 120 and i["height"] < 70
                 and i["bbox"][1] > 40]                          # robot glow fragments (header brand is at y < 50)
        assert small and all(b[1] > h - 70 for b in small)
        top = [d for d in p.get_drawings() if d["rect"].y1 < 120 and d["rect"].width > p.rect.width * 0.9
               and d["rect"].height > 5]
        assert top == []                                         # no footer band fragment at the top of a page


@requires_browser
@pytest.mark.browser
def test_reference_render_is_stamped_and_never_touches_the_brand(rendered):
    from apex_one.document.editorial.modes import html_mode, pdf_mode
    from apex_one.lab.blockers import probe_brand_valid

    res, out, (before, after) = rendered
    assert pdf_mode(res.pdf_path) == "reference"
    assert html_mode(res.html_path.read_text(encoding="utf-8")) == "reference"
    assert before == after                                       # nothing written to the production brand directory
    ok, _ = probe_brand_valid()
    assert ok is False                                           # BRAND_ASSETS_VALIDATED stays NO
    jd = out / "job"
    jd.mkdir(exist_ok=True)
    shutil.copy(res.pdf_path, jd / "final.pdf")                  # the PDF stamp alone is enough to block release
    assert any("final.pdf" in p for p in render_mode_problems(jd))


@requires_browser
@pytest.mark.browser
def test_directory_matches_the_approved_pdf(rendered, tmp_path):
    from apex_one.document.editorial.visual_diff import compare_pdfs

    res, _, _ = rendered
    rep = compare_pdfs(DIRECTORY_PDF, res.pdf_path, dpi=100, diff_dir=tmp_path / "diff")
    assert rep.pages_ref == rep.pages_cand == 4
    assert rep.fonts_ref == rep.fonts_cand
    for page, text in zip(rep.pages, rep.text):
        assert page.changed_pct_t32 <= MAX_CHANGED_PCT, page
        assert text.text_equal and text.line_breaks_equal and text.max_shift_px <= 0.5, text
    assert len(list((tmp_path / "diff").glob("*-diff.png"))) == 4


@requires_browser
@pytest.mark.browser
def test_negative_control_a_real_change_is_caught(tmp_path):
    from apex_one.document.editorial.render import build_directory_html, render_html_to_pdf
    from apex_one.document.editorial.visual_diff import compare_pdfs

    content = load_directory()
    entries = list(content.entries)
    entries[2], entries[3] = entries[3], entries[2]                # swap entries 03 and 04
    bad = content.model_copy(update={"entries": entries})
    html_path = build_directory_html(tmp_path, profile=get_profile("A4"), method="zoom", mode=RenderMode.REFERENCE,
                                     content=bad)
    r = render_html_to_pdf(html_path, tmp_path / "bad.pdf", get_profile("A4"), method="zoom",
                           mode=RenderMode.REFERENCE)
    rep = compare_pdfs(DIRECTORY_PDF, r.pdf_path, dpi=100)
    assert rep.pages[0].changed_pct_t32 > MAX_CHANGED_PCT and not rep.text[0].text_equal
    assert all(p.changed_pct_t32 <= MAX_CHANGED_PCT for p in rep.pages[1:])        # only page 1 changed


@requires_browser
@pytest.mark.browser
def test_missing_font_fails_loudly_instead_of_falling_back(tmp_path):
    from apex_one.document.editorial.render import FontLoadError, build_directory_html, render_html_to_pdf

    html_path = build_directory_html(tmp_path, profile=get_profile("A4"), method="zoom", mode=RenderMode.REFERENCE)
    (tmp_path / "fonts" / "DejaVuSans-Bold.ttf").unlink()
    with pytest.raises(FontLoadError):
        render_html_to_pdf(html_path, tmp_path / "x.pdf", get_profile("A4"), method="zoom", mode=RenderMode.REFERENCE)
    assert not (tmp_path / "x.pdf").exists()
