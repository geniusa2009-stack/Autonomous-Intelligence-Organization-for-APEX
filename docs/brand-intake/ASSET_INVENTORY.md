# Existing APEX-related assets in the repository (audit, 2026-11-29)

**Scope.** Every tracked file that could be a brand asset: logos, marks, mascot, fonts, font licences, colours,
tokens, brand documents, certificates and templates.

**Method.** Each file was hashed (SHA-256). For SVGs, the viewBox was read and checked for raster or script content.
For fonts, the header bytes and the embedded `name` table were read.

**Nothing here was modified.** Nothing here is assumed to be official.

| path | type | SHA-256 | dimensions / facts | production-grade? | provenance / licence evidence | may enter the production brand package? |
|---|---|---|---|---|---|---|
| `apex_one/assets/brand/apex_wordmark_placeholder.svg` | SVG wordmark | `6c8f2d71e02ba5f62dbcb544365e10f9db82a3a51b0f4589b5445d2518499dfb` | viewBox `0 0 120 32`; strokes in `currentColor`; no raster or script | **No.** Its own title reads "APEX placeholder wordmark"; geometry was drawn in this repository | none: created in this repository as a stand-in | **No.** It is listed in `config/asset_contract.yaml` → `placeholders`, and the importer rejects it by hash |
| `apex_one/assets/brand/apex_robot_signature.svg` | SVG robot mark | `3b11ae0afadd7ee5c4b8eb81d521c7ad4844c4706a799f758953aa49b0c67b8b` | viewBox `0 0 32 32`; `currentColor`; no raster or script | **No.** Its own title reads "placeholder geometry" | none: created in this repository | **No.** It is a listed placeholder and is rejected by hash |
| `apex_one/assets/fonts/IBMPlexSansArabic-300.ttf` | TrueType font | `725f23209775dc98dafd4dc1378b8c30e60ae3ac149b9cc2e740af1b383be57b` | valid TrueType header; family "IBM Plex Sans Arabic Light"; © 2019 IBM Corp.; licence URL in font: scripts.sil.org/OFL | yes, technically | `FONTS_LICENSE.md` names SIL OFL 1.1 and Google Fonts (2026-10-09). **The full OFL text is not in the repository** | **Only after** the owner confirms it is an official APEX font **and** the full OFL licence text is supplied as evidence |
| `apex_one/assets/fonts/IBMPlexSansArabic-400.ttf` | TrueType font | `02609c5ef845ef511676c8badb24d1fc8b4aed3dc3b9d8bbdab22c14431b7c16` | as above; "IBM Plex Sans Arabic" Regular | yes | as above | as above |
| `apex_one/assets/fonts/IBMPlexSansArabic-600.ttf` | TrueType font | `9e8b030f3326946e481c874a2f751c1321cb0708cba81b79e6c3f9ffacc931df` | as above; SemiBold | yes | as above | as above |
| `apex_one/assets/fonts/IBMPlexSansArabic-700.ttf` | TrueType font | `05616a64c5dca137a327b30b1fe7f4fcd1e16892a332e1665b49d52038858044` | as above; Bold | yes | as above | as above |
| `apex_one/assets/fonts/ReadexPro-300.ttf` | TrueType font | `b894ee34e6e09cca72039e6ec54bd2286d4e005b3b3c9472cea8b986fd58129f` | valid header; "Readex Pro Light"; © 2019 The Readex Pro Project Authors; licence URL openfontlicense.org | yes | as above (OFL 1.1, full text missing) | as above |
| `apex_one/assets/fonts/ReadexPro-500.ttf` | TrueType font | `dac14603167eac33b47f76251dbfdebd21f021562dd5ec5e872c07fc6e782a27` | "Readex Pro Medium" | yes | as above | as above |
| `apex_one/assets/fonts/ReadexPro-700.ttf` | TrueType font | `c565197127a3d28c9be69fd3925f691a35fe9a94703cc2ca261606700d393d5a` | "Readex Pro" Bold | yes | as above | as above |
| `apex_one/assets/fonts/IBMPlexMono-500.ttf` | TrueType font | `4fc14a73ca53ba9d32fd759ae1ca1a3133326035d0dd337862b3ee1633cc156e` | "IBM Plex Mono Medium"; © 2017 IBM Corp.; licence URL scripts.sil.org/OFL | yes | as above | as above |
| `apex_one/assets/fonts/FONTS_LICENSE.md` | licence note | `72743be52eada0ba098983e3ff8bb1267921cf7c629aa273857636de8dfe38c5` | 675 bytes: a summary table and a link | n/a | a **summary**, not the licence text | **No** as licence evidence. The contract needs the licence text itself (`fonts/licences/`) |
| `config/apex_brand.yaml` → `invariants.palette` | colour definitions (design genome) | file `config/apex_brand.yaml` (tracked) | navy_900 #0A1A33, navy_700 #13294B, navy_500 #24426E, silver_400 #A9B3C1, silver_200 #D5DBE3, silver_100 #ECEFF3, white #FFFFFF, ink #0B1424, signal #C8A75A, warning #B2452F | used by the renderer today | **no APEX approval record**: the system's design genome, not a confirmed brand spec | **Only as candidates.** The owner must confirm or replace each value. The importer reports any difference from the genome (`palette_vs_genome`) |
| `config/apex_brand.yaml` → `fonts`, `typography`, `forbidden`, `logo.min_width_mm: 18` | type roles, typographic tokens, forbidden effects | (same file) | display Readex Pro; Arabic text IBM Plex Sans Arabic; figures IBM Plex Mono; body ≥ 12.5 px; no gradients, glassmorphism, shadows; radius ≤ 4 px | current system defaults | not owner-approved brand rules | **Only as candidates** for the usage rules; the owner confirms them |
| `assets/apex/README.md` | intake note | (tracked) | describes the contract | n/a | n/a | not an asset (kept during import) |
| `config/asset_contract.yaml` | contract | (tracked) | brand-contract version 2 | n/a | n/a | not an asset |

**Searched for and not found:** an official APEX logo or wordmark, an official robot or mascot, a compact mark or
favicon, certificate artwork, letterhead or old APEX templates, APEX MUN sub-brand material, approved usage rules, and
font licence texts.

**Conclusion.** No file in the repository can enter the production brand package as it is.
- **Logos and mascot:** the two SVGs are placeholders by their own titles, and the importer rejects them by hash.
- **Fonts:** the eight OFL font files are technically suitable. They may enter only after the owner confirms them as official APEX fonts and supplies the full licence texts.
- **Colours and tokens:** the design-genome values can serve as candidates for the owner to confirm, nothing more.
