"""Build the QCF v4 Kindle edition from the A5 PDF's rendered pages."""

import argparse
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image
import pymupdf

from make_epub import AR_DIGITS, OUT, SURAH_RE, load_surah_meta, xhtml_doc
from qcf_pdf import PAGE_COUNT, PDF_NAME, mushaf_start


STEM = "Madinah-Mushaf-KFGQPC-QCF-v4"
TITLE = "المصحف الشريف — Mushaf Al-Madinah (QCF v4 Kindle)"
UID = uuid5(NAMESPACE_URL, "https://github.com/mazhar266/Liquid-Mushaf/qcf-v4-kindle").urn
RENDER_SCALE = 2.5
GRAY_PALETTE = [channel for shade in range(0, 256, 17) for channel in (shade,) * 3]
GRAY_INDEX = [(shade + 8) // 17 for shade in range(256)]


def page_image(page):
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(RENDER_SCALE, RENDER_SCALE),
                             colorspace=pymupdf.csGRAY, alpha=False)
    image = pixmap.pil_image()
    if image.getextrema() != (0, 255):
        raise ValueError(f"Expected black ink on white on page {page.number + 1}")
    indexed = image.point(GRAY_INDEX, "P")
    indexed.putpalette(GRAY_PALETTE)
    with BytesIO() as data:
        indexed.save(data, "PNG", bits=4)
        return data.getvalue()


def page_document(number, width, height, headings):
    label = str(number).translate(AR_DIGITS)
    title = f"المصحف الشريف، الصفحة {label}"
    anchors = "".join(f'<div id="s{surah:03}"></div>' for surah in headings)
    body = (f'<div id="page-{number}" epub:type="pagebreak" role="doc-pagebreak" aria-label="{label}"></div>'
            f'{anchors}<img alt="{title}" src="../images/p{number:03}.png" width="{width}" height="{height}"/>')
    return xhtml_doc("ar", title, body, explicit_body_direction=True).replace(
        '<meta charset="utf-8"/>',
        f'<meta charset="utf-8"/>\n  <meta name="viewport" content="width={width}, height={height}"/>',
    )


def write_navigation(book, toc):
    metadata = load_surah_meta()
    links, points = [], []
    for surah, (_, _, page) in enumerate(toc, 1):
        english, arabic = metadata[surah]
        target = f"text/p{page:03}.xhtml#s{surah:03}"
        label = f"{surah}. {arabic} · {english}"
        links.append(f'<li><a href="{target}">{escape(arabic)} <span dir="ltr" lang="en">{surah}. {escape(english)}</span></a></li>')
        points.append(f'<navPoint id="s{surah:03}" playOrder="{surah}"><navLabel><text>{escape(label)}</text>'
                      f'</navLabel><content src="{target}"/></navPoint>')
    page_list = "\n".join(f'<li><a href="text/p{number:03}.xhtml#page-{number}">'
                          f'{str(number).translate(AR_DIGITS)}</a></li>' for number in range(1, PAGE_COUNT + 1))
    body = ('<nav epub:type="toc" id="toc"><h1>الفهرس</h1><ol>' + "\n".join(links) + '</ol></nav>'
            '<nav epub:type="page-list" hidden="hidden"><h2>صفحات مصحف المدينة</h2><ol>'
            + page_list + '</ol></nav>')
    nav = xhtml_doc("ar", "الفهرس", body).replace('../css/style.css', 'css/nav.css')
    book.writestr("OEBPS/nav.xhtml", nav)
    book.writestr("OEBPS/css/nav.css", 'html { margin: 0.6em; }\nol { padding-inline-start: 1.5em; }\n')
    book.writestr("OEBPS/toc.ncx", f'''<?xml version="1.0" encoding="utf-8"?>
<ncx version="2005-1" xml:lang="ar" xmlns="http://www.daisy.org/z3986/2005/ncx/">
  <head><meta name="dtb:uid" content="{UID}"/><meta name="dtb:depth" content="1"/>
  <meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>
  <docTitle><text>{escape(TITLE)}</text></docTitle>
  <navMap>{chr(10).join(points)}</navMap>
</ncx>''')


