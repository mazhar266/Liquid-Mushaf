# Liquid Mushaf

<img src="cover.png" width="300" alt="Liquid Mushaf cover with gold Arabic calligraphy on dark green and the subtitle ‘Unchanging text. Fluid presentation.’">

Liquid Mushaf brings all 114 surahs of the Madinah Mushaf into a single resizable EPUB with monochrome Arabic calligraphy and ornamental ayah numbers. A companion PDF preserves the 604 source pages for readers who prefer the printed layout.

| Edition | Resizable EPUB | Kindle Previewer | Print-style PDF | Offline browser |
| --- | --- | --- | --- | --- |
| Monochrome | [EPUB](output/Madinah-Mushaf-DigitalKhatt.epub) | [KPF](output/Madinah-Mushaf-DigitalKhatt.kpf) | [PDF](output/Madinah-Mushaf-DigitalKhatt.pdf) | [HTML](output/Mushaf.html) |
| Tajweed | [EPUB](output/Madinah-Mushaf-DigitalKhatt-Tajweed.epub) | [KPF](output/Madinah-Mushaf-DigitalKhatt-Tajweed.kpf) | [PDF](output/Madinah-Mushaf-DigitalKhatt-Tajweed.pdf) | [HTML](output/Mushaf-Tajweed.html) |

For Kobo, use the [monochrome KEPUB](output/compatibility/kobo/Liquid-Mushaf-kobo.kepub.epub) or [standard EPUB](output/compatibility/kobo/Liquid-Mushaf-kobo.epub). The final monochrome edition uses the static New Madina font and its native ayah ornaments. The project owner confirmed on a Kobo Clara Colour that applying the font’s line height directly to the ayahs resolves the clipping at the bottom of the page. Select the publisher’s font in the reading settings.

The KFGQPC Hafs v7 edition is available as a [reflowable EPUB](output/Madinah-Mushaf-KFGQPC-Hafs-v7.epub) and an [A5 PDF](output/Madinah-Mushaf-KFGQPC-QCF-v4-A5-v7.pdf). Both use double spacing. Both open with the Diwani cover and include “About This Edition” after Surah An-Nas. The PDF has 755 reading pages followed by the edition note and four index pages. After the two traditional eight-line opening pages, the QCF v4 text fills a 4 mm margin on all sides at about 24 pt. Full pages have 12 lines. Six pages have 11 lines to keep headings with the text and balance the ending.

The EPUB contains searchable Arabic text from the Complex’s Hafs Uthmanic Data 2.0. Select the publisher’s font to see the KFGQPC Hafs typeface and numbered ornaments. Its page list links to the same 755 starting positions as the PDF. Text reflows with the reader’s screen and font size.

## Project credit

Mazhar Ahmed (Mazhar Ibn Nasir Ibn Naim)\
BA in Islamic Studies at IOU\
Dawra-e-Hadith from Qawmi Madrasa, Bangladesh

## Reading and resizing

Both editions use DigitalKhatt letterforms widened by 6% horizontally. The vowel marks widen with the letters, and the ayah ornaments retain their original proportions. In your EPUB reader, select the publisher’s font to see this setting. For an offline browser preview, download and open the standalone HTML.

In both reflowable editions, each ayah follows the previous ornament in a continuous, justified paragraph. Line breaks adjust to the reader’s font size and screen width. Both EPUBs link to all 604 original page starts. [Monochrome reflow preview near the start of Madinah page 3](build/preview-page-003.png)

In Kindle Previewer, open the **KPF** and select **Kindle E-reader → Publisher Font**. This preconverted book includes DigitalKhatt and lets you change the text size. Importing the EPUB directly in the Windows Store version of Previewer 4.0.4 can silently drop the font if its font validator fails to load. The EPUB’s numbered ornaments stay together even when a reader substitutes a font.

The EPUB and HTML request a line height of twice the text size. Kindle applies its own body line spacing during conversion. On a Kindle, use the reader’s line-spacing setting for a wider gap. [Amazon’s reflowable text guidelines](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU)

For a Kindle device, send the EPUB for adjustable text or the PDF for the original page and line breaks. When sending the PDF, keep its original layout and use page zoom.

Both PDFs use 5 × 9¾ inch pages. The space between printed lines is measured from the actual letters, dots, and vowel marks, leaving at least 4 points of clear space even where marks stack. [Compare the spacing in Al-Hashr on page 546](build/preview-line-spacing-546.png)

For tajweed in Kindle Previewer, choose the **Tablet** profile to see the colors. A monochrome Kindle displays gray levels. The PDF preserves DigitalKhatt’s original palette and individual colored vowel marks at any zoom level.

## Build and validate

For Kobo font selection, start with the small controlled books and desktop references. The compatibility guide lists the Clara Colour procedure, device matrix, and separate Kobo and Kindle build commands. [E-reader compatibility](docs/EREADER_COMPATIBILITY.md) · [Test books](output/compatibility/tests) · [Reference renderings](output/compatibility/references)

Run these commands from the repository root. The KFGQPC PDF script repaginates the published A5 PDF in place and rebuilds the linked surah and juz indexes. Build the EPUB second so its cover and page list match the PDF. It uses the Hafs JSON and the unmodified font in `data/KFGQPC-Hafs/`. Both scripts read `LINE_HEIGHT` from `build/qcf_pdf.py`.

