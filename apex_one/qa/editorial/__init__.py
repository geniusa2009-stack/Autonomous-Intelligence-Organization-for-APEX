"""Editorial QA profile (DRAFT, not active): evaluates rendered editorial pages against config/editorial_qa_profile.yaml.

Input is what the editorial renderer already measures: the computed-style audit (style_audit.js), DOM geometry
(geometry.js), Chromium's rendered-font audit and the PDF. Nothing in the job pipeline calls this module until the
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


def evaluate(style_audit: list[dict[str, Any]], geometry: dict[str, Any], rendered_fonts: dict[str, Any],
             allowed_fonts: set[str], *, profile: dict[str, Any] | None = None) -> list[QAIssue]:
    prof = profile or load_profile()
    rules = prof["rules"]
    forbidden = {c.lower() for c in rules["colors"]["forbidden"]}
    issues: list[QAIssue] = []
    for pg in style_audit:
        pid = f"page-{pg['index']:02d}"
        for value in pg["colors"]:
            for h in _hexes(value):
                if h in forbidden or not is_editorial_color(h):
                    issues.append(QAIssue(check="editorial.colors", severity=rules["colors"]["severity"], page=pid,
                                          message=f"colour {h} outside the editorial palette families"))
        for g in pg["gradients"]:
            bad = [h for h in _hexes(g) if h in forbidden or not is_editorial_color(h)]
            if bad:
                issues.append(QAIssue(check="editorial.gradients", severity=rules["gradients"]["severity"], page=pid,
                                      message=f"gradient stop(s) {bad} outside the editorial families"))
        for r in pg["radii"]:
            px = float(r["radius"].rstrip("px%") or 0)
            circle = r["radius"].endswith("%") or px * 2 >= min(r["w"], r["h"]) - 1
            if px > rules["corner_radius"]["max_px"] and not (circle and rules["corner_radius"]["circles_allowed"]):
                issues.append(QAIssue(check="editorial.radius", severity=rules["corner_radius"]["severity"], page=pid,
                                      message=f"border-radius {r['radius']} on .{r['cls']}"))
        if len(pg["shadows"]) > rules["box_shadow"]["max_per_page"]:
            issues.append(QAIssue(check="editorial.shadow", severity=rules["box_shadow"]["severity"], page=pid,
                                  message=f"box-shadow {pg['shadows'][:2]}"))
        for s in pg["smallBody"]:
            issues.append(QAIssue(check="editorial.body_text", severity=rules["body_text"]["severity"], page=pid,
                                  message=f"body text {s['size']} < {rules['body_text']['min_px']}px"))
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
            issues.append(QAIssue(check="editorial.card_density", severity=cd["severity"], page=pid,
                                  message=f"{n_cards} {how}"))
    sev = rules["page_integrity"]["severity"]
    for sh in geometry.get("sheets", []):
        pid = f"page-{sh['index']:02d}"
        if len(sh["footers"]) != 1 or len(sh["robots"]) != 1:
            issues.append(QAIssue(check="editorial.page_integrity", severity=sev, page=pid,
                                  message=f"{len(sh['footers'])} footers / {len(sh['robots'])} robots"))
        if sh["overflowing"]:
            issues.append(QAIssue(check="editorial.page_integrity", severity=sev, page=pid,
                                  message=f"content outside the page body: {sh['overflowing'][:2]}"))
    foreign = sorted(f for f, rec in rendered_fonts.items() if f not in allowed_fonts or not rec.get("custom"))
    if foreign:
        issues.append(QAIssue(check="editorial.fonts", severity=sev, message=f"fallback/undeclared fonts {foreign}"))
    return issues
