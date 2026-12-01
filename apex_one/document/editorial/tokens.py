"""Editorial token layer (config/editorial_tokens.yaml), derived from the approved references.

Separate from the legacy design genome: nothing here reads or writes config/apex_brand.yaml. The loader rejects any
colour outside the navy / blue-grey / silver / white families, and the legacy gold and red accents explicitly."""

from __future__ import annotations

import colorsys
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


class EditorialTokenError(ValueError):
    pass


def _rgb(hexs: str) -> tuple[float, float, float]:
    h = hexs.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def is_editorial_color(hexs: str) -> bool:
    """Navy / blue-grey / silver / white: either nearly neutral, or a cool blue hue. Never warm (gold, red, ...)."""
    r, g, b = _rgb(hexs)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s <= 0.12:                       # greys, silvers, white
        return True
    return 0.55 <= h <= 0.70            # 198°-252°: the navy / steel-blue family


@dataclass(frozen=True)
class EditorialTokens:
    colors: dict[str, str]
    gradients: dict[str, str]
    chrome: dict[str, Any]
    directory: dict[str, Any]
    forbidden_colors: tuple[str, ...]

    def css_variables(self) -> str:
        lines = [f"--ed-{k.replace('_', '-')}:{v.lower()};" for k, v in self.colors.items()]
        lines += [f"--ed-grad-{k.replace('_', '-')}:{v};" for k, v in self.gradients.items()]
        return ":root{" + "".join(lines) + "}"

    def color(self, name: str) -> str:
        return self.colors[name].lower()


def parse_tokens(doc: dict[str, Any]) -> EditorialTokens:
    if not isinstance(doc, dict) or doc.get("schema_version") != 1:
        raise EditorialTokenError("editorial_tokens.yaml: schema_version must be 1")
    colors = {k: str(v) for k, v in (doc.get("colors") or {}).items()}
    gradients = {k: str(v) for k, v in (doc.get("gradients") or {}).items()}
    forbidden = tuple(str(c).lower() for c in doc.get("forbidden_colors") or ())
    problems = []
    for k, v in colors.items():
        if not HEX.fullmatch(v):
            problems.append(f"colors.{k} is not a hex colour: {v}")
        elif not is_editorial_color(v):
            problems.append(f"colors.{k} {v} is outside the navy/silver/white families")
    for k, g in gradients.items():
        for c in HEX.findall(g):
            if not is_editorial_color(c):
                problems.append(f"gradients.{k} stop {c} is outside the navy/silver/white families")
    for c in forbidden:
        used = [k for k, v in colors.items() if v.lower() == c] + [k for k, g in gradients.items() if c in g.lower()]
        if used:
            problems.append(f"forbidden colour {c} used by {used}")
    for need in ("navy", "white", "text_primary", "text_secondary", "border"):
        if need not in colors:
            problems.append(f"colors.{need} missing")
    if problems:
        raise EditorialTokenError("; ".join(problems))
    return EditorialTokens(colors=colors, gradients=gradients, chrome=doc.get("chrome") or {},
                           directory=doc.get("directory") or {}, forbidden_colors=forbidden)


@lru_cache(maxsize=2)
def _load(path: str) -> EditorialTokens:
    return parse_tokens(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def load_tokens() -> EditorialTokens:
    from apex_one.settings import get_settings

    return _load(str(get_settings().config_dir / "editorial_tokens.yaml"))
