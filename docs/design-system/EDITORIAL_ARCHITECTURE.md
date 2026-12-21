# Editorial system architecture (stabilization, 2026-12-21)

Written at `3d10ec3`, after Directory, STAR, Berea, TGS and FLEX were reproduced. Every figure below is already
measured in the repository (`*_REPRODUCTION.md`, `EDITORIAL_QA_PROFILE.md`, the per-document lab summaries). No new
render was needed to write it.

## Two frozen migration paths

The approved references come in two source formats. Each has its own proven path, and the two stay separate.

| | template-engine path | React / dc-runtime path |
|---|---|---|
| proven by | STAR Method Guide, Berea Guide, engine component demo (both gates); structurally Berea Brief (no PDF) | TGS Spotlight, FLEX Global |
| approved source | `apex-document.js` engine pages (`section.page`, classed markup, one stylesheet per document) | `.dc.html` React `DocPage` templates: every element inline-styled, no classes, CDN runtime |
| source reader | `scripts/migrate_engine_reference.py` (BeautifulSoup over the pinned HTML) | `dc_source.py` (static dc-runtime reader: `walkText`, `x-import`, `sc-for`, `{{ }}`) and `scripts/migrate_react_reference.py` |
| logic / data | `fields.py`: strict port of the engine's `bindFields()` (`document.fields`) | per-document Python port of the logic arrays, read as JSON and checked against the script offline |
| typed-block rule | DOM-equivalent to the approved element (`dom.equivalent`), in a block tree | byte-identical to the source fragment, top-level blocks only |
| components | `guide_blocks.py` (engine classes plus per-instance `layout` overrides) | `docpage_blocks.py` (inline-style templates, documented variants) |
| composition | `guide_document.py`: blocks → bind → engine chrome → bidi → stylesheet | `docpage_document.py`: blocks → DocPage chrome, with the source's own `dir` and `<bdi>` |
| chrome | `engine_chrome.py` (port of the engine's `build()`) | `components.editorial_page` (the Directory's chrome; the DocPage chrome is the same design) |
| bidi | compile-time port of the engine's `autoIsolate` (`bidi.py`) | none added: the source's `<bdi>` and `dir` are kept verbatim |

**Engine-path source equivalence** (`engine_snapshot.py`, added with the Berea Brief): runs the approved engine
page offline in the pinned Chromium and compares DOM, element and text-run geometry, styles and images with the
native build. It is the primary gate for an engine document approved without a PDF, and the second, independent gate
(with PDF parity) for one approved with a PDF (engine demo: `DUAL_GATE` in the reproduction script).

