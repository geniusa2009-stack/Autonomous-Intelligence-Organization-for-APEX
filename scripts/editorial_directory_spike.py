"""Page-profile spike: reproduce the approved A4 Directory with both scaling methods and measure each against the
approved reference PDF. Writes PDFs, per-page rasters/diffs and metrics JSON. Never writes a baseline.

usage: .venv/bin/python scripts/editorial_directory_spike.py [out_dir]   (default artifacts/lab/editorial-spike)"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from apex_one.document.editorial.render import render_reference_directory
from apex_one.document.editorial.visual_diff import compare_pdfs
from apex_one.settings import REPO_ROOT

REFERENCE = REPO_ROOT / "references" / "01-directory" / "reference.pdf"


def main(out: Path) -> dict:
    summary = {}
    for method in ("zoom", "transform"):
        res = render_reference_directory(out / method, profile_id="A4", method=method)
        per_dpi = {}
        for dpi in (72, 150, 300):
            rep = compare_pdfs(REFERENCE, res.pdf_path, dpi=dpi, diff_dir=out / method / f"diff-{dpi}dpi")
            (out / method / f"comparison-{dpi}dpi.json").write_text(rep.to_json(), encoding="utf-8")
            per_dpi[dpi] = {
                "pages": [(p.page, p.changed_pct_any, p.changed_pct_t8, p.changed_pct_t32, p.mean_abs, p.max_abs)
                          for p in rep.pages],
                "text_equal": all(t.text_equal for t in rep.text),
                "line_breaks_equal": [t.line_breaks_equal for t in rep.text],
                "max_word_shift_px": [t.max_shift_px for t in rep.text],
                "mean_word_shift_px": [t.mean_shift_px for t in rep.text],
                "fonts_equal": rep.fonts_ref == rep.fonts_cand, "fonts": rep.fonts_cand,
                "images_equal": rep.images_ref == rep.images_cand,
                "images_ref": len(rep.images_ref), "images_cand": len(rep.images_cand),
                "vector_paths": [rep.vector_paths_ref, rep.vector_paths_cand],
                "page_size_pt": [rep.size_ref_pt, rep.size_cand_pt],
            }
        g = res.geometry
        summary[method] = {"pdf": str(res.pdf_path), "fonts_loaded": res.fonts_loaded,
                           "blocked_requests": res.blocked_requests, "sheets": [s["sheet"] for s in g["sheets"]],
                           "footers": g["allFooters"], "robots": g["allRobots"],
                           "overflowing": sum(len(s["overflowing"]) for s in g["sheets"]),
                           "clipped": sum(len(s["clipped"]) for s in g["sheets"]), "diff": per_dpi}
    (out / "spike-summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "artifacts" / "lab" / "editorial-spike"
    s = main(target)
    for m, v in s.items():
        print(m, {dpi: [p[3] for p in d["pages"]] for dpi, d in v["diff"].items()},
              "text_equal", v["diff"][150]["text_equal"], "paths", v["diff"][150]["vector_paths"])
    print("written:", target)
