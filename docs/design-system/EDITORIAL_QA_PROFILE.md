# Editorial QA profile: proposal (DRAFT, not active)

Files: `config/editorial_qa_profile.yaml` (`status: draft`, `active: false`) and `apex_one/qa/editorial/__init__.py`
(`evaluate`). Nothing in the job pipeline calls it. The legacy brand QA (`apex_one/qa/brand`,
`config/apex_brand.yaml`) is unchanged.

## Why a separate profile
The legacy rules reject every approved editorial reference:

| legacy rule | approved evidence |
|---|---|
| any gradient = critical | STAR uses 8 distinct gradients (navy bars, deep panels, silver numerals and text, metallic chips, rules, the chrome strip); the Directory uses 2 |
| at most 2 card-like boxes per page | STAR pages carry up to 10 (checklists, mistakes, examples, tiles) |

## Rules (evidence: Directory + STAR)

| rule | severity | definition |
|---|---|---|
| colours | critical | every text, fill and border colour (computed) is in the navy / blue-grey / silver / white families; legacy gold `#C8A75A` and red `#B2452F` are forbidden |
| gradients | critical | allowed; every stop must be an editorial-family colour |
| corner radius | major | at most 4 px; circles (dots, dome) allowed |
| box-shadow | major | none |
| body text | critical | running text at least 14 px: `.body` / `.body-sm`, and any element whose own text exceeds 70 characters (extended 2026-12-20, Berea evidence) |
| card density | minor | at most 16 card-like boxes per page (measured maximum 10) |
| page integrity | critical | exactly one footer and one robot per page; nothing outside the page body except into clipping containers; only declared faces actually rendered glyphs (Chromium font audit) |
| raster | critical | no full-page raster images |

## Measured results
- STAR Letter: 0 issues.
- STAR A4: 0 issues.
- Directory (A4): 0 issues.
- A synthetic page with gold, a warm gradient, a 12 px radius, a shadow, 12 px body text, 30 cards, two robots,
  overflow and a fallback font raises all 8 rule families
  (`tests/test_editorial_star.py::test_editorial_qa_profile_flags_real_violations`).

## Berea round (2026-12-20): five outputs

| output | pages | issues | max cards per page | distinct gradients | radii | shadows |
|---|---|---|---|---|---|---|
| Directory A4 | 4 | 0 | 0 | 2 | none | 0 |
| STAR Letter | 38 | 0 | 10 | 8 | 2 px, 4 px, 50 % | 0 |
| STAR A4 | 38 | 0 | 10 | 8 | 2 px, 4 px, 50 % | 0 |
| Berea Letter | 33 | 0 | 7 | 7 | 2 px, 4 px, 50 % | 0 |
| Berea A4 | 33 | 0 | 7 | 7 | 2 px, 4 px, 50 % | 0 |

- **Violations:** none on any approved output.
- **False positives:** none.
- **False negatives found and fixed:** the body-text rule only checked `.body` / `.body-sm`, so a long paragraph
  without that class could be any size. It now also covers any element with more than 70 characters of its own
  text. The approved references produce 0 hits under the stricter rule, so the change is evidence-backed.
- **False negative still open (candidate rule, not enforced):** contrast.
  - Approved pages have 58 (Berea) to 85 (STAR) text elements below 3:1, all decorative: silver ordinals (about
    2.3:1), arrows, `=` / `+` operators.
  - A contrast rule needs a decorative-glyph exemption and true alpha compositing; the probe misread a 5 %-opacity
    navy-panel grid overlay as a white background.
  - After the exemption, approved violations measure 0. It is recorded under `candidate_rules` in the YAML.
- **New legitimate patterns in Berea:**
  - `≠` / `→` route separators and `b-eq` operators: low-contrast decorative glyphs;
  - deep-navy fact tiles inside a white facts grid;
  - struck-through example text in navy panels;
  - up to 7 card-like boxes per page.
  All are within the draft rules.

## TGS round (2026-12-21): seven outputs

