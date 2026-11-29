# Brand intake workspace

This folder helps you **prepare** the official APEX brand package. **It is not a brand package and can never be
imported:**
- it contains no logo, mascot or font files;
- its manifest is named `manifest.example.yaml` (the importer reads only `manifest.yaml`);
- every value you must supply reads `REPLACE_WITH_VERIFIED_VALUE`, which the importer rejects.

`apex-one brand doctor docs/brand-intake` prints NOT_READY_FOR_IMPORT on purpose.

| file | what it is for |
|---|---|
| BRAND_HANDOFF_CHECKLIST.md | **start here:** the six things to supply |
| ASSET_INVENTORY.md | what already exists in the repository and why none of it can enter the package as it is |
| manifest.example.yaml | the manifest template, with the exact fields the importer reads |
| usage_rules.example.md | the usage-rules outline; every owner decision is marked |
| ASSET_CHECKLIST.md | per-file technical checks for the SVGs and the folder |
| FONT_LICENCE_CHECKLIST.md | what counts as font licence evidence |

The real package goes in a separate folder, `brand/`, laid out as **BRAND_PACKAGE_INTAKE.md** describes:

```
mkdir -p brand/logo brand/mascot brand/fonts/licences
cp docs/brand-intake/manifest.example.yaml brand/manifest.yaml
cp docs/brand-intake/usage_rules.example.md brand/usage_rules.md
# copy the official SVGs, font files and licence texts into brand/, fill in both files, then:
apex-one brand checksums brand/        # paste the output into brand/manifest.yaml (replace the checksums block)
apex-one brand doctor brand/           # READY_FOR_IMPORT, or the exact problems to fix
apex-one brand import brand/ --dry-run
apex-one brand import brand/
apex-one brand validate                # VALID
```
