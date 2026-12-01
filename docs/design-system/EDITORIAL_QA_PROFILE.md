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
| body text | critical | `.body` / `.body-sm` at least 14 px |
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

## To activate (owner decision)
1. Approve these rules and thresholds.
2. Wire `evaluate` into the editorial render path's release candidate, as a blocker for critical issues.
3. Keep the legacy brand QA for legacy output.
