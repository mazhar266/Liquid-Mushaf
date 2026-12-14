"""Regression checks for visible letters, marks, ornaments and blank crops."""

import json
from pathlib import Path
import unittest

from PIL import Image, ImageOps

from mushaf_ink_recognition import WordInkRecognizer, compare_ink


ROOT = Path(__file__).resolve().parents[1]


class InkRecognitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = WordInkRecognizer(ROOT / "data/KFGQPC-Hafs/Hafs.ttf")
        source = ROOT / "data/UthmanicHafs_v2-0 data/hafsData_v2-0.json"
        verse = json.loads(source.read_text(encoding="utf-8-sig"))[0]["aya_text"]
        cls.words = verse.split()

    def test_padded_and_transparent_crops(self):
        target = self.reader.template(self.words[0], 88)
        mask = Image.new("RGBA", target.size, (0, 0, 0, 0))
        mask.putalpha(ImageOps.invert(target))
        actual = Image.new("RGBA", (mask.width + 39, mask.height + 53))
        actual.paste(mask, (23, 19))
        self.assertEqual(self.reader.compare(actual, self.words[0], 88)["status"], "match")

    def test_missing_and_replaced_marks_or_letters(self):
        word = self.words[0]
        self.assertEqual(word[1], "\u0650")  # kasra under the initial beh
        alterations = (word[:1] + word[2:], word[:1] + "\u064e" + word[2:],
                       "\u062a" + word[1:])
        for size in (32, 88):
            for other in alterations:
                with self.subTest(size=size, other=other):
                    observed = self.reader.template(other, size)
                    self.assertEqual(self.reader.compare(observed, word, size)["status"], "review")

    def test_detect_erased_mark_in_pixels(self):
        # Remove actual ink without changing the source string or reference.
        original = self.reader.template(self.words[1], 88)
        damaged = original.copy()
        damaged.paste(255, (0, 0, damaged.width, 6))
        result = self.reader.compare(damaged, self.words[1], 88)
        self.assertEqual(result["status"], "review")
        self.assertGreater(result["missing"], 0)

    def test_read_the_number_inside_the_ornament(self):
        expected, wrong = chr(0xFBFF + 284), chr(0xFBFF + 285)
        for size in (32, 88):
            correct = self.reader.compare(self.reader.template(expected, size), expected, size)
            self.assertEqual((correct["status"], correct["closest_marker"]), ("match", 284))
            observed = self.reader.template(wrong, size)
            altered = self.reader.compare(observed, expected, size)
            self.assertEqual((altered["status"], altered["closest_marker"]), ("review", 285))
        # Direct comparisons with a PDF raster have no font-based numeral bank.
        one = self.reader.template(chr(0xFC00), 32)
        two = self.reader.template(chr(0xFC01), 32)
        self.assertEqual(compare_ink(one, two, 32)["status"], "review")

    def test_large_dpi_and_separate_raster_sizes(self):
        # Low-level MuPDF glyph caching can return blank at large pixel sizes.
        word = self.words[0]
        observed = self.reader.template(word, 88)
        for size in (91.5, 310):
            reference = self.reader.template(word, size)
            self.assertEqual(reference.getextrema()[0], 0)
            result = compare_ink(observed, reference, 88, reference_font_px=size)
            self.assertEqual(result["status"], "match", result)

    def test_blank_and_low_resolution_are_review(self):
        blank = Image.new("L", (19, 30), 255)
        expected = self.reader.template(self.words[0], 88)
        self.assertGreater(compare_ink(blank, expected, 88)["missing"], 0)
        self.assertGreater(compare_ink(expected, blank, 88)["extra"], 0)
        self.assertEqual(compare_ink(blank, blank, 88)["status"], "review")
        small = self.reader.template(self.words[0], 16)
        self.assertEqual(self.reader.compare(small, self.words[0], 16)["status"], "review")


if __name__ == "__main__":
    unittest.main()
