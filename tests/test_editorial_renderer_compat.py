"""Editorial PDFs in other PDF engines (docs/design-system/EDITORIAL_QA_RELEASE.md, "Renderer compatibility").

- Silver text: approved reproductions keep the engine's gradient text byte for byte; every new (COHERENT) document
  prints solid palette silver, so no text sits in a soft mask (which Apple PDFKit truncates into boxes).
- The renderer_compatibility check: covered, missing, clipped and hidden text and missing or unexpected graphics are
  found; anti-aliasing, sub-pixel shifts, faint shadows and gradient interpolation are not.
- Its report is deterministic, and is evidence: missing or changed, the candidate's QA is stale."""

import json
import re
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import yaml

from apex_one.compute.hardware import find_chromium
from apex_one.document.editorial import pdf_safe
from apex_one.document.editorial.candidate import build_candidate
from apex_one.document.editorial.guide_document import STYLES_DIR
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.pdf_safe import SILVER_ON_NAVY, SILVER_ON_WHITE, pdf_safe_silver
from apex_one.document.editorial.render import build_docpage_html, build_guide_html
from apex_one.document.editorial.text_layout import TextLayout
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from apex_one.qa.editorial import renderer_compat as C
from apex_one.qa.editorial import report as R
from apex_one.settings import REPO_ROOT
from tests.conftest import requires_browser

pytestmark = requires_browser

CONTENT = REPO_ROOT / "apex_one" / "document" / "editorial" / "content"
CANDIDATES = REPO_ROOT / "artifacts" / "candidates"                   # real opportunities: local only, never committed
HAS_PDFKIT = C.sys.platform == "darwin" and C.OSASCRIPT.exists()
needs_pdfkit = pytest.mark.skipif(not HAS_PDFKIT, reason="Apple PDFKit needs macOS")
CLIP = re.compile(r"background-clip:\s*text")
GUIDES = ("star_method_guide", "berea_guide", "berea_brief", "engine_demo")
DOCPAGES = ("tgs_spotlight", "flex_global")


# ------------------------------------------------------------------------------------------ silver text: the rewrite

def test_gradient_text_becomes_solid_palette_silver():
    html = ('<style>.a{font-size:9px;background-image:var(--grad-silver-ink);-webkit-background-clip:text;'
            'background-clip:text;color:transparent}.a--light{background-image:var(--grad-silver-text)}</style>'
            '<b style="color:var(--x);background-image:linear-gradient(100deg,#c4c6ca 0%,#f4f6fa 38%);'
            '-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;margin:0">$65</b>')
    out = pdf_safe_silver(html)
    assert not CLIP.search(out) and "transparent" not in out and "$65</b>" in out
    assert f".a{{font-size:9px;background-image:none!important;color:{SILVER_ON_WHITE}}}" in out
    assert f".a--light{{background-image:none!important;color:{SILVER_ON_NAVY}}}" in out        # a modifier class
    assert f'<b style="margin:0;background-image:none!important;color:{SILVER_ON_NAVY}">' in out
    assert pdf_safe_silver(out) == out


def test_other_gradients_and_images_are_not_touched():
    for keep in ('<i style="background:linear-gradient(90deg,#12264d 0%,#1c3766 100%);color:#fff">',
                 '<i style="background-image:linear-gradient(rgba(1,2,3,.05) 1px,transparent 1px)">',
                 '<i style="background-image:url(&quot;data:a;b,text&quot;);color:transparent">',
                 "<style>.x{background-color:#fff;color:red}</style><p>background-clip:text</p>"):
        assert pdf_safe_silver(keep) == keep
    # an opaque gradient hides the colour under it; the two layers together print as a form group PDFKit misplaces
    assert pdf_safe_silver('<i style="background-image:var(--grad-silver-fill)">') == \
        '<i style="background-image:var(--grad-silver-fill);background-color:transparent">'


def test_the_two_silvers_are_existing_palette_colours_and_not_gold():
    engine = (STYLES_DIR / "engine.css").read_text(encoding="utf-8")
    assert f"--text-on-navy-soft:{SILVER_ON_NAVY};" in engine and f"--apex-silver-mid:{SILVER_ON_WHITE};" in engine
    for h in (SILVER_ON_NAVY, SILVER_ON_WHITE):
        r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
        assert r <= g <= b and h not in load_tokens().forbidden_colors                      # cool grey, never warm


# --------------------------------------------------------------------------- silver text: legacy / COHERENT boundary

