# Asset checklist (tick before running `apex-one brand doctor brand/`)

## Each SVG (`logo/logo.svg`, `logo/logo-on-dark.svg`, `mascot/robot.svg`, optional `logo/watermark.svg`)
- [ ] It is the **official** artwork, not a draft, mock-up or AI-generated look-alike.
- [ ] Exported as SVG (vector), not a PNG/JPG renamed to .svg.
- [ ] The `<svg>` element has a `viewBox`. Width and height are > 0, and the longer side is at most 12× the shorter.
- [ ] No embedded images: no `<image>`, no `data:image/png` / `data:image/jpeg`.
- [ ] No `<script>`.
- [ ] Every colour used is in the manifest `palette`. Text converted to outlines is fine.
- [ ] Transparent background: no full-page rectangle behind the mark. *(Not machine-checked; look at it.)*
- [ ] `logo-on-dark.svg` reads clearly on navy. *(Not machine-checked; look at it.)*
- [ ] Each role is a different file.

## Folder
- [ ] The layout matches BRAND_PACKAGE_INTAKE.md section 1.
- [ ] No shortcuts or symbolic links. No paths with `..`.
- [ ] No extra files: drafts, PNG exports, .ai/.psd/.fig sources, zips. Only README and hidden OS files are ignored.
- [ ] `manifest.yaml` at the top level, started from `docs/brand-intake/manifest.example.yaml`, with **no**
      `REPLACE_WITH_VERIFIED_VALUE` left and no key written twice.
- [ ] `usage_rules.md` at the top level, started from `docs/brand-intake/usage_rules.example.md`, with every
      `OWNER DECISION REQUIRED` answered.
- [ ] Checksums pasted from `apex-one brand checksums brand/`, run **after** the last file change.
