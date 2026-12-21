"""Editorial reference reproduction (template-engine guides and React-source DocPage documents): Letter (compared with the approved PDF at 72/150/300 dpi) and the A4 reflow
(no approved A4 PDF exists: geometry/overflow QA only, for human review). Writes PDFs, metrics JSON and the diff
images of the most informative resolution (150 dpi); other resolutions are measured, not kept. Never writes a baseline.

usage: .venv/bin/python scripts/editorial_guide_reproduction.py <name> [out_dir]
       name: star_method_guide | berea_guide | tgs_spotlight | flex_global   (default out_dir: artifacts/lab/editorial-<name>)"""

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
              "flex_global": REPO_ROOT / "references" / "06-flex-global" / "reference.pdf"}
FONTS = {"DejaVu Sans", "Noto Naskh Arabic"}              # the faces Chromium reports drawing glyphs (any CSS alias)
DOCPAGE = {"tgs_spotlight", "flex_global"}                                              # React-source documents (DocPage chrome)


def _render(name: str, out: Path, profile_id: str):
    if name in DOCPAGE:
        return render_reference_docpage(name, out, profile_id=profile_id)
    return render_reference_guide(name, out, profile_id=profile_id)


def main(name: str, out: Path) -> dict:
    reference = REFERENCES[name]
    summary: dict = {"document": name}
    letter = _render(name, out / "letter", "LETTER")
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
    summary["letter"] = {"pdf": str(letter.pdf_path), "pages": len(letter.geometry["sheets"]), "diff": diff,
                         "rendered_fonts": letter.rendered_fonts,
                         "qa_profile_issues": [i.model_dump() for i in evaluate(letter.style_audit, letter.geometry,
                                                                                letter.rendered_fonts, FONTS)]}
    a4 = _render(name, out / "a4", "A4")
    g = a4.geometry
    summary["a4"] = {"pdf": str(a4.pdf_path), "pages": len(g["sheets"]), "footers": g["allFooters"],
                     "robots": g["allRobots"], "overflow_pages": [s["index"] for s in g["sheets"] if s["overflowing"]],
                     "page_numbers": [s["pageNumbers"][0]["text"] for s in g["sheets"]],
                     "rendered_fonts": a4.rendered_fonts,
                     "qa_profile_issues": [i.model_dump() for i in evaluate(a4.style_audit, g, a4.rendered_fonts, FONTS)]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    return summary


if __name__ == "__main__":
    doc_name = sys.argv[1]
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO_ROOT / "artifacts" / "lab" / f"editorial-{doc_name}"
    s = main(doc_name, target)
    n = s["letter"]["pages"]
    for dpi, d in s["letter"]["diff"].items():
        nz = [(p[0], p[1], p[3]) for p in d["pages"] if p[1] > 0]
        print(f"letter {dpi}dpi: nonzero pages {nz} text_equal {d['text_equal_pages']}/{n} "
              f"breaks_equal {d['line_breaks_equal_pages']}/{n} max_shift {d['max_word_shift_px']}")
    print("a4:", {k: v for k, v in s["a4"].items() if k not in ("page_numbers", "rendered_fonts")})
    print("written:", target)
