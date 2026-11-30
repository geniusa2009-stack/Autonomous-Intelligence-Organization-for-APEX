# CLAUDE.md

**APEX** is a student-opportunity organisation: Egyptian-Arabic/English guides to scholarships and programmes. This
repository is **APEX ONE**: Python 3.13 + HTML/CSS + Playwright/Chromium. It turns structured, fact-locked content
into A4 PDF guides. The current goal is the **APEX Editorial Design System**: reusable coded templates built from
approved Claude Design references, producing production-quality APEX PDFs.

Before editing, read `docs/handoff/LOCAL_SESSION_HANDOFF.md`, then `DECISIONS.md`, `KNOWN_ISSUES.md` and
`NEXT_STEPS.md` in the same folder.

## Rules
- **Approved references** live in `references/` (see `references/README.md`). Never redesign them, and never modify
  or overwrite any file there.
- The **reference PDF** is the visual source of truth. The Project HTML is the implementation reference.
- **APEX ≠ APEX MUN.** Never use APEX MUN logos, emblems, fonts or colours for APEX. Never invent, redraw or
  substitute brand assets. Only `apex-one brand import` installs brand files.
- **Real A4 only:** one `section.page` (210 × 297 mm) per printed page, with each footer and robot inside its own
  page.
- **Vector PDF via Chromium.** Never rasterize pages into images.
- Keep content separate from design. Facts come only from Fact Locks; dates only from `apex_one/core/dates.py`.
- After any design change, run visual QA: render the PDF, run the print/geometry QA (`tests/test_render_qa.py`), and
  compare against the reference PDF.
- Run `.venv/bin/python -m pytest -q` before committing.
- Do not change routing, memory policy or `config/production_acceptance.yaml`, and do not run
  `apex-one release baseline --write`, without the deliberate workflow in `PRODUCTION_ACCEPTANCE.md`.
- Never commit secrets, approver tokens, `.env`, `var/` or `.venv/`.
