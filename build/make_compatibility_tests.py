"""Build matched EPUB and processed KEPUB font controls from the Madinah source."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from kobo_convert import convert_kepub
from make_epub import (
    AR_DIGITS, AYAH_MARKER_RE, BASMALA, DATA, FONT_LICENSE, FONT_PATH, OUT,
    READING_FONT, esc, load_pages, split_surahs,
)


TESTS = OUT / "compatibility" / "tests"
FONTS = DATA / "compatibility"
PASSAGES = [(1, 1, 7), (2, 1, 7), (2, 284, 286), (11, 41, 41),
            (12, 11, 11), (18, 1, 2), (41, 44, 44)]


@dataclass(frozen=True)
class Control:
    label: str
    font: Path | None


CONTROLS = {
    "A": Control("New Madina variable TTF", FONT_PATH),
    "B": Control("New Madina static CFF2", FONTS / "madina.otf"),
    "B1": Control("New Madina static CFF1", FONTS / "LiquidMushafCFF1.otf"),
    "C": Control("New Madina static TTF", FONTS / "LiquidMushafRegular.ttf"),
    "D": Control("Amiri Quran", FONTS / "AmiriQuran.ttf"),
    "E": Control("Reader default", None),
    "W": Control("Production wide TTF", READING_FONT),
    "W-inherited": Control("Production wide TTF, inherited CSS", READING_FONT),
}
SAMPLE_TITLE = "نماذج من المصحف"
CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/package.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""


def verse_id(surah, number):
    return f"s{surah:03d}v{number:03d}"


def sample_passages():
    surahs = split_surahs(load_pages())
    passages = []
    for number, first, last in PASSAGES:
        surah = surahs[number - 1]
        # Source line breaks become one real word space, just as in the
        # reflowable edition. The numbered basmala in 1:1 stays in its verse.
        text = " ".join(line for _, line, _ in surah["lines"] if line != BASMALA)
        verses = []
        start = 0
        for n, marker in enumerate(AYAH_MARKER_RE.finditer(text), 1):
            if int(marker[0][1:]) != n:
                raise ValueError(f"Unexpected marker in surah {number}, verse {n}")
            if first <= n <= last:
                verses.append((verse_id(number, n), text[start:marker.end()]))
            if n == last:
                break
            if text[marker.end():marker.end() + 1] != " ":
                raise ValueError(f"Expected a source word separator after {number}:{n}")
            start = marker.end() + 1
        if len(verses) != last - first + 1:
            raise ValueError(f"Incomplete passage {number}:{first}–{last}")
        label = str(first) if first == last else f"{first}–{last}"
        passages.append((surah["header"], label.translate(AR_DIGITS), verses))
    return passages


def xhtml(body, css_path):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"
      lang="ar" xml:lang="ar" dir="rtl">
<head><title>{SAMPLE_TITLE}</title><link rel="stylesheet" href="{css_path}"/></head>
<body dir="rtl">{body}</body></html>"""


def contents(passages):
    body, links = [], []
    for heading, label, verses in passages:
        name = esc(heading)
        spans = " ".join(f'<span class="ayah" id="{ident}">{esc(text)}</span>' for ident, text in verses)
        # A verse can span several RTL columns. Give the TOC one point at
        # its beginning so readers never navigate to its last fragment.
        target = "toc-" + verses[0][0]
        body.append(f'<section><h2>{name}</h2><p><span id="{target}"></span>{spans}</p></section>')
        links.append((f"text/sample.xhtml#{target}", f"{name} ({label})"))
    sample = xhtml("\n".join(body), "../css/sample.css")
    entries = "".join(f'<li><a href="{href}">{text}</a></li>' for href, text in links)
    nav = xhtml(f'<nav epub:type="toc"><h1>{SAMPLE_TITLE}</h1><ol>{entries}</ol></nav>', "css/sample.css")
    return sample, nav, links


