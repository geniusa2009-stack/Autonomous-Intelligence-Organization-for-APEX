"""Mixed-script text integrity (2026-12-21, after the first independent real-opportunity run, AFS Global STEM
Academies 2027, drew "São Paulo" as "PauloãS o" and split mixed Arabic / English list rows into columns while every
editorial QA rule passed).

- Unicode Latin detection in the bidi isolation (accented Latin words stay one run; Arabic is never Latin).
- The COHERENT text layout: a flex / grid row keeps its inline text as ONE item; approved-reference reproductions
  keep the approved engine's output (APPROVED_ENGINE) byte for byte.
- The `text_integrity` QA rule (text_integrity.js): negative controls it must catch, and legitimate bidi content it
  must not flag."""

import copy
import re

import pytest
from bs4 import BeautifulSoup, NavigableString, Tag

from apex_one.document.editorial.bidi import (LATIN_LETTER, ROW_TEXT_CLASS, TextLayout, coalesce_row_text,
                                              isolate_text, row_container_selectors)
from apex_one.document.editorial.guide_document import STYLES_DIR, compose_guide, load_guide
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.text_layout import APPROVED_ARCHIVE, text_layout_for
from apex_one.document.editorial.tokens import load_tokens
from apex_one.document.page_profiles import get_profile
from tests.conftest import requires_browser

GUIDE_REFERENCES = ("star_method_guide", "berea_guide", "berea_brief", "engine_demo")


# ------------------------------------------------------------------------------------------- Unicode Latin detection

@pytest.mark.parametrize("ch", list("AzßãéñçøåœŁĐŞţ") + ["ǅ", "ẞ", "ḁ"])
def test_latin_script_letters_are_latin(ch):
    assert LATIN_LETTER.fullmatch(ch)


@pytest.mark.parametrize("ch", list("بتثجحخدذرزسشصضطظعغفقكلمنهويىةءآأإؤئ") + ["ـ", "٣", "۴", "α", "Ж", "5", "\u0301",
                                                                                  "\u064e", "%", "$"])
def test_arabic_digits_marks_and_other_scripts_are_not_latin_letters(ch):
    assert not LATIN_LETTER.fullmatch(ch)


@pytest.mark.parametrize("text,runs", [
    ("قدم على Program جديد", ["Program"]),                                         # plain ASCII word (unchanged)
    ("السفر إلى São Paulo, Brazil", ["São Paulo, Brazil"]),                         # accented word, one run
    ("في México و résumé و café و naïve.", ["México", "résumé", "café", "naïve"]),  # accented words; "." outside
    ("اتعلم في São Paulo.", ["São Paulo"]),                                          # accented word + punctuation
    ("رحلة São Paulo: يوليو", ["São Paulo"]),                                        # ":" stays on the Arabic side
    ("رحلة São Paulo، البرازيل", ["São Paulo"]),                                     # Arabic comma outside the run
    ("السفر 19 June–16 July 2027 إلى São Paulo", ["June–16 July 2027", "São Paulo"]),  # dates next to accents
    ("الموعد 10/01/2027 في Ciudad de México 2027", ["Ciudad de México 2027"]),       # number after accented word
    ("كلمة re\u0301sume\u0301 هنا", ["re\u0301sume\u0301"]),                         # decomposed accents (NFD)
    # the engine rule (unchanged): continuation words may contain parentheses, so ")" joins the run
    ("منحة (AFS Intercultural Programs) بنسبة 100%", ["AFS Intercultural Programs)"]),
    ("التكلفة $1,500 للمرحلة لـ Grade 10", ["$1,500", "Grade 10"]),                  # currency (needs a letter)
])
def test_isolate_text_keeps_accented_latin_words_whole(text, runs):
    segs = isolate_text(text)
    assert [s for s, latin in segs if latin] == runs
    assert "".join(s for s, _ in segs) == text              # nothing added, lost, normalised or reordered


