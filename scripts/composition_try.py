"""Compose one content file (guide or composition YAML) and print it to PDF: a quick look, not a candidate."""
import json
import sys
from pathlib import Path

import yaml

from apex_one.compute.local.host import Meter
from apex_one.document.composition.engine import compose, verify
from apex_one.document.composition.measure import Session
from apex_one.document.composition.model import lift_guide
from apex_one.document.editorial.modes import RenderMode
from apex_one.document.editorial.render import build_guide_html, render_html_to_pdf
from apex_one.document.editorial.text_layout import TextLayout

src, out, prof = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "LETTER"
doc = yaml.safe_load(src.read_text(encoding="utf-8"))
doc = doc if doc.get("kind") == "composition" else lift_guide(doc)
out.mkdir(parents=True, exist_ok=True)
with Meter() as m:
    with Session(out / "work", out / "cache.sqlite") as s:
        c = compose(doc, profile_id=prof, session=s, on_event=print)
        s.release()
        html = build_guide_html("final", out, profile=c.profile, mode=RenderMode.REFERENCE, doc=c.doc, text_layout=TextLayout.COHERENT)
        render_html_to_pdf(html, out / "final.pdf", c.profile, method="zoom", mode=RenderMode.REFERENCE)
        rep = verify(c, html, out / "final.pdf", s)["content_completeness.json"]
(out / 'audit.json').write_text(json.dumps(c.final.audit['composition'], ensure_ascii=False))
print(c.status, c.first.score, "->", c.final.score, "pages", len(c.final.layout.pages), c.timing, c.stats, m.as_dict())
print("ink", [(x["text_match"], x["ink_match"]) for x in rep["verified_by_ink"]])
print("completeness", rep["status"], {k: len(rep[k]) for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unidentified", "unverified")})
for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unidentified", "unverified"):
    for x in rep[k][:4]:
        print("  ", k, json.dumps(x, ensure_ascii=False)[:260])
for f in c.final.integrity["findings"][:8] + c.final.balance["findings"][:12]:
    print("  ", f)
print("   fill", [p["fill"] for p in c.final.balance["pages"]], c.final.diagnostics)