def stylesheet(font, inherited):
    rules = ["body { line-height: 2; }",
             "h1, h2 { font-weight: normal; }",
             "p { margin: 0 0 1em; text-align: start; }"]
    if font:
        fmt = "opentype" if font.suffix == ".otf" else "truetype"
        rules.insert(0, '@font-face { font-family: "Sample Face"; '
                     f'src: url("../fonts/sample{font.suffix}") format("{fmt}"); '
                     'font-style: normal; font-weight: normal; }')
        target = "body" if inherited else "body, h1, h2, p, .ayah, .koboSpan"
        rules.append(f'{target} {{ font-family: "Sample Face", serif; }}')
    return "\n".join(rules) + "\n"


def write_fixture(path, key, engine, sample, nav, links):
    control = CONTROLS[key]
    font = control.font
    license_file = FONTS / "Amiri-OFL.txt" if key == "D" else FONT_LICENSE
    uid = uuid5(NAMESPACE_URL, f"urn:liquid-mushaf:compatibility:1:{key}:{engine}").urn
    title = f"Liquid Mushaf {key} — {control.label} ({engine})"
    resources = ""
    if font:
        resources = (f'<item id="font" href="fonts/sample{font.suffix}" media-type="font/{font.suffix[1:]}"/>'
                     f'<item id="license" href="licenses/{license_file.name}" media-type="text/plain"/>')
    opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" xml:lang="ar">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="pub-id">{uid}</dc:identifier><dc:title xml:lang="en">{title}</dc:title>
    <dc:language>ar</dc:language><dc:creator xml:lang="en">Liquid Mushaf</dc:creator>
    <meta property="dcterms:modified">2026-11-27T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="sample" href="text/sample.xhtml" media-type="application/xhtml+xml"/>
    <item id="style" href="css/sample.css" media-type="text/css"/>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>{resources}
  </manifest>
  <spine toc="ncx" page-progression-direction="rtl"><itemref idref="sample"/></spine>
</package>"""
    points = "".join(f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{text}</text></navLabel>'
                     f'<content src="{href}"/></navPoint>' for i, (href, text) in enumerate(links, 1))
    ncx = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="ar">
<head><meta name="dtb:uid" content="{uid}"/></head>
<docTitle><text>{title}</text></docTitle><navMap>{points}</navMap></ncx>"""
    files = {"META-INF/container.xml": CONTAINER, "OEBPS/package.opf": opf,
             "OEBPS/toc.ncx": ncx, "OEBPS/nav.xhtml": nav,
             "OEBPS/text/sample.xhtml": sample, "OEBPS/css/sample.css": stylesheet(font, key == "W-inherited")}
    if font:
        files[f"OEBPS/fonts/sample{font.suffix}"] = font.read_bytes()
        files[f"OEBPS/licenses/{license_file.name}"] = license_file.read_bytes()
    with ZipFile(path, "w") as book:
        book.writestr(ZipInfo("mimetype"), "application/epub+zip", ZIP_STORED)
        for name, data in files.items():
            book.writestr(ZipInfo(name), data, ZIP_DEFLATED)


def build_suite(kepubify=None):
    sample, nav, links = contents(sample_passages())
    TESTS.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=TESTS) as scratch:
        staging = Path(scratch)
        for key in CONTROLS:
            standard = staging / f"{key}.epub"
            kobo_source = staging / "input.epub"
            write_fixture(standard, key, "EPUB", sample, nav, links)
            write_fixture(kobo_source, key, "KEPUB", sample, nav, links)
            convert_kepub(kobo_source, staging / f"{key}.kepub.epub", kepubify)
        for key in CONTROLS:
            for suffix in (".epub", ".kepub.epub"):
                name = key + suffix
                (staging / name).replace(TESTS / name)
    print(f"Wrote {len(CONTROLS) * 2} font test books to {TESTS}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kepubify", help="path to the kepubify executable")
    build_suite(parser.parse_args().kepubify)
