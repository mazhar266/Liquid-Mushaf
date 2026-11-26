# Repository Guidelines

## Project structure

- `build/make_epub.py` generates both editions. Edit the layout CSS, chapter markup, and EPUB navigation here.
- `build/madina_pages.json` holds the Quran text in source page and line order. `data/UthmanicHafs_v2-0 data/hafsData_v2-0.json` supplies surah names.
- `data/DigitalKhattNewMadina-VF.ttf` is the embedded typeface. `build/madina_line_widths.json` holds its measured line widths. `build/cover.png` is the packaged cover.
- `build/make_print_pdf.py` generates the fixed-page PDF. `build/make_kindle_preview.py` converts the EPUB into a Kindle Previewer KPF. Published files live in `output/`.

## Build and preview

Run commands from the repository root.

- `python build/make_epub.py` builds the EPUB and HTML using the Python 3 standard library. On Windows, use `py -3 build/make_epub.py`.
- Open `output/Mushaf.html` directly in a browser for a local preview.
- `python build/make_print_pdf.py` rebuilds the 604-page PDF. Install the optional packages listed in the README.
- `python build/make_cover.py` regenerates the cover when its design changes. This optional step requires Pillow with libraqm support.

## Coding style and naming

Use four spaces for Python indentation, `snake_case` for functions, and `UPPER_CASE` for module constants. Resolve paths with `pathlib.Path` relative to the script. Keep EPUB chapter filenames zero-padded, from `s001.xhtml` through `s114.xhtml`. Preserve Arabic combining marks, verse markers, and source line order when editing text-processing code. Follow the existing scripts for formatting. The repository has no configured formatter or linter.

## Validation

The project has no automated test suite or coverage threshold. After rebuilding, confirm the builder reports `pages: 604, surahs: 114`. Run the bundled EPUBCheck with Java and review any errors or warnings.

```sh
java -jar build/tools/epubcheck-5.1.0/epubcheck.jar output/Madinah-Mushaf-DigitalKhatt.epub
```

For layout changes, compare Al-Baqarah on Madinah page 3 with [the reference preview](build/preview-page-003.png). Open the EPUB in Kindle Previewer’s e-reader mode and enlarge the font. Verify that the verse text reflows and that each number stays inside its ornament. If the text or font changes, refresh the widths with `python build/measure_lines.py`. For changes to the EPUB ornaments, regenerate `build/ayah_markers.zip` with `python build/make_ayah_markers.py`. The README lists both tools’ dependencies.

## Commits and pull requests

Git history contains only `initial commit`. Use a short, descriptive subject such as `Adjust spacing around verse markers`. In a pull request, explain the reader-visible change, link any related issue, and report validation results. For typography changes, include before-and-after screenshots with the reader name and font settings.