@pytest.mark.parametrize("text,engine,coherent", [
    ("رسوم الشنط (Excessive Baggage Fees).", ["Excessive Baggage Fees)"], ["Excessive Baggage Fees"]),
    ("منحة من AFS Programs (بنسبة 100%) قبل", ["AFS Programs ("], ["AFS Programs", "100%"]),
    ("منحة (AFS Programs) بنسبة", ["AFS Programs)"], ["AFS Programs"]),
    ("في Ciudad de México (CDMX) كده", ["Ciudad de México (CDMX)"], ["Ciudad de México (CDMX)"]),   # paired: kept
    ("اسأل (AFS Egypt) و Brazil (Rio) هنا", ["AFS Egypt)", "Brazil (Rio)"], ["AFS Egypt", "Brazil (Rio)"]),
])
def test_coherent_runs_never_take_half_of_a_bracket_pair(text, engine, coherent):
    assert [s for s, latin in isolate_text(text) if latin] == engine                  # approved engine: unchanged
    segs = isolate_text(text, coherent=True)
    assert [s for s, latin in segs if latin] == coherent
    assert "".join(s for s, _ in segs) == text


def test_arabic_with_marks_and_digits_is_never_isolated():
    for text in ("مُدَرِّسٌ في القاهرة", "الموعد ١٠ يناير ٢٠٢٧", "نسبة ٥٠٪ فقط"):
        assert isolate_text(text) == [(text, False)]


# ------------------------------------------------------------------------- semantic left-to-right tokens (COHERENT)

TOKENS = ["15–17.5", "3-4", "2027–2028", "2027–28", "2026 – 2027", "1 September 2009", "19–25 June", "September 1, 2009",
          "10:30 AM", "9–11 am", "18:00 GMT", "80%", "12.5 %", "70–80%", "80%+", "$1,000", "€250", "250 €", "3,000 EGP",
          "$1,000–$2,000", "2027-02-12", "1,000+", "3D", "10th"]


@pytest.mark.parametrize("token", TOKENS)
@pytest.mark.parametrize("before,after", [("السن ", " سنة"), ("", " بعد النص"), ("قبل النص ", ""), ("الـ", "، وبعدين"),
                                          ("كلام (", ") كمان"), ("آخر ", ".")])
def test_semantic_token_is_one_isolated_run(token, before, after):
    text = before + token + after
    segs = isolate_text(text, coherent=True)
    assert [s for s, ltr in segs if ltr] == [token]
    assert "".join(s for s, _ in segs) == text                      # exact source text, exact surrounding order


@pytest.mark.parametrize("text", [
    "عندنا 12 دولة", "في 2027 بس", "حوالي 1,000 طالب", "معدل 3.5 من 4", "يوم 10/01/2027 الصبح", "الساعة 10:30 الصبح",
    "دعم 24/7 طول السنة", "من 13 مارس لـ13 يونيو 2027", "من ١٥–١٧ سنة", "نسبة ٨٠٪ منهم", "عام 2026 – 12 دولة شاركت",
    "عندي 4 - 5 حاجات", "كلام من غير أرقام"])
def test_normal_numbers_in_arabic_are_not_isolated(text):
    assert isolate_text(text, coherent=True) == [(text, False)]


@pytest.mark.parametrize("text,runs", [
    ("تاريخ ميلادي بين 1 September 2009 و1 April 2012.", ["1 September 2009", "1 April 2012"]),   # AFS page 13
    ("الـ4 Forms مرفوعين", ["Forms"]),                              # a count and a word: not one value
    ("برنامج AFS 2027–2028 في 12 دولة", ["AFS 2027–2028"]),         # a token inside a Latin run stays in it
    ("طباعة 3D وشبكة 5G", ["3D", "5G"]),                            # the engine drew "D3"
])
def test_tokens_and_latin_runs_compose(text, runs):
    assert [s for s, ltr in isolate_text(text, coherent=True) if ltr] == runs


def test_tokens_in_text_without_arabic():
    """A value alone in its element is isolated; a longer phrase already orders itself and must not be cut up."""
    assert isolate_text("15–17.5", coherent=True) == [("", False), ("15–17.5", True), ("", False)]
    for text in ("1 September 2009 → 1 April 2012", "Open until 1 September 2009", "12", "2027"):
        assert isolate_text(text, coherent=True) == [(text, False)]


