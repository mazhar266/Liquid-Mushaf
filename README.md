# Liquid Quran

Liquid Quran brings all 114 surahs of the Madinah Mushaf into a single resizable EPUB with monochrome Arabic calligraphy and ornamental ayah numbers. A companion PDF preserves the 604 source pages for readers who prefer the printed layout.

**[Resizable EPUB](output/Madinah-Mushaf-DigitalKhatt.epub)** · **[Kindle Previewer file](output/Madinah-Mushaf-DigitalKhatt.kpf)** · **[Print-style PDF](output/Madinah-Mushaf-DigitalKhatt.pdf)** · [Standalone HTML](output/Mushaf.html)

## Reading and resizing

Open the EPUB in a reader that supports embedded fonts. If the reader offers a font choice, select the publisher’s font to see DigitalKhatt. For a browser preview, download the standalone HTML and open it locally. Both editions include the font and can be read offline.

At the default size, readers with CSS container-query support can reproduce the original Madinah line breaks, with narrow margins and justification on both edges. Change the font size and the same text wraps to the new reading width. Readers with simpler CSS support use continuous, right-to-left text. The EPUB page list links to the start of each of the 604 source pages. [Preview of Al-Baqarah, page 3](build/preview-page-003.png)

In Kindle Previewer, open the **KPF** and select **Kindle E-reader → Publisher Font**. This preconverted book includes DigitalKhatt and lets you change the text size. Importing the EPUB directly in the Windows Store version of Previewer 4.0.4 can silently drop the font if its font validator fails to load. The EPUB’s numbered ornaments stay together even when a reader substitutes a font.

For a Kindle device, send the EPUB for adjustable text or the PDF for the original page and line breaks. When sending the PDF, keep its original layout and use page zoom.

## Build and validate

From the repository root, run the builder with Python 3. It uses only the standard library and writes the EPUB and HTML to `output/`.

```sh
python build/make_epub.py
```

On Windows with the Python launcher, use `py -3 build/make_epub.py`.

To produce the KPF, install Kindle Previewer 4 on Windows and run `py -3 build/make_kindle_preview.py`. The script uses a temporary copy of the installed converter and its bundled runtime (about 1 GB of temporary space). It checks that the converted book contains the original DigitalKhatt font before replacing the published KPF.

To rebuild the print-style PDF, install the optional Python packages and run its builder.

```sh
python -m pip install uharfbuzz fonttools PyMuPDF
python build/make_print_pdf.py
```

To check the EPUB package, run the bundled EPUBCheck 5.1.0 with Java.

```sh
java -jar build/tools/epubcheck-5.1.0/epubcheck.jar output/Madinah-Mushaf-DigitalKhatt.epub
```

To check typography, open the rebuilt EPUB in your target reader, increase the font size, and inspect line wrapping and the spacing around vowel marks.

## Build inputs

| Path | Role |
| --- | --- |
| `build/madina_pages.json` | DigitalKhatt’s New Madinah text, grouped by source page and line. |
| `data/DigitalKhattNewMadina-VF.ttf` | Portable OpenType font embedded in both editions. |
| `build/madina_line_widths.json` | Precomputed line widths for the bundled text and font. |
| `build/ayah_markers.zip` | DigitalKhatt's 286 numbered ayah ornaments, reused throughout the EPUB. |
| `data/UthmanicHafs_v2-0 data/hafsData_v2-0.json` | KFGQPC Hafs metadata used for Arabic and English surah names. |
| `build/cover.png` | Cover image packaged in the EPUB. Regenerating it with `build/make_cover.py` requires Pillow with libraqm support. |

The layout CSS, chapter markup, and EPUB packaging are in [the Python builder](build/make_epub.py).

If you change the text or font, install `uharfbuzz==0.56.2` and run `python build/measure_lines.py` to refresh the line widths. The builder checks both inputs against the recorded hashes and uses ordinary reflow when the measurements are missing or out of date.

To regenerate the EPUB ornaments from the bundled font, install `uharfbuzz==0.56.2` and `Pillow==12.3.0`, then run `python build/make_ayah_markers.py`. Each ornament has an Arabic text alternative and scales with the surrounding verse. The HTML uses the font’s native ayah glyphs.

## Quran text and tajweed data

Reading each EPUB ornament by its text alternative reproduces all 9,046 lines of DigitalKhatt’s New Madinah export character for character, including vowel marks and all 6,236 ayah numbers. DigitalKhatt credits the King Fahd Glorious Qur’an Printing Complex’s Word Mushaf as the input to its Unicode text generator and describes making minor changes during conversion. [New Madinah source](https://github.com/DigitalKhatt/digitalkhatt-js/blob/d1a747344bf9be60b8152ad6c7bd56d1092729b3/apps/site-angular/src/app/services/quran_text_madina.ts) · [Text generator](https://github.com/DigitalKhatt/visualmetafont#quran-text-generator)

[The tajweed dataset](data/digitalkhatt-tajweed.json) contains the reader’s eight colors and 79,474 ranges. Its `pages[p][l]` array corresponds to the same zero-based page and line in `build/madina_pages.json`. Each entry is `[start, end, colorClass]` and selects `line[start:end]` in Python. Use the original Unicode string, including combining marks and invisible joiners. Entries can color a single mark. The current EPUB builder does not yet apply these annotations.

To download the original `tajweed_data.json`, open the [DigitalKhatt reader in debug mode](https://digitalkhatt.org/ot/newmedina?debug), choose **Debug → Save Tajweed**, and select `NewMadinah` in the downloaded JSON. The text is in `quranText.NewMadinah`. In `tajweedResult.NewMadinah`, page keys start at `"1"`, line arrays start at zero, and each line maps character offsets to color classes. Expanding the repository’s ranges reproduces every position in that export.

## Font attribution

The EPUB and HTML embed the unmodified DigitalKhatt New Madina TTF from the `fonts-v0.1.0` release. The font credits Amine Anane and Tarteel Inc. and is distributed under the SIL Open Font License 1.1. [Upstream release](https://github.com/DigitalKhatt/typesetting/releases/tag/fonts-v0.1.0) · [Bundled license](data/New-Madina-OFL.txt)

The optional cover script uses the earlier `data/digitalkhatt.otf`. That font carries a separate AGPL v3-or-later license with a document-embedding exception.
