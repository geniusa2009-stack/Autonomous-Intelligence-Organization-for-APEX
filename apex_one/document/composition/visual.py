"""Visual integrity and visual balance of a composed document, from the rendered geometry (composition_audit.js).

*Integrity* findings are defects: something is cut, covered, missing or outside the page. *Balance* findings are heuristics
about how a page reads. Both are advisory (REPORT_ONLY) and neither replaces a person looking at the pages. The
balance limits were set on the approved references, which must stay free of warnings, and on synthetic bad pages, which must
not (tests/test_composition_visual.py)."""

from __future__ import annotations

import statistics
from typing import Any

SCHEMA_VERSION = 1
L = {"image_shown": 0.98, "object_cut": 0.08, "stretched": 0.03, "overlap_px": 3.0, "covered": 0.34, "visible": 0.985,
     "sparse_fill": 0.56, "roomy_fill": 0.70, "crowded_fill": 0.985, "touching_px": 5.0, "dark_boxes": 3, "column_gap": 0.6, "same_variant": 4,
     "lone_fill": 0.2, "crowded_chars": 2600}
WEIGHT = {"stranded_heading": 6.0, "lone_block": 3.0, "sparse_page": 1.5, "crowded_page": 1.5, "touching_panels": 2.0,
          "heavy_emphasis": 1.0, "uneven_columns": 1.0, "monotony": 0.5, "uneven_spacing": 0.5}
EMPTY = 5.0                    # penalty for each whole page of space below `roomy_fill`, so a sparse layout never scores like a full one


def _f(kind: str, page: int, block: Any, detail: str, **m: Any) -> dict[str, Any]:
    return {"kind": kind, "page": page, "block": block, "detail": detail, **m}


def integrity(audit: dict[str, Any], *, engines: dict[str, str] | None = None) -> dict[str, Any]:
    out = []
    for i in audit["images"]:
        if i["broken"]:
            out.append(_f("image_missing", i["page"], i["block"], "the image did not load"))
        elif i["shown"] < L["image_shown"] and not i["intentional"]:
            out.append(_f("image_cropped", i["page"], i["block"], f"{100 * i['shown']:.0f}% of the {i['tag']} is on the page", shown=i["shown"]))
        elif i["objectCut"] > L["object_cut"] and not i["intentional"]:
            out.append(_f("image_cropped", i["page"], i["block"], f"{100 * i['objectCut']:.0f}% of the image is cut by its frame"))
        if i["stretched"] > L["stretched"]:
            out.append(_f("image_distorted", i["page"], i["block"], f"stretched by {100 * i['stretched']:.0f}%"))
        if i["labelsCut"] and not i["intentional"]:
            out.append(_f("diagram_cut", i["page"], i["block"], f"{i['labelsCut']} shapes or labels leave the drawing"))
    for o in audit["overlaps"]:
        if o["px"] > L["overlap_px"]:
            out.append(_f("overlap", o["page"], o["a"], f"overlaps {o['b']} by {o['px']} px"))
    for t in audit["tables"]:
        out.append(_f("component_overflow", t["page"], t["block"], f"{t['cls']}: {t['spill']} px wider than its box, {t['cells']} cells spill"))
    for a in audit["atoms"]:
        if a["covered"] > L["covered"]:
            out.append(_f("text_covered", a["page"], a["block"], a["text"][:80], atom=a["id"]))
        if a["visible"] < L["visible"]:
            out.append(_f("text_cut", a["page"], a["block"], a["text"][:80], atom=a["id"], hidden_px=a["hiddenPx"]))
        if a["faint"]:
            out.append(_f("text_transparent", a["page"], a["block"], a["text"][:80], atom=a["id"]))
    body = {p["page"]: p["body"] for p in audit["pages"]}
    for b in audit["blocks"]:
        x = body[b["page"]]
        over = max(b["box"][3] - x[3], b["box"][2] - x[2], x[0] - b["box"][0])
        if over > 2:
            out.append(_f("outside_page_body", b["page"], b["id"], f"{b['variant']} leaves the page body by {over:.0f} px", px=round(over, 1)))
    crops = [_f("intentional_crop", i["page"], i["block"], "declared by the author") for i in audit["images"] if i["intentional"]]
    return {"schema": "apex.visual_integrity", "schema_version": SCHEMA_VERSION, "status": "FINDINGS" if out else "CLEAN",
            "findings": out, "allowed": crops,
            "engines": {"chromium": "EVALUATED", "mupdf": "NOT_EVALUATED", "pdfkit": "NOT_EVALUATED", **(engines or {})}}


