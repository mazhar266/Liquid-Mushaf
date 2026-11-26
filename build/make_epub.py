#!/usr/bin/env python3
"""Build the Madinah Mushaf HTML and EPUB using DigitalKhatt New Madina.

Sources:
  - build/madina_pages.json        : 604-page Madinah mushaf text (digitalkhatt.org official text)
  - data/DigitalKhattNewMadina-VF.ttf : DigitalKhatt New Madina font
  - data/New-Madina-OFL.txt           : font copyright and license
  - data/UthmanicHafs_v2-0 data/hafsData_v2-0.json : surah name metadata (KFGQPC)

Outputs:
  - output/Madinah-Mushaf-DigitalKhatt.epub
  - output/Mushaf.html (standalone, font embedded as base64)
"""
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DATA = ROOT / "data"
OUT = ROOT / "output"

FONT_PATH = DATA / "DigitalKhattNewMadina-VF.ttf"
FONT_LICENSE = DATA / "New-Madina-OFL.txt"
PAGES_JSON = BUILD / "madina_pages.json"
WIDTHS_JSON = BUILD / "madina_line_widths.json"
AYAH_IMAGES = BUILD / "ayah_markers.zip"
HAFS_JSON = DATA / "UthmanicHafs_v2-0 data" / "hafsData_v2-0.json"

AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

FONT_FAMILY = "DigitalKhatt New Madina"
BOOK_TITLE_AR = "ٱلْمُصْحَفُ ٱلشَّرِيف"
BOOK_TITLE = "Mushaf Al-Madinah — DigitalKhatt Madina"
LANG = "ar"

SURAH_RE = re.compile(r"^سُورَةُ")
BASMALA = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"
AYAH_MARKER_RE = re.compile(r"۝[٠-٩]+")


