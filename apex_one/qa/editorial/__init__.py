"""Editorial QA profile (DRAFT, not active): evaluates rendered editorial pages against config/editorial_qa_profile.yaml.

Input is what the editorial renderer already measures: the computed-style audit (style_audit.js), DOM geometry
(geometry.js), Chromium's rendered-font audit, the text-integrity audit (text_integrity.js: logical text vs rendered
glyph order and geometry) and the PDF. Nothing in the job pipeline calls this module until the
owner activates the profile; the legacy brand QA (apex_one/qa/brand) is unchanged."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from apex_one.core.schemas.quality import QAIssue
from apex_one.document.editorial.tokens import is_editorial_color

RGB = re.compile(r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)")


@lru_cache(maxsize=2)
def load_profile(path: str | None = None) -> dict[str, Any]:
    from apex_one.settings import get_settings

    p = Path(path) if path else get_settings().config_dir / "editorial_qa_profile.yaml"
    prof = yaml.safe_load(p.read_text(encoding="utf-8"))
    if prof.get("schema_version") != 1 or "rules" not in prof:
        raise ValueError("editorial_qa_profile.yaml: schema_version 1 with rules required")
    return prof


def _hexes(css_value: str) -> list[str]:
    """Opaque-enough colours in a computed CSS value, as #rrggbb (fully transparent stops are ignored)."""
    out = []
    for r, g, b, a in RGB.findall(css_value):
        if a and float(a) == 0:
            continue
        out.append(f"#{int(r):02x}{int(g):02x}{int(b):02x}")
    return out


