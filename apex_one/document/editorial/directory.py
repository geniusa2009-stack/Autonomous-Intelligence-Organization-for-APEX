"""Directory template family (F3): structured entries → fixed, numbered A4 index pages.

The content is data (apex_one/document/editorial/content/*.yaml), validated here. Layout and pagination rules come from the
approved Directory reference via config/editorial_tokens.yaml: 10 entries on the first page, then 14 per page;
entries never split; numbering and page ranges are computed, never typed."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from apex_one.document.page_profiles import PageProfile
from apex_one.document.editorial.components import PageAssets, editorial_css, editorial_page
from apex_one.document.editorial.modes import RenderMode, html_marker
from apex_one.document.editorial.tokens import EditorialTokens

CONTENT_DIR = Path(__file__).parent / "content"
# Approved behaviour: all-caps acronyms (UWC, ALA, FLEX, HMC, ASSIST, YES, AFS) use the large tracked style;
# every other name, however short or long, uses the full-name style.
ACRONYM = re.compile(r"[A-Z]{2,8}")


class DirectoryEntry(BaseModel):
    name: str = Field(min_length=1)
    expansion: str | None = None

    @field_validator("name", "expansion")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        if v is not None and v != v.strip():
            raise ValueError("leading/trailing whitespace")
        return v

    @property
    def style(self) -> str:
        return "acronym" if ACRONYM.fullmatch(self.name) else "full"


class DirectoryContent(BaseModel):
    schema_version: int
    id: str
    eyebrow: str
    title: str
    subtitle: str
    section_label: str
    running_header: str
    entries: list[DirectoryEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> "DirectoryContent":
        seen: set[str] = set()
        dupes = [e.name for e in self.entries if e.name.casefold() in seen or seen.add(e.name.casefold())]
        if dupes:
            raise ValueError(f"duplicate directory entries: {dupes}")
        return self


def load_directory(name: str = "global_scholarships_directory") -> DirectoryContent:
    return DirectoryContent.model_validate(yaml.safe_load((CONTENT_DIR / f"{name}.yaml").read_text(encoding="utf-8")))


@dataclass(frozen=True)
class DirectoryPage:
    index: int                       # 1-based page number
    first: int                       # 1-based number of the first entry on the page
    entries: tuple[DirectoryEntry, ...]

    @property
    def last(self) -> int:
        return self.first + len(self.entries) - 1


def paginate(content: DirectoryContent, tokens: EditorialTokens) -> list[DirectoryPage]:
    """Fixed-form pagination: never splits an entry, never reorders, every entry exactly once."""
    pg = tokens.directory["pagination"]
    first_n, cont_n = int(pg["first_page_entries"]), int(pg["continuation_page_entries"])
    if first_n < 1 or cont_n < 1:
        raise ValueError("directory pagination must place at least one entry per page")
    pages, i = [], 0
    while i < len(content.entries):
        n = first_n if not pages else cont_n
        pages.append(DirectoryPage(index=len(pages) + 1, first=i + 1, entries=tuple(content.entries[i:i + n])))
        i += n
    return pages


def _range_bar(content: DirectoryContent, page: DirectoryPage) -> str:
    total = len(content.entries)
    return (f'<div class="dir-range" data-ed-range data-first="{page.first}" data-last="{page.last}" '
            f'data-total="{total}"><div>{escape(content.section_label)}</div>'
            f'<div>{page.first:02d} — {page.last:02d}<span class="dir-range__total"> / {total}</span></div></div>')


def _entry(number: int, e: DirectoryEntry) -> str:
    exp = f'<div class="dir-entry__expansion">{escape(e.expansion)}</div>' if e.expansion else ""
    return (f'<div class="dir-entry" data-ed-entry="{number}" data-style="{e.style}">'
            f'<div class="dir-entry__marker"><div class="dir-entry__rule"></div>'
            f'<div class="dir-entry__number">{number:02d}</div></div>'
            f'<div class="dir-entry__text"><div class="dir-entry__name dir-entry__name--{e.style}">{escape(e.name)}</div>'
            f'{exp}</div></div>')


def _heading(content: DirectoryContent) -> str:
    return (f'<header class="dir-heading" data-ed-heading><div class="dir-heading__kicker">{escape(content.eyebrow)}</div>'
            f'<h1 class="dir-heading__title">{escape(content.title)}</h1>'
            f'<div class="dir-heading__subtitle">{escape(content.subtitle)}</div></header>')


def compose_directory(content: DirectoryContent, tokens: EditorialTokens, profile: PageProfile, assets: PageAssets,
                      *, mode: RenderMode, method: str, font_faces: str, title: str | None = None) -> str:
    """The whole document as one HTML string (one `.ed-page` per printed page)."""
    pages = paginate(content, tokens)
    html_pages = []
    for p in pages:
        block = (_range_bar(content, p) + '<div class="dir-grid">' +
                 "".join(_entry(p.first + k, e) for k, e in enumerate(p.entries)) + "</div>")
        body = (_heading(content) if p.index == 1 else "") + f"<div>{block}</div>"
        html_pages.append(editorial_page(index=p.index, variant="first" if p.index == 1 else "continuation",
                                         body=body, tokens=tokens, assets=assets,
                                         running_header=content.running_header))
    css = editorial_css(tokens, profile, method, font_faces)
    return (f'<!DOCTYPE html><html lang="en" dir="ltr"><head><meta charset="utf-8">{html_marker(mode)}'
            f'<meta name="apex-page-profile" content="{profile.id}"><meta name="apex-scaling" content="{method}">'
            f'<title>{escape(title or content.title)}</title><style>{css}</style></head>'
            f'<body>{"".join(html_pages)}</body></html>')