def test_the_approved_engine_never_sees_semantic_tokens():
    for token in ("15–17.5", "2027–2028", "80%", "$1,000", "€250"):
        assert isolate_text(f"نص {token} نص") == [(f"نص {token} نص", False)]
    assert [s for s, ltr in isolate_text("يوم 1 September 2009") if ltr] == ["September 2009"]


# --------------------------------------------------------------------------------------- COHERENT text layout (DOM)

ROWS = ('<div class="covered">'
        '<div class="covered__item"><span class="num">01</span>السفر إلى São Paulo, Brazil لمدة 4 أسابيع.</div>'
        '<div class="covered__item"><span class="num">02</span>Full Tuition للجزء الأونلاين (12 أسبوع)</div>'
        '<div class="covered__item"><span class="num">03</span>كل حاجة عربي من غير إنجليزي</div>'
        '</div><div class="extras">'
        '<div class="extras__item">منحة من AFS Intercultural Programs (بنسبة 100%) قبل 10 January 2027، '
        'بقيمة $1,500.</div>'
        '<div class="extras__item">التقديم من 16 November 2026 لحد 10 January 2027</div>'
        '</div>'
        '<div style="display:flex;gap:8px"><span style="flex:none;width:5px;height:5px">•</span>'
        'تذاكر الطيران بين البيت والـTerm</div>')


def _doc(html: str, *, source: dict | None = None) -> dict:
    return {"schema_version": 1,
            "source": source if source is not None else {"kind": "test-fixture"},
            "document": {"title": "Text integrity fixture", "program_name": "Fixture", "running_header": "Fixture",
                         "lang": "ar", "dir": "rtl", "stylesheet": None},
            "pages": [{"variant": "content-page", "dir": "rtl", "label": "Fixture",
                       "blocks": [{"type": "markup", "html": html}]}]}


def _compose(doc: dict, layout: TextLayout | None = None) -> BeautifulSoup:
    html = compose_guide(doc, load_tokens(), get_profile("LETTER"), mode=RenderMode.REFERENCE,
                         logo_src="assets/reference-logo.png", text_layout=layout)
    return BeautifulSoup(html, "html.parser")


def _source_text(html: str) -> str:
    return BeautifulSoup(html, "html.parser").get_text()


def test_coherent_rows_keep_one_text_item_with_isolation_inside():
    soup = _compose(_doc(ROWS))                                    # no approved provenance: COHERENT
    rows = soup.select(".covered__item, .extras__item") + soup.select('div[style^="display:flex"]')
    assert len(rows) == 6
    for row in rows:
        texts = [c for c in row.children if (type(c) is NavigableString and c.strip()) or
                 (isinstance(c, Tag) and c.name != "span")]
        assert len(texts) <= 1, row                                # at most one text item per row
    first = soup.select_one(".covered__item")
    kids = [c for c in first.children if isinstance(c, Tag)]
    assert [k.get("class") for k in kids] == [["num"], [ROW_TEXT_CLASS]]   # the badge keeps its own item
    text = kids[1]
    assert [b.get_text() for b in text.find_all("bdi")] == ["São Paulo, Brazil"]
    assert text.get_text() == "السفر إلى São Paulo, Brazil لمدة 4 أسابيع."   # punctuation stays in the row text
    extra = soup.select_one(".extras__item")
    assert [b.get_text() for b in extra.select(f"span.{ROW_TEXT_CLASS} bdi")] == [
        "AFS Intercultural Programs", "100%", "10 January 2027", "$1,500"]
    bullet = soup.select('div[style^="display:flex"]')[-1]
    assert [c.name for c in bullet.children if isinstance(c, Tag)] == ["span", "span"]
    assert bullet.find("span").get("style", "").startswith("flex:none")   # a box-styled bullet is a layout part
    assert soup.select_one(".covered__item:nth-of-type(3)").find("span", class_=ROW_TEXT_CLASS) is None  # Arabic only


def test_coherent_layout_never_changes_the_text():
    for layout in (TextLayout.COHERENT, TextLayout.APPROVED_ENGINE):
        assert _compose(_doc(ROWS), layout).select_one(".page-body").get_text() == _source_text(ROWS)


