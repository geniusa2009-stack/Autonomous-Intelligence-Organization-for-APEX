"""Editorial reference reproduction (template-engine guides and React-source DocPage documents): Letter (compared with the approved PDF at 72/150/300 dpi) and the A4 reflow.
A document approved WITHOUT a PDF (STRUCTURAL) is never pixel-compared: its Letter build is compared with the approved
engine source run in the same Chromium (DOM, element and text-run geometry, computed styles, images; engine_snapshot)
(no approved A4 PDF exists: geometry/overflow QA only, for human review). Writes PDFs, metrics JSON and the diff
images of the most informative resolution (150 dpi); other resolutions are measured, not kept. Never writes a baseline.

usage: .venv/bin/python scripts/editorial_guide_reproduction.py <name> [out_dir]
       name: star_method_guide | berea_guide | berea_brief | tgs_spotlight | flex_global | engine_demo
       (default out_dir: artifacts/lab/editorial-<name>)"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from apex_one.document.editorial.render import render_reference_docpage, render_reference_guide
from apex_one.document.editorial.visual_diff import compare_pdfs
from apex_one.qa.editorial import evaluate
from apex_one.settings import REPO_ROOT

REFERENCES = {"star_method_guide": REPO_ROOT / "references" / "02-star-guide" / "reference.pdf",
              "berea_guide": REPO_ROOT / "references" / "03-berea-guide" / "reference.pdf",
              "tgs_spotlight": REPO_ROOT / "references" / "05-tgs-spotlight" / "reference.pdf",
              "flex_global": REPO_ROOT / "references" / "06-flex-global" / "reference.pdf",
              "engine_demo": REPO_ROOT / "references" / "07-template-engine" / "reference.pdf"}
FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}              # the faces Chromium reports drawing glyphs (any CSS alias)
DOCPAGE = {"tgs_spotlight", "flex_global"}
# approved without a PDF: source member and page count (structural / geometry reproduction, no pixel parity claimed)
STRUCTURAL = {"berea_brief": ("documents/berea-2027/Berea 2027 Brief.html", 27)}
# template-engine documents that have BOTH an approved PDF and a runnable engine source: both gates are required
# (engine-runtime equivalence AND PDF parity); neither alone is accepted
DUAL_GATE = {"engine_demo": ("templates/apex-document/demo.html", 10)}


def _render(name: str, out: Path, profile_id: str):
    if name in DOCPAGE:
        return render_reference_docpage(name, out, profile_id=profile_id)
    return render_reference_guide(name, out, profile_id=profile_id)


def _density(res) -> list[dict]:
    return [{"page": pg["index"], "cards": pg["cards"], "boxes": pg.get("boxes", 0)} for pg in res.style_audit]


def _structural(name: str, out: Path, letter) -> dict:
    from apex_one.document.editorial import engine_snapshot as es

    member, n = {**STRUCTURAL, **DUAL_GATE}[name]
    engine = es.snapshot(es.extract_engine_source(member, out / "engine-source"), pages=n, engine=True)
    native = es.snapshot(letter.html_path, pages=n)
    cmp = es.compare(engine, native)
    (out / "letter" / "source-equivalence.json").write_text(json.dumps(cmp, indent=1, ensure_ascii=False),
                                                            encoding="utf-8")
    pp = cmp["per_page"]
    return {"pages": cmp["pages"], "equivalent": cmp["equivalent"],
            "dom_equal_pages": sum(d["dom_equal"] for d in pp), "text_equal_pages": sum(d["text_equal"] for d in pp),
            "styles_equal_pages": sum(d["styles_equal"] for d in pp),
            "images_equal_pages": sum(d["images_equal"] for d in pp),
            "elements": sum(d["elements"][0] for d in pp), "text_runs": sum(d["text_runs"] for d in pp),
            "max_element_shift_px": max(d["max_element_shift_px"] for d in pp),
            "max_text_shift_px": max(d["max_text_shift_px"] for d in pp),
            "engine_overflow_pages": [d["page"] for d in pp if d["overflowing"][0]],
            "network": {"engine": engine["blocked"], "native": native["blocked"]}}


def main(name: str, out: Path) -> dict:
    summary: dict = {"document": name}
    letter = _render(name, out / "letter", "LETTER")
    if name in STRUCTURAL:
        summary["letter"] = {"pdf": str(letter.pdf_path), "pages": len(letter.geometry["sheets"]),
                             "pixel_parity": "not claimed: no approved PDF",
                             "source_equivalence": _structural(name, out, letter),
                             "density": _density(letter), "rendered_fonts": letter.rendered_fonts,
                             "blocked_requests": letter.blocked_requests,
                             "qa_profile_issues": [i.model_dump() for i in evaluate(
                                 letter.style_audit, letter.geometry, letter.rendered_fonts, FONTS)]}
        return _a4(name, out, summary)
    reference = REFERENCES[name]
    diff = {}
    for dpi in (72, 150, 300):
        rep = compare_pdfs(reference, letter.pdf_path, dpi=dpi,
                           diff_dir=out / "letter" / "diff-150dpi" if dpi == 150 else None)
        (out / "letter" / f"comparison-{dpi}dpi.json").write_text(rep.to_json(), encoding="utf-8")
        diff[dpi] = {"pages": [(p.page, p.changed_pct_any, p.changed_pct_t8, p.changed_pct_t32, p.mean_abs, p.max_abs)
                               for p in rep.pages],
                     "text_equal_pages": sum(t.text_equal for t in rep.text),
                     "line_breaks_equal_pages": sum(t.line_breaks_equal for t in rep.text),
                     "max_word_shift_px": max(t.max_shift_px for t in rep.text),
                     "fonts_equal": rep.fonts_ref == rep.fonts_cand, "images_equal": rep.images_ref == rep.images_cand,
                     "vector_paths_equal": rep.vector_paths_ref == rep.vector_paths_cand}
    if name in DUAL_GATE:
        summary["source_equivalence"] = _structural(name, out, letter)
    summary["letter"] = {"pdf": str(letter.pdf_path), "pages": len(letter.geometry["sheets"]), "diff": diff,
                         "rendered_fonts": letter.rendered_fonts,
                         "qa_profile_issues": [i.model_dump() for i in evaluate(letter.style_audit, letter.geometry,
                                                                                letter.rendered_fonts, FONTS)]}
    return _a4(name, out, summary)


def _a4(name: str, out: Path, summary: dict) -> dict:
    a4 = _render(name, out / "a4", "A4")
    g = a4.geometry
    summary["a4"] = {"pdf": str(a4.pdf_path), "pages": len(g["sheets"]), "footers": g["allFooters"],
                     "robots": g["allRobots"], "overflow_pages": [s["index"] for s in g["sheets"] if s["overflowing"]],
                     "page_numbers": [s["pageNumbers"][0]["text"] for s in g["sheets"]],
                     "rendered_fonts": a4.rendered_fonts, "density": _density(a4),
                     "qa_profile_issues": [i.model_dump() for i in evaluate(a4.style_audit, g, a4.rendered_fonts, FONTS)]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    return summary


if __name__ == "__main__":
    doc_name = sys.argv[1]
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO_ROOT / "artifacts" / "lab" / f"editorial-{doc_name}"
    s = main(doc_name, target)
    n = s["letter"]["pages"]
    if "source_equivalence" in s["letter"]:
        print("letter source equivalence:", s["letter"]["source_equivalence"])
    if "source_equivalence" in s:
        print("letter source equivalence:", s["source_equivalence"])
    for dpi, d in s["letter"].get("diff", {}).items():
        nz = [(p[0], p[1], p[3]) for p in d["pages"] if p[1] > 0]
        print(f"letter {dpi}dpi: nonzero pages {nz} text_equal {d['text_equal_pages']}/{n} "
              f"breaks_equal {d['line_breaks_equal_pages']}/{n} max_shift {d['max_word_shift_px']}")
    print("a4:", {k: v for k, v in s["a4"].items() if k not in ("page_numbers", "rendered_fonts")})
    print("written:", target)
