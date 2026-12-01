# Page profiles: architecture proposal

Status: **implemented for A4 / LETTER; zoom chosen by the spike** (`PAGE_PROFILE_SPIKE.md`), 2026-12-01. The original
proposal follows. Owner decision: A4 is the production default;
LETTER must exist so that the references can be reproduced and compared at their original size; Letter pages must
never simply be stretched to A4.

## 1. Evidence: how the approved A4 reference was made

The only approved A4 PDF (`01-directory`) is the 816-px-wide Letter design laid out on a taller canvas and scaled
uniformly onto A4:

| measure | Letter design (px) | A4 PDF (px) | ratio |
|---|---|---|---|
| page width | 816 | 793.3 | 0.9722 |
| side margin | 72 | 70.0 | 0.9722 |
| entry name "UWC" | 26 | 25.28 | 0.9723 |
| entry number | 13 | 12.64 | 0.9723 |
| footer band height | 13.44 | 13.07 | 0.9725 |
| watermark width | 537.6 | 523 | 0.9728 |
| running header top | 48.9 (TGS) | 47.3 | 0.967 (rounding of a text box) |
| page height | 1056 | 1122.6 | 1.063 (taller, **not** scaled to fit) |

So the A4 profile is: **the same 816-px design canvas, made A4-proportioned (816 × 1154), and printed at a 0.9727
scale.**
- Typography relationships, proportions, chrome and component styling are preserved exactly, because every value
  scales together.
- The extra 98 design px of height (+9.3 %) are real page space, so content **reflows** into it instead of being
  stretched.
- Body text prints at 15 × 0.9727 = 14.6 px, above the engine's 14 px floor.

## 2. The profile model

```
PageProfile
  id               "A4" | "LETTER"                          (closed, validated set)
  paper_mm         (210, 297) | (215.9, 279.4)
  canvas_px        (816, 1154) | (816, 1056)               design coordinates; all tokens live here
  scale            0.97266 | 1.0                            = paper width px (@96dpi) / 816
  pdf_size_pt      (595.28, 841.89) | (612, 792)            print QA target, tolerance ±2 pt (existing rule)
  content_box      top 96 (cover 192), sides 72, bottom 88  canvas px, identical in both profiles
  content_height   970 | 872                                canvas px on content pages (pagination budget)
```

- **Registry:** `config/page_profiles.yaml`, loaded through a validated loader. Unknown ids, mismatched dimensions, or a
  scale that disagrees with `paper_mm` are load errors. `A4` is the default.
- **Selection:**
  - The document requests a profile (`page_profile` on the Document AST / job). Production accepts only ids in an
    `approved_production_profiles` list (initially `[A4]`). LETTER for production needs an explicit, approved request.
  - The visual-regression harness renders each reference at its manifest `page_profile`.

## 3. Where the current A4 hard-coding changes (into lookups, not removals)

| file | today | becomes |
|---|---|---|
| `apex_one/document/compiler/styles.py:38,42` | `@page{size:A4}`, `.page{width:210mm;height:297mm}` | `@page{size:<paper_mm>}`; `.page` sized from the profile. Legacy output keeps the exact current CSS when the profile is A4 and the template is legacy |
| `apex_one/vision/render/renderer.py:15,75,96,101` | `A4 = {794, 1123}`, `format="A4"` | viewport and `pdf(width, height)` from the profile |
| `apex_one/qa/print/__init__.py:12,28` | `A4_PT`; "non-A4 pages" | expected size from the job's profile; message names the profile |
| geometry QA | A4 page bounds | profile `canvas_px` × `scale` |

Acceptance for this refactor: with the A4 profile, legacy output is **byte-identical** to today's, and the whole existing
suite still passes.

## 4. Scaling mechanism (needs a spike before adoption)

The editorial `.page` is authored at `canvas_px` and printed at `scale`. Two candidates:
- (a) CSS `zoom:<scale>` on `.page`, with `@page{size:A4;margin:0}`;
- (b) a `transform:scale()` wrapper, as Claude Design's `doc-page` "scaled-fit" does.

**Spike acceptance:**
1. Re-create the Directory reference from structured content at the A4 profile and diff it against
   `01-directory/reference.pdf`, within the agreed pixel tolerance.
2. The output stays vector (fonts embedded, text extractable, no full-page images).
3. The footer and robot stay inside each page.

Choose (a) if it passes, since it keeps layout boxes physical and makes geometry QA simplest.

## 5. Render modes (keeps reference fidelity apart from production brand validation)

| mode | assets | fonts | allowed output |
|---|---|---|---|
| `reference` | the unchanged reference PNG logo and inline robot, read from the registered archive by SHA-256 | **reference typography** (the archive's DejaVu Sans + Noto Naskh Arabic files) | visual-regression artifacts only. Stamped `render_mode=reference`; **the release gate refuses it** |
| `production` | the imported brand package only (`apex-one brand import`); until it is VALID, `BRAND_ASSETS_VALIDATED = NO` blocks release, as today | the **brand typography** profile once decided; until then the family's reference typography, recorded as such in the release candidate | normal pipeline → approval → FINAL |

## 6. Pagination per profile

- Flowing families (F1 and F2 content pages) paginate against `content_height` (970 vs 872 canvas px). An A4
  document may therefore have fewer pages than its Letter rendition, which is the intended reflow.
- Fixed forms (Story Bank, worksheets, directory pages) declare per-profile constants (rows, lines, entries per page)
  in their template. They are never derived by stretching. Example to decide in implementation: Directory = 10 / 14
  entries per page on A4, as approved.
- Chrome is anchored in canvas coordinates: the header and cover logo at the top, the footer at the bottom, and the
  watermark at its fixed canvas position (the A4 Directory keeps y = 285, not re-centred).

## 7. Tests this adds (at implementation time)
- profile loader validation (unknown id, inconsistent dimensions);
- print QA per profile (A4 and LETTER sizes accepted only for their own profile);
- legacy A4 byte-identical regression;
- reference-mode Letter regression for STAR, Berea Guide and the demo (pixel-exact today);
- A4 Directory regression;
- release gate refuses `render_mode=reference`.