def test_approved_engine_layout_reproduces_the_approved_engine_rows():
    soup = _compose(_doc(ROWS), TextLayout.APPROVED_ENGINE)
    assert not soup.select(f".{ROW_TEXT_CLASS}")
    first = soup.select_one(".covered__item")
    assert [type(c).__name__ for c in first.children][:4] == ["Tag", "NavigableString", "Tag", "NavigableString"]


def test_text_layout_comes_from_approved_provenance_only():
    for name in GUIDE_REFERENCES:
        assert text_layout_for(load_guide(name)) == TextLayout.APPROVED_ENGINE, name
    assert text_layout_for(_doc("")) == TextLayout.COHERENT
    assert text_layout_for({"source": {"kind": "real-opportunity", "provider": "AFS"}}) == TextLayout.COHERENT
    assert text_layout_for({"source": {"archive": APPROVED_ARCHIVE}}) == TextLayout.COHERENT   # no sha / reference
    assert text_layout_for({}) == TextLayout.COHERENT


def test_token_runs_state_their_direction():
    soup = _compose(_doc('<p>السن 15–17.5 سنة</p><p>شوف Program جديد</p>'))
    assert [str(b) for b in soup.select(".page-body bdi")] == ['<bdi dir="ltr">15–17.5</bdi>', "<bdi>Program</bdi>"]


def test_only_committed_reference_content_keeps_the_approved_layout_as_a_candidate():
    """A new document is often started from a copy of a reference YAML and inherits its `source` block: it is still a
    new document."""
    from apex_one.document.editorial.candidate import candidate_text_layout
    from apex_one.document.editorial.guide_document import CONTENT_DIR

    for name in GUIDE_REFERENCES:
        raw = (CONTENT_DIR / f"{name}.yaml").read_bytes()
        assert candidate_text_layout(raw, load_guide(name)) == TextLayout.APPROVED_ENGINE, name
        assert candidate_text_layout(raw + b"\n# edited copy\n", load_guide(name)) == TextLayout.COHERENT, name
    assert candidate_text_layout(b"id: new", _doc("")) == TextLayout.COHERENT


def test_references_differ_in_coherent_only_by_row_wrapping_and_tokens(monkeypatch):
    """With semantic tokens and the PDF-safe silver off (tests/test_editorial_renderer_compat.py), COHERENT would only WRAP the approved Berea 2027 Brief's split rows (its own source
    defect); everything else compiles to the approved output. The reproductions themselves stay approved."""
    from apex_one.document.editorial import bidi, guide_document

    monkeypatch.setattr(bidi, "_token_spans", lambda text: [])
    monkeypatch.setattr(guide_document, "pdf_safe_silver", lambda html: html)
    monkeypatch.setattr(guide_document, "COHERENT_CSS", "")          # tests/test_editorial_hidden_content.py
    for name in GUIDE_REFERENCES:
        doc = load_guide(name)
        approved = str(_compose(doc))
        coherent = _compose(doc, TextLayout.COHERENT)
        wrapped = coherent.select(f"span.{ROW_TEXT_CLASS}")
        for s in wrapped:
            s.unwrap()
        for b in coherent.select("bdi[dir=ltr]"):
            if b.get_text().startswith("$"):                        # "$2,000 a year": the run states its direction
                del b["dir"]
        assert str(coherent) == approved, name
        assert ROW_TEXT_CLASS not in approved
        assert len(wrapped) == (4 if name == "berea_brief" else 0), (name, len(wrapped))   # p7, p8, 2 x p11


def test_row_containers_come_from_display_flex_or_grid_rules():
    css = (STYLES_DIR / "engine.css").read_text(encoding="utf-8")
    sels = row_container_selectors(css)
    assert ".covered__item" in sels and ".extras__item" in sels
    assert row_container_selectors(".a::before{display:flex}.b > .c{display:grid}.d{display:block}"
                                   "@media print{.e{display:inline-flex}}") == (".b > .c", ".e")


