"""The two proven editorial migration paths stay separate (docs/design-system/EDITORIAL_ARCHITECTURE.md).

Template-engine path (STAR, Berea) and React / dc-runtime path (TGS, FLEX) share only the common infrastructure:
pinned reference assets, page profiles, render modes, tokens, the Chromium renderer, visual diff and QA. Neither
path's reader, components, composition, chrome or bidi may be pulled into the other without a recorded decision."""

import ast
from pathlib import Path

import pytest
import yaml

from apex_one.settings import REPO_ROOT

ED = "apex_one.document.editorial"
ENGINE = {f"{ED}.guide_blocks", f"{ED}.guide_document", f"{ED}.engine_chrome", f"{ED}.fields", f"{ED}.bidi",
          f"{ED}.dom"}
REACT = {f"{ED}.dc_source", f"{ED}.docpage_blocks", f"{ED}.docpage_document"}
FILES = {
    "engine": ["apex_one/document/editorial/guide_blocks.py", "apex_one/document/editorial/guide_document.py",
               "apex_one/document/editorial/engine_chrome.py", "apex_one/document/editorial/fields.py",
               "apex_one/document/editorial/bidi.py", "apex_one/document/editorial/engine_snapshot.py",
               "scripts/migrate_engine_reference.py"],
    "react": ["apex_one/document/editorial/dc_source.py", "apex_one/document/editorial/docpage_blocks.py",
              "apex_one/document/editorial/docpage_document.py", "scripts/migrate_react_reference.py"],
}


def _imports(rel: str) -> set[str]:
    tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
            out.update(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
    return out


@pytest.mark.parametrize("path, forbidden", [("engine", REACT), ("react", ENGINE)])
def test_migration_paths_do_not_import_each_other(path, forbidden):
    for rel in FILES[path]:
        assert not (_imports(rel) & forbidden), f"{rel} crosses into the other migration path"


def test_both_paths_use_the_shared_infrastructure():
    for path in FILES:
        used = set().union(*(_imports(rel) for rel in FILES[path]))
        assert {f"{ED}.reference_assets", f"{ED}.modes", f"{ED}.tokens"} <= used, path


def test_every_reproduced_document_belongs_to_exactly_one_path():
    content = REPO_ROOT / "apex_one" / "document" / "editorial" / "content"
    paths = {}
    for f in sorted(content.glob("*.yaml")):
        d = yaml.safe_load(f.read_text(encoding="utf-8"))
        src = d.get("source") or {}
        if "entries" in d:
            paths[f.stem] = "directory"
        elif str(src.get("engine", "")).startswith("dc-runtime"):
            paths[f.stem] = "react"
        elif "stylesheet" in (d.get("document") or {}):      # null when the source uses the engine CSS only
            paths[f.stem] = "engine"
    assert paths == {"global_scholarships_directory": "directory", "star_method_guide": "engine",
                     "berea_guide": "engine", "berea_brief": "engine", "engine_demo": "engine",
                     "tgs_spotlight": "react",
                     "flex_global": "react"}