def balance(audit: dict[str, Any]) -> dict[str, Any]:
    out, pages = [], []
    last = len(audit["pages"])
    run: list[tuple[int, Any]] = []
    for p in audit["pages"]:
        no, (x0, y0, x1, y1) = p["page"], p["body"]
        blocks = [b for b in audit["blocks"] if b["page"] == no and b["box"][3] > b["box"][1]]
        h = y1 - y0
        if not blocks:
            continue
        fill = (max(b["box"][3] for b in blocks) - y0) / h
        real = [b for b in blocks if b["role"] != "continued"]
        gaps = [b["box"][1] - a["box"][3] for a, b in zip(blocks, blocks[1:])]
        chars = sum(b["chars"] for b in real)
        f: list[dict[str, Any]] = []
        if p["role"] == "content":
            if fill < L["lone_fill"] or (len(real) == 1 and fill < 0.3):
                f.append(_f("lone_block", no, real[0]["id"] if real else None, f"the page is {100 * fill:.0f}% used"))
            elif fill < L["sparse_fill"] and no != last:
                f.append(_f("sparse_page", no, None, f"the page is {100 * fill:.0f}% used"))
            if fill > L["crowded_fill"] and chars > L["crowded_chars"]:
                f.append(_f("crowded_page", no, None, f"{chars} characters, {100 * fill:.0f}% used"))
            if real and real[-1]["role"] in ("head", "heading"):
                f.append(_f("stranded_heading", no, real[-1]["id"], "a heading is the last thing on the page"))
            elif real and "section-bar" in str(real[-1]["variant"]):
                f.append(_f("stranded_heading", no, None, "a section bar is the last thing on the page"))
            for (a, b), g in zip(zip(blocks, blocks[1:]), gaps):
                if a["boxed"] and b["boxed"] and a["role"] != "heading" and -L["overlap_px"] < g < L["touching_px"]:
                    f.append(_f("touching_panels", no, b["id"], f"{g:.0f} px between two boxes"))
            dark = [b for b in real if b["dark"]]
            if len(dark) > L["dark_boxes"]:
                f.append(_f("heavy_emphasis", no, None, f"{len(dark)} dark boxes on one page"))
            for b in real:                                    # (an empty column is a space to write in)
                if len(b["fill"]) > 1 and min(b["fill"]) > 0.05 and max(b["fill"]) - min(b["fill"]) > L["column_gap"] and b["box"][3] - b["box"][1] > 150:
                    f.append(_f("uneven_columns", no, b["id"], f"columns are {100 * min(b['fill']):.0f}–{100 * max(b['fill']):.0f}% full"))
            boxed = [g for (a, b), g in zip(zip(blocks, blocks[1:]), gaps) if a["boxed"] and b["boxed"] and a["role"] != "heading"]
            if len(boxed) > 2 and statistics.pstdev(boxed) > 14:
                f.append(_f("uneven_spacing", no, None, f"gaps between boxes from {min(boxed):.0f} to {max(boxed):.0f} px"))
        for b in real:
            if b["role"] in ("box",) and b["id"]:
                run = [*run, (no, b)] if run and run[-1][1]["variant"] == b["variant"] else [(no, b)]
                if len(run) == L["same_variant"] and len({x["id"] for _, x in run}) == len(run) and b["variant"] != "authored":
                    f.append(_f("monotony", no, b["id"], f"{len(run)} {b['variant']} in a row"))
        out += f
        pages.append({"page": no, "role": p["role"], "fill": round(fill, 3), "blocks": len(real), "characters": chars,
                      "dark_boxes": sum(b["dark"] for b in real), "findings": [x["kind"] for x in f]})
    fills = [p["fill"] for p in pages if p["role"] == "content"]
    empty = sum(max(0.0, L["roomy_fill"] - p["fill"]) for p in pages if p["role"] == "content" and p["page"] != last)
    penalty = sum(WEIGHT[x["kind"]] for x in out) + EMPTY * empty
    return {"schema": "apex.visual_balance", "schema_version": SCHEMA_VERSION, "mode": "REPORT_ONLY",
            "status": "FINDINGS" if out else "CLEAN", "penalty": round(penalty, 2),
            "score": round(100 / (1 + penalty / max(len(pages), 1)), 1),
            "mean_fill": round(statistics.fmean(fills), 3) if fills else None,
            "min_fill": min(fills, default=None), "pages_under_70": sum(f < L["roomy_fill"] for f in fills), "findings": out, "pages": pages,
            "note": "Heuristic. It ranks layouts and points at pages to look at; it does not judge design quality."}
