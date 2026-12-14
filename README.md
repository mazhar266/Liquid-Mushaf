# Liquid Mushaf

Liquid Mushaf has moved to a **black-only edition of the Madinah Mushaf** in the narration of Ḥafṣ ʿan ʿĀṣim. The Quranic text, vowel marks, and ayah ornaments all appear in black, without color-coded tajweed.

<img src="docs/cover-v7.png" width="240" alt="Liquid Mushaf edition 7 cover with black Diwani calligraphy on white">

## Digital Edition 7

| Download | Font | Reading layout |
| --- | --- | --- |
| [Reflowable EPUB](output/Madinah-Mushaf-KFGQPC-Hafs-v7.epub) | KFGQPC Hafs Uthmanic Script 2.2 | Searchable Arabic text that adjusts to your screen and font size |
| [A5 PDF](output/Madinah-Mushaf-KFGQPC-QCF-v4-A5-v7.pdf) | QCF v4 Hafs | 755 fixed reading pages with linked surah and juz indexes |

Both formats include all 114 surahs and 6,236 ayahs, a Diwani cover, and a bilingual “About This Edition” page after Surah An-Nas.

### Reading on an e-reader

Choose the **EPUB** for adjustable text. Select **Publisher Font** in your reader to see the KFGQPC calligraphy and numbered ayah ornaments. Each surah flows as a continuous, justified paragraph. The EPUB requests double line spacing and leaves the side margins to your reader. Its page list links to the start of each of the 755 PDF reading pages.

Choose the **PDF** to keep the same line and page breaks on every device. The A5 pages have 4 mm margins and double spacing. Most pages have 12 lines. The two opening pages have eight lines each, and six pages have 11 lines to keep headings with the text and balance the ending.

## Credits

- **Quranic text and original calligraphy** — King Fahd Glorious Qur’an Printing Complex (KFGQPC), Madinah, Saudi Arabia
- **Calligrapher** — Shaykh Uthman Taha (الشيخ عثمان طه)
- **Digital preparation and typesetting** — Mazhar Ahmed, Mazhar Ibn Nasir Ibn Naim (مظهر بن ناصر بن نعيم)\
  BA in Islamic Studies at IOU and Dawra-e-Hadith from Qawmi Madrasa, Bangladesh
- **PDF font and glyph mapping** — QCF v4 Hafs by Ahmad ElGharib, with glyph mapping by Mohamad Hajj Rabee
- **Cover lettering** — [Layla Diwani](data/cover/LaylaDiwani-OFL.txt) by Mohammed Isam

The EPUB uses [Hafs Uthmanic Data 2.0](data/UthmanicHafs_v2-0%20data/hafsData_v2-0.json) and embeds the unmodified [KFGQPC Hafs font](data/KFGQPC-Hafs/Hafs.ttf). The [font license](data/KFGQPC-Hafs/LICENSE.txt) is also included in the EPUB.

## Build and validate edition 7

Run these commands from the repository root. The PDF script updates the published A5 PDF **in place** and rebuilds its indexes. Build the EPUB second so its cover and page list match the PDF. If the PDF is already up to date, you can skip the spacing script.

```sh
python -m pip install PyMuPDF uharfbuzz fonttools
python build/update_qcf_spacing.py
python build/make_kfgqpc_epub.py
```

The [EPUB builder](build/make_kfgqpc_epub.py) contains the stylesheet, chapter markup, and navigation. Both builders use the line height in [qcf_pdf.py](build/qcf_pdf.py).

To update only the [cover](build/add_qcf_pdf_frontmatter.py) or [edition note](build/qcf_edition.py), run `python build/add_qcf_pdf_frontmatter.py` followed by `python build/make_kfgqpc_epub.py`. This preserves the PDF reading pages.

The EPUB build should report `pages: 755, surahs: 114`. Run the bundled EPUBCheck with Java, then open the book in your reader and enlarge the text to check line wrapping, vowel marks, and ayah ornaments.

```sh
java -jar build/tools/epubcheck-5.1.0/epubcheck.jar output/Madinah-Mushaf-KFGQPC-Hafs-v7.epub
```

### Verify the rendered Mushaf page by page

