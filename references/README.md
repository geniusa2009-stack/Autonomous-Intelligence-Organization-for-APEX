# Approved design references

This folder holds the approved **Claude Design** exports from which the APEX Editorial Design System is built.
Registered 2026-12-01; the registry is `reference-manifest.json` (schema 2). The audit is in
`docs/design-system/REFERENCE_AUDIT.md`.

## Layout
```
references/
  00-claude-design-project/project.zip   the ONE Claude Design project export, unchanged; holds every design's HTML
  01-directory/reference.pdf             Global Scholarships & Schools Directory (A4)
  02-star-guide/reference.pdf            STAR Method Guide (Letter)
  03-berea-guide/reference.pdf           Berea College Fall 2027 Guide (Letter)
  04-berea-brief/NO_PDF.md               Berea 2027 Brief: approved, no PDF supplied yet
  05-tgs-spotlight/reference.pdf         TGS 2027-28 Spotlight (Letter)
  06-flex-global/reference.pdf           FLEX Global 2027-28 (Letter)
  07-template-engine/reference.pdf       APEX document engine component demo (Letter)
```
Every design is a file inside the single project archive, so the archive is stored once rather than once per folder.
Each manifest entry names its `source_html` inside the archive, with a SHA-256. Supplemental material (the ALA PDF
inside the archive), negative evidence (ApexDocument) and the excluded UWC page are listed under `supplemental` in the
manifest.

## Roles of each file
- **reference PDF:** the final visual reference. Generated output is compared against it at the reference's own
  page profile.
- **Project HTML (inside the zip):** the implementation reference for structure and CSS.
- Both are **immutable**. Never edit, re-export, "fix" or overwrite them; the files are read-only on disk. Record
  differences in `docs/design-system/REFERENCE_AUDIT.md` and `docs/handoff/KNOWN_ISSUES.md` instead.
- The reference PNG logo and fonts inside the archive are **reference assets**. They may be used only in `reference`
  render mode for regression, never as production brand assets (DECISIONS.md).

## Registering a new reference
1. Copy the files unchanged into `references/NN-<id>/` (and the project archive into `00-…/` if it changed: register
   a new archive, never overwrite the old one).
2. Add an entry to `references` in `reference-manifest.json` with SHA-256 values for every file.
3. Brand check: only **APEX** master-brand designs belong here. APEX MUN is a separate identity.

## Large files
GitHub rejects files over 100 MB and warns above 50 MB. The current largest file is 7.1 MB (`project.zip`); total
about 23.5 MB. See `docs/handoff/START_LOCAL.md` section 5 for enabling Git LFS if a future export exceeds 50 MB.
