# E-reader compatibility

## What we know about the Clara Colour

On a physical Clara Colour, the project owner saw what appeared to be Noto Sans Arabic in Liquid Mushaf and in purchased Mushafs. The original test did not record the firmware, filename/reading engine, selected primary font, or a matched reference. The identity of the painted font and the cause of the substitution remain open. Purchased books are a useful observation, but their fonts and markup were not available for inspection.

The current release **already embeds a static TrueType font**. Its Unicode map covers every one of the 81 distinct code points in the source. We verified the manifest, font bytes, CSS path, regular face selection and Arabic RTL configuration. Stock HarfBuzz shapes the source, and Chromium identifies the actual embedded face while painting the controlled passages. A missing source glyph, missing file or a variable-only production font therefore does not explain a book-wide change of face on its own. [Font audit](FONT_AUDIT.md)

For the **first hardware test**, record the Clara Colour’s firmware and whether it runs the optional 6.x beta. Copy **W** (the actual 6% wider font) and **E** (no embedded font) in both formats. Choose Publisher Default, record the supplemental setting, and compare the same ayah against the W reference. Then try **W-inherited** to isolate a reader style overriding an inherited family. A supplemental font appearing in a menu tells us which fallback is configured. Compare the rendered glyphs to identify whether it took effect. [Test books](../output/compatibility/tests/) · [Desktop references](../output/compatibility/references/) · [Clara Colour procedure and results sheet](KOBO_COMPATIBILITY.md)