def test_coalesce_wraps_only_rows_with_split_text():
    soup = BeautifulSoup('<div class="page-body">'
                         '<div class="r"><span class="tag">X</span>نص عربي فقط</div>'
                         '<div class="r"> <strong>كلمة</strong> و<bdi>Word</bdi>. </div>'
                         '<div class="r"><span class="chip">A</span><span class="chip">B</span></div>'
                         '<p>نص <bdi>Word</bdi> عادي</p></div>', "html.parser")
    assert coalesce_row_text(soup.div, (".r",)) == 1
    rows = soup.select(".r")
    assert rows[0].find("span", class_=ROW_TEXT_CLASS) is None
    assert str(rows[1]) == ('<div class="r"> <span class="ed-row-text"><strong>كلمة</strong> و<bdi>Word</bdi>. '
                            '</span></div>')
    assert soup.p.find("span", class_=ROW_TEXT_CLASS) is None      # not a row: untouched


# ---------------------------------------------------------------------- text_integrity QA: negative / legit controls

NEGATIVE = {
    # 1. a reversed accented Latin word (explicit override; the auto-isolation skips dir="ltr")
    "reversed_word": '<p class="body"><span dir="ltr" style="unicode-bidi:bidi-override;direction:rtl">'
                     'São Paulo</span> مدينة كبيرة</p>',
    # 1b. the exact markup the ASCII-only isolation produced for the AFS candidate
    "afs_split_word": '<p class="body">السفر إلى <bdi>S</bdi>ã<bdi>o Paulo</bdi>، البرازيل</p>',
    # 2. reordered mixed Arabic / English runs: an Arabic paragraph laid out left-to-right
    "reordered_runs": '<p class="body" dir="ltr">السفر إلى São Paulo ثم الرجوع إلى القاهرة</p>',
    # 2b. reordered runs: a reversed row
    "reversed_row": '<div class="body" style="display:flex;flex-direction:row-reverse;justify-content:flex-end">'
                    '<span>الجزء الأول من الجملة</span><span>&nbsp;ثم الجزء الثاني</span></div>',
    # 3. detached punctuation
    "detached_punct": '<p class="body">انتهى البرنامج<span style="margin-inline-start:48px">.</span> وبعدين</p>',
    # 3b. a bracket pair split across directions: the exact markup the engine rule produced for the AFS candidate
    "split_brackets": '<p class="body">رسوم الوزن الزيادة في الشنط (<bdi>Excessive Baggage Fees)</bdi>.</p>',
    # 3c. semantic tokens as the approved engine leaves them: the AFS age range and birth dates
    "reversed_range": '<p class="body">السن 15–17.5 سنة وقت بداية البرنامج</p>',
    "split_date": '<p class="body">تاريخ ميلادي بين 1 September 2009 وبعدين</p>',
    # 4. horizontally split list-row fragments (columns)
    "split_row": '<div class="body" style="display:flex;gap:14px;width:300px">السفر إلى <bdi>São Paulo, Brazil</bdi>'
                 ' لمدة أربعة أسابيع في صيف 2027 مع برنامج <bdi>AFS Global STEM Academies</bdi> الممول بالكامل</div>',
}
EXPECTED = {"reversed_word": ("word_order", "critical"), "afs_split_word": ("word_order", "critical"),
            "reordered_runs": ("run_order", "critical"), "reversed_row": ("run_order", "critical"),
            "detached_punct": ("detached_punctuation", "major"), "split_brackets": ("bracket_pair", "major"),
            "reversed_range": ("token_order", "major"), "split_date": ("token_order", "major"),
            "split_row": ("split_row", "major")}