**Shared by both paths:**
- `reference_assets.py` (pinned archive members);
- `page_profiles` and render modes (`modes.py`);
- `tokens.py`;
- `render.py` (offline Chromium, font gate, geometry);
- `visual_diff.py` (pixels at 72/150/300 dpi, 0.005 % gate at 100 dpi, plus text, fonts, images and paths);
- `style_audit.js`, `geometry.js` and the editorial QA profile;
- `candidate.py`: the release-candidate flow (both families; it calls `render.py` only, never a path's internals)
  and `apex_one/qa/editorial/report.py` (REPORT_ONLY QA evidence; EDITORIAL_QA_RELEASE.md);
- the reference/production separation.

**Boundary decision:** the paths are not merged.
- **What looks shared is not.** The readers, typed-block rules, chrome ports and bidi strategies all differ. Each
  one reproduces its own source format exactly.
- **The near-duplicates count differently.** Both paths have a `coverage()` helper and a `story_bank`. The engine one
  counts a block tree with engine classes; the React one counts top-level, inline-styled blocks. Merging either would
  change what is reported or rendered.
- **Enforcement:** `tests/test_editorial_architecture.py` fails if one path's modules import the other's.
- **Adding a document:** choose its path by source format. A third source format needs evidence that neither path
  can read it before a third path is added.

The Directory predates both paths. It is a hand-built, data-driven template (`directory.py`): 47 structured entries
and paginate rules. Its chrome (`components.editorial_page`) became the DocPage chrome.

## Cross-document matrix

| | Directory | STAR | Berea Guide | TGS | FLEX | Berea Brief | Engine demo |
|---|---|---|---|---|---|---|---|
| source format | dc-runtime print HTML (read for facts only) | engine HTML | engine HTML + `data-field` | React `.dc.html` | React `.dc.html` (page-frame `div`s) | engine HTML + `data-field`, no `<style>`, unlabelled pages | engine HTML + `data-field` (the engine's own catalogue) |
| page profile (approved) | A4 (816 × 1154 canvas, × 0.9725) | Letter | Letter | Letter | Letter | Letter (approved HTML; no PDF) | Letter |
| chrome family | editorial page (DocPage design) | engine chrome | engine chrome | editorial page (DocPage) | editorial page (DocPage) | engine chrome | engine chrome |
| migration path | data-driven template | template-engine | template-engine | React / dc-runtime | React / dc-runtime | template-engine (+ opt-in card / stat / banner) | template-engine (+ opt-in card / stat / banner) |
| pages | 4 | 38 | 33 | 23 | 28 | 27 | 10 |
| typed coverage | 100 % (47 structured entries) | 526 / 578 (91.0 %), tree | 524 / 587 (89.3 %), tree | 85 / 146 (58.2 %), top level | 114 / 190 (60.0 %), top level | 300 / 353 (85.0 %), tree | 65 / 89 (73.0 %), tree |
| verbatim coverage | 0 | 52 | 63 | 61 | 76 | 53 | 24 |
| bidi strategy | LTR, English only | compile-time `autoIsolate` (equals the engine's JS output) | compile-time `autoIsolate` (71 `<bdi>`) | source `dir` / `<bdi>` verbatim (118 `<bdi>`, 13 element RTL) | source `dir` / `<bdi>` verbatim (135 `<bdi>`, 0 element RTL) | compile-time `autoIsolate` (177 `<bdi>`, equal to the engine runtime) | compile-time `autoIsolate` (2 `<bdi>`, equal to the engine runtime) |
| fonts (custom, no fallback) | DejaVu Sans 400 / 700 | Noto Naskh Arabic 29,209 + DejaVu Sans 9,183 glyphs | Noto Naskh Arabic 25,191 + DejaVu Sans 10,300 | Noto Naskh Arabic 30,170 + DejaVu Sans 5,108 | Noto Naskh Arabic 33,871 + DejaVu Sans 5,221 | Noto Naskh Arabic 26,951 + DejaVu Sans 5,746 | Noto Naskh Arabic 4,077 + DejaVu Sans 1,530 |
| visual parity (72 / 150 / 300 dpi) | 0 px | 0 px, except p38 at 72 dpi (0.0078 % > 32; KNOWN_ISSUES #22) | 0 px | 0 px | ≤ 2 pages per dpi of glyph float noise, ≤ 0.001 % (0 at the 100 dpi gate; #31) | not applicable (no PDF): engine-runtime DOM / geometry equivalent, 0.00 px on 3,226 elements | 0 px at all three, AND engine-runtime equivalent (0.00 px) |
| text / fonts / images / paths | identical | identical | identical | identical | identical | text, styles, images equal to the engine runtime | identical |
| A4 status | approved format (reference) | 38 pp review build, no parity claimed | 33 pp review build, no parity claimed | 23 pp review build, no parity claimed | 28 pp review build, no parity claimed | 27 pp review build, no parity claimed | 10 pp review build, no parity claimed |
| QA status (draft profile) | 0 issues | 0 / 0 (Letter / A4) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 (semantic density; p19 = 3 units; 1 / 1 under the replaced 16-card count) | 0 / 0 |

- Typed coverage is not comparable across the two paths. The engine path counts every node of a block tree
  (containers included). The React path counts top-level blocks only, and a top-level one-off composition stays
  whole.
- The A4 review builds all use the zoom page profile (816 × 1154 canvas printed at 0.97267, the Directory
  precedent). Nothing in them is forced to a page count.

## Shared-component decisions (TGS + FLEX)

The two patterns that appear in both React sources were compared element by element in the pinned sources.

| pattern | TGS | FLEX | verdict |
|---|---|---|---|
| silver 1 px divider (`height:1px; linear-gradient(90deg, #a7adb6 0%, #e4e6ea 38%, #c4c6ca 70%, #8b929d 100%)`) | 1, `margin:18px 0 18px`, inside the cover composition (p1 block 0) | 4: `18px 0 18px` inside the cover; `30px 0 0` (p12); `22px 0 0` ×2 (p13) | **kept verbatim** |
| `text-wrap:pretty` paragraph (15 px / 1.9 / `#3a3f47`) | 1, `margin:0 0 18px`, inside the cover composition | 1, `margin:0 0 10px`, top level (p2 block 2) | **kept verbatim** |

- **The instances are not identical.** The gradient and height match, but the margins differ, and so do the
  paragraph's bottom margins.
- **There is no shared use to type.** The only TGS instances live inside the TGS cover, a one-off verbatim
  composition. Promoting either pattern would type FLEX blocks only, so it would be a FLEX variant presented as a
  shared component.
- **The paragraph is not the shared `body` style.** `text-wrap:pretty` changes line breaking, so the instance cannot
  be expressed as `paragraph/body`.
- No shared code changed, so TGS, FLEX, Directory, STAR and Berea output is untouched by this decision.
- **Revisit when** a third document repeats either pattern with identical declarations, at top level.