The [image verifier](build/verify_mushaf_images.py) opens the shipped v7 EPUB in Chromium. It captures the actual reading view and compares each word, sign and numbered ornament with the publisher data rendered in the Hafs font. It groups the results by the **604 Madinah folios** in the publisher data. These numbers differ from the 755 reading pages in our A5 PDF.

For direct comparisons with the King Fahd Complex’s electronic Hafs v2 edition, extract `uthmanic_hafs_v2-0.pdf` and `uthmanic_hafs_v20.ttf` from the publisher’s `UthmanicHafs_v2-0.zip` into `output/verification-inputs/original/`. Use Python 3.11 or later and Chromium, Chrome or Edge. On Windows, substitute `py -3` for `python`.

```sh
python -m pip install playwright pillow numpy fonttools pymupdf uharfbuzz
python -m playwright install chromium
python build/verify_mushaf_images.py --pages 1,3,49,226,546,604 --reference-pdf output/verification-inputs/original/uthmanic_hafs_v2-0.pdf --pdf-font output/verification-inputs/original/uthmanic_hafs_v20.ttf
```

Use `--pages all --jobs 4` in place of the sample selection to screen all 6,236 numbered ayahs. Open `index.html` in the output directory printed by the command. Choose a folio, then **Inspect individual words** to compare the EPUB and PDF crops alongside the surrounding lines. Each folio also includes the full images and findings. The JSON records input hashes, reader settings and word coordinates. To check a different reading width or size, pass `--width` or `--root-px`.

The PDF comparison uses the original publisher font to locate glyphs, then compares the actual pixels on the page. Uncertain positions, missing ink and different shapes go into the review report. A second PDF edition or scan can be attached for manual comparison using `--reference-pdf` and, for front matter, `--pdf-offset`. Omitting the PDF runs the font-template comparison alone. The automated checks cover numbered ayahs. Headings, unnumbered basmalas and final editorial sign-off require visual review.

## Earlier editions

The earlier DigitalKhatt editions, including the color-coded Tajweed edition, remain in [output](output/) for reference.

<details>
<summary>DigitalKhatt reading, build, and font notes</summary>

| Edition | Resizable EPUB | Kindle Previewer | Print-style PDF | Offline browser |
| --- | --- | --- | --- | --- |
| Monochrome | [EPUB](output/Madinah-Mushaf-DigitalKhatt.epub) | [KPF](output/Madinah-Mushaf-DigitalKhatt.kpf) | [PDF](output/Madinah-Mushaf-DigitalKhatt.pdf) | [HTML](output/Mushaf.html) |
| Tajweed | [EPUB](output/Madinah-Mushaf-DigitalKhatt-Tajweed.epub) | [KPF](output/Madinah-Mushaf-DigitalKhatt-Tajweed.kpf) | [PDF](output/Madinah-Mushaf-DigitalKhatt-Tajweed.pdf) | [HTML](output/Mushaf-Tajweed.html) |

For Kobo, use the [monochrome KEPUB](output/compatibility/kobo/Liquid-Mushaf-kobo.kepub.epub) or [standard EPUB](output/compatibility/kobo/Liquid-Mushaf-kobo.epub). The DigitalKhatt Kobo edition uses the static New Madina font and its native ayah ornaments. The project owner confirmed on a Kobo Clara Colour that applying the font’s line height directly to the ayahs resolves the clipping at the bottom of the page. Select the publisher’s font in the reading settings.

### Reading and resizing

Both editions use DigitalKhatt letterforms widened by 6% horizontally. The vowel marks widen with the letters, and the ayah ornaments retain their original proportions. In your EPUB reader, select the publisher’s font to see this setting. For an offline browser preview, download and open the standalone HTML.

In both reflowable editions, each ayah follows the previous ornament in a continuous, justified paragraph. Line breaks adjust to the reader’s font size and screen width. Both EPUBs link to all 604 original page starts. [Monochrome reflow preview near the start of Madinah page 3](build/preview-page-003.png)

In Kindle Previewer, open the **KPF** and select **Kindle E-reader → Publisher Font**. This preconverted book includes DigitalKhatt and lets you change the text size. Importing the EPUB directly in the Windows Store version of Previewer 4.0.4 can silently drop the font if its font validator fails to load. The EPUB’s numbered ornaments stay together even when a reader substitutes a font.