LEGIT = ('<p class="body">السفر إلى São Paulo, Brazil في يوليو 2027 (لمدة 4 أسابيع) بتكلفة $1,500 أو 25% من المنحة. '
         'وكمان México، résumé، café، naïve و re\u0301sume\u0301.</p>'
         '<p class="body">المنحة من <bdi>AFS Intercultural Programs</bdi> (مصر)، والتقديم من 16 November 2026 '
         'لحد 10 January 2027 — يعني 55 يوم؛ والقرار يوم 2027-02-12.</p>'
         '<p class="body">منحة (AFS Intercultural Programs) بنسبة 100% من (Brazil) أو (Ciudad de México).</p>'
         '<p class="body">رسوم الوزن الزيادة في الشنط (Excessive Baggage Fees). أي ضرائب محلية (Local Tax '
         'Liabilities). «اقتباس» و[ملاحظة] و(ملاحظة تانية).</p>'
         '<p class="body">لو الـ<bdi>Host Family</bdi> عندهم <bdi>Rules</bdi> مختلفة، هتعمل إيه؟ «سؤال مهم».</p>'
         # adjacent blocks with no whitespace between them: a quote never belongs to the paragraph before it
         '<p class="body">الجملة اللي قبلها أطول بكتير من اللي بعدها وبتخلص عند آخر السطر</p><p class="body">"أنا" في '
         'كل حاجة.</p><p class="body">«عندي لحد 5… هبعت 4:58.»</p><p class="body">مش محتاج 100%.</p>'
         '<p class="body" dir="ltr" style="direction:ltr;text-align:left">AFS Egypt (مصر) runs the 2027 program.</p>'
         + ROWS)


def _render(tmp_path, html: str, layout: TextLayout):
    from apex_one.document.editorial.render import build_guide_html, render_html_to_pdf

    profile = get_profile("LETTER")
    page = build_guide_html("fixture", tmp_path, profile=profile, mode=RenderMode.REFERENCE, doc=_doc(html),
                            text_layout=layout)
    return render_html_to_pdf(page, tmp_path / "fixture.pdf", profile, method="zoom", mode=RenderMode.REFERENCE)


def _text_findings(res):
    from apex_one.qa.editorial import load_profile, text_integrity_findings

    return text_integrity_findings(res.text_integrity, load_profile()["rules"]["text_integrity"])


@requires_browser
@pytest.mark.browser
@pytest.mark.parametrize("case", sorted(NEGATIVE))
def test_text_integrity_catches_each_negative_control(case, tmp_path):
    # APPROVED_ENGINE: the fixture reaches Chromium as written (the COHERENT layout would repair case 4)
    found = _text_findings(_render(tmp_path, NEGATIVE[case], TextLayout.APPROVED_ENGINE))
    signal, severity = EXPECTED[case]
    hits = [f for f in found if f["measured"]["signal"] == signal]
    assert hits, (case, found)
    assert {f["severity"] for f in hits} == {severity}
    assert all(f["page"] == "page-01" and f["rule"] == "text_integrity" for f in hits)
    if case in ("reversed_word", "afs_split_word"):
        assert hits[0]["measured"]["text"] == "São" and hits[0]["measured"]["drawn"] != "São"
    if signal == "token_order":
        assert (hits[0]["measured"]["text"], hits[0]["measured"]["drawn"]) in {
            ("15–17.5", "17.5–15"), ("1 September 2009", "September 2009 1")}


TOKEN_PAGE = "".join(f'<p class="body">قبل {t} بعد، و(<strong>{t}</strong>) كمان.</p>' for t in TOKENS)
PLAIN_PAGE = ('<p class="body">عندنا 12 دولة في 2027، وحوالي 1,000 طالب بمعدل 3.5 من 4 يوم 10/01/2027 الساعة 10:30، '
              'ودعم 24/7 من 13 مارس لـ13 يونيو 2027.</p>')


@requires_browser
@pytest.mark.browser
def test_semantic_tokens_are_drawn_in_source_order_in_coherent_only(tmp_path):
    whole = _render(tmp_path / "c", TOKEN_PAGE, TextLayout.COHERENT)
    assert _text_findings(whole) == []
    assert whole.text_integrity[0]["tokens"] == 2 * len(TOKENS)     # every token was found and measured
    engine = _text_findings(_render(tmp_path / "a", TOKEN_PAGE, TextLayout.APPROVED_ENGINE))
    reversed_ = {f["measured"]["text"] for f in engine if f["measured"]["signal"] == "token_order"}
    assert {"15–17.5", "2027–2028", "1 September 2009", "10:30 AM", "80%", "$1,000"} <= reversed_


