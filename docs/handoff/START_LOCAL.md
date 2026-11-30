# Start the local session

## 1. Get the code
```
git clone https://github.com/geniusa2009-stack/Autonomous-Intelligence-Organization-for-APEX.git
cd Autonomous-Intelligence-Organization-for-APEX
git checkout claude/charming-archimedes-2guzc9
git pull
```

## 2. Install (Python 3.12 or newer; developed on 3.13)
```
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e ".[dev,pdf-fallback]"
python -m playwright install chromium  # the PDF renderer; the cloud container had it preinstalled
```
- `pdf-fallback` installs WeasyPrint, which needs Pango/Cairo system libraries. Skip it if those libraries are
  missing: one test (`tests/test_render_qa.py`) then skips instead of passing.
- Model weights (`var/models/`) are **not** needed for the design-system work and are not in git.

## 3. Verify
```
.venv/bin/python -m pytest -q          # expected: 264 passed (about 5–6 minutes; browser tests use Chromium)
.venv/bin/apex-one release baseline     # expected: ... UNCHANGED
.venv/bin/apex-one release check        # expected: BLOCKED on brand, approver, real opportunity
```

## 4. Develop
```
.venv/bin/apex-one --help                                       # every command
.venv/bin/apex-one benchmark --suite golden --quality ultra     # the offline golden guide: content → A4 PDF
.venv/bin/apex-one api                                          # local API + studio on 127.0.0.1:8787
```
The golden run writes its PDF to `artifacts/jobs/<job_id>/final.pdf`. `artifacts/jobs/` is gitignored.

## 5. Where to put the Claude Design references
Copy each exported project into its own numbered folder under `references/`:
```
references/
  01-directory/
    project.zip        ← the Claude Design project export, unchanged
    reference.pdf      ← the approved PDF for that design, unchanged
  02-star-guide/
    project.zip
    reference.pdf
  03-<short-name>/
  ...
  09-<short-name>/
```
Use lowercase-hyphen short names. Then register every folder in `references/reference-manifest.json`; see
`references/README.md`.

**Large files.**
- GitHub rejects files over 100 MB and warns above 50 MB.
- Before the first `git add` of the references, check the sizes:
  ```
  find references -type f -size +50M
  ```
- If any file is listed, configure Git LFS **before** adding the files:
  ```
  git lfs install
  git lfs track "references/**/*.zip" "references/**/*.pdf"
  git add .gitattributes
  ```
- Git LFS is not configured in the repository yet, because nothing large has been added.

## 6. Read first, in this order
1. `docs/handoff/LOCAL_SESSION_HANDOFF.md`
2. `docs/handoff/DECISIONS.md`
3. `docs/handoff/KNOWN_ISSUES.md`
4. `docs/handoff/NEXT_STEPS.md`
5. `references/README.md`