def load_pages():
    with io.open(PAGES_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def source_digest(pages):
    # Hash the strings, independent of JSON formatting or checkout line endings.
    text = json.dumps(pages, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_line_widths(pages):
    """Return verified widths in em, or use normal text flow without a cache."""
    try:
        data = json.loads(WIDTHS_JSON.read_text(encoding="utf-8"))
        if (data["sourceSha256"] != source_digest(pages)
                or data["fontSha256"] != hashlib.sha256(FONT_PATH.read_bytes()).hexdigest()):
            raise ValueError("source or font has changed")
        units = data["unitsPerEm"]
        widths = data["widths"]
        if type(units) is not int or units <= 0 or len(widths) != len(pages):
            raise ValueError("invalid units or page count")
        for page, row in zip(pages, widths):
            if len(row) != len(page) or any(type(w) is not int or w <= 0 for w in row):
                raise ValueError("invalid line widths")
        return [[width / units for width in row] for row in widths]
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Using plain reflow without line measurements ({error}).")
        return None


def load_surah_meta():
    """sura_no -> (english name, arabic name) from KFGQPC data."""
    with io.open(HAFS_JSON, encoding="utf-8-sig") as fh:
        rows = json.load(fh)
    meta = {}
    for r in rows:
        meta.setdefault(r["sura_no"], (r["sura_name_en"], r["sura_name_ar"]))
    return meta


def split_surahs(pages, widths=None):
    """Keep each source page start attached to its first heading or text line."""
    surahs = []
    cur = None
    for pno, pg in enumerate(pages, 1):
        for line_index, ln in enumerate(pg):
            if SURAH_RE.match(ln):
                cur = {
                    "no": len(surahs) + 1,
                    "header": ln,
                    "start_page": pno,
                    "starts_page": line_index == 0,
                    "lines": [],
                }
                surahs.append(cur)
            elif cur is not None:
                width = widths[pno - 1][line_index] if widths is not None else None
                cur["lines"].append((pno if line_index == 0 else None, ln, width))
            else:
                # text before the first header (should not happen)
                raise SystemExit(f"unexpected text before first surah: {ln!r}")
    if len(surahs) != 114:
        raise ValueError(f"expected 114 surahs, got {len(surahs)}")
    return surahs


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --------------------------------------------------------------------------- CSS
CSS = """
@font-face {
  font-family: "%(family)s";
  font-weight: normal;
  font-style: normal;
  src: url("../fonts/DigitalKhattNewMadina-VF.ttf") format("truetype");
}
body {
  font-family: "%(family)s", serif;
  margin: 0;
  padding: 0 1.7%%;
  color: #1a1b1f;
  background: white;
  line-height: 1.6;
}
.reading-column {
  max-width: 730px;
  margin: 0 auto;
  container: reading-column / inline-size;
}
.mushaf {
  font-size: 1.75em;
  line-height: 1.44;
}
@container reading-column (min-width: 465px) { .mushaf { font-size: 2.5em; } }
@container reading-column (min-width: 660px) { .mushaf { font-size: 3.5em; } }
/* Keep the default page proportions while respecting the reader's base size. */
@supports (font-size: calc(1em * (1cqi / 1px))) {
  .mushaf { font-size: calc(1em * clamp(1.35, 100cqi / 208.57px, 3.5)); }
}
.surah-head, .basmala, h1.title {
  text-align: center;
  font-weight: normal;
}
.surah-head { font-size: 1.08em; margin: 0.6em 0 0.3em; break-after: avoid; }
.basmala { margin: 0 0 0.3em; break-after: avoid; }
.quran-text {
  margin: 0;
  text-indent: 0;
  text-align: justify;
  text-align-last: start;
  hyphens: none;
  container-type: inline-size;
  overflow-x: clip;
}
.ayah-ending, .ayah-marker { white-space: nowrap; }
@container (max-width: 7em) {
  .ayah-ending { white-space: normal; }
  .source-line { overflow-wrap: break-word; }
}
/* At a printed page's text measure, align the original lines to both edges.
   Outside this band the same inline text wraps naturally at word boundaries. */
@container (min-width: 12.65em) and (max-width: 14em) {
  .source-line.fitted {
    display: block;
    width: calc(100%% / var(--fit));
    transform: scaleX(var(--fit));
    transform-origin: right center;
    text-align-last: justify;
  }
  .source-line.short-line {
    width: 100%%;
    transform: none;
    text-align: center;
    text-align-last: center;
  }
}
.credit, .font-license { font-family: serif; font-size: 0.9em; }
.credit { text-align: center; }
.font-license { max-width: 42em; margin: 1em auto; }
hr.sep { border: 0; border-top: 1px solid #ccc; margin: 2.2em 15%%; }
.cover { text-align: center; margin-top: 30%%; }
.cover .big { font-size: 2.4em; }
.cover .sub { font-size: 1em; margin-top: 1.5em; }
.cover .eng { font: 0.9em serif; margin-top: 2.5em; }
@media (prefers-color-scheme: dark) {
  body { color: #eee; background: #17181b; }
}
""" % {"family": FONT_FAMILY}

# Inline image dimensions use the font's advance and baseline. Kindle can
# retain these images even when it discards the embedded font during conversion.
EPUB_MARKER_CSS = """
img.ayah-ornament {
  width: 0.864em;
  height: 1.134em;
  vertical-align: -0.249em;
}
@media (prefers-color-scheme: dark) {
  img.ayah-ornament { filter: invert(1); }
}
"""

# ------------------------------------------------------------------ XHTML parts
def xhtml_doc(lang_dir, title, body):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{lang_dir}" lang="{lang_dir}" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <title>{esc(title)}</title>
  <link rel="stylesheet" type="text/css" href="../css/style.css"/>
</head>
<body>
{body}
</body>
</html>
"""


def cover_xhtml():
    body = """
<div class="cover">
  <p class="big">ٱلْقُرْآنُ ٱلْكَرِيم</p>
  <p class="sub">مُصْحَفُ ٱلْمَدِينَةِ ٱلنَّبَوِيَّة</p>
  <p class="eng" dir="ltr" lang="en">Madinah Mushaf &#8212; DigitalKhatt New Madina</p>
</div>
"""
    return xhtml_doc("ar", "ٱلْقُرْآنُ ٱلْكَرِيم", body)


def font_license_markup():
    lines = FONT_LICENSE.read_text(encoding="utf-8").splitlines()
    license_text = esc("\n".join(line.rstrip() for line in lines))
    return ('<details class="font-license" dir="ltr" lang="en">'
            '<summary>DigitalKhatt New Madina font license</summary>'
            f'<pre style="white-space: pre-wrap">{license_text}</pre></details>')


def info_xhtml():
    body = """
<h1 class="title">عن هذا المصحف</h1>
<p>يعرض هذا الكتاب نصّ مصحف المدينة النبوية بالرسم العثماني بخطّ DigitalKhatt.
يمكنك تغيير حجم الخطّ في تطبيق القراءة، والانتقال من الفهرس إلى أيّ سورة أو صفحة من صفحات المصحف الأصلية.</p>
<hr class="sep"/>
<p class="credit" dir="ltr" lang="en">Text and typeface from DigitalKhatt. Surah names from the King Fahd Glorious Qur’an Printing Complex.</p>
<p class="credit" dir="ltr" lang="en">DigitalKhatt New Madina is distributed under the SIL Open Font License, Version 1.1.</p>
"""
    return xhtml_doc("ar", "عن هذا المصحف", body + font_license_markup())


def page_anchor(page, epub):
    label = str(page).translate(AR_DIGITS)
    epub_type = ' epub:type="pagebreak"' if epub else ''
    return (f'<span id="page-{page}" class="pagebreak"{epub_type} role="doc-pagebreak"'
            f' aria-label="صفحة {label}" title="{label}"></span>')


def surah_markup(surah, epub):
    heading = "h1" if epub else "h2"
    anchor = page_anchor(surah["start_page"], epub) if surah["starts_page"] else ""
    parts = [f'<{heading} id="s{surah["no"]}" class="surah-head">'
             f'{anchor}{esc(surah["header"])}</{heading}>']
    lines = []
    for page_start, text, width in surah["lines"]:
        anchor = page_anchor(page_start, epub) if page_start is not None else ""
        if text == BASMALA:
            if lines:
                parts.append(f'<p class="quran-text">{" ".join(lines)}</p>')
                lines.clear()
            parts.append(f'<p class="basmala">{anchor}{esc(text)}</p>')
            continue

        words = []
        for word in text.split(" "):
            if AYAH_MARKER_RE.fullmatch(word):
                if epub:
                    number = int(word[1:])
                    marker = (f'<img class="ayah-ornament" src="../images/ayah/ayah-{number:03d}.png"'
                              f' alt="{word}"/>')
                else:
                    marker = f'<span class="ayah-marker">{word}</span>'
                if words:
                    words[-1] = f'<span class="ayah-ending">{words[-1]} {marker}</span>'
                else:
                    words.append(marker)
            else:
                words.append(esc(word))
        attrs = 'class="source-line"'
        if width is not None:
            fit = min(1.0, 12.65 / (width + 0.16))
            short = " short-line" if width < 10.0 else ""
            attrs = f'class="source-line fitted{short}" style="--fit:{fit:.4f}"'
        lines.append(f'<span {attrs}>{anchor}{" ".join(words)}</span>')
    if lines:
        parts.append(f'<p class="quran-text">{" ".join(lines)}</p>')
    return '<div class="reading-column"><section class="mushaf">\n' + "\n".join(parts) + '\n</section></div>'


# ----------------------------------------------------------------------- EPUB
def build_epub(surahs, meta):
    book = OUT / "Madinah-Mushaf-DigitalKhatt.epub"
    uid = "urn:uuid:8f2b1c66-9c3a-4c2e-9a44-83158e11d479"

    manifest, spine, nav_ol, ncx_pts = [], [], [], []
    page_links = []
    chapters = {}
    manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
    manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
    manifest.append('<item id="css" href="css/style.css" media-type="text/css"/>')
    manifest.append(f'<item id="font" href="fonts/{FONT_PATH.name}" media-type="font/ttf"/>')
    manifest.append(f'<item id="font-license" href="licenses/{FONT_LICENSE.name}" media-type="text/plain" fallback="info"/>')
    manifest.append('<item id="coverpage" href="text/cover.xhtml" media-type="application/xhtml+xml"/>')
    manifest.append('<item id="info" href="text/info.xhtml" media-type="application/xhtml+xml"/>')
    manifest.append(f'<item id="cover-image" href="images/cover.png" media-type="image/png" properties="cover-image"/>')
    with zipfile.ZipFile(AYAH_IMAGES) as archive:
        ayah_images = {f"ayah-{n:03d}.png": archive.read(f"ayah-{n:03d}.png") for n in range(1, 287)}
    for name in ayah_images:
        manifest.append(f'<item id="{name[:-4]}" href="images/ayah/{name}" media-type="image/png"/>')
    spine.append('<itemref idref="coverpage"/>')
    spine.append('<itemref idref="info"/>')

    nav_ol.append(f'<li><a href="text/info.xhtml">عَنْ هَٰذَا ٱلْمُصْحَف</a></li>')
    ncx_pts.append((1, "عن هذا المصحف", "text/info.xhtml"))

    for s in surahs:
        en, ar = meta.get(s["no"], ("", ""))
        fname = f"text/s{s['no']:03d}.xhtml"
        chapters[f"OEBPS/{fname}"] = xhtml_doc("ar", f"{s['no']}. {en}", surah_markup(s, epub=True))
        manifest.append(f'<item id="s{s["no"]:03d}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="s{s["no"]:03d}"/>')
        nav_ol.append(f'<li><a href="{fname}">{esc(s["header"])} <span class="toc-en">{s["no"]}. {esc(en)} · ص{str(s["start_page"]).translate(AR_DIGITS)}</span></a></li>')
        ncx_pts.append((2, f"{s['no']}. {en} — {ar}", fname))
        page_numbers = [page for page, _, _ in s["lines"] if page is not None]
        if s["starts_page"]:
            page_numbers.insert(0, s["start_page"])
        for page in page_numbers:
            label = str(page).translate(AR_DIGITS)
            page_links.append(f'<li><a href="{fname}#page-{page}">{label}</a></li>')

    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{LANG}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{uid}</dc:identifier>
    <dc:title>{BOOK_TITLE_AR} — Mushaf Al-Madinah</dc:title>
    <dc:language>{LANG}</dc:language>
    <dc:publisher>Liquid Quran</dc:publisher>
    <dc:description>مصحف المدينة النبوية بالرسم العثماني بخطّ DigitalKhatt New Madina.</dc:description>
    <dc:source>DigitalKhatt New Madinah Mushaf</dc:source>
    <meta property="dcterms:modified">2026-11-26T00:00:00Z</meta>
    <meta name="cover" content="cover-image"/>
  </metadata>
  <manifest>
    {chr(10).join('    ' + m for m in manifest)}
  </manifest>
  <spine toc="ncx" page-progression-direction="rtl">
    {chr(10).join('    ' + m for m in spine)}
  </spine>
</package>
"""

    nav = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{LANG}" lang="{LANG}" dir="rtl">
<head><meta charset="utf-8"/><title>ٱلْفَهْرَس</title>
<link rel="stylesheet" type="text/css" href="css/style.css"/>
<style>span.toc-en {{ font-size: 0.6em; color: #777; }}</style></head>
<body>
<h1 class="title">ٱلْفَهْرَس</h1>
<nav epub:type="toc" id="toc">
<ol>
{chr(10).join('  ' + li for li in nav_ol)}
</ol>
</nav>
<nav epub:type="page-list" aria-label="صفحات مصحف المدينة" hidden="hidden">
<h2>صفحات مصحف المدينة</h2>
<ol>
{chr(10).join(page_links)}
</ol>
</nav>
</body>
</html>
"""

    ncx_points = "\n".join(
        f'    <navPoint id="np{i}" playOrder="{i}"><navLabel><text>{esc(t)}</text></navLabel><content src="{src}"/></navPoint>'
        for i, (_, t, src) in enumerate(ncx_pts, 1)
    )
    ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="{uid}"/>
    <meta name="dtb:depth" content="1"/>
  </head>
  <docTitle><text>{esc(BOOK_TITLE)}</text></docTitle>
  <navMap>
{ncx_points}
  </navMap>
</ncx>
"""

    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

    files = {
        "META-INF/container.xml": container,
        "OEBPS/content.opf": opf,
        "OEBPS/nav.xhtml": nav,
        "OEBPS/toc.ncx": ncx,
        "OEBPS/css/style.css": CSS + EPUB_MARKER_CSS,
        "OEBPS/text/cover.xhtml": cover_xhtml(),
        "OEBPS/text/info.xhtml": info_xhtml(),
    }
    files.update(chapters)
    files.update({f"OEBPS/images/ayah/{name}": png for name, png in ayah_images.items()})

    with zipfile.ZipFile(book, "w") as zf:
        zf.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
        for name, content in files.items():
            zf.writestr(name, content, zipfile.ZIP_DEFLATED)
        zf.write(FONT_PATH, f"OEBPS/fonts/{FONT_PATH.name}", zipfile.ZIP_DEFLATED)
        zf.write(FONT_LICENSE, f"OEBPS/licenses/{FONT_LICENSE.name}", zipfile.ZIP_DEFLATED)
        cover_png = BUILD / "cover.png"
        if cover_png.exists():
            zf.write(str(cover_png), "OEBPS/images/cover.png", zipfile.ZIP_DEFLATED)
    print("EPUB written:", book, f"({book.stat().st_size/1e6:.1f} MB)")
    return book


# ----------------------------------------------------------------- single HTML
def build_standalone_html(surahs):
    b64 = base64.b64encode(FONT_PATH.read_bytes()).decode()
    css = CSS.replace(f'url("../fonts/{FONT_PATH.name}")', f'url("data:font/ttf;base64,{b64}")')
    css += "\n@page { margin: 1cm; }\n"

    body = ['<div class="cover"><p class="big">ٱلْقُرْآنُ ٱلْكَرِيم</p><p class="sub">مُصْحَفُ ٱلْمَدِينَةِ ٱلنَّبَوِيَّة</p><p class="eng" dir="ltr" lang="en">Madinah Mushaf — DigitalKhatt New Madina</p></div>']
    body.extend(surah_markup(s, epub=False) for s in surahs)
    html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{BOOK_TITLE}</title>
<style>
{css}
</style>
</head>
<body>
{chr(10).join(body)}
<p class="credit" dir="ltr" lang="en">New Madinah Mushaf text and typeface from DigitalKhatt.</p>
{font_license_markup()}
</body>
</html>
"""
    out = OUT / "Mushaf.html"
    out.write_text(html, encoding="utf-8")
    print("HTML written:", out, f"({out.stat().st_size/1e6:.1f} MB)")


def main():
    OUT.mkdir(exist_ok=True)
    pages = load_pages()
    meta = load_surah_meta()
    surahs = split_surahs(pages, load_line_widths(pages))
    print(f"pages: {len(pages)}, surahs: {len(surahs)}")
    build_epub(surahs, meta)
    build_standalone_html(surahs)


if __name__ == "__main__":
    main()
