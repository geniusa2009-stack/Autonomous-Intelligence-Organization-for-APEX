"""Which documents may change, and which must stay byte for byte: the one compatibility boundary of the editorial
compilers. Shared by the guide and the DocPage path, so it imports neither."""

from __future__ import annotations

from enum import Enum
from typing import Any

APPROVED_ARCHIVE = "references/00-claude-design-project/project.zip"


class TextLayout(str, Enum):
    """How mixed-script rows and values (bidi.py) and silver text (pdf_safe.py) are compiled."""
    APPROVED_ENGINE = "approved-engine"   # the approved engine's output, exactly: reproductions of approved references
    COHERENT = "coherent"                 # every other document (the default)


def text_layout_for(doc: dict[str, Any]) -> TextLayout:
    """APPROVED_ENGINE only for a reproduction of an approved reference: content migrated verbatim from the approved
    design project, which records the archive, the approved source's sha256 and its reference folder. Every other
    document (real opportunities, new templates) compiles in the COHERENT text layout."""
    src = doc.get("source") or {}
    approved = src.get("archive") == APPROVED_ARCHIVE and src.get("sha256") and src.get("reference")
    return TextLayout.APPROVED_ENGINE if approved else TextLayout.COHERENT
