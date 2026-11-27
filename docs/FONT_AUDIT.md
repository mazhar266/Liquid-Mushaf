# Font and EPUB audit

The published monochrome EPUB already uses a **static TrueType font**. It embeds Liquid Mushaf Wide in full, and its Unicode map covers every character in the Madinah source. In desktop Chromium, both the production face and its body-inheritance control painted all 22 sample verses without supplemental fonts. Font selection on the Clara Colour still requires an on-device comparison of the same controls. [Device investigation and test procedure](EREADER_COMPATIBILITY.md)

## Files inspected

These counts come from the font binaries, using FontTools 4.66.1. The first coverage number counts characters from the 81-code-point source repertoire. The second counts all entries in the font’s best Unicode cmap. Every face in this table has 1,000 units per em, OS/2, cmap, GSUB, GPOS and GDEF. None contains avar.

| Control or asset | Font name and name-table version | Outlines | Variation tables | Glyphs | Coverage, source / mapped | OS/2 fsType |
| --- | --- | --- | --- | ---: | --- | --- |
| A, upstream release | DigitalKhatt New Madina 0.1 | TrueType glyf | fvar, gvar, HVAR, STAT | 1,417 | 81 / 91 | 0x0008 |
| B, upstream portable regular input | DigitalKhatt New Madina 0.1 | Static CFF2 | None | 1,221 | 81 / 91 | 0x0008 |
| B1, conversion of B | Liquid Mushaf CFF1 0.1 | Static CFF1 | None | 1,221 | 81 / 91 | 0x0008 |
| C, regular instance of A | Liquid Mushaf Regular 0.1 | Static TrueType glyf | None | 1,417 | 81 / 91 | 0x0008 |
| W and W-inherited, production font | Liquid Mushaf Wide 1.000 | Static TrueType glyf | None | 1,417 | 81 / 91 | 0x0008 |
| D, independent control | Amiri Quran 1.003 | Static TrueType glyf | None | 1,446 | 80 / 266 | 0x0000 |
| Historical data/digitalkhatt.otf | DigitalKhatt Madina Quranic 0.1 | CFF2 | fvar, HVAR, STAT | 1,343 | 81 / 90 | 0x0008 |

