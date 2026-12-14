"""A damaged reading view can keep perfectly selectable ayah text."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import pymupdf
from PIL import Image

from mushaf_ink_recognition import WordInkRecognizer, compare_ink
from mushaf_page_capture import EpubCapture
from mushaf_reference_pdf import ReferencePDF
from verify_mushaf_images import DEFAULT_DATA, DEFAULT_FONT, EPUB_NAME, ROOT, process_folio, reference_data


class ReadingViewTest(unittest.TestCase):
    def test_scanned_reference_uses_physical_offset_and_requires_manual_mapping(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "reference.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page(width=72, height=72)
                page = pdf.new_page(width=72, height=72)
                page.draw_rect((12, 12, 60, 60), fill=(0, 0, 0))
                pdf.save(path)
            output = path.with_suffix(".png")
            with ReferencePDF(path, offset=1) as ref:
                words, issues = ref.folio(1, [], output)
                with self.assertRaises(ValueError):
                    ref.page(2)
            self.assertEqual(words, {})
            self.assertTrue(issues)
            with Image.open(output) as raster:
                self.assertEqual(raster.size, (300, 300))
                self.assertEqual(raster.getpixel((150, 150)), 0)

    def test_different_word_at_real_publisher_coordinates_is_flagged(self):
        inputs = ROOT / "output/verification-inputs/original"
        pdf, font = inputs / "uthmanic_hafs_v2-0.pdf", inputs / "uthmanic_hafs_v20.ttf"
        if not (pdf.is_file() and font.is_file()):
            self.skipTest("Original publisher PDF and companion font required")
        folios, _ = reference_data(DEFAULT_DATA)
        with ReferencePDF(pdf, official_font=font) as ref:
            words, issues = ref.folio(1, folios[1])
        self.assertEqual(issues, [])
        self.assertEqual(len(words), 36)
        first, second = words[1, 1, 1], words[1, 1, 2]
        self.assertEqual(first.status, "matched")
        self.assertEqual(compare_ink(first.image, first.image, first.font_px)["status"], "match")
        self.assertEqual(compare_ink(first.image, second.image, first.font_px)["status"], "review")

    def test_invisible_number_is_flagged_even_with_identical_text(self):
        folios, chapters = reference_data(DEFAULT_DATA)
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            source = ROOT / "output" / EPUB_NAME
            altered = directory / "invisible-number.epub"
            with ZipFile(source) as book, ZipFile(altered, "w") as copy:
                for info in book.infolist():
                    content = book.read(info)
                    if info.filename.endswith("/style.css"):
                        content += b"\n#s001v001 .ayah-number {opacity:0 !important}\n"
                    copy.writestr(info, content)
            with EpubCapture(altered, scale=2) as capture:
                process_folio(1, folios[1], capture, chapters, WordInkRecognizer(DEFAULT_FONT),
                              {}, False, directory)
            result = json.loads((directory / "folio-001/folio.json").read_text(encoding="utf-8"))
            first = result["ayahs"][0]
            self.assertNotIn("reference_text", first)
            marker = next(f for f in first["findings"] if f["word"] == first["expected_tokens"])
            self.assertEqual(marker["expected"], marker["observed"])
            self.assertEqual(marker["template"]["status"], "review")
            self.assertTrue(first["screens"])
            self.assertEqual(result["summary"]["status"], "review")


if __name__ == "__main__":
    unittest.main()
