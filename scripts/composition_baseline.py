"""Measured baseline of the existing editorial path (no composition code involved): compiled-HTML hashes of every approved
reference, and render cost plus QA result of the real candidates and one DocPage document. Resumable: finished
documents are kept. Usage: python scripts/composition_baseline.py [out_dir]"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from apex_one.compute.local.host import Meter, host_state, wait_for_room
from apex_one.document.editorial import guide_blocks, docpage_blocks
from apex_one.document.editorial.candidate import build_candidate
from apex_one.document.editorial.directory import load_directory
from apex_one.document.editorial.docpage_document import load_docpage
from apex_one.document.editorial.guide_document import load_guide
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import build_directory_html, build_docpage_html, build_guide_html
from apex_one.document.page_profiles import get_profile
from apex_one.qa.editorial.report import sha256_file
from apex_one.settings import REPO_ROOT

GUIDES, DOCPAGES = ("star_method_guide", "berea_guide", "berea_brief", "engine_demo"), ("tgs_spotlight", "flex_global")
CONTENT = REPO_ROOT / "apex_one/document/editorial/content"
CAND = REPO_ROOT / "artifacts/candidates"


def reference_html(tmp: Path) -> dict[str, str]:
    out = {}
    for pid in ("LETTER", "A4"):
        prof = get_profile(pid)
        for n in GUIDES:
            out[f"{n}:{pid}"] = sha256_file(build_guide_html(n, tmp, profile=prof, mode=RenderMode.REFERENCE))
        for n in DOCPAGES:
            out[f"{n}:{pid}"] = sha256_file(build_docpage_html(n, tmp, profile=prof, mode=RenderMode.REFERENCE))
        out[f"directory:{pid}"] = sha256_file(build_directory_html(tmp, profile=prof, method="zoom",
                                                                   mode=RenderMode.REFERENCE, content=load_directory()))
    return out


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    html = reference_html(out / "tmp")
    (out / "reference_html.json").write_text(json.dumps(html, indent=1), encoding="utf-8")
    p = out / "documents.json"
    docs = json.loads(p.read_text()) if p.exists() else {}
    sources = {"afs": CAND / "afs-global-stem-2027.yaml", "exeter": CAND / "phillips-exeter-2027-2028.yaml",
               "culver": CAND / "culver-batten-2027-2028.yaml", "tgs-docpage": CONTENT / "tgs_spotlight.yaml"}
    for name, src in sources.items():
        if name in docs or not src.exists():
            continue
        wait = wait_for_room(timeout_s=600)
        work = out / "tmp" / name
        with Meter() as m:
            dec = build_candidate(src, work, profile_id="LETTER")
        cand = json.loads((work / "candidate.json").read_text(encoding="utf-8"))
        cov = (docpage_blocks if name.startswith("tgs") else guide_blocks).coverage(
            (load_docpage("tgs_spotlight") if name.startswith("tgs") else __import__("yaml").safe_load(
                src.read_text(encoding="utf-8")))["pages"])
        docs[name] = {"cost": m.as_dict(), "host": wait["state"], "pages": cand.get("page_count"),
                      "failed": cand.get("error"), "qa": dec["editorial_qa"]["counts"],
                      "html_sha256": cand.get("compiled_html_sha256"),
                      "typed_pct": cov.get("typed_pct"), "source_sha256": sha256_file(src)}
        p.write_text(json.dumps(docs, indent=1), encoding="utf-8")
        shutil.rmtree(work, ignore_errors=True)
        print(name, docs[name]["cost"], docs[name]["pages"], docs[name]["qa"], docs[name]["failed"], flush=True)
    print("host", host_state().as_dict(), "guides", [load_guide(n)["id"] for n in GUIDES])


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "artifacts/composition/baseline")
