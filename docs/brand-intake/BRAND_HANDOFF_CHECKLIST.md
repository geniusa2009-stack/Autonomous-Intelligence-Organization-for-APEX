# What do I need to give APEX ONE?

Six things. Nothing in the repository can stand in for them: the existing logo and robot are placeholders. The full
audit is in ASSET_INVENTORY.md.

| # | asset | required format | required evidence | example role in the package |
|---|---|---|---|---|
| 1 | Official APEX logo, for light backgrounds | SVG (vector) with a viewBox; transparent background; no embedded images; only official colours | it is the official logo (your approval in the manifest: `approved_by`, `approved_at`) | `logo/logo.svg` → role `logo` |
| 2 | Official APEX logo, light variant for dark/navy backgrounds | SVG, same rules; a **separate file** | same | `logo/logo-on-dark.svg` → role `logo_on_dark` |
| 3 | Official APEX robot / mascot | SVG, same rules | same | `mascot/robot.svg` → role `robot` |
| 4 | Approved font files, one per family used | .woff2, .woff, .ttf or .otf (real font files) | you confirm these are the official APEX fonts | `fonts/<file>` → `font_files` |
| 5 | Licence evidence for each font | the licence text (e.g. the OFL text shipped with the font) or the purchase receipt / licence certificate; .txt, .md or .pdf, at least 200 bytes | the licence name (e.g. `OFL-1.1`) | `fonts/licences/<file>` → `font_licences` |
| 6 | Confirmed brand colours **and** completed usage rules | colours as `#RRGGBB` in the manifest; rules in `usage_rules.md` (from usage_rules.example.md) | your approval (name + date) | `palette`, `usage`, `usage_rules.md` |

Optional: `logo/watermark.svg`, used at ≤ 6 % opacity.

## Notes
- The repository's IBM Plex Sans Arabic, Readex Pro and IBM Plex Mono files (OFL) may be used as item 4 **if you
  confirm they are the APEX fonts**. You still have to add item 5: the full OFL licence text for each family.
- The colours in `config/apex_brand.yaml` are candidates for item 6, not confirmed values.
- You never type checksums: `apex-one brand checksums brand/` computes them.
- Every file in the package must be named in the manifest. Remove drafts, PNG exports and source files (.ai, .psd)
  before running `apex-one brand doctor`.