```sh
python -m pip install PyMuPDF uharfbuzz fonttools
python build/update_qcf_spacing.py
python build/make_kfgqpc_epub.py
```

To change only the KFGQPC cover or edition note, edit `build/add_qcf_pdf_frontmatter.py` or the shared text in `build/qcf_edition.py`. Run `python build/add_qcf_pdf_frontmatter.py` and then `python build/make_kfgqpc_epub.py`. This preserves the PDF reading pages.

For DigitalKhatt, run the builder with Python 3. It uses only the standard library and writes the EPUB and HTML to `output/`.

```sh
python build/make_epub.py
```

On Windows with the Python launcher, use `py -3 build/make_epub.py`.

Add `--tajweed` to build the separate color edition. Build the EPUB before the Kindle file.

```sh
python build/make_epub.py --tajweed
python build/make_kindle_preview.py --tajweed
python build/make_print_pdf.py --tajweed
```

To produce the KPF, install Kindle Previewer 4 on Windows and run `py -3 build/make_kindle_preview.py`. The script uses a temporary copy of the installed converter and its bundled runtime (about 1 GB of temporary space). It verifies the widened publisher font and the source EPUB before replacing the published KPF.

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
| `data/DigitalKhattNewMadina-VF.ttf` | Upstream typeface used to generate the reading font, ayah ornaments and print PDFs. |
| `data/LiquidMushafWide.ttf` | Widened reading font embedded in the EPUB, Kindle and HTML editions. |
| `build/ayah_markers.zip` | DigitalKhatt's 286 numbered ayah ornaments, reused throughout the EPUB. |
| `data/UthmanicHafs_v2-0 data/hafsData_v2-0.json` | KFGQPC Hafs metadata used for Arabic and English surah names. |
| `build/cover.png` | Cover image packaged in the EPUB. Regenerating it with `build/make_cover.py` requires Pillow with libraqm support. |

The layout CSS, chapter markup, and EPUB packaging are in [the Python builder](build/make_epub.py).

To regenerate the EPUB ornaments from the bundled font, install `uharfbuzz==0.56.2` and `Pillow==12.3.0`, then run `python build/make_ayah_markers.py`. Each ornament has an Arabic text alternative and scales with the surrounding verse. The HTML uses the font’s native ayah glyphs.

## Quran text and tajweed data

Reading each EPUB ornament by its text alternative reproduces all 9,046 lines of DigitalKhatt’s New Madinah export character for character, including vowel marks and all 6,236 ayah numbers. DigitalKhatt credits the King Fahd Glorious Qur’an Printing Complex’s Word Mushaf as the input to its Unicode text generator and describes making minor changes during conversion. [New Madinah source](https://github.com/DigitalKhatt/digitalkhatt-js/blob/d1a747344bf9be60b8152ad6c7bd56d1092729b3/apps/site-angular/src/app/services/quran_text_madina.ts) · [Text generator](https://github.com/DigitalKhatt/visualmetafont#quran-text-generator)

[The tajweed dataset](data/digitalkhatt-tajweed.json) contains the reader’s eight colors and 79,474 ranges. Its `pages[p][l]` array corresponds to the same zero-based page and line in `build/madina_pages.json`. Each entry is `[start, end, colorClass]` and selects `line[start:end]` in Python. The color builders verify the text hash before applying the annotations, including ranges that color only a single combining mark.

The tajweed EPUB and HTML contain selectable Arabic text with native color spans. In readers that support COLR v0 and embedded fonts, a second font paints the shaped words so a single vowel mark can carry its own color. To regenerate that font and its checksum file after changing the source, palette or font, install `uharfbuzz` and `fonttools`, then run `python build/make_tajweed_ink.py`. Kindle uses its own text-color rendering and can darken colors or extend color from a mark onto an adjacent stroke.

To download the original `tajweed_data.json`, open the [DigitalKhatt reader in debug mode](https://digitalkhatt.org/ot/newmedina?debug), choose **Debug → Save Tajweed**, and select `NewMadinah` in the downloaded JSON. The text is in `quranText.NewMadinah`. In `tajweedResult.NewMadinah`, page keys start at `"1"`, line arrays start at zero, and each line maps character offsets to color classes. Expanding the repository’s ranges reproduces every position in that export.

## Font attribution

Liquid Mushaf Wide is derived from the regular weight of DigitalKhatt New Madina, from the `fonts-v0.1.0` release. The font credits Amine Anane and Tarteel Inc. and is distributed under the SIL Open Font License 1.1. [Upstream release](https://github.com/DigitalKhatt/typesetting/releases/tag/fonts-v0.1.0) · [Bundled license](data/New-Madina-OFL.txt)

The PDF builder applies the shared width setting as it positions the original glyphs. To regenerate the reflowable fonts, install `fonttools` and `uharfbuzz`, run `python build/make_wide_font.py`, then run `python build/make_tajweed_ink.py`. Liquid Quran Tajweed Ink uses the widened outlines and the same license.

The optional cover script uses the earlier `data/digitalkhatt.otf`. That font carries a separate AGPL v3-or-later license with a document-embedding exception.
