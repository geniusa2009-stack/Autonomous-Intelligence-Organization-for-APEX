# Approved design references

This folder holds the approved **Claude Design** exports from which the APEX Editorial Design System is built.

**As of 2026-11-30 no reference has been supplied.** `reference-manifest.json` therefore lists none. Its
`_example_DO_NOT_USE` entry only shows the shape of an entry.

## Layout
```
references/
  01-<id>/project.zip     the Claude Design project export, byte-for-byte as delivered
  01-<id>/reference.pdf   the approved PDF of that design
  02-<id>/...
```

## Roles of each file
- **reference PDF:** the final visual reference. The generated output is compared against it.
- **Project HTML (inside the zip):** the implementation reference for structure and CSS.
- Both are **immutable**. Never edit, re-export, "fix" or overwrite them. Record differences in
  `REFERENCE_AUDIT.md` and `docs/handoff/KNOWN_ISSUES.md` instead.

## Registering a reference
1. Copy the files into `references/NN-<id>/`.
2. Add an entry to `references` in `reference-manifest.json` with `sha256sum` values for both files.
3. Brand check: only **APEX** master-brand designs belong here. APEX MUN is a separate identity.

## Large files
GitHub rejects files over 100 MB and warns above 50 MB. See `docs/handoff/START_LOCAL.md` section 5 for enabling Git
LFS before adding large exports.
