"""Composed experimental builds of the real candidates and of different document families, on Letter and A4.

    python scripts/composition_validate.py [name ...] [--paper LETTER|A4]     → artifacts/composition/real/<name>-<paper>/

The manual candidates are only read: their YAML is lifted to structured content (same words, no pages) and built elsewhere.
Resumable: a build whose engine sources, content and evidence are unchanged is kept. `synthetic-*` are test fixtures, not
documents. Everything is REPORT_ONLY; nothing here is a release."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apex_one.compute.local.host import Meter  # noqa: E402
from apex_one.document.composition.model import lift_guide  # noqa: E402
from apex_one.document.editorial.candidate import build_candidate  # noqa: E402
from apex_one.document.editorial.guide_document import load_guide  # noqa: E402
from tests import composition_corpus as corpus  # noqa: E402

OUT = Path("artifacts/composition/real")


def manual(name: str):
    return lambda: lift_guide(yaml.safe_load(Path(f"artifacts/candidates/{name}.yaml").read_text(encoding="utf-8")))


DOCS = {"culver": manual("culver-batten-2027-2028"), "afs": manual("afs-global-stem-2027"), "exeter": manual("phillips-exeter-2027-2028"),
        "star-instructional": lambda: lift_guide(load_guide("star_method_guide")),
        "synthetic-english-handbook": lambda: corpus.handbook(7), "synthetic-directory": lambda: corpus.directory(7),
        "synthetic-technical": lambda: corpus.technical(7), "synthetic-extremes": corpus.extremes}


def engine_key() -> str:
    h = hashlib.sha256()
    for d in ("apex_one/document/composition", "apex_one/document/editorial", "apex_one/qa/editorial"):
        for p in sorted(Path(d).rglob("*")):
            if p.suffix in (".py", ".js", ".css"):
                h.update(p.read_bytes())
    return h.hexdigest()[:16]


def summary(d: Path) -> dict:
    c = json.loads((d / "candidate.json").read_text(encoding="utf-8"))
    comp = {n: json.loads((d / "composition" / f"{n}.json").read_text(encoding="utf-8"))
            for n in ("content_completeness", "visual_balance", "visual_integrity", "repair_attempts")}
    f = comp["content_completeness"]
    return {"composition": c.get("composition"), "completeness": f["status"], "atoms": f["expected"]["atoms"],
            **{k: len(f[k]) for k in ("missing", "duplicated", "changed", "reordered", "hidden", "unverified", "verified_by_ink")},
            "integrity": [x["detail"] for x in comp["visual_integrity"]["findings"]], "engines": comp["visual_integrity"]["engines"],
            "balance": comp["visual_balance"]["score"], "balance_findings": [x["kind"] for x in comp["visual_balance"]["findings"]],
            "repairs": len(comp["repair_attempts"]["attempts"])}


def main(argv: list[str]) -> None:
    papers = [argv[argv.index("--paper") + 1]] if "--paper" in argv else ["LETTER", "A4"]
    names = [a for a in argv if a in DOCS] or list(DOCS)
    OUT.mkdir(parents=True, exist_ok=True)
    key = engine_key()
    for n in names:
        src = OUT / f"{n}.yaml"
        src.write_text(yaml.safe_dump(DOCS[n](), allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
        for p in papers:
            d, note = OUT / f"{n}-{p}", OUT / f"{n}-{p}.json"
            tag = f"{key}:{hashlib.sha256(src.read_bytes()).hexdigest()[:16]}"
            if note.exists() and json.loads(note.read_text(encoding="utf-8")).get("tag") == tag:
                print("kept", n, p)
                continue
            with Meter() as m:
                dec = build_candidate(src, d, profile_id=p)
            rec = {"tag": tag, "document": n, "paper": p, "decision": dec, **summary(d), "resources": m.as_dict()}
            note.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            print(n, p, rec["composition"], {k: rec[k] for k in ("completeness", "missing", "unverified", "verified_by_ink", "integrity", "balance", "repairs")},
                  rec["resources"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
