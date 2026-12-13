"""Build the reflowable KFGQPC Hafs EPUB from the Complex's Unicode verse data."""

from datetime import datetime, timezone
from itertools import groupby
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pymupdf

from make_epub import (
    AR_DIGITS, AYAH_MARKER_RE, BASMALA, DATA, HAFS_JSON, OUT, SURAH_RE, esc, page_anchor, xhtml_doc,
)
from qcf_edition import ABOUT_AR, ABOUT_CSS, about_markup
from qcf_pdf import (
    ABOUT_LABEL, EDITION, EPUB_NAME, LINE_HEIGHT, LINE_SOURCE, LINES_PER_PAGE, PAGE_COUNT, PDF_NAME, mushaf_start,
)


FONT_DIR = DATA / "KFGQPC-Hafs"
TITLE = f"المصحف الشريف — Liquid Mushaf (KFGQPC Hafs, {EDITION})"
UID = uuid5(NAMESPACE_URL, "https://github.com/mazhar266/Liquid-Mushaf/kfgqpc-hafs").urn
CSS = f"""@font-face {{
  font-family: "KFGQPC Hafs";
  src: url("../fonts/Hafs.ttf") format("truetype");
  font-weight: normal;
  font-style: normal;
}}
/* Leave the reading margins to the device. Only the supplementary pages need an inset. */
html, body, .mushaf {{ margin: 0; padding: 0; }}
nav, section {{ margin: 4mm; }}
.cover {{ text-align: center; }}
.cover img {{ display: block; width: 100%; height: auto; margin: auto; }}
@supports (object-fit: contain) {{
  .cover img {{ height: 99vh; object-fit: contain; }}
}}
.surah-head, .basmala, .quran-text {{
  font-family: "KFGQPC Hafs", serif;
  font-size: 2em;
  font-weight: normal;
  line-height: {LINE_HEIGHT};
}}
.surah-head, .basmala {{ margin: 0 0 0.25em; text-align: center; break-after: avoid; }}
.mushaf {{ text-align: justify; }}
p.quran-text {{
  margin: 0;
  padding: 0;
  text-indent: 0;
  text-align: justify !important;
  text-justify: inter-word;
  text-align-last: start;
}}
.ayah, .ayah-number {{ font-family: "KFGQPC Hafs", serif; line-height: {LINE_HEIGHT}; }}
.ayah-number {{ white-space: nowrap; font-variant-ligatures: common-ligatures; }}
.translation {{ font-size: 0.85em; padding-inline-start: 0.4em; }}
""" + ABOUT_CSS


def word_starts(text):
    # Section and prostration signs are not words and differ between the two encodings.
    return [word.start() for word in re.finditer(r"[^\s۞۩]+", text)]


def pdf_breaks(rows):
    """Locate each PDF page by ayah and word, including breaks inside long ayahs."""
    breaks = {}
    index = offset = 0
    with pymupdf.open(OUT / PDF_NAME) as document:
        start = mushaf_start(document)
        for page in document.pages(start, start + PAGE_COUNT):
            number = page.number - start + 1
            if page.get_label() != str(number):
                raise ValueError(f"Unexpected PDF label for page {number}")
            lines = [bytes.fromhex(code.decode()).decode("utf-16-be").strip()
                     for code, _ in LINE_SOURCE.findall(page.read_contents())]
            # A first ayah may start on the page after its heading and basmala.
            heading = bool(SURAH_RE.match(lines[0]))
            breaks.setdefault(rows[index]["id"], []).append((number, offset, heading))
            for line in lines:
                if SURAH_RE.match(line) or line == BASMALA:
                    continue
                cursor = 0
                for marker in AYAH_MARKER_RE.finditer(line):
                    if int(marker[0][1:]) != rows[index]["aya_no"]:
                        raise ValueError(f"Unexpected ayah on PDF page {number}")
                    index += 1
                    cursor = marker.end()
                    offset = 0
                offset += len(word_starts(line[cursor:]))
    if index != len(rows) or offset:
        raise ValueError("PDF and Hafs text do not end at the same ayah")
    return breaks


