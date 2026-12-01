# APEX visual DNA (from the approved references)

Status: draft for owner review, 2026-12-01. Derived from **all seven** approved references together (see
`REFERENCE_AUDIT.md`). Values are measured from the PDFs or read from `templates/apex-document/apex-document.css`, the
engine that STAR, Berea Guide, Berea Brief and the demo are built on and that reproduces their PDFs pixel-exactly.
Units are CSS px on the 816 × 1056 Letter design canvas. A4 output uses the same values on an 816 × 1154 canvas,
scaled 0.9725 (`PAGE_PROFILES.md`).

The document has two parts:
- **Shared APEX DNA** (§1–§9): present in every approved print reference. Templates must not vary it.
- **Template-specific design** (§10): belongs to one family. Templates must not spread it to other families.

---

## 1. Palette: the editorial token layer

The palette is navy, metallic silver and white only. **No gold or yellow, no red, no other hue.** A full inventory of
every hex and rgba value in the 7 sources (HTML plus engine CSS/JS) finds only navy, blue-grey, silver and white:
- The table below covers the content and chrome colours.
- The remaining blues (`#1c366f`, `#3a5fb0`, `#3a66c8`, `#2b4f9a`, `#1e3a7a`, `#0f2350`, `#0a1530`, `#9fb3dc`, `#e6eeff`, `#f2f6ff`) occur only inside the robot, dome and logo artwork, and are part of that asset.
- Screen-only values: the grey desk `#d9dde3` and the red overflow outline `#d33`. Neither ever prints.

| token (proposed `--ed-*`) | hex | role (observed) |
|---|---|---|
| navy | `#12264d` | titles, section bars, footer band, chips, navy cards. The dominant ink (TGS ×293, FLEX ×259) |
| navy-2 | `#1c3766` | end of the section-bar gradient |
| navy-mid | `#142a5c` | start of the deep-panel gradient |
| navy-deep | `#0b1838` | middle of the deep panel |
| navy-ink | `#070f26` | end of the deep panel (closing pages, money hero) |
| silver | `#a7adb6` | numerals, bullets, small footer peaks |
| silver-light | `#c4c6ca` | labels on navy |
| silver-mid | `#8b929d` | IMPORTANT border, rules |
| silver-dark | `#7b7e84` | gradient stops |
| silver-ink | `#4a5160` | label on a metallic fill |
| text-primary | `#3a3f47` | body copy |
| text-secondary | `#7d8593` | kickers, labels, muted |
| text-tertiary | `#4a505a` | Directory expansion line |
| text-faint | `#b4b9c1` | Directory "/ 47" total |
| border | `#e4e6ea` | hairlines, card borders |
| border-dashed | `#b9bfc9` | dashed chips |
| surface-muted | `#f3f5f8` | muted cards, keep-in-mind, banner |
| white | `#ffffff` | page |
| on-navy | `#ffffff`, `#dfe2e6`, `#cfd6e4`, `#9aa8c4`, `#eef3ff` | text tiers on navy |
| lamp | `#cfe0ff` | only as the dome glow and the on-navy grid tint |

**Gradients.** These are the only gradients in the references. Each is a token, never ad hoc:
- **navy bar:** `90deg #12264d → #1c3766`;
- **deep panel:** `135deg #142a5c → #0b1838 55% → #070f26`;
- **silver text** (on navy): `100deg #c4c6ca, #f4f6fa 38%, #b9bfc9 64%, #e4e6ea`;
- **silver ink** (on white: the cover year, "APEX" in the header): `100deg #5f646c, #a7adb6 45%, #6f747c`;
- **silver fill** (metallic chip / timeline dot): `180deg #f4f6fa, #d9dee7 48%, #b6bdca 55%, #e6e9ef`;
- **silver rule** (hairline): `90deg #a7adb6, #e4e6ea 38%, #c4c6ca 70%, #8b929d`;
- **silver edge** (callout edge): `180deg #e9ecf1, #8b929d 42%, #f2f3f5 58%, #7b7e84`;
- **chrome strip** (footer): `90deg #12264d, #b9bfc9 18%, #f2f4f6 32%, #9aa1ac 46%, #dfe2e6 58%, #8b929d 72%, #eef0f2 86%, #12264d`.

