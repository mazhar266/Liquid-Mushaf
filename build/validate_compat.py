"""Check controlled EPUBs, KEPUBs and full Mushafs against the authoritative text."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
import zipfile

from fontTools.ttLib import TTFont
import uharfbuzz as hb

from make_epub import KOBO_FONT_SHA256, KOBO_READING_FONT


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
COMPAT = ROOT / "output" / "compatibility"
FONTS = {
    "A": DATA / "DigitalKhattNewMadina-VF.ttf",
    "B": DATA / "compatibility/madina.otf",
    "B1": DATA / "compatibility/LiquidMushafCFF1.otf",
    "C": KOBO_READING_FONT,
    "D": DATA / "compatibility/AmiriQuran.ttf",
    "E": None,
    "W": DATA / "LiquidMushafWide.ttf",
    "W-inherited": DATA / "LiquidMushafWide.ttf",
}
SAMPLES = [(1, n) for n in range(1, 8)] + [(2, n) for n in (*range(1, 8), 284, 285, 286)]
SAMPLES += [(11, 41), (12, 11), (18, 1), (18, 2), (41, 44)]
MARKER = re.compile(r"۝([٠-٩]+)")
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
DC = "{http://purl.org/dc/elements/1.1/}"
SOURCE_DIGEST = "f430ae988980380e7c605444c5de627c50007da0c6169e42791b1715681069fb"
KOBO_C_CSS_SHA256 = "afe4b91a295b6a407adc69070f83c80569e3d3f4e6c3831307cfc8948ccbd2d7"
URL = re.compile(r"""url\(\s*(?:"([^"]+)"|'([^']+)'|([^)'"]+))\s*\)""", re.I)
FONT_MIME = {".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source_data():
    pages = json.loads((ROOT / "build/madina_pages.json").read_text("utf-8"))
    serialized = json.dumps(pages, ensure_ascii=False, separators=(",", ":")).encode()
    require(hashlib.sha256(serialized).hexdigest() == SOURCE_DIGEST, "Authoritative source digest changed")
    chapters, verses = [], {}
    for page in pages:
        for line in page:
            if line.startswith("سُورَةُ "):
                chapters.append([])
            chapters[-1].append(line)
    for surah, lines in enumerate(chapters, 1):
        verse_lines = lines[1:]
        if surah not in (1, 9):
            require(verse_lines[0] == pages[1][1], f"Unexpected opening of surah {surah}")
            verse_lines = verse_lines[1:]
        text = " ".join(verse_lines)
        start = 0
        for number, match in enumerate(MARKER.finditer(text), 1):
            require(int(match[1]) == number, f"Source marker {surah}:{number}")
            verses[surah, number] = text[start:match.end()]
            start = match.end() + 1
        require(start == len(text) + 1, f"Unnumbered text in surah {surah}")
    require(len(pages) == 604 and len(chapters) == 114 and len(verses) == 6236, "Source counts changed")
    return pages, chapters, verses


def has_class(node, name):
    return name in node.get("class", "").split()


def reading_text(node):
    if node.tag == "{http://www.w3.org/1999/xhtml}img":
        return node.attrib["alt"]
    return (node.text or "") + "".join(reading_text(child) + (child.tail or "") for child in node)


def local_ref(base, href):
    url = urlsplit(href)
    require(not url.scheme and not url.netloc, f"External resource {href} in {base}")
    path = unquote(url.path)
    require(not path.startswith("/") and "\\" not in path, f"Invalid package path {href}")
    name = posixpath.normpath(posixpath.join(posixpath.dirname(base), path)) if path else base
    require(name != ".." and not name.startswith("../"), f"Resource outside package: {href}")
    return name


def package_path(z):
    container = ET.fromstring(z.read("META-INF/container.xml"))
    rootfile = container.find(".//{*}rootfile")
    require(rootfile is not None and rootfile.get("media-type") == "application/oebps-package+xml",
            "Invalid package document declaration")
    return rootfile.attrib["full-path"]


def package(z):
    files = z.namelist()
    require(len(files) == len(set(files)) and z.testzip() is None, "Duplicate or corrupt ZIP entry")
    require(files[0] == "mimetype" and z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
            and z.read("mimetype") == b"application/epub+zip", "Invalid EPUB mimetype entry")
    require("META-INF/encryption.xml" not in files, "Unexpected font obfuscation/encryption")
    opf = package_path(z)
    doc = ET.fromstring(z.read(opf))
    require(doc.get("version") == "3.0" and doc.findtext(".//" + DC + "language") == "ar",
            "Invalid EPUB version or dc:language")
    spine = doc.find("{*}spine")
    require(spine is not None and spine.get("page-progression-direction") == "rtl", "Invalid RTL spine")
    items, by_path = {}, {}
    for el in doc.findall("./{*}manifest/{*}item"):
        ident, path, mime = el.attrib["id"], local_ref(opf, el.attrib["href"]), el.attrib["media-type"]
        require(ident not in items and path not in by_path and path in files, f"Invalid manifest item {ident}: {path}")
        ext = PurePosixPath(path).suffix
        expected = {**FONT_MIME, ".png": "image/png", ".css": "text/css", ".xhtml": "application/xhtml+xml"}
        require(ext not in expected or mime == expected[ext], f"Incorrect media type {mime} for {path}")
        items[ident], by_path[path] = path, mime
    nav = [e for e in doc.findall("./{*}manifest/{*}item") if "nav" in e.get("properties", "").split()]
    require(len(nav) == 1, "Expected one navigation document")
    spine_paths = [items[e.attrib["idref"]] for e in spine.findall("{*}itemref")]
    require(len(spine_paths) == len(set(spine_paths)) and all(by_path[p] == "application/xhtml+xml"
            for p in spine_paths), "Duplicate or invalid spine entry")
    fonts = {path for path, mime in by_path.items() if mime.startswith("font/")}
    require(fonts == {p for p in files if PurePosixPath(p).suffix in FONT_MIME}, "Unmanifested font")
    css_fonts = set()
    for path, mime in by_path.items():
        if mime == "text/css":
            css = z.read(path).decode("utf-8")
            for match in URL.finditer(css):
                href = next(value for value in match.groups() if value is not None)
                dest = local_ref(path, href.strip())
                require(dest in by_path, f"Missing CSS resource {href} in {path}")
                if dest in fonts:
                    css_fonts.add(dest)
    require(css_fonts == fonts, "Font missing from CSS or incorrectly referenced")
    return doc, by_path, spine_paths, fonts


def check_xhtml(z, path, resources):
    doc = ET.fromstring(z.read(path))
    require(doc.tag == "{http://www.w3.org/1999/xhtml}html" and
            doc.get(XML_LANG) == "ar" and doc.get("dir") == "rtl", f"Invalid XHTML language/direction in {path}")
    styles = doc.findall(".//{*}link[@rel='stylesheet']")
    require(styles and all(resources.get(local_ref(path, n.attrib["href"])) == "text/css" for n in styles),
            f"No linked package stylesheet for {path}")
    for el in doc.findall(".//{*}img"):
        require(resources.get(local_ref(path, el.attrib["src"]), "").startswith("image/"), f"Missing image in {path}")
    return doc


def check_sample_toc(z, opf, resources, chapter, paragraphs, expected):
    starts = []
    previous = None
    for surah, verse in expected:
        if previous != (surah, verse - 1):
            starts.append(f"s{surah:03d}v{verse:03d}")
        previous = surah, verse
    require(len(paragraphs) == len(starts), "Unexpected number of passage paragraphs")
    targets = []
    for paragraph, ident in zip(paragraphs, starts):
        require(len(paragraph) >= 2, f"Missing passage start for {ident}")
        anchor, ayah = paragraph[:2]
        target = "toc-" + ident
        require(anchor.tag == "{http://www.w3.org/1999/xhtml}span" and anchor.get("id") == target and
                not len(anchor) and not anchor.text and not (anchor.tail or "").strip() and
                ayah.get("id") == ident and has_class(ayah, "ayah"), f"Incorrect verse start anchor for {ident}")
        targets.append((chapter, target))
    nav_item = next(n for n in opf.findall("./{*}manifest/{*}item") if "nav" in n.get("properties", "").split())
    nav_path = local_ref(package_path(z), nav_item.attrib["href"])
    nav = check_xhtml(z, nav_path, resources)
    toc = next(n for n in nav.findall(".//{*}nav") if
               "toc" in n.get("{http://www.idpf.org/2007/ops}type", "").split())
    ncx_path = next(p for p, mime in resources.items() if mime == "application/x-dtbncx+xml")
    ncx = ET.fromstring(z.read(ncx_path))
    for path, links in ((nav_path, [a.attrib["href"] for a in toc.findall(".//{*}a")]),
                        (ncx_path, [n.attrib["src"] for n in ncx.findall(".//{*}navPoint/{*}content")])):
        actual = [(local_ref(path, link), unquote(urlsplit(link).fragment)) for link in links]
        require(actual == targets, f"TOC does not target passage starts in {path}")


def verify_sample(path, variant, processed, expected):
    with zipfile.ZipFile(path) as z:
        opf, resources, spine, fonts = package(z)
        chapter = next(p for p in spine if PurePosixPath(p).name == "sample.xhtml")
        document = check_xhtml(z, chapter, resources)
        entries = [el for el in document.iter() if has_class(el, "ayah")]
        require(len(entries) == len(expected), "Missing or duplicated sample verse")
        for el, ((s, v), text) in zip(entries, expected.items()):
            ident = f"s{s:03d}v{v:03d}"
            require(el.get("id") == ident and reading_text(el) == text, f"Verse text, ID, order or numbering changed: {ident}")
        paragraphs = document.findall(".//{*}p")
        require(" ".join(reading_text(p) for p in paragraphs) == " ".join(expected.values()),
                "Extra or missing passage text outside the verse spans")
        ids = [n.attrib["id"] for n in document.iter() if "id" in n.attrib]
        require(len(ids) == len(set(ids)), "Duplicate content-document ID")
        check_sample_toc(z, opf, resources, chapter, paragraphs, expected)
        converted = [n.get("id", "") for n in document.iter() if has_class(n, "koboSpan")]
        require(bool(converted) == processed and len(set(converted)) == len(converted), "Incorrect Kobo segmentation")
        font = FONTS[variant]
        require(len(fonts) == int(font is not None), f"Incorrect number of fonts for {variant}")
        if font is not None:
            member = next(iter(fonts))
            require(z.read(member) == font.read_bytes(), f"Substituted or modified {variant} font")
            license_path = (DATA / "compatibility/Amiri-OFL.txt" if variant == "D" else DATA / "New-Madina-OFL.txt")
            require(any(z.read(p) == license_path.read_bytes() for p in resources if p.endswith(".txt")),
                    "Missing or altered font license")
        return opf.findtext(".//" + DC + "identifier")


def source_colors():
    source = json.loads((ROOT / "build/madina_pages.json").read_text("utf-8"))
    annotation = json.loads((DATA / "digitalkhatt-tajweed.json").read_text("utf-8"))
    palette = {"tj-" + color: idx for idx, color in enumerate(annotation["palette"], 1)}
    chapters = []
    for page, rows in zip(source, annotation["pages"], strict=True):
        for line, runs in zip(page, rows, strict=True):
            if line.startswith("سُورَةُ "):
                chapters.append([])
            colors = bytearray(len(line))
            for first, last, color in runs:
                colors[first:last] = bytes([palette["tj-" + color]]) * (last - first)
            chapters[-1].append(colors)
    return palette, [b"\0".join(lines) for lines in chapters]


def rendered_colors(node, palette, inherited=0):
    color = next((palette[c] for c in node.get("class", "").split() if c in palette), inherited)
    label = bytes([color])
    if node.tag == "{http://www.w3.org/1999/xhtml}img":
        return label * len(node.attrib["alt"])
    values = [label * len(node.text or "")]
    for child in node:
        values.extend((rendered_colors(child, palette, color), label * len(child.tail or "")))
    return b"".join(values)


def check_full(path, chapters, profile, colored):
    modern = profile == "modern"
    kobo_static = profile == "kobo" and not colored
    with zipfile.ZipFile(path) as z:
        _, resources, spine, fonts = package(z)
        face = KOBO_READING_FONT if kobo_static else FONTS["W"]
        font_path = f"OEBPS/fonts/{face.name}"
        expected = {font_path: face}
        if modern and colored:
            expected["OEBPS/fonts/tajweed_ink.ttf"] = ROOT / "build/tajweed_ink.ttf"
        require(fonts == expected.keys() and all(z.read(k) == v.read_bytes() for k, v in expected.items()),
                "Wrong full-edition reading or color font")
        if kobo_static:
            require(hashlib.sha256(z.read(font_path)).hexdigest() == KOBO_FONT_SHA256,
                    "Kobo reading font differs from sample C")
            css = z.read("OEBPS/css/style.css").replace(f"../fonts/{face.name}".encode(), b"../fonts/sample.ttf")
            require(hashlib.sha256(css).hexdigest() == KOBO_C_CSS_SHA256,
                    "Kobo reading stylesheet differs from sample C")
            require(not any(p.startswith("OEBPS/images/ayah/") for p in resources), "Kobo uses native ornaments")
        books = [p for p in spine if re.fullmatch(r"s\d{3}\.xhtml", PurePosixPath(p).name)]
        require([PurePosixPath(p).stem for p in books] == [f"s{i:03}" for i in range(1, 115)], "Incomplete surah spine")
        palette, color_chapters = source_colors()
        anchors, markers, painted, kobo = [], 0, 0, 0
        for path_in_book, lines, colors in zip(books, chapters, color_chapters):
            doc = check_xhtml(z, path_in_book, resources)
            section = next(n for n in doc.iter() if has_class(n, "mushaf"))
            blocks = [el for el in section.iter() if any(has_class(el, c) for c in ("surah-head", "basmala", "quran-text"))]
            require(" ".join(reading_text(el) for el in blocks) == " ".join(lines), f"Source text changed in {path_in_book}")
            actual_colors = b"\0".join(rendered_colors(el, palette) for el in blocks)
            require(actual_colors == (colors if colored else bytes(len(colors))), f"Incorrect color positions in {path_in_book}")
            if kobo_static:
                require(doc.find("{*}body").get("dir") == "rtl" and section.find("{*}h2") is blocks[0]
                        and section.find("{*}p[@class='quran-text']") is blocks[-1],
                        f"Kobo chapter structure differs from sample C in {path_in_book}")
                ayahs = [n for n in blocks[-1].findall("{*}span") if has_class(n, "ayah")]
                require(len(ayahs) == len(MARKER.findall(reading_text(blocks[-1]))),
                        f"Kobo ayah span count in {path_in_book}")
                surah = PurePosixPath(path_in_book).stem
                for n, ayah in enumerate(ayahs, 1):
                    verse = reading_text(ayah)
                    numbers = MARKER.findall(verse)
                    require(ayah.get("id") == f"{surah}v{n:03d}" and len(numbers) == 1
                            and int(numbers[0]) == n and verse.endswith("۝" + numbers[0]),
                            f"Incorrect native ornament in {path_in_book}, ayah {n}")
                markers += len(ayahs)
            for el in section.iter():
                if has_class(el, "pagebreak"):
                    anchors.append(el.get("id"))
                if has_class(el, "ayah-ornament"):
                    num = MARKER.fullmatch(el.get("alt", ""))
                    require(num and el.get("src", "").endswith(f"/ayah-{int(num[1]):03}.png"), f"Incorrect marker image in {path_in_book}")
                    markers += 1
                if has_class(el, "tj-ink"):
                    painted += 1
                if has_class(el, "koboSpan"):
                    kobo += 1
        require(anchors == [f"page-{i}" for i in range(1, 605)] and markers == 6236, "Invalid page anchors or marker count")
        require(bool(kobo) == path.name.endswith(".kepub.epub"), "Unexpected Kobo segmentation")
        require(bool(painted) == (modern and colored), "Unexpected color paint layer")


def shape(font, text):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.direction, buf.script, buf.language = "rtl", "Arab", "ar"
    hb.shape(font, buf)
    return [(g.codepoint, g.cluster, p.x_advance, p.y_advance, p.x_offset, p.y_offset)
            for g, p in zip(buf.glyph_infos, buf.glyph_positions)]


def check_fonts(pages):
    lines = [line for page in pages for line in page]
    chars = {ord(c) for line in lines for c in line}
    words = sorted({word for line in lines for word in line.split(" ")})
    require(len(chars) == 81, "Source character repertoire changed")
    faces = {}
    for variant in ("A", "B", "B1", "C", "D", "W"):
        path = FONTS[variant]
        with TTFont(path) as font:
            require({"cmap", "GSUB", "GPOS", "GDEF", "OS/2"} <= set(font.keys()), f"Missing tables in {variant}")
            require(("fvar" in font) == (variant == "A"), f"Variation-table mismatch in {variant}")
            expected_outline = {"B": "CFF2", "B1": "CFF "}.get(variant, "glyf")
            require(expected_outline in font, f"Unexpected outline type in {variant}")
            if variant == "A":
                axes = [(a.axisTag, a.minValue, a.defaultValue, a.maxValue) for a in font["fvar"].axes]
                require(axes == [("wght", 400, 400, 700)], "Upstream variation axes changed")
            require(font["OS/2"].fsType in (0, 8), f"Unexpected embedding permissions for {variant}")
            missing = chars - font.getBestCmap().keys()
            require(missing == ({0x034F} if variant == "D" else set()), f"Unexpected Unicode gaps for {variant}: {missing}")
            for table, required in (("GSUB", {"init", "medi", "fina", "rlig"}), ("GPOS", {"curs", "mark", "mkmk"})):
                layout = font[table].table
                require("arab" in {r.ScriptTag for r in layout.ScriptList.ScriptRecord} and
                        required <= {r.FeatureTag for r in layout.FeatureList.FeatureRecord}, f"Incomplete {table} in {variant}")
        faces[variant] = hb.Font(hb.Face(path.read_bytes()))
    for text in words:
        for variant, font in faces.items():
            result = shape(font, text)
            require(all(g[0] != 0 for g in result), f"{variant}: .notdef in {text!r}")
    for text in lines:
        original, static, wide = (shape(faces[key], text) for key in ("A", "C", "W"))
        require(original == static, f"Regular instance changed default shaping: {text!r}")
        require(shape(faces["B"], text) == shape(faces["B1"], text), f"CFF conversion changed shaping: {text!r}")
        require([(g[0], g[1], g[3], g[5]) for g in original] == [(g[0], g[1], g[3], g[5]) for g in wide],
                f"Production face changed substitutions or vertical shaping: {text!r}")
    print(f"Fonts: {len(chars)} source characters, {len(words)} distinct tokens, {len(lines)} source lines. "
          "D lacks a cmap entry for default-ignorable U+034F; every tested token shaped without .notdef.")


def full_books():
    for profile in ("modern", "compatible", "kobo", "kindle"):
        for suffix in ("", "-Tajweed"):
            if profile == "modern":
                yield ROOT / f"output/Madinah-Mushaf-DigitalKhatt{suffix}.epub", profile, bool(suffix)
            else:
                for ext in (("epub", "kepub.epub") if profile == "kobo" else ("epub",)):
                    yield COMPAT / profile / f"Liquid-Mushaf-{profile}{suffix}.{ext}", profile, bool(suffix)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tests", type=Path, default=COMPAT / "tests")
    p.add_argument("--scope", choices=("all", "fonts", "samples", "full"), default="all")
    p.add_argument("--java", default=os.environ.get("JAVA") or shutil.which("java") or "java")
    p.add_argument("--epubcheck", type=Path, default=ROOT / "build/tools/epubcheck-5.1.0/epubcheck.jar")
    p.add_argument("--skip-epubcheck", action="store_true", help="Only run the independent structural/content checks.")
    args = p.parse_args()
    pages, chapters, verses = source_data()
    paths = []
    if args.scope in ("all", "fonts"):
        check_fonts(pages)
    if args.scope in ("all", "samples"):
        expected = {ref: verses[ref] for ref in SAMPLES}
        ids = set()
        for variant in FONTS:
            for ext in ("epub", "kepub.epub"):
                path = args.tests / f"{variant}.{ext}"
                ident = verify_sample(path, variant, ext == "kepub.epub", expected)
                require(ident and ident not in ids, f"Shared library identifier for {path.name}")
                ids.add(ident)
                paths.append(path)
                print(f"{path.name}: {len(expected)} exact verses")
    if args.scope in ("all", "full"):
        for path, profile, colored in full_books():
            check_full(path, chapters, profile, colored)
            paths.append(path)
            print(f"{path.name}: 114 surahs, 604 anchors, 6,236 ayat")
    if not args.skip_epubcheck:
        for path in paths:
            subprocess.run([args.java, "-jar", str(args.epubcheck), str(path), "--failonwarnings"], check=True)


if __name__ == "__main__":
    main()
