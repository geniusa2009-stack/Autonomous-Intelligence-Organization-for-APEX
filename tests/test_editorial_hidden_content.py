"""Content silently cut off inside a box (2026-12-26, found by the Culver Batten candidate, KNOWN_ISSUES 48).

On an overfull page, boxes with `overflow:hidden` were squeezed below their content height and hid their last lines,
so the page never overflowed and QA said PASS. New (COHERENT) documents no longer squeeze them, so the page
overflows visibly to QA; and text cut by any clipping box is a finding of its own, in every document."""

import json
from pathlib import Path

import pytest
import yaml

from apex_one.document.editorial.candidate import build_candidate
from apex_one.document.editorial.guide_document import COHERENT_CSS, CONTENT_DIR
from apex_one.document.editorial.render import GEOMETRY_JS
from apex_one.qa.editorial import report as R
from tests.conftest import requires_browser

pytestmark = [requires_browser, pytest.mark.browser]

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
.page{position:relative;width:816px;height:1056px;overflow:hidden}
.page-body{position:absolute;inset:60px 72px;display:flex;flex-direction:column;font:16px/24px sans-serif}
.box{overflow:hidden;border:1px solid #ccd}.free{overflow:visible}
%s</style></head><body><section class="page" data-ed-sheet="1"><div class="page-body" data-ed-body>%s</div>
</section></body></html>"""
ROWS = "".join(f"<p>row {i}</p>" for i in range(6))


def _measure(cases: dict[str, tuple[str, str]]) -> dict[str, dict]:
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium

    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=str(find_chromium()))
        for name, (css, body) in cases.items():
            pg = b.new_page()
            pg.set_content(PAGE % (css, body))
            out[name] = pg.evaluate(GEOMETRY_JS)["sheets"][0]
            pg.close()
        b.close()
    return out


@pytest.fixture(scope="module")
def measured():
    tall = f'<div class="box">{ROWS}</div><div style="flex:none;height:860px">fixed</div>'
    return _measure({
        "squeezed": ("", tall),
        "not_squeezed": (COHERENT_CSS, tall),
        "fixed_height": ("", f'<div class="box" style="height:70px;flex:none">{ROWS}</div>'),
        "too_wide": ("", '<div class="box" style="width:80px;white-space:nowrap">one very long unbroken line</div>'),
        "nested": ("", f'<div class="box" style="height:70px;flex:none"><div><div>{ROWS}</div></div></div>'),
        "fits": ("", f'<div class="box">{ROWS}</div>'),
        "decoration": ("", '<div class="box" style="position:relative;height:60px">text'
                           '<i style="position:absolute;top:30px;width:90px;height:90px;background:#dde"></i></div>'),
        "decorative_text": ("", '<div class="box" style="position:relative;height:40px">text'
                                '<b aria-hidden="true" style="position:absolute;top:20px;font-size:90px">7</b></div>'),
        "invisible": ("", '<div class="box" style="height:24px;flex:none">text<p style="visibility:hidden">x</p></div>')})


@pytest.mark.parametrize("case", ["squeezed", "fixed_height", "too_wide", "nested"])
def test_text_cut_by_a_clipping_box_is_measured(measured, case):
    assert measured[case]["overflowing"] == []            # the page itself looks fine: this was the blind spot
    hidden = measured[case]["hiddenText"]
    assert hidden and max(h["px"] for h in hidden) > 2 and all(h["text"] and h["box"] for h in hidden)


@pytest.mark.parametrize("case", ["fits", "decoration", "decorative_text", "invisible"])
def test_legitimate_clipping_is_not_reported(measured, case):
    assert measured[case]["hiddenText"] == []


def test_new_documents_overflow_instead_of_hiding(measured):
    assert measured["not_squeezed"]["overflowing"] and measured["not_squeezed"]["hiddenText"] == []


@pytest.mark.parametrize("name", ["star_method_guide", "berea_guide", "berea_brief", "engine_demo"])
def test_only_new_documents_get_the_rule(name):
    from apex_one.document.editorial.guide_document import compose_guide, load_guide
    from apex_one.document.editorial.modes import RenderMode
    from apex_one.document.editorial.text_layout import TextLayout
    from apex_one.document.editorial.tokens import load_tokens
    from apex_one.document.page_profiles import get_profile

    def html(layout):
        return compose_guide(load_guide(name), load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE,
                             logo_src="logo.png", text_layout=layout)
    assert COHERENT_CSS.strip() not in html(None) and COHERENT_CSS.strip() in html(TextLayout.COHERENT)


def _overfull(tmp: Path) -> Path:
    """A new document whose second page holds a facts grid that is taller than the space left for it."""
    doc = yaml.safe_load((CONTENT_DIR / "engine_demo.yaml").read_text(encoding="utf-8"))
    row = {"label": "Label", "value": "Value", "classes": ["span-3"]}
    doc["pages"][1]["blocks"] = [{"type": "facts", "items": [dict(row) for _ in range(16)]}]
    p = tmp / "overfull.yaml"
    p.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


def test_overfull_candidate_is_a_critical_finding_and_still_never_blocks(tmp_path):
    out = tmp_path / "cand"
    build_candidate(_overfull(tmp_path), out)
    rep = json.loads((out / R.REPORT_NAME).read_text(encoding="utf-8"))
    found = [f for f in rep["findings"] if f["rule"].endswith("page_integrity")]
    assert found and {f["page"] for f in found} == {"page-02"} and {f["severity"] for f in found} == {"critical"}
    assert rep["measurements"]["geometry"]["overflow_pages"] == [2] and rep["summary"]["result"] == "FAIL"
    assert rep["qa"]["mode"] == "REPORT_ONLY" and rep["disposition"]["blocks_release"] is False


def test_hidden_text_alone_is_a_page_integrity_finding():
    from apex_one.qa.editorial import findings

    sheet = {"index": 6, "footers": [{}], "robots": [{}], "overflowing": [],
             "hiddenText": [{"box": "facts", "px": 8.6, "text": "last row"}]}
    prof, _ = R.load_profile_file()
    found = findings([], {"sheets": [sheet]}, {}, set(), profile=prof)
    assert [(f["page"], f["severity"]) for f in found] == [("page-06", "critical")]
    assert findings([], {"sheets": [{**sheet, "hiddenText": []}]}, {}, set(), profile=prof) == []