def write_package(book, width, height, subject):
    manifest = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="style" href="css/style.css" media-type="text/css"/>',
        '<item id="nav-style" href="css/nav.css" media-type="text/css"/>',
    ]
    spine = []
    for number in range(1, PAGE_COUNT + 1):
        stem = f"p{number:03}"
        manifest.append(f'<item id="{stem}" href="text/{stem}.xhtml" media-type="application/xhtml+xml"/>')
        manifest.append(f'<item id="image-{stem}" href="images/{stem}.png" media-type="image/png"/>')
        spine.append(f'<itemref idref="{stem}"/>')
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    book.writestr("OEBPS/content.opf", f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="ar">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{UID}</dc:identifier>
    <dc:title>{escape(TITLE)}</dc:title><dc:language>ar</dc:language>
    <dc:description>{escape(subject)}</dc:description>
    <meta property="dcterms:modified">{modified}</meta>
    <meta property="rendition:layout">pre-paginated</meta>
    <meta property="rendition:spread">none</meta>
    <meta name="original-resolution" content="{width}x{height}"/>
    <meta name="fixed-layout" content="true"/>
    <meta name="book-type" content="comic"/>
    <meta name="primary-writing-mode" content="horizontal-rl"/>
    <meta name="region-mag" content="false"/>
    <meta name="zero-gutter" content="true"/>
    <meta name="zero-margin" content="true"/>
  </metadata>
  <manifest>{chr(10).join(manifest)}</manifest>
  <spine toc="ncx" page-progression-direction="rtl">{chr(10).join(spine)}</spine>
</package>''')
    book.writestr("META-INF/container.xml", '''<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>''')


def build(pdf, target):
    with pymupdf.open(pdf) as source, ZipFile(target, "w", compression=ZIP_DEFLATED) as book:
        start = mushaf_start(source)
        end = start + PAGE_COUNT
        toc = [(level, label, page - start) for level, label, page in source.get_toc()
               if start < page <= end and SURAH_RE.match(label.split(". ", 1)[-1])]
        if len(source) < end or len(toc) != 114 or "QCF v4" not in (source.metadata.get("title") or ""):
            raise ValueError(f"Expected the complete QCF v4 A5 PDF with {PAGE_COUNT} pages and 114 surah bookmarks")
        rect = source[start].rect
        size = (rect * pymupdf.Matrix(RENDER_SCALE, RENDER_SCALE)).irect
        width, height = size.width, size.height
        headings = {}
        for surah, (_, _, page) in enumerate(toc, 1):
            headings.setdefault(page, []).append(surah)
        book.writestr(ZipInfo("mimetype"), "application/epub+zip", ZIP_STORED)
        book.writestr("OEBPS/css/style.css", '''html, body { margin: 0; padding: 0; background-color: white; }
img { display: block; width: 100%; height: auto; margin: 0; }
''')
        write_package(book, width, height, source.metadata["subject"])
        write_navigation(book, toc)
        for number, page in enumerate(source.pages(start, end), 1):
            if page.rect != rect:
                raise ValueError(f"Page {number} has unexpected dimensions")
            book.writestr(f"OEBPS/text/p{number:03}.xhtml",
                          page_document(number, width, height, headings.get(number, ())))
            book.writestr(f"OEBPS/images/p{number:03}.png", page_image(page), ZIP_STORED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=OUT / PDF_NAME)
    parser.add_argument("--output", type=Path, default=OUT / f"{STEM}-Kindle.epub")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as scratch:
        staged = Path(scratch) / args.output.name
        build(args.pdf, staged)
        with ZipFile(staged) as book:
            if book.testzip() is not None:
                raise ValueError("Corrupt EPUB resource")
        staged.replace(args.output)
    print(f"EPUB written: {args.output} ({PAGE_COUNT} pages, {args.output.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