The EPUB and HTML request a line height of twice the text size. Kindle applies its own body line spacing during conversion. On a Kindle, use the reader’s line-spacing setting for a wider gap. [Amazon’s reflowable text guidelines](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU)

For a Kindle device, send the EPUB for adjustable text or the PDF for the original page and line breaks. When sending the PDF, keep its original layout and use page zoom.

Both PDFs use 5 × 9¾ inch pages. The space between printed lines is measured from the actual letters, dots, and vowel marks, leaving at least 4 points of clear space even where marks stack. [Compare the spacing in Al-Hashr on page 546](build/preview-line-spacing-546.png)

For tajweed in Kindle Previewer, choose the **Tablet** profile to see the colors. A monochrome Kindle displays gray levels. The PDF preserves DigitalKhatt’s original palette and individual colored vowel marks at any zoom level.

### Build and validate

For Kobo font selection, start with the small controlled books and desktop references. The compatibility guide lists the Clara Colour procedure, device matrix, and separate Kobo and Kindle build commands. [E-reader compatibility](docs/EREADER_COMPATIBILITY.md) · [Test books](output/compatibility/tests) · [Reference renderings](output/compatibility/references)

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

### Build inputs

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

### Quran text and tajweed data

Reading each EPUB ornament by its text alternative reproduces all 9,046 lines of DigitalKhatt’s New Madinah export character for character, including vowel marks and all 6,236 ayah numbers. DigitalKhatt credits the King Fahd Glorious Qur’an Printing Complex’s Word Mushaf as the input to its Unicode text generator and describes making minor changes during conversion. [New Madinah source](https://github.com/DigitalKhatt/digitalkhatt-js/blob/d1a747344bf9be60b8152ad6c7bd56d1092729b3/apps/site-angular/src/app/services/quran_text_madina.ts) · [Text generator](https://github.com/DigitalKhatt/visualmetafont#quran-text-generator)

[The tajweed dataset](data/digitalkhatt-tajweed.json) contains the reader’s eight colors and 79,474 ranges. Its `pages[p][l]` array corresponds to the same zero-based page and line in `build/madina_pages.json`. Each entry is `[start, end, colorClass]` and selects `line[start:end]` in Python. The color builders verify the text hash before applying the annotations, including ranges that color only a single combining mark.

The tajweed EPUB and HTML contain selectable Arabic text with native color spans. In readers that support COLR v0 and embedded fonts, a second font paints the shaped words so a single vowel mark can carry its own color. To regenerate that font and its checksum file after changing the source, palette or font, install `uharfbuzz` and `fonttools`, then run `python build/make_tajweed_ink.py`. Kindle uses its own text-color rendering and can darken colors or extend color from a mark onto an adjacent stroke.

To download the original `tajweed_data.json`, open the [DigitalKhatt reader in debug mode](https://digitalkhatt.org/ot/newmedina?debug), choose **Debug → Save Tajweed**, and select `NewMadinah` in the downloaded JSON. The text is in `quranText.NewMadinah`. In `tajweedResult.NewMadinah`, page keys start at `"1"`, line arrays start at zero, and each line maps character offsets to color classes. Expanding the repository’s ranges reproduces every position in that export.

### Font attribution

Liquid Mushaf Wide is derived from the regular weight of DigitalKhatt New Madina, from the `fonts-v0.1.0` release. The font credits Amine Anane and Tarteel Inc. and is distributed under the SIL Open Font License 1.1. [Upstream release](https://github.com/DigitalKhatt/typesetting/releases/tag/fonts-v0.1.0) · [Bundled license](data/New-Madina-OFL.txt)

The PDF builder applies the shared width setting as it positions the original glyphs. To regenerate the reflowable fonts, install `fonttools` and `uharfbuzz`, run `python build/make_wide_font.py`, then run `python build/make_tajweed_ink.py`. Liquid Quran Tajweed Ink uses the widened outlines and the same license.

The optional cover script uses the earlier `data/digitalkhatt.otf`. That font carries a separate AGPL v3-or-later license with a document-embedding exception.

</details>
