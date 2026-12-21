"""Read-only access to the resources of the registered approved references (REFERENCE render mode only).

Every file is read from `references/00-claude-design-project/project.zip`. The archive must match its manifest
SHA-256 and every member must match the hash pinned below, so a reference resource can never be altered or swapped.
Nothing is traced, redrawn, wrapped or written into the production brand directory."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# archive member -> sha256 (verified at registration, 2026-12-01)
PINNED = {
    "assets/apex-logo.png": "c777171ea5128004efd00ffb93e4bdefc4d3253815256f1cda2d8e69bd44b2ab",
    "templates/apex-document/apex-document.js": "926448f25d0eb441ea1ea826e3e1def3fdae1d1561cb83efd556f964a2b5ea43",
    "templates/apex-document/assets/fonts/DejaVuSans.ttf":
        "7da195a74c55bef988d0d48f9508bd5d849425c1770dba5d7bfc6ce9ed848954",
    "templates/apex-document/assets/fonts/DejaVuSans-Bold.ttf":
        "e6476c1b80502924294eed40894c5b18e06c181444ca953e5334262df9c27724",
    "templates/apex-document/assets/fonts/NotoNaskhArabic-Variable.ttf":
        "67b5a525a661b607971fbd3f96a81b89d3a768e74534fca84f18ac97e6fab72f",
    # implementation references (read by scripts/migrate_engine_reference.py only, never at render time)
    "templates/apex-document/apex-document.css": "e49077d25061b2039cec9dbf8e81d83cfe7bc9a243b685eff78ff96b9ad4df1e",
    "documents/star-method/STAR Method Guide.html":
        "4cad45923be413d9327d68c1d465770dcd697568f8a842d3e5793f57068f68f0",
    "documents/berea-2027/Berea College Fall 2027 Guide.html":
        "a04f5a2adbae92ec7ff31f2cbe1243a2b94116540887eec68139ea7568e76998",
    # approved without a PDF: structural reference (the HTML is authoritative; no pixel parity is claimed)
    "documents/berea-2027/Berea 2027 Brief.html":
        "e021da128870e7c70133f0b235f7cb6e6826dd1d33d5c57b00d4c79b9b4292e3",
    # the engine's own component catalogue (approved, with a PDF: references/07-template-engine/)
    "templates/apex-document/demo.html": "cf6b69c47d0f00143fecf06955c60dfbd3445a571fccb0b52ef5423cfebb969c",
    # dc-runtime (React DocPage) sources: read statically by scripts/migrate_react_reference.py, never executed
    "TGS 2027-28 Spotlight.dc.html": "31e1a0ed4a3f4cef4dcad757b647f160915db7f3358e33e6aff4f53322219ef8",
    "FLEX Global 2027-28.dc.html": "0a166b02ae1f2a25209c80215bfff7af89c32b4e2666cce1d47f2a11b91468b6",
    # the dc-runtime and design-system bundle: read only to validate that the static reader and the chrome port
    # follow the approved runtime's rules (tests), never loaded into a render
    "support.js": "8fe7df74405f3c55f49b7249c74ea1397e65d07dea2b1bd3b4a489bec2e28cbe",
    "_ds/apex-design-system-81f55ba4-1964-4be5-bb72-4c288369ec80/_ds_bundle.js":
        "04e6b3091e34bb0362ce00bcc9647dc9acbb4226a9faa7c5970aae34e5314e2e",
}
LOGO = "assets/apex-logo.png"
ROBOT_SOURCE = "templates/apex-document/apex-document.js"


@dataclass(frozen=True)
class ReferenceFont:
    """A font required to reproduce an approved reference. Reference typography, not brand typography."""
    family: str           # the unique CSS family name used in reference renders (prevents silent system fallback)
    weight: str           # CSS weight or range
    member: str           # archive member
    filename: str


# Reference typography (DECISIONS.md): exact files, unique family names so no installed font can stand in.
REFERENCE_FONTS = {
    "latin-400": ReferenceFont("APEX Ref DejaVu Sans", "400", "templates/apex-document/assets/fonts/DejaVuSans.ttf",
                               "DejaVuSans.ttf"),
    "latin-700": ReferenceFont("APEX Ref DejaVu Sans", "700",
                               "templates/apex-document/assets/fonts/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"),
    "arabic": ReferenceFont("APEX Ref Noto Naskh Arabic", "400 700",
                            "templates/apex-document/assets/fonts/NotoNaskhArabic-Variable.ttf",
                            "NotoNaskhArabic-Variable.ttf"),
}


class ReferenceIntegrityError(RuntimeError):
    pass


def _repo_root() -> Path:
    from apex_one.settings import REPO_ROOT

    return REPO_ROOT


@lru_cache(maxsize=1)
def _archive() -> tuple[str, str]:
    root = _repo_root()
    manifest = json.loads((root / "references" / "reference-manifest.json").read_text(encoding="utf-8"))
    entry = manifest["project_archive"]
    path = root / entry["path"]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise ReferenceIntegrityError(f"{entry['path']} sha256 {digest} != manifest {entry['sha256']}")
    return str(path), digest


def read_member(member: str) -> bytes:
    if member not in PINNED:
        raise ReferenceIntegrityError(f"{member} is not a pinned reference resource")
    path, _ = _archive()
    with zipfile.ZipFile(path) as z:
        data = z.read(member)
    digest = hashlib.sha256(data).hexdigest()
    if digest != PINNED[member]:
        raise ReferenceIntegrityError(f"{member} sha256 {digest} != pinned {PINNED[member]}")
    return data


def logo_png() -> bytes:
    """The approved references' PNG logo, unchanged. Reference mode only: never a production brand asset."""
    return read_member(LOGO)


def robot_svg(uid: str) -> str:
    """The reference robot exactly as the approved engine draws it (`ROBOT` in apex-document.js), with only its
    gradient/filter ids made unique. The drawing is not modified."""
    js = read_member(ROBOT_SOURCE).decode("utf-8")
    m = re.search(r"const ROBOT = id => `(<svg.*?</svg>)`;", js, re.S)
    if not m:
        raise ReferenceIntegrityError("ROBOT template not found in apex-document.js")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", uid):
        raise ValueError(f"invalid svg id prefix {uid!r}")
    return m.group(1).replace("${id}", uid)


def install_fonts(target_dir: Path, keys: tuple[str, ...] = ("latin-400", "latin-700")) -> list[ReferenceFont]:
    """Copy the required reference font files (verified) next to the rendered HTML."""
    target_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for k in keys:
        f = REFERENCE_FONTS[k]
        (target_dir / f.filename).write_bytes(read_member(f.member))
        out.append(f)
    return out
