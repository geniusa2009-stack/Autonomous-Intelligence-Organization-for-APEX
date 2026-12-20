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

## To activate (owner decision)
1. Approve these rules and thresholds.
2. Wire `evaluate` into the editorial render path's release candidate, as a blocker for critical issues.
3. Keep the legacy brand QA for legacy output.