@requires_browser
@pytest.mark.browser
def test_plain_numbers_need_no_isolation(tmp_path):
    """The reason they are not tokens: un-isolated, Chromium already draws them left-to-right inside Arabic."""
    from playwright.sync_api import sync_playwright

    from apex_one.compute.hardware import find_chromium
    from apex_one.document.editorial.render import TEXT_INTEGRITY_JS

    res = _render(tmp_path, PLAIN_PAGE, TextLayout.COHERENT)
    assert "<bdi" not in res.html_path.read_text(encoding="utf-8").split("<body", 1)[1]
    assert _text_findings(res) == [] and res.text_integrity[0]["tokens"] == 0
    with sync_playwright() as p:
        exe = find_chromium()
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        pg.goto(res.html_path.resolve().as_uri())
        audit = pg.evaluate(TEXT_INTEGRITY_JS, "[0-9]+(?:[.,:/][0-9]+)*")   # measure every number as if it were a token
        b.close()
    assert audit[0]["tokens"] == 11 and audit[0]["issues"] == []


@requires_browser
@pytest.mark.browser
def test_legitimate_mixed_script_text_has_no_text_integrity_finding(tmp_path):
    res = _render(tmp_path, LEGIT, TextLayout.COHERENT)
    assert _text_findings(res) == []
    assert res.text_integrity[0]["chars"] > 500                     # the audit did measure the page


@requires_browser
@pytest.mark.browser
def test_the_same_rows_split_in_the_approved_engine_layout_and_stay_whole_in_coherent(tmp_path):
    """The AFS defect class, end to end: the approved engine's rows are split (reported); COHERENT rows are whole."""
    approved = _text_findings(_render(tmp_path / "a", ROWS, TextLayout.APPROVED_ENGINE))
    assert {f["measured"]["signal"] for f in approved} == {"split_row", "detached_punctuation", "token_order"}
    assert sum(f["measured"]["signal"] == "split_row" for f in approved) == 5   # 2 covered, 2 extras, the bullet row
    assert _text_findings(_render(tmp_path / "c", ROWS, TextLayout.COHERENT)) == []


@requires_browser
@pytest.mark.browser
def test_text_integrity_audit_is_deterministic_and_read_only(tmp_path):
    a = _render(tmp_path / "a", NEGATIVE["split_row"] + LEGIT, TextLayout.APPROVED_ENGINE)
    b = _render(tmp_path / "b", NEGATIVE["split_row"] + LEGIT, TextLayout.APPROVED_ENGINE)
    assert a.text_integrity == b.text_integrity
    assert re.sub(r"\s+", "", a.html_path.read_text(encoding="utf-8")) == \
        re.sub(r"\s+", "", b.html_path.read_text(encoding="utf-8"))


def test_text_integrity_findings_map_signals_to_profile_severities():
    from apex_one.qa.editorial import findings, load_profile

    prof = copy.deepcopy(load_profile())
    audit = [{"index": 3, "chars": 10, "issues": [
        {"signal": "word_order", "script": "Latin", "text": "São", "drawn": "ãSo", "context": "x"},
        {"signal": "run_order", "text": "ab", "direction": "ltr", "context": "x"},
        {"signal": "token_order", "text": "15–17", "drawn": "17–15", "context": "x"},
        {"signal": "detached_punctuation", "text": ".", "gap_px": 40, "font_px": 15, "context": "x"},
        {"signal": "bracket_pair", "text": "(Fees)", "outside": 4, "context": "x"},
        {"signal": "split_row", "fragments": 3, "columns": True, "display": "flex", "cls": "", "context": "x"},
        {"signal": "split_row", "fragments": 3, "columns": False, "display": "flex", "cls": "", "context": "x"}]}]
    got = [(f["check"], f["severity"], f["page"]) for f in findings([], {}, {}, set(), profile=prof,
                                                                     text_integrity=audit)]
    assert got == [("editorial.text_integrity.word_order", "critical", "page-03"),
                   ("editorial.text_integrity.run_order", "critical", "page-03"),
                   ("editorial.text_integrity.token_order", "major", "page-03"),
                   ("editorial.text_integrity.detached_punctuation", "major", "page-03"),
                   ("editorial.text_integrity.bracket_pair", "major", "page-03"),
                   ("editorial.text_integrity.split_row", "major", "page-03"),
                   ("editorial.text_integrity.split_row", "minor", "page-03")]
    assert findings([], {}, {}, set(), profile=prof) == []           # not measured: not evaluated