**Effects:**
- no box-shadows (0 in the engine);
- corner radius 4 px (`--card-radius`), with circles for dots and the dome;
- the only transparency is the 4 % watermark, plus rgba tiers on navy.

### Map against the legacy genome (`config/apex_brand.yaml`)
The legacy genome is left untouched. The editorial layer is new and isolated.

| legacy | value | editorial counterpart | verdict |
|---|---|---|---|
| navy_900 | `#0A1A33` | `#0b1838` / `#070f26` | conflicting (close, not equal) |
| navy_700 | `#13294B` | `#12264d` | conflicting (close, not equal) |
| navy_500 | `#24426E` | `#1c3766` | conflicting |
| silver_400 | `#A9B3C1` | `#a7adb6` | conflicting (close) |
| silver_200 | `#D5DBE3` | `#dfe2e6` / `#e4e6ea` | conflicting |
| silver_100 | `#ECEFF3` | `#f3f5f8` | conflicting (close) |
| white | `#FFFFFF` | `#ffffff` | confirmed |
| ink | `#0B1424` | `#3a3f47` body / `#12264d` titles | conflicting: references never use near-black body text |
| signal | `#C8A75A` (gold) | — | **forbidden** in the editorial layer (owner decision) |
| warning | `#B2452F` (red) | — | absent from the references; warnings use navy/silver IMPORTANT panels |
| new | — | `#3a3f47`, `#7d8593`, `#4a505a`, `#b4b9c1`, `#4a5160`, `#f3f5f8`, `#e4e6ea`, `#b9bfc9`, `#cfe0ff` | new in the editorial layer |
| `forbidden.gradients: true` | — | 8 registered gradients | conflicting: the references are built on gradients |
| `max_card_like_boxes_per_page: 2` | — | up to 9+ tiles per page (fact grids, mistake grids) | conflicting |
| `max_border_radius_px: 4`, `max_box_shadows_per_page: 0` | — | 4 px, 0 shadows | confirmed |

The legacy brand QA would therefore reject every approved reference. The editorial templates need a
**reference-derived QA profile**:
- allow only the registered gradient tokens;
- keep 0 shadows and radius ≤ 4;
- set per-family density limits measured from the references.

The legacy rules stay in force for legacy output. (Owner decision pending; see the unresolved list.)

## 2. Page geometry (shared)

| element | value |
|---|---|
| canvas | 816 × 1056 (Letter); 816 × 1154 for A4 (`PAGE_PROFILES.md`) |
| side margins | 72 → content column 672 wide |
| content top | 96 on content pages (the first child gets +18), 192 on the cover |
| content bottom | 88 (above the footer) |
| footer zone | bottom 66 px of the page |
| overflow | `overflow:hidden` per page; the engine outlines overflowing pages in red on screen only |

## 3. Page chrome (shared; injected, never authored per page)

- **Watermark.**
  - The full APEX logo (`apex-logo.png`) at (139.2, 293.38), 537.6 × 469.23, opacity 0.04.
  - It sits behind content on every page; a page can opt out with `data-watermark="off"`.
  - On A4 it keeps the same canvas position (it is not re-centred), as the Directory PDF shows.
- **Cover logo** (page 1 only): (62.4, 52.8), 129.6 × 113.12, top-left.
- **Running header** (every page except the cover):
  - box: top 38, height 26, left/right 72;
  - programme name on the left, 13 px bold navy, tracking .01em, truncated with an ellipsis on one line;
  - "APEX" on the right, 9.5 px bold, tracking .34em, silver-ink gradient;
  - a 1 px silver-rule gradient line 10 px below.
- **Footer** (every page, including the cover and the closing page). It is an 816 × 66 SVG at the page bottom:
  - five peaks on the strip line at y 49.2: silver small (17.28 × 12.48, `#a7adb6` at .85) at x 62.4, 399.36 and 736.32; navy large (30.72 × 21.12, `#12264d` at .9) at x 224.16 and 561.12;
  - chrome strip 3.36 high; navy band `#12264d` 13.44 high, at y 52.56;
  - **robot dome** (signature "dome", the default): the centre silver peak is removed; a circle at cx 408, cy 63, r 44 (radial `#2b4f9a → #142a5c → #12264d`) with a 3.36 silver rim, a lamp-glow ellipse, and the robot (64 × 64 at x 376) rising from it;
  - signature "none" restores five plain peaks.
