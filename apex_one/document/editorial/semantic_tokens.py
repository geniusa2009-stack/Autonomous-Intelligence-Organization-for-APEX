"""Semantic left-to-right tokens inside Arabic text: compact numeric / date values whose internal order must stay LTR.

Why they need help: after an Arabic letter the Unicode Bidi Algorithm treats European digits as Arabic numbers (rule
W2), and the dash of a range, `%`, currency signs, `+` and the space before a month name are neutral. They take the
right-to-left paragraph direction, so "15–17.5" is drawn "17.5–15", "80%" is drawn "%80" and "1 September 2009" is
drawn "September 2009 1".

This is a grammar of values, not "anything with a digit". A plain number (12, 2027, 1,000, 3.5), a slash date
(10/01/2027), a clock time (10:30) and a ratio (24/7) already keep their order next to Arabic, so they are not tokens.
Neither is a number followed by an ordinary word ("4 Forms"), nor anything in Arabic-Indic digits.

One source for the engine (`bidi.py`, Python `re`) and the QA audit (`text_integrity.js`, JavaScript `RegExp` with the
`u` flag), so the two can never disagree about what a token is: only syntax common to both dialects is used."""

from __future__ import annotations

_MONTH = ("(?:January|February|March|April|May|June|July|August|September|October|November|December|"
          "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)")
_CODE = "(?:USD|EUR|GBP|EGP|SAR|AED|CAD|AUD|CHF|JPY)"
_ZONE = "(?:GMT|UTC|EST|EDT|PST|PDT|CET|CEST|EET|EEST)"


def token_source(*, latin: str, currency: str) -> str:
    """The token pattern. `latin` / `currency`: character-class bodies of the regex dialect in use."""
    dash = "[\u2010\u2011\u2013\u2014\u2212-]"
    end = f"(?![{latin}0-9])"                                      # a word or number may not continue the token
    num = "[0-9]+(?:[.,:/][0-9]+)*"
    day = "(?:3[01]|[12][0-9]|0?[1-9])(?:st|nd|rd|th)?"
    year = "(?:19|20)[0-9]{2}"
    clock = "[0-9]{1,2}(?::[0-9]{2})?"
    unit = f"(?:\\s?%|\\s?[{currency}](?!\\s?[0-9])|\\s{_CODE}{end})"
    plus = "(?:\\+(?![0-9]))"
    amount = f"(?:[{currency}]\\s?)?{num}{unit}?{plus}?"
    kinds = (
        # dates: 1 September 2009 · 19–25 June · 1st of May 2027 · September 1, 2009
        f"{day}(?:\\s?{dash}\\s?{day})?\\s(?:of\\s)?{_MONTH}{end}(?:(?:\\.(?=\\s[0-9]))?,?\\s{year}{end})?",
        f"{_MONTH}\\.?\\s{day}{end}(?:,?\\s{year}{end})?",
        # times: 10:30 AM · 9–11 am · 18:00 GMT (a bare 10:30 already keeps its order)
        f"{clock}(?:{dash}{clock})?\\s?(?:(?:AM|PM|am|pm){end}|[ap]\\.m\\.)(?:\\s{_ZONE}{end})?",
        f"[0-9]{{1,2}}:[0-9]{{2}}\\s{_ZONE}{end}",
        # ranges: 15–17.5 · 2027–2028 · $1,000–$2,000 · 70–80% · 2027-02-12; spaced only between two years
        f"{year}\\s{dash}\\s{year}{end}",
        f"{amount}(?:{dash}{amount})+",
        # amounts with a sign: $1,000 · €250 · 250 € · 3,000 EGP · 80% · 80%+ · 1,000+
        f"[{currency}]\\s?{num}{unit}?{plus}?",
        f"{num}(?:{unit}{plus}?|{plus})",
        "\\+[0-9]{7,15}(?![0-9])",                                 # +201001234567
        # a number written into Latin letters: 3D · 5G · 10th · 25kg
        f"[0-9]+(?:[.,][0-9]+)*[{latin}]+",
    )
    return f"(?<![{latin}0-9])(?:{'|'.join(kinds)})"


def js_token_source() -> str:
    return token_source(latin="\\p{Script=Latin}", currency="\\p{Sc}")