The source release identifies A as a variable font. Its sole axis is weight, with minimum and default 400 and maximum 700. C pins the axis at the upstream Regular design, 400. W uses that design with six percent wider lettering. B predates the upstream variable TTF build. Compare A with C to isolate variation support, B with B1 to isolate CFF encoding, and C with W to test the production width. W and W-inherited compare direct Arabic element selectors with a body-only font declaration. [DigitalKhatt release and portable inputs](https://github.com/DigitalKhatt/typesetting/releases/tag/fonts-v0.1.0) · [FontTools instancing](https://fonttools.readthedocs.io/en/latest/varLib/instancer.html)

The DigitalKhatt release and its derivatives carry SIL OFL 1.1 and the upstream copyright notice. The new derivatives have distinct family and PostScript names. Amiri ships unmodified with its own OFL. OS/2 value 0x0008 denotes editable embedding, and 0x0000 denotes installable embedding. The historical OTF’s name record 13 instead declares AGPL-3.0-or-later and a font embedding exception. It has LTAT and RTAT elongation axes, each ranging from −20 to +20 with default zero, and contains COLR and CPAL. This file is absent from all current reading editions and controls. [DigitalKhatt OFL](../data/New-Madina-OFL.txt) · [Amiri release](https://github.com/aliftype/amiri/releases/tag/1.003) · [Amiri OFL](../data/compatibility/Amiri-OFL.txt) · [OpenType embedding permissions](https://learn.microsoft.com/en-us/typography/opentype/spec/os2#fstype)

## Production packaging

The original full EPUB is EPUB 3.0, with Arabic language metadata, RTL XHTML chapters and a spine specifying RTL page progression. Its main stylesheet is OEBPS/css/style.css. The font-face declaration points to ../fonts/LiquidMushafWide.ttf, declares the TrueType format and uses normal style and weight. The body sets Liquid Mushaf Wide followed by serif. Reading paragraphs and ordinary word spans inherit that choice. A reading system can still override an inherited publisher font. The OPF lists the font as font/ttf and the license as text/plain. The validator compares the embedded font byte-for-byte with the local 591,052-byte original. The EPUB has no encryption.xml and the builder performs no font subsetting. [Production builder](../build/make_epub.py)

Each full EPUB uses an inline PNG for each numbered ayah ornament. Its text alternative preserves the original U+06DD and Arabic-Indic numeral sequence. The rest of the verse remains real selectable Arabic text. The small controls also render the ornament as selectable Unicode, which makes an engine’s numeral positioning and ligature support directly visible.

The original Tajweed EPUB adds a second font/ttf asset with COLR/CPAL paint glyphs. A guarded CSS layer displays those glyphs over annotated words while keeping their Arabic Unicode text in the document. The ink face is designed for private-use paint glyphs and has no Arabic reading repertoire; assessing its cmap as a body face would misidentify the purpose of that font. The compatible, Kobo and Kindle profile books carry just the wide reading font and retain the original per-character color annotations. [Color font builder](../build/make_tajweed_ink.py)

## Shaping and text integrity

The source contains 9,046 lines, 6,236 numbered verses and 21,594 distinct space-delimited tokens, including the numbered ornaments. The repertoire includes U+034F COMBINING GRAPHEME JOINER, U+065C ARABIC VOWEL SIGN DOT BELOW, U+06DD ARABIC END OF AYAH and U+08F0 through U+08F3. A font’s cmap establishes the availability of characters. Arabic joins, attached superscript letters, stacked marks and their positions additionally depend on the shaping engine.

All six embedded control faces expose Arabic contextual substitutions and GPOS cursive, mark-to-base and mark-to-mark positioning. New Madina exposes the standard init, medi, fina, rlig, curs, mark and mkmk features alongside upstream-specific features. The stock HarfBuzz 14.5.0 library through uharfbuzz 0.56.2 shaped every source token without a .notdef glyph, using Arabic script, Arabic language, RTL direction and default features. The reading EPUB contains no custom shaping library or JavaScript. DigitalKhatt’s separate dynamic justification application has additional capabilities. [DigitalKhatt typesetting](https://github.com/DigitalKhatt/typesetting) · [HarfBuzz shaping](https://harfbuzz.github.io/shaping-and-shape-plans.html)

On every source line, A and C yielded identical glyph IDs, clusters, advances and offsets. The same test passed for B and B1. W retained the original substitutions, clusters and vertical geometry. Amiri lacks a direct cmap entry for U+034F, a default-ignorable shaping control. The source retains every occurrence. HarfBuzz shaped the original sequences and Chromium reported only Amiri for all verse glyphs in the D books. Other reading engines can handle this control differently.

The validator independently reconstructs verses from the 604-page JSON and enforces its canonical SHA-256. It compares actual archive resources, Arabic text, numbering and RTL configuration in both EPUB formats. Full editions must preserve all 114 surahs, 604 page anchors, 6,236 image-to-number mappings, and the source color on every annotated character. Processed books must contain genuine Kobo reading spans. The mutation tests damage font resources, CSS paths, media types, direction, combining marks, verse IDs, text boundaries and verse numbers in disposable copies. [Validator](../build/validate_compat.py) · [Regression tests](../build/test_validate_compat.py)

## Desktop reference results

Chrome 158.0.8127.37 on Windows loaded the packaged XHTML, fonts and CSS through an in-memory HTTP route. The renderer queried the Chrome DevTools Protocol for the actual platform fonts painted under every verse at both 22px and 34px root sizes. All 16 books retained exactly the original selectable verse strings, expanded onto additional lines and fit a 720px viewport. Each embedded control used only its packaged typeface. The E books selected the local Times New Roman. A deliberately overridden copy of A selected Times New Roman, and the renderer identified the substitution on all 22 verses at both sizes. [Browser font report](../output/compatibility/references/chromium.json) · [Desktop reference PNGs](../output/compatibility/references)

At 22px the A and C captures matched pixel-for-pixel, as did W and W-inherited. The B1 outlines preserve B’s design and shaped positions. Desktop rasterization can produce different pixels for the two outline encodings. A screenshot or a successful desktop font selection establishes behavior in this browser. Hardware results are recorded separately in the device guide.

## Reproduce

The full validator requires Python, FontTools, uharfbuzz and Java on PATH. The reference renderer additionally needs Playwright and Chromium. These are optional QA tools. The normal EPUB build still uses the standard library.

~~~sh
python build/validate_compat.py
python build/test_validate_compat.py -v
python -m playwright install chromium
python build/render_compat.py
~~~

Use `--scope fonts`, `--scope samples` or `--scope full` to run a subset. Pass `--java` with a Java executable if needed, or `--browser` with an installed Chrome executable for rendering. The default validation runs EPUBCheck with `--failonwarnings` on every book it checks. `--skip-epubcheck` runs only the independent content and package checks. The renderer writes each standard control’s PNG and the font report for both package formats under `output/compatibility/references`. A detected fallback causes a failing exit status and records the affected verse IDs.
