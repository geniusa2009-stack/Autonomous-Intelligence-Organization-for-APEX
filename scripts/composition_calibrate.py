"""Visual balance and integrity of the approved references, as they are: the limits must not flag approved pages.

    python scripts/composition_calibrate.py [name ...]      → artifacts/composition/calibration/<name>.json
Read-only for the references: their committed content is compiled to a work folder and looked at, never printed or changed."""
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

from apex_one.document.composition.measure import Session
from apex_one.document.composition.visual import balance, integrity
from apex_one.document.editorial.guide_document import CONTENT_DIR
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import build_docpage_html, build_guide_html
from apex_one.document.page_profiles import get_profile

OUT = Path("artifacts/composition/calibration")
OUT.mkdir(parents=True, exist_ok=True)
names = sys.argv[1:] or [p.stem for p in sorted(CONTENT_DIR.glob("*.yaml"))]
with Session(OUT / "work") as s:
    for n in names:
        doc = yaml.safe_load((CONTENT_DIR / f"{n}.yaml").read_text(encoding="utf-8"))
        build = build_docpage_html if doc.get("kind") == "docpage" else build_guide_html
        prof = get_profile("LETTER")
        a = s.audit(build(n, s.work, profile=prof, mode=RenderMode.REFERENCE), prof)["composition"]
        b, i = balance(a), integrity(a)
        (OUT / f"{n}.json").write_text(json.dumps({"balance": b, "integrity": i}, ensure_ascii=False, indent=1))
        print(n, "pages", len(a["pages"]), "score", b["score"], dict(Counter(f["kind"] for f in b["findings"])), "integrity",
              dict(Counter(f["kind"] for f in i["findings"])))
        for f in (b["findings"] + i["findings"])[:6]:
            print("    ", f["kind"], "p", f["page"], f["detail"][:110], f["block"])