- **Page number:** right edge 72, in the navy band; 8 px, tracking .2em, `rgba(255,255,255,.75)`; format `NN / NN`, zero-padded, with the total counted automatically.
- **Robot:** exactly **one per page**, always in the footer dome, never redrawn and never repeated. The source is the inline SVG `ROBOT` in `apex-document.js` (viewBox 0 0 160 160).

## 4. Title system and hierarchy (shared)

Each content page has this order:
1. **kicker**: English, 11 px bold, tracking .32em, `#7d8593`, always LTR and right-aligned on RTL pages. Chapter guides number it: `NN · TITLE`.
2. **page title**: 26 px / 1.5 bold navy, margin 6 / 10.
3. **lead body**: 15 px / 1.9, `#3a3f47`.
4. **one dominant element**: a navy panel, a hero number, a table, a grid or a worksheet.
5. a **closing strip** at the page foot (a navy APEX TAKE, an outlined banner, or a two-column takeaway). Most guide pages end on one.

**Section bars.**
- Full-width navy bar, `navy bar` gradient, radius 4.
- Padding 11 / 18, minimum height 46, 16 px bold white, kept with the content that follows.
- `--sub` variant: 14 px, minimum height 38.
- On RTL pages the label sits on the right; a numbered tag (`01`) sits on the left in a bordered box.

**Eyebrow labels / micro labels:** 10.5 px, tracking .26em (`.micro`); numerals 10 px, tracking .2em, silver (`.num`).

## 5. Typography

### 5.1 Reference typography (fonts required to reproduce the approved designs)

| role | font | files (in the project archive) | used for |
|---|---|---|---|
| Latin | **DejaVu Sans** 400 / 700 | `templates/apex-document/assets/fonts/DejaVuSans.ttf`, `DejaVuSans-Bold.ttf` (and identical copies under `_ds/…/fonts/`) | all Latin text, numerals, kickers, the header |
| Arabic | **Noto Naskh Arabic** variable 400–700 | `…/NotoNaskhArabic-Variable.ttf` | Arabic body and titles on RTL pages |
| (DS only) | Sora variable | `_ds/…/fonts/Sora-Variable.ttf` | product UI; **not used in any approved print reference** |

These fonts are confirmed **only** as reference typography. They are **not** APEX brand typography (owner decision,
2026-12-01). Reproductions must use these exact files, because substituting IBM Plex or Readex changes the metrics
and the line breaks.

### 5.2 Brand typography
**Unresolved.** The legacy genome lists IBM Plex Sans Arabic / Readex Pro / IBM Plex Mono as candidates; none appears
in the references. Until the owner decides, production editorial templates render with the reference typography of
the family they come from. Any future brand font is introduced as a separate typography profile, with its own
visual-regression baseline.

### 5.3 Type scale (engine tokens; what the PDFs use)

| token | size / line height | weight / tracking | use |
|---|---|---|---|
| cover-year | 84 / 1 | 700, −.02em, silver-ink gradient | cover year or second word ("2027–28", "METHOD") |
| cover-program | 46 / 1.05 | 700, −.01em | cover programme name |
| cover-sub | 22 | 700 | cover subtitle (Arabic) |
| title | 26 / 1.5 | 700 navy | page title |
| h3 | 21 / 1.6 | 700 navy | sub-heads |
| section-bar | 16 / 1.4 (sub-bar 14) | 700 white | section bars |
| body | 15 / 1.9 | 400 `#3a3f47` | body (**never below 14 px**, per the engine rule) |
| body-sm | 14.5 / 1.85 | 400 | dense body |
| card | 14 / 1.6 | 700 navy | card text |
| label | 12 | `#7d8593` | field labels |
| kicker | 11 | 700, .32em | kickers, eyebrows |
| micro | 10.5 | 700, .26em | micro labels |
| num | 10 | 700, .2em, silver | ordinal numerals |
| stat | 48 / 1 | 700, silver-text gradient | stat values |
| hero numerals | 68–95 (Berea), 92 (TGS money) | 700 | page heroes |
| header programme name | 13 | 700 | running header |
| header "APEX" | 9.5 | 700, .34em | running header |
| page number | 8 | .2em | footer band |

