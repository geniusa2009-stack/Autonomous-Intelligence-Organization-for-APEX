"""`data-field` binding layer (engine bindFields port): strict, deterministic, position-preserving."""

import pytest
from bs4 import BeautifulSoup

from apex_one.document.editorial.fields import FieldBindingError, bind_fields, referenced_fields

FIELDS = {"programName": "Berea College", "year": "Fall 2027", "deadline": "آخر موعد: 30 نوفمبر 2026",
          "closingStatement": ["لو Berea استثمرت أربع سنين فيا…", "إيه اللي هيخلي الاستثمار ده يستاهل؟"]}


def _soup(html):
    return BeautifulSoup(f"<div id=r>{html}</div>", "html.parser")


def test_declared_and_repeated_fields_resolve_consistently_in_place():
    s = _soup('<div class="cover-program" data-field="programName"></div><p>x</p>'
              '<div class="eyebrow"><span data-field="programName"></span> · <span data-field="year"></span></div>'
              '<div class="line1" style="font-size:42px" data-field="closingStatement.0"></div>'
              '<div class="line2" data-field="closingStatement.1"></div>')
    assert bind_fields(s.div, FIELDS) == 5
    out = str(s.div)
    assert out == ('<div id="r"><div class="cover-program" data-field="programName">Berea College</div><p>x</p>'
                   '<div class="eyebrow"><span data-field="programName">Berea College</span> · '
                   '<span data-field="year">Fall 2027</span></div>'
                   '<div class="line1" data-field="closingStatement.0" style="font-size:42px">'
                   'لو Berea استثمرت أربع سنين فيا…</div>'
                   '<div class="line2" data-field="closingStatement.1">إيه اللي هيخلي الاستثمار ده يستاهل؟</div></div>')
    # attributes, element order and siblings are untouched; binding twice gives the same result
    bind_fields(s.div, FIELDS)
    assert str(s.div) == out


def test_bound_value_replaces_any_placeholder_content():
    s = _soup('<div data-field="year">{{year}}<b>old</b></div>')
    bind_fields(s.div, FIELDS)
    assert str(s.div) == '<div id="r"><div data-field="year">Fall 2027</div></div>'


@pytest.mark.parametrize("html, fields, match", [
    ('<div data-field="country"></div>', FIELDS, "required field 'country' is missing"),
    ('<div data-field="sponsor"></div>', FIELDS, "unknown field 'sponsor'"),
    ('<div data-field="year"></div>', {**FIELDS, "year": "  "}, "value is empty"),
    ('<div data-field="closingStatement.2"></div>', FIELDS, "out of range"),
    ('<div data-field="closingStatement"></div>', FIELDS, "needs an index"),
    ('<div data-field="year.0"></div>', FIELDS, "not a list field"),
    ('<div></div>', {**FIELDS, "sponsor": "x"}, "unknown field"),
    ('<div></div>', {**FIELDS, "closingStatement": "one line"}, "must be a list"),
])
def test_unresolvable_fields_fail_explicitly(html, fields, match):
    with pytest.raises(FieldBindingError, match=match):
        bind_fields(_soup(html).div, fields)


def test_referenced_fields_lists_every_binding_in_document_order():
    s = _soup('<i data-field="year"></i><b data-field="programName"></b><i data-field="year"></i>')
    assert referenced_fields(s.div) == ["year", "programName", "year"]
