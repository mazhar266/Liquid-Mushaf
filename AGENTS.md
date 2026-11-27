# Repository Guidelines

## Project structure

- `build/make_epub.py` generates both editions. Edit the layout CSS, chapter markup, and EPUB navigation here.
- `build/madina_pages.json` holds the Quran text in source page and line order. `data/UthmanicHafs_v2-0 data/hafsData_v2-0.json` supplies surah names.
- `data/DigitalKhattNewMadina-VF.ttf` supplies the print glyphs. EPUB, HTML and Kindle embed `data/LiquidMushafWide.ttf`. The cover is `build/cover.png`.
- `build/make_print_pdf.py` generates the fixed-page PDF. `build/make_kindle_preview.py` converts the EPUB into a Kindle Previewer KPF. Published files live in `output/`.

## Build and preview

Run commands from the repository root.

- `python build/make_epub.py` builds the EPUB and HTML using the Python 3 standard library. On Windows, use `py -3 build/make_epub.py`.
- Open `output/Mushaf.html` directly in a browser for a local preview.
- `python build/make_print_pdf.py` rebuilds the 604-page PDF. Install the optional packages listed in the README.
- After changing `WORD_WIDTH_FACTOR` (default 1.06), run `python build/make_wide_font.py` then `python build/make_tajweed_ink.py`. Refresh cached widths with `python build/measure_lines.py`.
- Add `--tajweed` to the EPUB, Kindle or PDF builder for the color edition. Verify continuous justified reflow in the EPUB and individual colored vowel marks against the PDF.
- `python build/make_cover.py` regenerates the cover when its design changes. This optional step requires Pillow with libraqm support.

## Coding style and naming

Use four spaces, `snake_case` functions and `UPPER_CASE` constants. Resolve paths with `pathlib.Path` relative to the script. Keep EPUB chapter filenames zero-padded (`s001.xhtml` through `s114.xhtml`). Preserve Arabic combining marks, verse markers and source line order. Follow the existing scripts for formatting. The repository has no configured formatter or linter.

## Validation

For compatibility work, build the test profile and run `python build/validate_compat.py --scope samples`. See [the compatibility guide](docs/EREADER_COMPATIBILITY.md) for dependencies, full-book checks and device tests. A full build should report `pages: 604, surahs: 114`.

```sh
java -jar build/tools/epubcheck-5.1.0/epubcheck.jar output/Madinah-Mushaf-DigitalKhatt.epub
```

Compare Al-Baqarah with [the page 3 reflow preview](build/preview-page-003.png). In Kindle Previewer’s e-reader mode, enlarge the font and verify consecutive ayahs share justified lines and each number stays inside its ornament. Check Al-Hashr 59:9 against [the page 546 spacing sample](build/preview-line-spacing-546.png). Regenerate edited EPUB ornaments with `python build/make_ayah_markers.py`. See the README for dependencies.

## Commits and pull requests

Use a short, descriptive subject such as `Adjust spacing around verse markers`. In a pull request, explain the reader-visible change, link any related issue, and report validation results. For typography changes, include before-and-after screenshots with the reader name and font settings.
