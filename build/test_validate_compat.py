"""Exercise the validator against damaged copies of an actual generated control."""
import io
import unittest
import xml.etree.ElementTree as ET
import zipfile

from validate_compat import COMPAT, FONTS, SAMPLES, source_data, verify_sample


def changed(data, old, new):
    if old not in data:
        raise AssertionError(f"Mutation fixture missing {old!r}")
    return data.replace(old, new, 1)


def altered_book(source, member, edit):
    out = io.BytesIO()
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(out, "w") as copy:
        for info in original.infolist():
            data = original.read(info)
            if info.filename == member:
                data = edit(data)
            if data is not None:
                copy.writestr(info, data)
    out.seek(0)
    return out


def move_long_verse_anchor_to_end(content):
    document = ET.fromstring(content)
    for paragraph in document.findall(".//{*}p"):
        anchor = paragraph.find("{*}span[@id='toc-s002v284']")
        if anchor is not None:
            paragraph.remove(anchor)
            paragraph.insert(1, anchor)
            return ET.tostring(document, encoding="utf-8")
    raise AssertionError("Missing anchor for long verse 2:284")


class CompatibilityChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, _, verses = source_data()
        cls.expected = {key: verses[key] for key in SAMPLES}
        cls.book = COMPAT / "tests/A.epub"

    def test_known_good(self):
        self.assertTrue(verify_sample(self.book, "A", False, self.expected))

    def test_reject_corruption(self):
        opf, chapter = "OEBPS/package.opf", "OEBPS/text/sample.xhtml"
        font, css = "OEBPS/fonts/sample.ttf", "OEBPS/css/sample.css"
        faults = [
            ("missing font file", font, lambda b: None),
            ("substituted face", font, lambda b: FONTS["D"].read_bytes()),
            ("wrong MIME", opf, lambda b: changed(b, b"font/ttf", b"font/otf")),
            ("font URL", css, lambda b: changed(b, b"../fonts/", b"./fonts/")),
            ("spine direction", opf, lambda b: changed(b, b'page-progression-direction="rtl"', b'page-progression-direction="ltr"')),
            ("document direction", chapter, lambda b: changed(b, b'dir="rtl"', b'dir="ltr"')),
            ("missing CGJ", chapter, lambda b: changed(b, "\u034f".encode(), b"")),
            ("missing vowel", chapter, lambda b: changed(b, "بِسْمِ".encode(), "بِسْم".encode())),
            ("verse number", chapter, lambda b: changed(b, "۝١".encode(), "۝٢".encode())),
            ("duplicate verse ID", chapter, lambda b: changed(b, b's001v002', b's001v001')),
            ("duplicate passage text", chapter, lambda b: changed(b, b"</p>", " ۝١</p>".encode())),
            ("anchor after wrapped verse", chapter, move_long_verse_anchor_to_end),
            ("missing start anchor", chapter, lambda b: changed(b, b'id="toc-s002v284"', b'id="wrong"')),
            ("EPUB TOC links whole verse", "OEBPS/nav.xhtml", lambda b: changed(b, b"#toc-s002v284", b"#s002v284")),
            ("NCX links whole verse", "OEBPS/toc.ncx", lambda b: changed(b, b"#toc-s002v284", b"#s002v284")),
        ]
        for fault, name, mutation in faults:
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                verify_sample(altered_book(self.book, name, mutation), "A", False, self.expected)

    def test_renaming_epub_does_not_make_kepub(self):
        with self.assertRaisesRegex(ValueError, "Kobo segmentation"):
            verify_sample(self.book, "A", True, self.expected)


if __name__ == "__main__":
    unittest.main()