@pytest.mark.parametrize("name", GUIDES + DOCPAGES)
def test_approved_references_keep_gradient_text_and_new_documents_do_not(tmp_path, name):
    build = build_docpage_html if name in DOCPAGES else build_guide_html
    kw = {"profile": get_profile("LETTER"), "mode": RenderMode.REFERENCE}
    approved = build(name, tmp_path / "a", **kw).read_text(encoding="utf-8")
    new = build(name, tmp_path / "n", text_layout=TextLayout.COHERENT, **kw).read_text(encoding="utf-8")
    assert CLIP.search(approved) and pdf_safe.SILVER_ON_NAVY + ";background" not in approved
    assert not CLIP.search(new) and "text-fill-color" not in new and "--grad-silver-text)" not in new


def test_no_document_is_named_in_the_fix_or_the_check():
    src = "".join(Path(m.__file__).read_text(encoding="utf-8") for m in (pdf_safe, C)).lower()
    for word in ("exeter", "phillips", "afs", "berea", "flex global", "page-01", "2027–2028"):
        assert word not in src, word


# ------------------------------------------------------------------------------------ controls: synthetic pages
BASE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>@page{size:816px 1056px;margin:0}
html,body{margin:0;background:#fff}.page{position:relative;width:816px;height:1056px;overflow:hidden;background:#fff;
font-family:Helvetica,Arial,sans-serif;color:#3a3f47}.page>*{position:absolute;left:72px}h1{top:80px;margin:0;font-size:36px;color:#12264d}
.big{top:150px;font-size:84px;font-weight:700;line-height:1;color:#8b929d}p{top:280px;width:672px;margin:0;font-size:15px;line-height:1.9}
.bar{top:420px;width:672px;height:52px;border-radius:4px;background:linear-gradient(90deg,#12264d,#1c3766);color:#fff;line-height:52px}
.chip{top:500px;width:332px;height:54px;border-radius:4px;background:linear-gradient(180deg,#f4f6fa 0%,#d9dee7 48%,#b6bdca 55%,#e6e9ef 100%)}
.icon{top:600px;width:60px;height:60px;border-radius:50%;background:#12264d}.small{top:700px;font-size:10px;color:#7d8593}
__CSS__</style></head><body><section class="page" data-ed-sheet><h1>Application deadline</h1><div class="big">2027-2028</div>
<p>Applicants submit two essays of 200-500 words, four recommendations and official transcripts before
<span class="w">January</span> and the interview must be completed by the same day.</p>
<div class="bar">&nbsp; Financial aid</div><div class="chip"></div><div class="icon"></div>
<div class="small">Source: official page</div>__HTML__</section></body></html>"""

NEGATIVE = {      # name: (css, extra html, the finding it must raise)
    "text covered by a box of the text's own colour": ("", '<div style="top:150px;width:460px;height:84px;background:#8b929d"></div>', "text_obscured"),
    "one word of a paragraph covered": (".w{background:#3a3f47}", "", "text_obscured"),
    "large filled box over text": ("", '<div style="top:270px;width:672px;height:110px;background:#0b1838"></div>', "text_obscured"),
    "missing heading": ("h1{display:none}", "", "text_missing"),
    "hidden text (zero alpha)": ("h1{color:transparent}", "", "text_missing"),
    "hidden text (white on white)": (".big{color:#fff}", "", "text_missing"),
    "half a text line clipped": ("h1{clip-path:inset(0 0 50% 0)}", "", "text_clipped"),
    "end of a line clipped": (".big{clip-path:inset(0 40% 0 0)}", "", "text_clipped"),
    "missing graphic": (".icon{display:none}", "", "missing_graphic"),
    "unexpected filled region": ("", '<div style="top:800px;width:200px;height:80px;background:#a7adb6"></div>', "unexpected_fill"),
    "text and background inverted": (".bar{background:#fff;color:#12264d}", "", "text_obscured"),
    "metallic fill flattened": (".chip{background:linear-gradient(180deg,#f4f6fa,#f4f6fa)}", "", "divergence"),
}
LEGITIMATE = {
    "the same page": "",
    "fractional glyph positions": ".page>*{transform:translate(.4px,.35px)}",
    "different glyph rasterisation": "*{text-rendering:geometricPrecision;font-kerning:none;-webkit-font-smoothing:antialiased}",
    "slightly heavier glyph edges": "p,.small{-webkit-text-stroke:.15px currentColor}",
    "faint shadow": ".chip,.bar{box-shadow:0 1px 3px rgba(18,38,77,.12)}",
    "small gradient difference": ".chip{background:linear-gradient(180deg,#f2f4f8 0%,#d3d8e1 47%,#bcc3d0 56%,#e9ecf2 100%)}",
    "hairline": ".icon{outline:.5px solid #a7adb6}.big{border-top:.5px solid #7d8593}",
}
RENDERER_IDS = ["mupdf", pytest.param("pdfkit", marks=needs_pdfkit)]


def _page(css: str = "", html: str = "") -> str:
    return BASE.replace("__CSS__", css).replace("__HTML__", html)


@pytest.fixture(scope="module")
def controls(tmp_path_factory):
    """The clean page's Chromium baseline, and one PDF whose pages are the clean page with one change each."""
    from playwright.sync_api import sync_playwright

    d = tmp_path_factory.mktemp("controls")
    (d / "clean.html").write_text(_page(), encoding="utf-8")
    cases = {**{k: _page(v[0], v[1]) for k, v in NEGATIVE.items()}, **{k: _page(v) for k, v in LEGITIMATE.items()}}
    exe = find_chromium()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        for i, html in enumerate(cases.values()):
            pg.set_content(html)
            pg.pdf(path=str(d / f"{i}.pdf"), print_background=True, prefer_css_page_size=True)
        b.close()
    import pymupdf

    allp = pymupdf.open()
    for i in range(len(cases)):
        with pymupdf.open(str(d / f"{i}.pdf")) as one:
            assert one.page_count == 1
            allp.insert_pdf(one)
    allp.save(str(d / "all.pdf"))
    base = C.chromium_baseline(d / "clean.html", (816, 1056))[0]
    return base, list(cases), {n: C.RENDERERS[n](d / "all.pdf")[0] for n in ("mupdf", *(["pdfkit"] * HAS_PDFKIT))}


def _result(controls, renderer: str, case: str) -> dict:
    base, names, rasters = controls
    return C.compare_page(base["raster"], rasters[renderer][names.index(case)], base["texts"])


@pytest.mark.parametrize("renderer", RENDERER_IDS)
@pytest.mark.parametrize("case", NEGATIVE)
def test_negative_controls_are_caught(controls, renderer, case):
    kinds = {f["kind"] for f in _result(controls, renderer, case)["findings"]}
    assert NEGATIVE[case][2] in kinds, (case, kinds)


@pytest.mark.parametrize("renderer", RENDERER_IDS)
@pytest.mark.parametrize("case", LEGITIMATE)
def test_legitimate_renderer_differences_are_tolerated(controls, renderer, case):
    r = _result(controls, renderer, case)
    assert r["findings"] == [], case
    assert r["metrics"]["worst_text_window_loss"] < 0.5 * C.WINDOW_LOSS, r["metrics"]          # a real margin
    assert r["metrics"]["pixels_differing_pct"] > 0                                    # a raw pixel test would fire


def test_one_covered_word_is_found_although_the_page_barely_changes(controls):
    r = _result(controls, "mupdf", "one word of a paragraph covered")
    clean = _result(controls, "mupdf", "the same page")
    assert r["metrics"]["pixels_differing_pct"] - clean["metrics"]["pixels_differing_pct"] < 0.5
    f = next(f for f in r["findings"] if f["kind"] == "text_obscured")
    assert f["text"] == "January" and 40 < f["box"][2] < 80


def test_page_count_and_page_size_differences_are_serious(controls):
    base, _, rasters = controls
    clean = rasters["mupdf"][len(NEGATIVE)]
    rep = C._compare_document([base, base], [clean], {"name": "x"})
    assert rep["serious_findings"][-1]["severity"] == "critical" and "1 PDF pages, 2" in rep["serious_findings"][-1]["detail"]
    assert C.compare_page(base["raster"], clean[:1000], base["texts"])["findings"][0]["kind"] == "divergence"
    assert C.compare_page(base["raster"], np.pad(clean, ((0, 1), (0, 1)), mode="edge"), base["texts"])["findings"] == []


# ------------------------------------------------------------------------------------------------ the PDFKit defects

def _new_doc(tmp: Path, name: str = "engine_demo") -> Path:
    p = tmp / "new.yaml"
    p.write_bytes((CONTENT / f"{name}.yaml").read_bytes() + b"\n# a new document\n")
    return p


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """The Engine Demo as the approved reproduction and as a new document, through the whole candidate flow."""
    t = tmp_path_factory.mktemp("pair")
    build_candidate(CONTENT / "engine_demo.yaml", t / "approved")
    build_candidate(_new_doc(t), t / "new")
    return t / "approved", t / "new"


def _full(d: Path) -> dict:
    return json.loads((d / "qa" / R.COMPAT_NAME).read_text(encoding="utf-8"))


def _rep(d: Path) -> dict:
    return json.loads((d / R.REPORT_NAME).read_text(encoding="utf-8"))


def test_new_documents_have_no_soft_mask_and_keep_the_text_selectable(pair):
    import pymupdf

    approved, new = pair
    assert _full(approved)["pdf_soft_masks"] > 0 and _full(new)["pdf_soft_masks"] == 0
    chars = [Counter(re.sub(r"\s+", "", "".join(p.get_text() for p in pymupdf.open(str(d / "final.pdf"))))) for d in pair]
    # nothing is lost; the approved PDF only holds its gradient text a second time, as mask glyphs
    assert not chars[1] - chars[0] and "".join((chars[0] - chars[1]).elements())
    page1 = pymupdf.open(str(new / "final.pdf"))[0].get_text()
    assert "2030–2031" in page1                                                  # the cover year: real, selectable text
    assert [json.loads((d / "candidate.json").read_text())["silver_text"] for d in pair] == ["approved gradient",
                                                                                            "solid (PDF-safe)"]


@needs_pdfkit
def test_pdfkit_boxes_are_reported_for_the_approved_engine_and_gone_for_new_documents(pair):
    approved, new = (_full(d) for d in pair)
    by = {c["renderer"]["name"]: c for c in approved["comparisons"]}
    assert by["pdfkit"]["differing_pages"] == [1, 8, 10] and by["mupdf"]["differing_pages"] == []
    assert {f["scope"] for f in C.merged_findings(approved)} == {"renderer_specific"}
    assert all(c["status"] == "CHECKED" and c["serious_findings"] == [] for c in new["comparisons"])


@needs_pdfkit
def test_gradient_over_a_colour_with_rounded_corners_is_repaired(tmp_path):
    """Second PDFKit defect: two background layers with a radius print as a form group with a misplaced gradient."""
    from playwright.sync_api import sync_playwright

    css = ('.m{top:760.2px;width:332px;height:54.4px;background:#fff;border:1px solid #fff;border-radius:4px;box-sizing:border-box}'
           '.m--s{border-color:transparent;background-image:linear-gradient(180deg,#f4f6fa 0%,#d9dee7 48%,#b6bdca 55%,#e6e9ef 100%)}')
    raw = _page(css, '<div class="m m--s"></div>')
    found = {}
    exe = find_chromium()
    for name, html in (("raw", raw), ("safe", pdf_safe_silver(raw))):
        h = tmp_path / f"{name}.html"
        h.write_text(html, encoding="utf-8")
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            pg = b.new_page()
            pg.goto(h.as_uri())
            pg.pdf(path=str(tmp_path / f"{name}.pdf"), print_background=True, prefer_css_page_size=True)
            b.close()
        rep = C.build_compat_report(h, tmp_path / f"{name}.pdf", (816, 1056))
        found[name] = [(f["kind"], f["renderers"]) for f in C.merged_findings(rep)]
    assert found["raw"] and all(f == ("divergence", ["pdfkit"]) for f in found["raw"]) and found["safe"] == []


# ------------------------------------------------------------------------------------------------- report and evidence

def test_report_is_complete_deterministic_and_carries_no_path_or_time(pair, tmp_path):
    _, new = pair
    rep = _full(new)
    assert rep["schema"] == C.SCHEMA and rep["digest"] == C.digest(rep)
    assert C.build_compat_report(new / "final.html", new / "final.pdf", (816, 1056)) == rep
    build_candidate(_new_doc(tmp_path), tmp_path / "again")               # another render of the same content
    assert _full(tmp_path / "again")["digest"] == rep["digest"]
    assert R.strip_per_render(_rep(tmp_path / "again")) == R.strip_per_render(_rep(new))
    raw = json.dumps(rep)
    assert not re.search(r"/Users/|/home/|/Volumes/|/private/|/tmp|\d\d:\d\d|sha256", raw)
    for c in rep["comparisons"]:
        if c["status"] == "CHECKED":
            assert c["renderer"]["version"] and c["pages_checked"] == 10 == len(c["pages"])
            assert {"page", "classification", "pixels_differing_pct", "worst_text_window_loss"} <= set(c["pages"][0])


def test_section_in_the_qa_report_and_summary(pair):
    approved, new = pair
    for d in pair:
        s = _rep(d)["renderer_compatibility"]
        assert s["report_digest"] == _full(d)["digest"] and s["baseline_renderer"]["name"] == "chromium"
        assert [c["renderer"]["name"] for c in s["comparisons"]] == ["pdfkit", "mupdf"]
        assert "- PDF in mupdf" in (d / R.SUMMARY_NAME).read_text(encoding="utf-8")
    assert _rep(new)["summary"]["result"] == "PASS"


@needs_pdfkit
def test_the_rule_is_report_only_even_in_blocking_mode(tmp_path, pair):
    found = [f for f in _rep(pair[0])["findings"] if f["rule"] == "renderer_compatibility"]
    assert {f["severity"] for f in found} >= {"critical"} and not any(f["would_block_in_blocking_mode"] for f in found)
    dec = build_candidate(CONTENT / "engine_demo.yaml", tmp_path / "b", qa_mode=R.QAMode.BLOCKING)
    rep = _rep(tmp_path / "b")
    assert rep["summary"]["counts"]["critical"] and rep["disposition"]["blocks_release"] is False
    assert dec["editorial_qa"]["blocking"] is False and R.configured_mode() == R.QAMode.REPORT_ONLY


def test_missing_or_changed_compatibility_report_makes_the_evidence_stale(pair, tmp_path):
    d = tmp_path / "c"
    shutil.copytree(pair[1], d)
    assert R.verify_evidence(d)["status"] == "VALID"
    p = d / "qa" / R.COMPAT_NAME
    good = p.read_text(encoding="utf-8")
    rep = json.loads(good)
    rep["comparisons"][0]["pages_checked"] = 9
    p.write_text(json.dumps(rep), encoding="utf-8")                                              # edited
    assert "changed after QA" in R.verify_evidence(d)["reasons"][0]
    rep["digest"] = C.digest(rep)
    p.write_text(json.dumps(rep), encoding="utf-8")                                  # edited and signed again
    assert R.verify_evidence(d)["status"] == "STALE"
    p.write_text("[]", encoding="utf-8")
    assert "malformed" in R.verify_evidence(d)["reasons"][0]
    p.unlink()
    assert R.verify_evidence(d)["reasons"] == [f"qa/{R.COMPAT_NAME} is missing"]
    assert R.editorial_qa_problems(d)[0].startswith("editorial QA evidence STALE")
    p.write_text(good, encoding="utf-8")
    assert R.verify_evidence(d)["status"] == "VALID"


def test_without_pdfkit_the_rule_is_reported_as_not_evaluated(tmp_path, monkeypatch):
    def gone(_):
        raise C.RendererUnavailable("PDFKit needs macOS")

    monkeypatch.setitem(C.RENDERERS, "pdfkit", gone)
    build_candidate(_new_doc(tmp_path), tmp_path / "c")
    rep = _rep(tmp_path / "c")
    assert rep["qa"]["rules_not_evaluated"]["renderer_compatibility"] == "PDFKit was not available: PDFKit needs macOS"
    assert "renderer_compatibility" not in {r["rule"] for r in rep["qa"]["rules_evaluated"]}
    assert [c["status"] for c in rep["renderer_compatibility"]["comparisons"]] == ["UNAVAILABLE", "CHECKED"]
    assert R.verify_evidence(tmp_path / "c")["status"] == "VALID"


def test_profile_and_module_agree_on_severities():
    rule = yaml.safe_load(R.profile_path().read_text(encoding="utf-8"))["rules"]["renderer_compatibility"]
    assert rule["signals"] == C.SEVERITY and set(rule["thresholds"]) == set(C.SEVERITY)
    assert rule["operating_mode"] == "REPORT_ONLY"


# ------------------------------------------------------------------------------------- the two real opportunities

@pytest.mark.parametrize("name, pages, must_show", [
    ("phillips-exeter-2027-2028", 18, {1: "2027–2028", 6: "$0", 14: "$65", 18: "Aid"}),
    ("afs-global-stem-2027", 14, {1: "2027", 7: "Full Scholarship", 14: "مشكلة"})])
def test_real_opportunities_are_the_same_in_every_renderer(tmp_path, name, pages, must_show):
    src = CANDIDATES / f"{name}.yaml"
    if not src.exists():
        pytest.skip("real-opportunity content is local only")
    build_candidate(src, tmp_path / "c")
    full = _full(tmp_path / "c")
    assert full["pdf_soft_masks"] == 0
    for c in full["comparisons"]:
        if c["status"] == "CHECKED":
            assert c["pages_checked"] == pages and c["serious_findings"] == [], c["renderer"]
    boxes = C.chromium_baseline(tmp_path / "c" / "final.html", (816, 1056))
    for page, text in must_show.items():
        assert any(text in t["text"] for t in boxes[page - 1]["texts"]), (page, text)
    assert _rep(tmp_path / "c")["measurements"]["text_integrity"]["issues_by_signal"]["token_order"] == 0