Measured on the rendered outputs (Chromium computed styles). "Boxes" counts every element with a border, an opaque
background or a gradient fill, at least 60 × 30 px, with text inside; it does not use class names, because TGS has
no classes. "Low contrast" counts text below 3:1.

| output | pages | issues | classed cards / boxes (max per page) | gradients | radii | shadows | low contrast |
|---|---|---|---|---|---|---|---|
| Directory A4 | 4 | 0 | 0 / 0 | 2 | none | 0 | 4 |
| STAR Letter | 38 | 0 | 10 / 20 | 8 | 2 px, 4 px, 50 % | 0 | 85 |
| STAR A4 | 38 | 0 | 10 / 20 | 8 | 2 px, 4 px, 50 % | 0 | 85 |
| Berea Letter | 33 | 0 | 7 / 14 | 7 | 2 px, 4 px, 50 % | 0 | 57 |
| Berea A4 | 33 | 0 | 7 / 14 | 7 | 2 px, 4 px, 50 % | 0 | 57 |
| TGS Letter | 23 | 0 | 0 / 15 | 10 | 4 px, 50 %, 999 px | 0 | 39 |
| TGS A4 | 23 | 0 | 0 / 15 | 10 | 4 px, 50 %, 999 px | 0 | 39 |

- **Violations:** none. **False positives:** none. No low-contrast text element is longer than 20 characters on any
  output.
- **What TGS adds:**
  - **Gradients:** 10 distinct. New: the short silver rule `linear-gradient(90deg,#7b7e84,#f2f3f5)` and the
    blueprint grid on the closing panel.
  - **Colours:** on-dark blue-greys `#eef3ff`, `#cfd6e4`, `#9aa8c4` and `rgba(207,224,255,.28/.18)`. All cool; the
    no-warm-colour rule holds.
  - **Radius:** `999px` pill chips (pages 7, 14, 15, 17, 18). This is a new value; the radius rule still passes,
    because it limits large radii on cards, not on chips.
  - **Font size:** 11.5 px (pages 11, 13, 18) is new. The smallest size is still 10 px, for labels and kickers. The
    longest run below 14 px has 56 characters (a struck search query on page 15), under the 70-character rule.
  - **Chrome:** the DocPage page label ("NN / 23"), the first new chrome element since Directory. Footer, robot and
    watermark counts are 1 per page.
  - **Card density:** up to 15 boxes per page (page 10), between Berea (14) and STAR (20).
  - **Component classes:** none. Every TGS style is inline, so the class-based card rule counts 0. **This is a gap
    in the draft profile:** class-based card rules do not see class-less sources. Candidate fix (not enforced): count
    by geometry, as the "boxes" column does.
- **Profile:** unchanged and still inactive.

## FLEX round (2026-12-21): nine outputs and the geometry card count

| output | pages | issues | cards by class / by geometry (max per page) | gradients | radii | shadows | low contrast (> 20 chars) |
|---|---|---|---|---|---|---|---|
| Directory A4 | 4 | 0 | 0 / 0 | 2 | none | 0 | 4 (0) |
| STAR Letter | 38 | 0 | 10 / 10 | 8 | 2 px, 4 px, 50 % | 0 | 85 (0) |
| STAR A4 | 38 | 0 | 10 / 10 | 8 | 2 px, 4 px, 50 % | 0 | 85 (0) |
| Berea Letter | 33 | 0 | 7 / 8 | 7 | 2 px, 4 px, 50 % | 0 | 57 (0) |
| Berea A4 | 33 | 0 | 7 / 8 | 7 | 2 px, 4 px, 50 % | 0 | 57 (0) |
| TGS Letter | 23 | 0 | 0 / 15 | 10 | 4 px, 50 %, 999 px | 0 | 39 (0) |
| TGS A4 | 23 | 0 | 0 / 15 | 10 | 4 px, 50 %, 999 px | 0 | 39 (0) |
| FLEX Letter | 28 | 0 | 0 / 16 | 9 | 2 px, 4 px, 50 % | 0 | 59 (0) |
| FLEX A4 | 28 | 0 | 0 / 16 | 9 | 2 px, 4 px, 50 % | 0 | 59 (0) |

