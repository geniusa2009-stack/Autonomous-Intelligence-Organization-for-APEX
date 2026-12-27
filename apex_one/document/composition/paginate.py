"""Page breaks from measured heights: the sequence of pages with the lowest total cost (dynamic programming).

Input is a flat list of measured flow blocks in reading order. A break may fall between two blocks, or between two units of a
block that can be divided (table rows, list entries, sentences). Rules that are never traded against looks:

- a page never holds more than its height;
- a heading never ends a page: it stays with the first unit of what follows;
- a qualification stays on the page of the claim it limits, a caption with its table or image;
- a divided block keeps at least `keep` units on each side when it has enough of them;
- a table repeats its head on every page (its height is part of every part).

Everything else is a cost: empty space, extra pages, breaking inside a section, dividing a block, parting a line that ends in a
colon from what it announces. No randomness and no
thresholds to tune at run time, so equal input gives equal pages."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

FIRST_MARGIN = 18.0            # `.content-page .page-body>:first-child{margin-top:18px}` (engine.css)
SAFETY = 1.0                   # px kept free: A4 is printed at zoom 0.9727, which rounds line boxes
COST = {"page": 0.35, "slack": 1.0, "slack_section_end": 0.55, "slack_document_end": 0.15, "inside_section": 0.10,
        "share_page": 0.12, "split_table": 0.22, "split_list": 0.28, "split_prose": 0.34, "before_note": 0.12, "tiny_tail": 0.5,
        "sparse": 2.0, "lead_in": 0.2}
ROOMY = 0.25                   # share of a page that may stay empty before it costs `sparse` for every further share
AIR = (4, 6, 8, 10, 12, 14, 16)                     # px that a page with room left may add between its components
AIR_FILL = 0.94                # and never beyond this share of the page


@dataclass
class Flow:
    """One measured block of the flow."""
    id: str
    section: str
    height: float
    gap_before: float = 0.0            # space above it when it is not the first block of its page
    gap_after: float = 0.0             # space below it when it is not the last
    keep_next: bool = False
    keep_prev: bool = False
    announces: bool = False            # its text ends in a colon: a break after it costs extra
    starts_section: bool = False
    own_page: bool = False
    break_before: bool = False         # always starts a page (first section after the cover)
    avoid_before: bool = False         # a limit or note about what precedes it: a break here costs extra
    kind: str = "list"
    keep: int = 1
    units: list[tuple[float, float]] = field(default_factory=list)      # (top, bottom) of each divisible unit
    actual: dict[tuple[int, int], float] = field(default_factory=dict)  # measured heights of real parts

    @property
    def cuts(self) -> list[int]:
        """Unit indices before which the block may be divided (never inside one visual row)."""
        n = len(self.units)
        if n < 2:
            return []
        k = self.keep if n >= 2 * self.keep else 1
        return [i for i in range(k, n - k + 1) if self.units[i][0] >= self.units[i - 1][1] - 0.5
                and self.units[i][0] > self.units[i - 1][0] + 0.5]

    def part_height(self, a: int, b: int) -> float:
        n = len(self.units)
        if not n or (a == 0 and b == n):
            return self.height
        if (a, b) in self.actual:
            return self.actual[(a, b)]
        head, tail = self.units[0][0], self.height - self.units[-1][1]
        return head + self.units[b - 1][1] - self.units[a][0] + tail


@dataclass
class Break:
    page: int
    before: str
    unit: int
    reason: str
    used: float
    capacity: float


@dataclass
class Layout:
    pages: list[list[tuple[str, int, int | None]]]      # (block id, first unit, end unit or None)
    continued: list[str | None]                         # section continued at the top of each page
    breaks: list[Break]
    cost: float
    oversize: list[dict[str, Any]]
    used: list[float]
    air: list[int] = field(default_factory=list)        # px added between the components of each page


def air(joints: int, used: float, capacity: float) -> int:
    """Extra space between the components of a page that is not full, so that what stays empty is spread and not left below."""
    free = capacity * AIR_FILL - used
    return max((a for a in AIR if a * joints <= free), default=0) if joints else 0


def paginate(flow: list[Flow], capacity: float, first_capacity: float | None = None, *,
             continuation: dict[str, float] | None = None, cost: dict[str, float] | None = None) -> Layout:
    """Lowest-cost pages. `first_capacity` applies to page 1 (the cover). A unit taller than a page is reported in
    `oversize` and set alone on a page: it is never clipped, shrunk or dropped here."""
    C, more = {**COST, **(cost or {})}, continuation or {}
    n = len(flow)
    points: list[tuple[int, int]] = []                  # (block, unit): a page may start here
    for i, f in enumerate(flow):
        glued = i > 0 and (flow[i - 1].keep_next or f.keep_prev) and not f.break_before
        if not glued:
            points.append((i, 0))
        points += [(i, k) for k in f.cuts]
    points.append((n, 0))
    index = {p: j for j, p in enumerate(points)}
    oversize: list[dict[str, Any]] = []

    def cap(start: tuple[int, int]) -> float:
        base = first_capacity if start == (0, 0) and first_capacity is not None else capacity
        i, k = start
        return base - SAFETY - (more.get(flow[i].section, 0.0) if i < n and (k > 0 or not flow[i].starts_section) and start != (0, 0) else 0.0)

    def used(start: tuple[int, int], end: tuple[int, int]) -> float:
        i, a = start
        j, b = end
        total, prev = 0.0, None
        for x in range(i, j + (1 if b else 0)):
            f = flow[x]
            lo, hi = a if x == i else 0, b if (x == j and b) else len(f.units)
            total += (max(f.gap_before, 0.0) + prev.gap_after if prev else 0.0) + f.part_height(lo, hi)
            prev = f
        return total

    INF = float("inf")
    best = [INF] * len(points)
    back = [-1] * len(points)
    best[0] = 0.0
    for s, start in enumerate(points[:-1]):
        if best[s] == INF:
            continue
        room, fitted = cap(start), False
        for e in range(s + 1, len(points)):
            end = points[e]
            blocks = range(start[0], end[0] + (1 if end[1] else 0))
            if any(flow[x].own_page for x in blocks) and len(blocks) > 1:
                break                                        # an own-page block shares with nothing
            if any(flow[x].break_before for x in blocks if x != start[0]):
                break
            u = used(start, end)
            over = u > room + 0.01
            if over and fitted:
                break
            j, b = end
            slack = max(0.0, (room - u) / room)
            own = flow[start[0]].own_page
            if end[0] == n and not end[1]:
                c = 0.0 if own else C["slack_document_end"] * slack ** 2
            elif b == 0 and (flow[j].starts_section or flow[j].own_page or flow[j].break_before):
                c = 0.0 if own else C["slack_section_end"] * slack ** 2
            else:
                c = C["slack"] * slack ** 2 + C["inside_section"]
                if not b and flow[j].avoid_before:
                    c += C["before_note"]
                if not b and flow[j - 1].announces:
                    c += C["lead_in"]
                if b:
                    c += C[f"split_{flow[j].kind}"]
                    if len(flow[j].units) - b == 1 or b - (start[1] if start[0] == j else 0) == 1:
                        c += 0.08                            # one row alone on either side
            if not own and not (end[0] == n and not end[1]) and not (start == (0, 0) and first_capacity is not None):
                c += C["sparse"] * max(0.0, slack - ROOMY)   # neither the cover nor the end of the document
            c += C["share_page"] * sum(flow[x].starts_section for x in blocks if x != start[0])
            if u < 0.18 * room and s > 0 and not own:
                c += C["tiny_tail"]
            if over:
                c += 50.0 + (u - room) / room
            if best[s] + C["page"] + c < best[e] - 1e-9:
                best[e], back[e] = best[s] + C["page"] + c, s
            if over:
                break                                        # the smallest unit does not fit: alone, and reported
            fitted = True
    chain = [len(points) - 1]
    while chain[-1] > 0:
        chain.append(back[chain[-1]])
    chain.reverse()
    pages, conts, breaks, uses = [], [], [], []
    for no, (s, e) in enumerate(zip(chain, chain[1:]), 1):
        start, end = points[s], points[e]
        u, room = used(start, end), cap(start)
        page = []
        for x in range(start[0], end[0] + (1 if end[1] else 0)):
            lo = start[1] if x == start[0] else 0
            hi = end[1] if x == end[0] and end[1] else None
            page.append((flow[x].id, lo, hi))
        pages.append(page)
        uses.append(round(u, 1))
        i, k = start
        conts.append(None if start == (0, 0) or (k == 0 and flow[i].starts_section) or flow[i].own_page else flow[i].section)
        if u > room + 0.01:
            oversize.append({"block": flow[i].id, "unit": k, "height": round(u, 1), "capacity": round(room, 1), "page": no})
        if end[0] < n:
            j, b = end
            why = ("the block is divided between units" if b else "the next section starts" if flow[j].starts_section
                   else "the next block needs its own page" if flow[j].own_page else "the next block does not fit")
            breaks.append(Break(no, flow[j].id, b, why, round(u, 1), round(room, 1)))
    assert index[(0, 0)] == 0
    return Layout(pages, conts, breaks, round(best[-1], 4), oversize, uses)