The documents also use one-off display sizes inline (15.5–34 px; see `REFERENCE_AUDIT.md` §2). Templates expose them
as named per-component values, not as new global tokens.

## 6. Line, border and surface treatment
- Hairlines: 1 px `#e4e6ea`. Decorative rules: 1 px silver-rule gradient (`.silver-rule`, margin 18).
- Cards: white, 1 px hairline, radius 4, padding 14 / 18 (`.card`); variants `--muted` (`#f3f5f8`), `--navy`, `--deep` (deep panel), `--silver` (metallic fill), `--struck` (struck-through text).
- Callouts:
  - **IMPORTANT:** border `#8b929d`, with a navy head band and a statement line;
  - **keep in mind:** muted fill with a silver-edge strip on the reading-start side;
  - **APEX TAKE:** a deep-navy panel with a tracked "APEX TAKE" label and a silver dash. It holds APEX's opinion only, never official requirements.
- Navy panels may carry a 16 px blueprint grid (`rgba(150,180,255,.05)`): the closing page and framework heroes.
- Outline frames around hero numerals and statements: a thin rectangle on navy (closing line 2, deadline numerals).

## 7. Spacing rhythm and density
- Scale: 4, 6, 8, 10, 12, 14, 18, 22. Section gap 26. Card gap 8. Utilities `mt-s`, `mt-m` and `mt-l`.
- Grids: `.grid` with `cols-2…7`, `span-2/3`.
- Density: one idea per page, built around one dominant element. Pages are **full but never tight**: the overflow guard flags pages, and the rule is to add a page rather than shrink type.
- Typical content page: a kicker plus title block of about 90 px, 2–4 body blocks, one panel, and an optional closing strip.

## 8. Bilingual conventions (shared)
- Pages default to RTL (Egyptian colloquial Arabic). The Directory is the only fully LTR reference.
- English runs inside Arabic are wrapped in `<bdi>` (auto-isolate), so trailing punctuation stays on the Arabic side.
- English-only lines (kickers, English quotes, headings) use `.ltr` and right-align on RTL pages; `.align-start` left-aligns English quotes.
- Money, dates and numbers use Latin figures in fixed-width digits, isolated and kept on one line (`.money`, `.date`, `.number`). Arabic dates stay as Arabic text ("31 أكتوبر 2026").
- Punctuation: Arabic comma ،, guillemets «…», and the em dash — for asides.
- Kickers and micro labels are always English uppercase and tracked, even on Arabic pages.

## 9. Brand rules the references enforce
- Do not change the logo, the footer geometry, the watermark position or the palette (engine README, "Never change").
- No emoji, no icons other than numbered discs, checkboxes, arrows and the peak motif.
- No photos. No invented facts, statistics or testimonials.
- The APEX TAKE box holds APEX's opinion only.

---

## 10. Template-specific design (do not generalise)

| family | specific to that family |
|---|---|
| **Opportunity Spotlight** (TGS, FLEX, Berea Guide/Brief) | Cover with the programme name, a silver year, an Arabic subtitle, a quote box, summary tiles and a depart/return route. Quick-facts grid; deadline hero (large numeral in an outline frame on a deep panel); money hero ($ numeral); trait cards with numbered navy tags; stage timelines; admitted-student profiles; visa steps; final checklist; full-navy closing page with a two-line statement |
| **Skills Guide / Workbook** (STAR) | Chapter-numbered kickers (`NN · …`); S/T/A/R letter tiles; "+ Reflection" tile; weak-vs-stronger paired examples; ranking boxes; Story Bank matrix; ruled worksheets ("اكتب بالقلم" write-in pages). A cover with a two-word title (navy word + silver word) and a 5-tile legend strip at the foot |
| **Directory** | A4; centred cover title block; two-column numbered index; acronym/name size switch; range indicator `NN — NN / total`; LTR only; no body copy |
| **Component catalogue** (demo) | Placeholder content (`Program Name`, `00`, `0000`). A specimen, never a production layout |