**Geometry card count: adopted into the draft profile (still inactive).**
- **Evidence:** TGS and FLEX both build every card from inline styles with no classes, so the class rule counted 0 on
  51 pages that hold up to 16 cards.
- **Definition (`style_audit.js` `boxes`):**
  - a visible box: a border on all four sides, or an opaque or gradient fill that differs from its parent's;
  - at least 60 × 30 px and holding text;
  - outside the chrome; grid textures and gradient text do not count;
  - counted only when no other such box contains it.
- **Check:** `editorial.card_density` uses the larger of the class and geometry counts. It is never looser than before.
- **False positives:** none on the nine approved outputs.
  - On STAR the geometry maximum equals the class maximum (10). On Berea it is 8 against 7 by class.
  - Per page the two counts differ: the class list is a hand-picked set, while geometry counts every boxed text
    container. Only the maximum is compared against the limit.
- **Threshold:** unchanged at 16.
  - FLEX page 19 (the 8-question interview grid, plus its title and tips) measures exactly 16, so the approved design
    sits at the limit with no headroom.
  - TGS page 10 has 15.
  - This is recorded, not adjusted.
- **Tests:** a class-less synthetic page with 16 boxes passes and one with 17 is flagged
  (`tests/test_editorial_flex.py`).

**Re-evaluated with FLEX:**
- **`999px` pills:** TGS only (5 places); FLEX has none. The radius rule exempts circles and pills by geometry, so
  they stay allowed. One document is not enough to state a pill rule.
- **11.5 px captions:** present in both TGS and FLEX. FLEX also adds 9.5 px (the "STEP" label: 4 characters, a
  label, not running text). The body-text rule (running text ≥ 14 px) is unchanged and passes.
- **Gradients:** FLEX renders 9 distinct gradients, all already in TGS; none are warm.
- **Cool blue-greys:** FLEX adds `rgba(207,224,255,.16 / .2 / .3)` (translucent hairlines on navy). They are in the
  editorial families, so no rule change is needed.
- **Contrast:** 59 FLEX text elements are below 3:1, none longer than 20 characters (silver ordinals, step numbers,
  arrows). It stays a candidate rule; the alpha-compositing blocker remains.
- **Density:** see the geometry count above; the threshold stays at 16.

## Stabilization (2026-12-21): rule semantics, contrast and activation readiness

**Card density (fixed, not raised for headroom):**
- `max_cards_per_page = 16`. A page passes at ≤ 16 and fails at > 16.
- The count is the larger of the class-based count and the geometry count. Either count alone can fail a page.
- Tests cover class only, geometry only, both, and both just over the limit (`tests/test_editorial_flex.py`).
- **Geometry count (`style_audit.js` `boxes`):** deterministic. It walks the page's elements in document order and
  reads only computed style and layout boxes, with no randomness, timing or sampling.
  - A box counts if it has a border on all four sides, or an opaque (alpha ≥ 0.5) or gradient fill different from
    its parent's.
  - It must be at least 60 × 30 CSS px and contain text.
  - Chrome and anything inside an svg or img are excluded. So are `background-clip:text` gradients and `1px,
    transparent 1px` grid textures.
  - Only outermost boxes count.
  - Measured values are the same on Letter and A4 for all eight multi-format outputs.

**Contrast: candidate only.** No contrast check exists, and none is added. The approved references use decorative
silver typography (about 2.3:1) and translucent layers on purpose, so a plain WCAG ratio on `color` against the page
white would flag approved designs. A future implementation needs all of the following (also listed in the profile's
`candidate_rules.contrast.requires`):
1. **Alpha compositing:** every translucent ancestor layer (rgba fills, the 5 % grid textures, the 0.16–0.32 alpha
   hairlines on navy) blended to an opaque colour before measuring.
2. **The real rendered background** behind each text run: the nearest painted ancestor, gradient panels included,
   sampled at the text box using the worst stop.