def verse(row, anchors):
    # The source encodes each ornament as a single presentation-form character.
    # This font also shapes ordinary Arabic digits into the same numbered ornament.
    number = row["aya_no"]
    text = row["aya_text"]
    if ord(text[-1]) != 0xFBFF + number or not text[-2].isspace():
        raise ValueError(f"Unexpected verse marker at {row['sura_no']}:{number}")
    anchor = f"s{row['sura_no']:03}v{number:03}"
    digits = str(number).translate(AR_DIGITS)
    content = text[:-2]
    starts = word_starts(content)
    parts = []
    cursor = 0
    for offset, fragment in anchors:
        position = starts[offset] if offset else 0
        parts.extend((esc(content[cursor:position]), fragment))
        cursor = position
    parts.append(esc(content[cursor:]))
    return (f'<span class="ayah" id="{anchor}">{"".join(parts)}&#160;'
            f'<span class="ayah-number" dir="ltr">{digits}</span></span>')


def chapter(number, rows, basmala, page_links, breaks):
    first = rows[0]
    title = f"{first['sura_name_ar']} · {first['sura_name_en']}"
    heading = f'<h1 class="surah-head">سُورَةُ {esc(first["sura_name_ar"])}</h1>'
    if number not in (1, 9):
        heading += f'<p class="basmala">{esc(basmala)}</p>'
    verses = []
    for expected, row in enumerate(rows, 1):
        if row["aya_no"] != expected:
            raise ValueError(f"Missing ayah {number}:{expected}")
        anchors = []
        for page, offset, at_heading in breaks.get(row["id"], ()):
            if page != len(page_links) + 1:
                raise ValueError(f"Unexpected page {page}")
            page_links.append(f'<li><a href="text/s{number:03}.xhtml#page-{page}">'
                              f'{str(page).translate(AR_DIGITS)}</a></li>')
            anchor = page_anchor(page, epub=True)
            if at_heading:
                heading = anchor + heading
            else:
                anchors.append((offset, anchor))
        verses.append(verse(row, anchors))
    body = (f'<main class="mushaf">{heading}'
            f'<p class="quran-text" dir="rtl">{" ".join(verses)}</p></main>')
    return xhtml_doc("ar", title, body, explicit_body_direction=True)


def write_edition_pages(book):
    # Reuse the printed Diwani cover for both the library thumbnail and first page.
    with pymupdf.open(OUT / PDF_NAME) as pdf:
        if pdf[0].get_label() != "Cover":
            raise ValueError("Build the PDF cover before the EPUB")
        cover = pdf[0].get_pixmap(matrix=pymupdf.Matrix(4, 4), colorspace=pymupdf.csGRAY)
        book.writestr("OEBPS/images/cover.png", cover.tobytes("png"))
    body = ('<div epub:type="cover" class="cover">'
            '<img src="../images/cover.png" alt="المصحف الشريف — Liquid Mushaf"/></div>')
    cover_page = xhtml_doc("ar", "الغلاف", body).replace("<body>", '<body class="cover-page">')
    book.writestr("OEBPS/text/cover.xhtml", cover_page)

    note = f'<section epub:type="colophon">{about_markup(epub=True)}</section>'
    book.writestr("OEBPS/text/credits.xhtml", xhtml_doc("ar", ABOUT_AR, note))
    license_text = (FONT_DIR / "LICENSE.txt").read_text(encoding="utf-8")
    license_body = ('<section dir="ltr" lang="en" epub:type="copyright-page">'
                    '<h1>Font License</h1>'
                    + "".join(f"<p>{esc(line)}</p>" for line in license_text.splitlines() if line)
                    + '</section>')
    book.writestr("OEBPS/text/license.xhtml", xhtml_doc("ar", "Font License", license_body))