def findings(style_audit: list[dict[str, Any]], geometry: dict[str, Any], rendered_fonts: dict[str, Any],
             allowed_fonts: set[str], *, profile: dict[str, Any] | None = None,
             text_integrity: list[dict[str, Any]] | None = None,
             renderer_compatibility: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every rule violation as a structured finding: rule, check, severity, page, measured value, threshold and the
    message. `evaluate()` is the same list as QAIssue objects (unchanged messages). `text_integrity` (the renderer's
    text_integrity.js audit) is evaluated when given; without it the rule is not evaluated (and the report says so)."""
    prof = profile or load_profile()
    rules = prof["rules"]
    forbidden = {c.lower() for c in rules["colors"]["forbidden"]}
    out: list[dict[str, Any]] = []

    def add(rule: str, check: str, severity: str, page: str | None, measured: Any, threshold: Any, message: str):
        out.append({"rule": rule, "check": check, "severity": severity, "page": page, "measured": measured,
                    "threshold": threshold, "message": message})

    for pg in style_audit:
        pid = f"page-{pg['index']:02d}"
        for value in pg["colors"]:
            for h in _hexes(value):
                if h in forbidden or not is_editorial_color(h):
                    add("colors", "editorial.colors", rules["colors"]["severity"], pid, h,
                        "navy / blue-grey / silver / white families; not " + ", ".join(sorted(forbidden)),
                        f"colour {h} outside the editorial palette families")
        for g in pg["gradients"]:
            bad = [h for h in _hexes(g) if h in forbidden or not is_editorial_color(h)]
            if bad:
                add("gradients", "editorial.gradients", rules["gradients"]["severity"], pid, bad,
                    "every stop in the editorial families", f"gradient stop(s) {bad} outside the editorial families")
        for r in pg["radii"]:
            px = float(r["radius"].rstrip("px%") or 0)
            circle = r["radius"].endswith("%") or px * 2 >= min(r["w"], r["h"]) - 1
            if px > rules["corner_radius"]["max_px"] and not (circle and rules["corner_radius"]["circles_allowed"]):
                add("corner_radius", "editorial.radius", rules["corner_radius"]["severity"], pid, r["radius"],
                    f"<= {rules['corner_radius']['max_px']}px (circles allowed)",
                    f"border-radius {r['radius']} on .{r['cls']}")
        if len(pg["shadows"]) > rules["box_shadow"]["max_per_page"]:
            add("box_shadow", "editorial.shadow", rules["box_shadow"]["severity"], pid, len(pg["shadows"]),
                rules["box_shadow"]["max_per_page"], f"box-shadow {pg['shadows'][:2]}")
        for s in pg["smallBody"]:
            add("body_text", "editorial.body_text", rules["body_text"]["severity"], pid, s["size"],
                f">= {rules['body_text']['min_px']}px", f"body text {s['size']} < {rules['body_text']['min_px']}px")
        cd = rules["card_density"]
        if cd.get("count") == "semantic" and "semantic" in pg:
            # semantic units (style_audit `density`): a repeated structure counts once; headings and chips not at all
            n_cards, how = pg["semantic"], (f"semantic units ({pg['cards']} by class, {pg.get('boxes', 0)} boxes by "
                                            f"geometry, {pg['density']})")
        else:
            # no semantic measurement (or the legacy count configured): the stricter class / geometry count
            n_cards = max(pg["cards"], pg.get("boxes", 0))
            how = f"card-like boxes ({pg['cards']} by class, {pg.get('boxes', 0)} by geometry)"
        if n_cards > cd["max_cards_per_page"]:
            add("card_density", "editorial.card_density", cd["severity"], pid, n_cards, cd["max_cards_per_page"],
                f"{n_cards} {how}")
    sev = rules["page_integrity"]["severity"]
    for sh in geometry.get("sheets", []):
        pid = f"page-{sh['index']:02d}"
        if len(sh["footers"]) != 1 or len(sh["robots"]) != 1:
            add("page_integrity", "editorial.page_integrity", sev, pid,
                {"footers": len(sh["footers"]), "robots": len(sh["robots"])}, {"footers": 1, "robots": 1},
                f"{len(sh['footers'])} footers / {len(sh['robots'])} robots")
        if sh["overflowing"]:
            add("page_integrity", "editorial.page_integrity", sev, pid, len(sh["overflowing"]), 0,
                f"content outside the page body: {sh['overflowing'][:2]}")
        for h in sh.get("hiddenText", []):
            add("page_integrity", "editorial.page_integrity", sev, pid, {"hidden_text_px": h["px"], "box": h["box"]},
                {"hidden_text_px": 0}, f"text cut off inside .{h['box']} by {h['px']} px: {h['text']!r}")
    foreign = sorted(f for f, rec in rendered_fonts.items() if f not in allowed_fonts or not rec.get("custom"))
    if foreign:
        add("fonts", "editorial.fonts", sev, None, foreign, sorted(allowed_fonts),
            f"fallback/undeclared fonts {foreign}")
    if text_integrity is not None and "text_integrity" in rules:
        out.extend(text_integrity_findings(text_integrity, rules["text_integrity"]))
    if renderer_compatibility is not None and "renderer_compatibility" in rules:
        out.extend(renderer_compat_findings(renderer_compatibility, rules["renderer_compatibility"]))
    return out


def renderer_compat_findings(report: dict[str, Any], rule: dict[str, Any]) -> list[dict[str, Any]]:
    """`renderer_compatibility` findings: one per defect (seen in one or several PDF engines), its severity from the
    rule's per-signal table."""
    from apex_one.qa.editorial.renderer_compat import merged_findings

    out = []
    for f in merged_findings(report):
        where = f"{f['text']!r}" if f.get("text") else f"region {f['box']}" if f["box"] else f.get("detail", "")
        out.append({"rule": "renderer_compatibility", "check": f"editorial.renderer_compatibility.{f['kind']}",
                    "severity": rule["signals"][f["kind"]], "page": f"page-{f['page']:02d}" if f["page"] else None,
                    "measured": {k: v for k, v in f.items() if k not in ("page", "severity")},
                    "threshold": rule["thresholds"][f["kind"]],
                    "message": f"{f['kind'].replace('_', ' ')} in {' and '.join(f['renderers'])}: {where}"})
    return out


TEXT_SIGNAL_MESSAGES = {
    "word_order": lambda i: f"{i['script']} word {i['text']!r} is drawn as {i['drawn']!r} (letters out of order)",
    "run_order": lambda i: f"right-to-left runs drawn out of logical order around {i['text']!r}",
    "token_order": lambda i: f"left-to-right value {i['text']!r} is drawn as {i['drawn']!r}",
    "detached_punctuation": lambda i: f"punctuation {i['text']!r} drawn {i['gap_px']}px from its text "
                                      f"(font {i['font_px']:g}px)",
    "bracket_pair": lambda i: f"brackets drawn apart from their content {i['text']!r} "
                              f"({i['outside']} glyph(s) outside the pair)",
    "split_row": lambda i: f"one text row laid out as {i['fragments']} side-by-side {i['display']} items "
                           f"(.{i['cls'] or 'unclassed'}){', wrapping as separate columns' if i['columns'] else ''}",
}


def text_integrity_findings(audit: list[dict[str, Any]], rule: dict[str, Any]) -> list[dict[str, Any]]:
    """`text_integrity` findings: one per audited issue, its severity from the rule's per-signal table. Measured is
    the issue itself (text, rendered order or gap, and the paragraph it belongs to), so a reviewer can see it."""
    out = []
    for pg in audit:
        pid = f"page-{pg['index']:02d}"
        for i in pg["issues"]:
            sig = i["signal"]
            sev = rule["signals"][sig]
            if isinstance(sev, dict):                  # split_row: by measured outcome (columns / one line)
                sev = sev["columns" if i.get("columns") else "single_line"]
            out.append({"rule": "text_integrity", "check": f"editorial.text_integrity.{sig}",
                        "severity": sev, "page": pid,
                        "measured": {k: v for k, v in i.items() if k != "signal"} | {"signal": sig},
                        "threshold": rule["thresholds"][sig],
                        "message": TEXT_SIGNAL_MESSAGES[sig](i) + f": {i.get('context', '')[:60]!r}"})
    return out


def evaluate(style_audit: list[dict[str, Any]], geometry: dict[str, Any], rendered_fonts: dict[str, Any],
             allowed_fonts: set[str], *, profile: dict[str, Any] | None = None,
             text_integrity: list[dict[str, Any]] | None = None) -> list[QAIssue]:
    return [QAIssue(check=f["check"], severity=f["severity"], page=f["page"], message=f["message"])
            for f in findings(style_audit, geometry, rendered_fonts, allowed_fonts, profile=profile,
                              text_integrity=text_integrity)]
