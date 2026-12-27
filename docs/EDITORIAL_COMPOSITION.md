# Intelligent composition

Structured, verified content goes in; a paginated APEX document with evidence comes out. Nobody assigns pages. It is a third
content family of the editorial candidate workflow (`kind: composition`) and runs only for content that asks for it.
References, guides and DocPages are compiled exactly as before. QA stays REPORT_ONLY and nothing here can release a document.

## Use

```bash
apex-one editorial lift artifacts/candidates/x.yaml --out x-structured.yaml     # manual guide → structured content
apex-one editorial compose x-structured.yaml --out artifacts/candidates/x --page A4
apex-one editorial explain artifacts/candidates/x                               # why each component and page break
apex-one editorial memory status
```

`compose` exits 0 when the content is COMPLETE and nothing is UNRESOLVED. `editorial candidate` accepts the same file.
From Python: `apex_one.document.composition.engine.compose(doc, profile_id="A4")`, or `build_candidate(path, out)`.

## Content

```yaml
schema_version: 1
kind: composition
id: my-guide
document: {title: ..., program_name: ..., lang: ar, dir: rtl}
cover: {eyebrow: ..., program: ..., year: ..., subtitle: ..., content: [...]}
sections:
- kicker: TIMELINE
  title: المواعيد
  content:
  - {type: events, items: [{when: 15 يناير 2031, title: آخر ميعاد}]}
  - {type: restriction, statement: ..., paragraphs: [...], with_previous: true}
closing: {eyebrow: ..., lines: [..., ...], foot: ...}
```

| Type | Meaning | Components the planner chooses from |
|---|---|---|
| `prose`, `heading` | explanation, subsection | paragraph (continued over pages at sentence ends), section bar |
| `events` | dated things | timeline, deadline card, dated rows |
| `tasks` | things to prepare | checklist, two-column list |
| `steps` | ordered instructions | process band, numbered steps |
| `contrast` | sides read against each other | paired table, comparison, stacked sides |
| `facts`, `figures` | labelled values, headline numbers | 3-column, 2-column or full-width grid; stat tiles |
| `table` | rows and columns | table with repeated head, one titled group per row |
| `restriction` | a limit the reader must not miss | IMPORTANT panel, callout |
| `note`, `opinion`, `points` | reminder, APEX's opinion, statements | callout, APEX TAKE, cards, bullets in 1 or 2 columns |
| `image` | picture with `alt` and caption | figure; cut only with `crop: intentional` |
| `authored` | any typed guide block, used as it is | none |

Author controls on any item: `component` (a named component always wins), `keep_together`, `with_previous` (same page as the item
before), `page_break`, `id`.

## How it works

1. **Identity** (`model.py`). Each piece of text becomes an *atom* with an id made from its content. The id travels inside the text
   through every stage and ends as `data-cid` in the HTML.
2. **Components** (`planner.py`). Hard constraints first (a fact that makes a component unreadable), then a fit score, then a declared
   order. The reason, the alternatives and what blocked them are recorded.
3. **Measurement** (`measure.py`). Real components, real fonts, one browser page, on the paper that will be printed (A4 rounds line
   boxes differently from Letter). Planned and drawn heights agree within 0.1 px. Heights are cached by markup, stylesheet, paper and
   browser build. A work folder belongs to one session at a time.
4. **Pagination** (`paginate.py`). Dynamic programming over measured heights finds the cheapest sequence of pages. Never traded away: page
   height, headings with their content, qualifications with their claim, repeated table heads. A line ending in a colon stays with what it
   announces unless that leaves a page about half empty. More than a quarter of a page left empty costs extra, so a section may start on the page where another ends. At most 4
   measuring passes. Space still left on a page is spread between its components: 4 to 16 px each, up to 94% of the page.
5. **Checks** (`completeness.py`, `visual.py`, `composition_audit.js`). See below.
6. **Repair** (`engine.py`). At most 3 attempts. A repair can change component, spacing or image size and has no access to the text. It is
   kept only when the ordered score (lost content, defects, balance, pages) improves; otherwise it is rolled back. What stays
   broken is `UNRESOLVED`, and visible.
7. **Printing** uses the renderer, QA and evidence guards of every other candidate. The printed files are then checked again.