3. **Gradient text** (`background-clip:text` silver numerals) measured by its own gradient stops, not by `color`.
4. **A decorative-text exemption by role:** ordinals, step numbers, arrows, operators and separators.
5. **Running text vs ornament:** enforce only on running text (more than 20 characters of words, or classed body).
   A short decorative label must never fail an approved design.

**Activation verdict: KEEP DRAFT.** The profile is not activated.

| condition | state |
|---|---|
| approved references evaluated with zero violations | **not met**: the five reproduced references (nine outputs) have 0 issues, but two approved references have never been evaluated: the engine component demo (`07-template-engine`, 10 pages, approved PDF) and the Berea 2027 Brief (`04-berea-brief`, approved without a PDF; 81 `card`s on 27 pages, the densest source yet) |
| geometry card counting stable | met: deterministic, tested, identical on Letter and A4 |
| no known false positive | met on the nine evaluated outputs |
| no unresolved rule that would invalidate an approved design | **not met**: the density limit has zero headroom on FLEX p19 (16 / 16), and the Brief's density is unmeasured. Contrast is unresolved but kept out of the enforced rules. |

**Blockers:**
1. Evaluate `07-template-engine` and `04-berea-brief` with the profile. Each needs a reproduction first; that is
   reference work, not part of stabilization.
2. Owner approval of the rule set and of 16 as the density limit, knowing that FLEX p19 has no headroom.
3. Owner acceptance that the profile has no contrast rule until the five requirements above exist.
4. Wiring `evaluate` into the editorial release path (step 2 below), after 1–3.

## Berea Brief round (2026-12-21): eleven outputs, and the 16-card limit fails on an approved design

| output | issues | cards by class / by geometry (max) | gradients | radii | low contrast (> 20 chars) |
|---|---|---|---|---|---|
| nine earlier outputs (Directory, STAR, Berea, TGS, FLEX) | 0 each | unchanged (see the FLEX round) | — | — | 0 |
| Berea Brief Letter | **1** (card density, p19) | 17 / 18 | 7 | 4 px, 50 % | 30 (0) |
| Berea Brief A4 | **1** (card density, p19) | 17 / 18 | 7 | 4 px, 50 % | 30 (0) |

**Density across the Brief (rule = max of the two counts):** min 1, median 8, max 18. Pages at or near the limit:
11 (16), 18 (15), 14 (14). Over the limit: page 19 (17 by class, 18 by geometry).

**Classification of page 19 (MAJORS):**
- 15 one-line `.card` tiles in a 3-column grid: one tag list. Counted one by one, it measures list length, not
  clutter.
- A banner and a keep-in-mind: genuine callouts.
- A section bar: a heading, counted by the geometry heuristic because of its navy fill. Section bars, chips and
  route stops are also counted on pages 11 and 18.

**Conclusion: the 16-card limit is not general.** The class-based count alone (17) breaks it on an approved design,
and the geometry count also includes headings and tags.
- The limit is **not raised** and the profile stays draft. The approved Brief is reported with one issue, recorded
  as a known false positive of the rule.
- **What a general rule would need:**
  - count a grid of homogeneous tiles as one structure;
  - exclude headings (section bars) and inline tags (chips);
  - measure visual density (boxed area or box count per content area) rather than the raw element count.
  - Design it only with the engine component demo's evidence as well.

**Other stress checks:**
- **Small labels:** 8 px is the page number and 9.5 px the running-header brand (engine chrome, also in STAR /
  Berea). No running text is below 14 px on Letter or A4.
- **Gradients:** 7, all engine tokens.
- **Spacing and radii:** 4 px and 50 % only; no shadows.
- **Contrast candidates:** 30 short elements below 3:1, none longer than 20 characters.

**Activation:** further away, not closer. A rule now fails an approved design. Card density needs a redesign, and the
engine component demo is still unevaluated. The verdict stays KEEP DRAFT.

## To activate (owner decision)
1. Approve these rules and thresholds.
2. Wire `evaluate` into the editorial render path's release candidate, as a blocker for critical issues.
3. Keep the legacy brand QA for legacy output.
