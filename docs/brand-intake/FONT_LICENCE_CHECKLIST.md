# Font licence checklist

Fonts are embedded in every PDF APEX ONE produces, so each font family needs a licence that permits embedding, and
evidence of that licence.

For **each** family named in `fonts`:

- [ ] **Font file** in `fonts/`: .woff2, .woff, .ttf or .otf. It must be a real font; the importer checks the
      file's first bytes.
- [ ] **Licence name** in `font_licences`, for example `OFL-1.1`, `Apache-2.0` or `commercial`. These are rejected:
      `unknown`, `none`, `n/a`, `tbd`, `?`, `proprietary`.
- [ ] **Licence evidence file** in `fonts/licences/`, at least 200 bytes:
  - open-source fonts: the licence text that ships with the font (for OFL fonts, usually `OFL.txt`);
  - commercial fonts: the licence certificate or the purchase receipt naming the licensee and the permitted use
    (embedding in PDF documents).
- [ ] The licence permits **embedding in PDFs that are distributed**. OFL 1.1 does. For a commercial font, check the
      licence wording.
- [ ] `font_licences.<family>.evidence` points at that file.

About the fonts already in the repository (IBM Plex Sans Arabic, Readex Pro, IBM Plex Mono):
- They declare the SIL Open Font License 1.1. The licence URL is embedded in each font file, and
  `apex_one/assets/fonts/FONTS_LICENSE.md` summarises it.
- The **full OFL text is not in the repository**. The 675-byte summary does not count as evidence.
- If you confirm these as APEX fonts, add the OFL text for each family, as published with the font by its authors,
  to `fonts/licences/`.