def build(target):
    rows = json.loads(HAFS_JSON.read_text(encoding="utf-8-sig"))
    breaks = pdf_breaks(rows)
    basmala = rows[0]["aya_text"][:-2]
    pages, links, manifest, spine = [], [], [], []
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as book:
        book.writestr(ZipInfo("mimetype"), "application/epub+zip", ZIP_STORED)
        book.writestr("META-INF/container.xml", """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>""")
        book.writestr("OEBPS/css/style.css", CSS)
        book.write(FONT_DIR / "Hafs.ttf", "OEBPS/fonts/Hafs.ttf")
        write_edition_pages(book)
        for number, group in groupby(rows, key=lambda row: row["sura_no"]):
            if number != len(links) + 1:
                raise ValueError(f"Unexpected surah {number}")
            entries = list(group)
            name = entries[0]
            key = f"s{number:03}"
            path = f"text/{key}.xhtml"
            book.writestr(f"OEBPS/{path}", chapter(number, entries, basmala, pages, breaks))
            links.append(f'<li><a href="{path}">{esc(name["sura_name_ar"])} '
                         f'<span class="translation" lang="en" dir="ltr">{number}. '
                         f'{esc(name["sura_name_en"])}</span></a></li>')
            manifest.append(f'<item id="{key}" href="{path}" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="{key}"/>')
        if (len(rows), len(links), len(pages)) != (6236, 114, PAGE_COUNT):
            raise ValueError("Incomplete Hafs source")
        links.append(f'<li><a href="text/credits.xhtml">{ABOUT_AR} '
                     f'<span class="translation" lang="en" dir="ltr">{ABOUT_LABEL}</span></a></li>')
        nav = ('<nav epub:type="toc" id="toc"><h1>الفهرس</h1><ol>' + "\n".join(links) + '</ol></nav>'
               '<nav epub:type="page-list" hidden="hidden"><h2>صفحات مصحف المدينة</h2><ol>'
               + "\n".join(pages) + '</ol></nav>'
               '<nav epub:type="landmarks" hidden="hidden"><h2>أقسام الكتاب</h2><ol>'
               '<li><a epub:type="cover" href="text/cover.xhtml">الغلاف</a></li>'
               '<li><a epub:type="bodymatter" href="text/s001.xhtml">الفاتحة</a></li>'
               '<li><a epub:type="copyright-page" href="text/license.xhtml">ترخيص الخط</a></li>'
               '</ol></nav>')
        book.writestr("OEBPS/nav.xhtml", xhtml_doc("ar", "الفهرس", nav).replace("../css/", "css/"))
        modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        book.writestr("OEBPS/content.opf", f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="ar">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{UID}</dc:identifier>
    <dc:title>{esc(TITLE)}</dc:title><dc:language>ar</dc:language>
    <meta name="cover" content="cover-image"/>
    <dc:source>KFGQPC Hafs Uthmanic Data 2.0</dc:source>
    <dc:source id="print">Liquid Mushaf — QCF v4 Hafs A5 ({EDITION}, {LINES_PER_PAGE} lines per page)</dc:source>
    <meta refines="#print" property="source-of">pagination</meta>
    <meta property="dcterms:modified">{modified}</meta>
    <meta property="rendition:layout">reflowable</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="style" href="css/style.css" media-type="text/css"/>
    <item id="font" href="fonts/Hafs.ttf" media-type="font/ttf"/>
    <item id="cover-image" href="images/cover.png" media-type="image/png" properties="cover-image"/>
    <item id="cover" href="text/cover.xhtml" media-type="application/xhtml+xml"/>
    <item id="license" href="text/license.xhtml" media-type="application/xhtml+xml"/>
    <item id="credits" href="text/credits.xhtml" media-type="application/xhtml+xml"/>
    {chr(10).join(manifest)}
  </manifest>
  <spine page-progression-direction="rtl">
    <itemref idref="cover"/>
    {chr(10).join(spine)}
    <itemref idref="credits"/>
    <itemref idref="license"/>
  </spine>
</package>""")


def main():
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as directory:
        target = OUT / EPUB_NAME
        staged = Path(directory) / EPUB_NAME
        build(staged)
        staged.replace(target)
    print(f"EPUB written: {target} (pages: {PAGE_COUNT}, surahs: 114)")


if __name__ == "__main__":
    main()
