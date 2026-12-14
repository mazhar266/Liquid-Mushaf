# Mushaf verification plan

Verify every ayah in the released monochrome and tajweed EPUB and KEPUB against the King Fahd Complex edition. The reader tests on Kindle, Kobo and iPad establish the starting point. This review asks two further questions. Does the book contain the correct text? Does it visibly paint every letter, dot, vowel, sign and verse number?

## 1. Identify the reference

Use the original Complex data and PDF supplied for the same Hafs edition. Record the edition, numbering convention and SHA-256 hashes of both references and all four release files. Map printed folios to PDF page indices, accounting for front matter. Keep any publisher-supplied font or character map with the data so its special signs can be read correctly.

## 2. Compare the encoded text

Read each release in spine order and compare it directly with the official records by surah and ayah. Check for missing, repeated or reordered words and ayahs. Compare the original Unicode sequences, including stacked marks, small letters and stop signs. Record both raw sequences for every difference before applying any documented encoding equivalence. Account separately for headings, opening basmalas and verse ornaments. Check that the basmala within 27:30 stays part of the ayah.

## 3. Capture what the reader displays

Extend the packaged-book reader in `build/check_epubjs.py` to capture every screen as a lossless PNG for each release. Record the reader version, viewport, font size and fonts actually used. Index each visible word by surah, ayah and word position. Keep the full screen and adjacent lines so a crop cannot hide clipped marks or overlap. Capture all ayahs at the baseline setting and repeat the pilot at a narrow width and a larger font size. Label desktop captures with their rendering engine.

## 4. Match the screenshots to the printed Mushaf

Render the supplied PDF pages to PNG at 300 dpi or higher. Build a side-by-side view for each ayah with the official folio on one side and every matching EPUB or KEPUB fragment on the other. Match by word position across line, screen and page breaks. Use official page and line fields where available. Confirm boundaries from the printed words and ornaments, especially on scans.

Inspect dots, stacked vowels, waqf signs, spacing and the numeral **inside** each ornament. Preserve marginal symbols as separately identified evidence. Use OCR or image differences to flag candidates for review. A monochrome PDF supports review of the tajweed edition’s lettering. Independent verification of its colors requires an official color key with verse annotations or a matching color Mushaf.

## 5. Pilot, review and sign off

Start with Al-Fatihah, 2:284–286 for three-digit ornaments, 11:41 for a distinctive recitation sign and 59:9 for the reported line-spacing issue. Deliver the pilot as a side-by-side gallery and discrepancy list, then apply the method to all 114 surahs and 6,236 numbered ayahs in each release.

Track text comparison and visual review separately for each ayah and release. Every finding should identify the word, official folio, screenshot and reviewer decision. A qualified Mushaf reviewer resolves ambiguous marks and disagreements between the two official sources. Mark a release verified when every ayah has been reviewed and every discrepancy resolved. Report tajweed color coverage separately.