Kobo documents a new renderer in software 6.0.279225. Clara Colour, Clara BW and Libra Colour are eligible for the optional 6.x software. On these builds, label each observation by **firmware and filename**. The classic Adobe/WebKit mapping below is insufficient to identify the active 6.x engine. This comparison can be made on the firmware already installed. [Kobo renderer change](https://help.kobo.com/hc/en-us/articles/43753873356055-Missing-books-reading-stats-or-notes-after-Kobo-software-update) · [Beta eligibility](https://help.kobo.com/hc/en-us/articles/44033559633175-Learn-more-about-the-Kobo-eReader-beta-software-6-0)

| Reproducible observation | What it would narrow down |
| --- | --- |
| W matches its reference on both routes after selecting Publisher Default | The previous book's font choice or reader settings are plausible causes. Close, reopen and switch books to test persistence. |
| W and W-inherited differ on the same route | Both use the same font bytes. The placement of the font-family declaration affects selection. |
| W matches in processed KEPUB but resembles E in standard EPUB | Test the same font on the two reader engines and record firmware. The file container and reading path matter. |
| C works where A fails, or B1 works where B fails | A/C isolates the weight variation tables at Regular. B/B1 isolates static CFF2 versus CFF1 outlines. Repeat on the other engine. |
| Letters match W but individual marks differ, clip or disappear | Inspect mark attachment, fallback for an individual cluster and line metrics. Record the verse, font size and line-spacing setting. |
| W and D both resemble E | First recheck Publisher Default, the import route and whether the correct library entry was opened. Capture screenshots before changing any other setting. |

## Existing release audit

- **Text and structure.** The Python builder reads `build/madina_pages.json` once, uses Hafs metadata for surah names and writes an EPUB 3 package (`version="3.0"`). Its navigation and NCX cover 114 surahs, and the EPUB page list links 604 source page starts. Arabic XHTML uses `lang="ar"`, `xml:lang="ar"` and `dir="rtl"`. The OPF has `dc:language=ar` and `page-progression-direction="rtl"`. Consecutive ayahs remain selectable, reflowable Unicode. The release uses 286 numbered ornament images with the original ayah sign and digits in their text alternatives. The controls exercise the font’s **native** number glyphs instead.
- **Font delivery.** The OPF lists `fonts/LiquidMushafWide.ttf` as `font/ttf`. From `OEBPS/css/style.css`, the regular, normal-weight `@font-face` points to `../fonts/LiquidMushafWide.ttf`. The modern release selects the family on `body`. Its Arabic headings, paragraphs and plain word spans inherit that family. Credits use generic serif. The regular reading font is embedded in full, unobfuscated. Its binary is identical to the file in `data/`. No downloaded fonts, JavaScript, SVG outlines or custom HarfBuzz runtime are involved in reading it.
- **Tajweed.** The modern edition adds a separate, intentionally limited COLR v0 word font for mark-level paint and a selectable native Arabic layer. Its private-use characters address paint glyphs, never the Qur’anic source. Readers that ignore the paint CSS use native colored spans. The device candidate profiles package only the regular reading font and native color spans. A reader can extend a color across a shaped cluster or change the palette for contrast. Inspect colored marks on the target display.
- **Source and licence.** DigitalKhatt publishes New Madina as a variable TrueType and a WOFF2. The release archive also supplies its portable Regular OTF input. The official exporter uses a pinned HarfBuzz at *build* time. Portable OpenType layout tables handle ordinary reading at runtime. The repository's earlier `data/digitalkhatt.otf` has different axes, outlines and an AGPL embedding exception. It is a cover-design input and is excluded from the reading experiments. The compatibility fonts carry their respective OFL texts. Derivatives have distinct family names. [DigitalKhatt release](https://github.com/DigitalKhatt/typesetting/releases/tag/fonts-v0.1.0) · [Pinned export manifest](https://github.com/DigitalKhatt/typesetting/blob/main/releases/fonts-v0.1.0.json) · [Bundled New Madina licence](../data/New-Madina-OFL.txt)

## Controlled books

Each row has a standard EPUB and a **processed** `.kepub.epub` with its own library identity. Each contains 22 ayahs drawn from 1:1–7, 2:1–7, 2:284–286, 11:41, 12:11, 18:1–2 and 41:44. These cover native ornaments, long verses, stacked marks, madd, hamzah, pause and recitation signs. Text and verse order come directly from the existing source. The CSS uses one common alias for the tested face so differences in CSS family names cannot identify the variant to a renderer.

| File prefix | What it tests |
| --- | --- |
| A | Original New Madina variable TrueType at its default `wght=400`. |
| B | DigitalKhatt's upstream portable Regular OTF, **static CFF2** with no variation axis. It precedes the spacing adjustments used for the published TTF. |
| B1 | Same B outlines encoded as static CFF1, with a distinct derivative name. |
| C | Same design as A, instantiated at weight 400 with TrueType outlines. Compare A to C before comparing either to the widened W. |
| D | Amiri Quran control. Its cmap omits U+034F COMBINING GRAPHEME JOINER, an invisible shaping control used by the source. It remains in every test string. |
| E | No font declaration or embedded face. The reader’s own font is the expected control result. |
| W | Exact Liquid Mushaf Wide production font, selected on body and Arabic text elements. |
| W-inherited | Identical W bytes with the family declared on body alone. |

The CGJ occurs 29,883 times in the full source. Its omission from a control font’s cmap does not mean 29,883 visible letters are missing. A shaper can consume a default-ignorable character without painting a glyph. The tests compare the preserved text, actual font used and positioned glyphs separately. A generic serif fallback in CSS cannot verify what an e-reader ultimately selected. [Font inspection and shaping results](FONT_AUDIT.md)

## Reader and font support

“Documented” denotes the scope of the linked specification or vendor statement. A successful desktop result is marked as a software experiment. Unverified entries need a matching reader build or hardware test. A container name such as OTF does not identify its outline flavour, whether it varies, or whether a reader implements every lookup in it.

| Reading environment | Documented or measured | Still unverified for this title |
| --- | --- | --- |
| Classic Kobo ordinary sideloaded EPUB | Kobo identifies the Adobe reading path, often called RMSDK. Kobo lists TTF, OTF and WOFF1, publisher font selection, HTML direction and RTL spine progression. | Firmware-specific WOFF2, variations, CFF1/CFF2 and this combination of GSUB/GPOS/GDEF, mark-to-base, mark-to-mark and supplemental Arabic fallback. |
| Classic Kobo processed KEPUB | Kobo documents the WebKit route for `.kepub.epub`. Our converter also inserts Kobo location spans. The same XHTML source reads back through those spans. | Font selection, CSS overrides, shaping, RTL gestures and mark clipping on the Clara and older firmware. |
| Kobo OS 6.x | Kobo documents a newer reading engine. The two file routes remain useful inputs to test. | Engine identity per extension, font wrappers, lookup support and fallback boundaries on the owner's specific build. |
| Kindle KF8 | Amazon documents OTF/TTF, optional publisher fonts and older-device KF8 delivery. KDP accepts reflowable Arabic and requires the proper reading direction. | Exact CFF/variation/WOFF handling, GSUB/GPOS/GDEF behaviour, mark attachment, font retention and RTL on individual KF8 devices. |
| Kindle Enhanced Typesetting / KFX | Previewer 4.0.5 on Windows retained the exact embedded font and CSS family in all seven font-bearing controls, including the variable TTF and both static CFF encodings. E contained zero linked fonts. Both full Kindle candidates retained the wide publisher face. [Converted font resources](../output/compatibility/references/kindle.json) | Retention does not measure hardware glyph placement. KDP and personal-document delivery may produce different renditions. Neither KFX delivery nor fidelity for this title can be inferred from a model's generation. |
| KOReader / CREngine | With embedded fonts and full HarfBuzz shaping enabled, the Linux desktop release used the seven embedded controls. Disabling book fonts made all seven match E on every rendered page at both tested sizes. C wrapped as WOFF1 and WOFF2 also matched the static TTF. [KOReader evidence](KOBO_COMPATIBILITY.md) | Physical Kobo/Kindle ports, configuration, underlying font-library versions and firmware. |
| Modern EPUB reading systems | EPUB Reading Systems 3.3 requires visual readers to handle TrueType, OpenType, WOFF and WOFF2 via `@font-face` and permits user overrides. In epub.js 0.3.93 with Chromium 158 the 16 packages reflowed from four to eight pages at 20→32 px and paginated forward and back in RTL. [Paginated reader results](../output/compatibility/references/epubjs.json) | Other EPUB apps, legacy engines and their handling of native font fallback and mark positioning. |

Neither Kobo nor Amazon publishes a per-model OpenType table conformance matrix. DigitalKhatt uses contextual substitution plus cursive, mark and mark-to-mark positioning. A font opening successfully or a word looking recognisably Arabic does not exercise all three. KDP documents TTF/OTF, but does not promise WOFF, WOFF2, variation axes or either CFF flavour for this use. Its Type 1 guidance alone does not decide support for an OpenType/CFF font. [Kobo EPUB guidelines](https://github.com/kobolabs/epub-spec) · [KDP embedded fonts](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU) · [KDP Arabic](https://kdp.amazon.com/en_US/help/topic/GUQT4C8J6RR6V8TY) · [EPUB core media types](https://www.w3.org/TR/epub-33/#sec-core-media-types) · [EPUB reading-system CSS](https://www.w3.org/TR/epub-rs-33/#sec-css)

**Kindle web-font experiment.** We also packaged two temporary versions of C, changing only the font wrapper, MIME type and CSS resource declaration. Both WOFF1 and WOFF2 books passed EPUBCheck and converted successfully in Previewer 4.0.5. Both converted documents still mentioned the CSS family, yet contained **zero linked fonts**. The TTF C control retained the exact font. Keep the static TTF in the Kindle profile. To repeat, use `python build/probe_kindle_fonts.py --webfonts` with fontTools, Brotli and Java installed. [Kindle wrapper results](../output/compatibility/references/kindle-webfonts.json)

## Hardware matrix

Status refers to **correct rendering of this Mushaf on that hardware**. The Clara Colour observation is physical evidence of the reported symptom, not a pass of the controlled suite. Desktop, emulator and vendor documentation cannot confer a “Physically verified” status on any row.

| Device families | Mushaf status | Evidence / test priority |
| --- | --- | --- |
| Kobo Clara Colour | Unverified | Physical fallback symptom reported. First paired W/E candidate on both engines. |
| Kobo Clara BW, Clara 2E, Clara HD | Unverified | Compare exact firmware, not just display size or family name. |
| Kobo Libra Colour, Libra 2, Libra H2O | Unverified | Check RTL next/previous using buttons as well as touch. |
| Kobo Sage, Forma, Nia, Elipsa and Elipsa 2E | Unverified | Check portrait/landscape, spacing and reopening the book. |
| Kobo Aura series, Glo/Glo HD, Touch/Touch 2.0, Mini and earlier Kobo models | Unverified | Record actual firmware and available font controls. See model-by-model Kobo notes. |
| Kindle Basic (including Kids and Aluminum) and Paperwhite (including Kids and Signature) | Unverified | Record release/generation, firmware, publisher font setting and delivery route. |
| Kindle Colorsoft, Kids and Signature editions | Unverified | Compare physical colored diacritics and contrast with the desktop result. |
| Kindle Scribe (including without front light) and Scribe Colorsoft | Unverified | Include large type, RTL turns and color where available. |
| Kindle Oasis and Voyage | Unverified | Verify publisher-font selection and RTL page buttons. |
| Earlier Kindle, Keyboard, DX, Touch and early Paperwhite | Unverified | Legacy format and delivery differ. Amazon lists ended online services for 2012-and-earlier devices. Use a supported local transfer format on those models. |

Amazon identifies additional 2026 Basic/Aluminum, Paperwhite and Colorsoft releases and the Scribe without front light. Its Enhanced Typesetting page documents capable devices starting at the sixth generation. The language list on that page is explicitly scoped to Kindle Enterprise Publishing and omits Arabic. The separate KDP Arabic guidance supports Arabic eBooks. Record the actual rendition or Previewer indicator on each route. [Identify your Kindle](https://www.amazon.com/gp/help/customer/display.html?nodeId=GK33S847NN4V6Y83) · [Enhanced Typesetting](https://kdp.amazon.com/en_US/help/topic/G202087570) · [Legacy service limitations](https://digprjsurvey.amazon.com/csad/help/node/TRXsYxKJr4WTdsVs2P) · [Kobo model list](https://help.kobo.com/hc/en-us/articles/360019127133-Supported-eReader-models)

## Build and reproduce

Run these commands from the repository root with Python 3 (`py -3` on Windows). The release and standard compatibility EPUBs build offline with the Python standard library and checked-in assets. Only KEPUB conversion needs the external `kepubify` executable. Put it on PATH, set `KEPUBIFY_PATH`, or pass `--kepubify PATH`. The tested version is 5.0.0. Merely renaming a file can switch engines on classic Kobo firmware. Use the converter to create the location spans that the processed books contain. [kepubify releases](https://github.com/pgaskin/kepubify/releases) · [Kobo sideloading guidance](https://github.com/kobolabs/epub-spec#sideloading-for-testing-purposes)

| Build | Output and purpose |
| --- | --- |
| `python build/make_epub.py --profile modern` | Existing release EPUB and standalone HTML in `output/`. Default when the profile is omitted. Retains 6% wider letters, original CSS and optional COLR paint. |
| `python build/make_epub.py --profile compatible` | Full static wide EPUB with simple CSS, an explicit Arabic paragraph font, user-adjustable sizing and native color spans. |
| `python build/make_epub.py --profile kobo` | Full monochrome EPUB and KEPUB based on sample C, with the regular static TrueType font, sample stylesheet, and Unicode ayah ornaments. The two formats have distinct library IDs. `--tajweed` builds the wide-font color edition. |
| `python build/make_epub.py --profile kindle` | Full EPUB for local Kindle conversion. Sets the main font on body and leaves body size, leading, theme and margins to the reader. |
| `python build/make_epub.py --profile test` | All sixteen short diagnostic books under `output/compatibility/tests/`. |

Add `--tajweed` to each full-book command to generate the color edition. Full candidates go to `output/compatibility/<profile>/`. Each uses the same authoritative text and production-wide reading face. To regenerate the two derived control fonts, install fontTools 4.66.1 and run `python build/make_compatibility_fonts.py`. The sources, versions, hashes, permissions and derivative names are recorded with the files. [Font provenance](../data/compatibility/SOURCES.md) · [fontTools instancer](https://fonttools.readthedocs.io/en/latest/varLib/instancer.html)

The validator requires `fonttools`, `uharfbuzz` and Java. Use `--scope samples` to check just the supplied small books. For the full suite, first build monochrome **and** tajweed for all full profiles above. Pass `--java PATH` if Java is outside PATH. Browser rendering additionally uses Playwright with Chromium (`python -m playwright install chromium`), or pass an installed Chrome executable to `--browser`.

```sh
python build/validate_compat.py --scope samples
python build/validate_compat.py
python build/test_validate_compat.py -v
python build/render_compat.py
```

The fixture validator independently reconstructs verses, checks exact Unicode, numbering, asset bytes, MIME types, CSS links, navigation, RTL and Kobo spans. The full validator checks the source digest, 114 surahs, 604 page anchors, all 6,236 ornaments and, in each color edition, the per-character color assignments. The 16 sample and 10 full packages passed the bundled EPUBCheck 5.1.0 without a warning. Both font pairs A/C and B/B1 had identical shaped glyph IDs, positions and advances across all 9,046 original lines. The browser separately verified selected text, reflow and actual painted fonts. [Desktop font report](../output/compatibility/references/chromium.json) · [W reference](../output/compatibility/references/W.png) · [E fallback reference](../output/compatibility/references/E.png)

In the first paginated trial, a TOC link around an entire long verse could open on its last rather than its first line. The final test books link to an empty anchor immediately before the verse. All 224 TOC comparisons placed the first character on the visible page. To repeat the reader check, pass the published minified epub.js 0.3.93 and JSZip 3.10.1 files to `python build/check_epubjs.py --epub-js PATH --jszip PATH`. [epub.js](https://github.com/futurepress/epub.js) · [Paginated test results](../output/compatibility/references/epubjs.json)

## Kindle Previewer and physical Kindle

1. Open a standard test EPUB locally in Kindle Previewer. Record Previewer version, device profile, font choice and Enhanced Typesetting indicator. Compare A/C, B/B1, W and E at a small and large font size. For tajweed, also use a color tablet profile. Note if the importer or converter drops the face.
2. For the full candidate on Windows, run `python build/make_kindle_preview.py --epub output/compatibility/kindle/Liquid-Mushaf-kindle.epub`. For color, use `Liquid-Mushaf-kindle-Tajweed.epub`. Open the adjacent KPF in Previewer and select the publisher font. The builder verifies its archived source EPUB, linked font binary and document font metadata. The local font probe for all short books is `python build/probe_kindle_fonts.py`. [Kindle Previewer](https://kdp.amazon.com/en_US/help/topic/G202131170)
3. On a physical device, record the exact model, firmware and transfer route. If you choose to use personal-document conversion, send the standard EPUB to your own device via Send to Kindle. Treat this as a separate test from opening a local KPF. KPF is a Previewer/authoring artifact for the local comparison. Select the publisher's font if offered, then repeat the same navigation, selection, search, min/max size, spacing and reopen checks as on the Kobo. [Amazon personal-document transfer](https://www.amazon.com/sendtokindle)
4. Compare markings at 11:41, 12:11 and 41:44, and inspect a three-digit ornament at 2:286. Log any cropping, misplaced mark, unexpected substitute, reading-order reversal or color change with its verse and screenshot. Record whether regular text and marks change together when switching the reader’s font.

## After hardware review

For a future Kobo Writing Life submission, retain the validated **standard EPUB** as the candidate master and inspect Kobo’s processed copy. The sideloaded KEPUB exercises an alternate reading route and its location markup. For a future KDP submission, use the checked reflowable Arabic Kindle-profile source with its static TTF, set the title language to Arabic and review the converted rendition. Record the exact file hash, firmware, delivery route and reviewer before approving the Qur’anic typography. [Kobo file types](https://kobowritinglife.zendesk.com/hc/en-us/articles/360059386271-File-Types-Sizes) · [Kobo validation and testing](https://kobowritinglife.zendesk.com/hc/en-us/articles/360058976112-Validating-and-Testing-Your-eBooks) · [KDP Arabic guidance](https://kdp.amazon.com/en_US/help/topic/GUQT4C8J6RR6V8TY)

The Clara controlled comparison, Kobo Store ingestion, Amazon delivery, legacy KF8, physical KFX and hardware KOReader ports remain separate, outstanding tests. No store submission was part of this investigation.