## Completeness

`composition/content_completeness.json` compares the source atoms with the plan, the HTML, the page as Chromium draws it and the PDF.
`COMPLETE` needs every atom found once, unchanged, in order, visible, and every number readable in the PDF. Chromium stores some
Arabic letter pairs in the PDF with a letter missing from the text layer. Such an atom is settled by comparing the PDF's ink with the
browser's inside its own lines (`verified_by_ink`: every window about three letters wide must correlate at 0.9 or more, within one pixel of
position), never when a number is involved. The ink check alone does not catch every missing letter; it only settles atoms whose text layer is
already at least 70% present. Anything else is `UNVERIFIED`, never "complete".

## Evidence

`composition/` in the candidate holds `composition_plan`, `component_decisions`, `pagination_decisions`, `content_completeness`,
`visual_balance`, `visual_integrity`, `repair_attempts` and `resource_consumption`. Each names the content, HTML, PDF, QA profile, browser and
stylesheet it describes. Their joint hash is in the QA report, so changing, adding or removing one makes the evidence STALE.

## Design memory

`var/design_memory.sqlite` (or `APEX_DESIGN_MEMORY`) is local and is never committed. It stores measurements, not documents: features,
heights, outcomes, repairs. Approved, observed, rejected and experimental records and human feedback stay separate.

Learning is a kernel-weighted success rate per component (at least 3 documents of evidence, at most ±0.25 on the score), a ridge height
forecast per component, and repair success counts. A learned state starts as `shadow` and is used only after
`scripts/composition_benchmark.py gate` finds it better on at least one measure and worse on none. `memory rollback` returns to the
state before. Learning cannot admit a component the constraints block, change code, edit text or approve anything.

`apex-one editorial memory feedback <document or type:component> approve|reject --reviewer NAME` is the only way a judgement gets in.

## Measured results

10 documents of 5 held-out families, never used to tune anything (`benchmark/holdout.json`):

| | A: one fixed component per type, greedy pages | B: this engine | C: B with the learned state |
|---|---|---|---|
| right on the first pass | 60% | 100% | 100% |
| lost pieces of content | 157 | 0 | 0 |
| mean balance score (engine 1.1.0: emptiness counts) | 55 | 99.7 | 99.7 |
| mean page fill | 78% | 85% | 85% |
| pages | 65 | 68 | 68 |

**Learning has shown no benefit.** The learned state chose the same components as the rules in all 10 documents, tied with them on all 8
gate documents, and was rejected. The rules already reach the ceiling of these measures, so there is nothing left for it to gain on them.
No learned state is active. The height forecast is off by 6% (median) on unseen documents: usable as a hint, never as a measurement.

Cost on an 8 GB Mac: composing takes 1.0 s for 7 pages and 5.3 s for 33 pages (4.2 s with a warm cache). A full Culver candidate with print, QA and
evidence takes 32 s composed against 18 s from manual pages (two alternating runs each); peak memory is about 0.8 GB, with one browser. The path
for manual pages is not changed.

These documents are synthetic fixtures. They measure layout, not editorial quality, which only a person can judge.

## Known limits

- An `authored` block (hand-made markup) cannot be divided. One that is taller than the page body is `UNRESOLVED`: two STAR worksheets on Letter
  (898 and 912 px against 853 px). They fit on A4. The pages
  around them stay partly empty: STAR on Letter takes 41 pages (39 before engine 1.1.0).
- Balance limits are heuristics and report only. A page under 56% is a finding (the emptiest approved reference page is 57%); every page under
  70% lowers the score; from 70% on, a page counts as full. `visual_balance.json` also gives `min_fill` and `pages_under_70`. The cover is left out.
- `compose` answers for completeness and geometry. Text size, colours and the other design rules are answered by the editorial QA report of the
  same candidate; read both.
- Only Chromium, MuPDF and Apple PDFKit are looked at. Adobe Acrobat, Chrome's own viewer and paper prints are not evaluated.

## Resources

One browser at a time, opened on the first cache miss. It waits under critical memory pressure (`compute/local/host.py`), then refuses.
`APEX_LAYOUT_CACHE=off` disables the height cache.
