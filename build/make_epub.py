#!/usr/bin/env python3
"""Build the Madinah Mushaf HTML + EPUB using DigitalKhatt Madina Quranic font.

Sources:
  - build/madina_pages.json        : 604-page Madinah mushaf text (digitalkhatt.org official text)
  - data/digitalkhatt.otf          : DigitalKhatt Madina Quranic font
  - data/UthmanicHafs_v2-0 data/hafsData_v2-0.json : surah name metadata (KFGQPC)

Outputs:
  - output/Madinah-Mushaf-DigitalKhatt.epub
  - output/Mushaf.html (standalone, font embedded as base64)
"""
import base64
import io
import json
import os
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DATA = ROOT / "data"
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)

FONT_PATH = DATA / "digitalkhatt.otf"
PAGES_JSON = BUILD / "madina_pages.json"
HAFS_JSON = DATA / "UthmanicHafs_v2-0 data" / "hafsData_v2-0.json"

AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

FONT_FAMILY = "DigitalKhatt Madina Quranic"
BOOK_TITLE_AR = "ٱلْمُصْحَفُ ٱلشَّرِيف"
BOOK_TITLE = "Mushaf Al-Madinah — DigitalKhatt Madina"
LANG = "ar"

SURAH_RE = re.compile(r"^سُورَةُ")


def load_pages():
    with io.open(PAGES_JSON, encoding="utf-8") as fh:
        pages = json.load(fh)
    pages = [[ln.strip() for ln in pg if ln.strip()] for pg in pages]
    return pages


def load_surah_meta():
    """sura_no -> (english name, arabic name) from KFGQPC data."""
    with io.open(HAFS_JSON, encoding="utf-8-sig") as fh:
        rows = json.load(fh)
    meta = {}
    for r in rows:
        meta.setdefault(r["sura_no"], (r["sura_name_en"], r["sura_name_ar"]))
    return meta


def split_surahs(pages):
    """Return list of dicts: no, header, start_page, lines=[(page_no, text)]."""
    surahs = []
    cur = None
    for pno, pg in enumerate(pages, 1):
        for ln in pg:
            if SURAH_RE.match(ln):
                cur = {
                    "no": len(surahs) + 1,
                    "header": ln,
                    "start_page": pno,
                    "lines": [],
                }
                surahs.append(cur)
            elif cur is not None:
                cur["lines"].append((pno, ln))
            else:
                # text before the first header (should not happen)
                raise SystemExit(f"unexpected text before first surah: {ln!r}")
    assert len(surahs) == 114, f"expected 114 surahs, got {len(surahs)}"
    return surahs


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --------------------------------------------------------------------------- CSS
CSS = """
@font-face {
  font-family: "%(family)s";
  font-weight: normal;
  font-style: normal;
  src: url("../fonts/digitalkhatt.otf");
}
body {
  font-family: "%(family)s", serif;
  margin: 0;
  padding: 0.5em 0.6em;
  line-height: 2;
}
h1.title {
  text-align: center;
  font-weight: normal;
  font-size: 1.6em;
  margin: 2em 0 0.4em 0;
}
p.subtitle { text-align: center; font-size: 0.85em; margin: 0.2em 0 2em 0; color: #555; }
p.surah-head {
  text-align: center;
  font-size: 1.25em;
  margin: 1.1em 0 0.7em 0;
  font-weight: normal;
}
p.line {
  text-align: justify;
  text-align-last: center;
  margin: 0.25em 0;
}
p.page-num {
  text-align: center;
  font-size: 0.62em;
  color: #6a7a5a;
  margin: 1.2em 0 0.4em 0;
}
p.credit { text-align: center; font-size: 0.7em; color: #666; }
hr.sep { border: 0; border-top: 1px solid #ccc; margin: 2.2em 15%%; }
.cover { text-align: center; margin-top: 30%%; }
.cover .big { font-size: 2.4em; }
.cover .sub { font-size: 1.0em; margin-top: 1.5em; color: #444; }
.cover .eng { font-size: 0.7em; color: #777; margin-top: 2.5em; }
""" % {"family": FONT_FAMILY}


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
  <p class="sub">طَرْحُ DigitalKhatt ٱلْمَدِينَة</p>
  <p class="eng">Madinah Mushaf &#8212; DigitalKhatt Madina Quranic typeface</p>
</div>
"""
    return xhtml_doc("ar", "ٱلْقُرْآنُ ٱلْكَرِيم", body)


def info_xhtml():
    body = """
<h1 class="title">عَنْ هَٰذَا ٱلْمُصْحَف</h1>
<p class="line">نَصُّ مُصْحَفِ ٱلْمَدِينَةِ ٱلنَّبَوِيَّةِ بِرَسْمِ عُثْمَانِ، وَرَقْمِ ٱلْآيَاتِ وَٱلصَّفْحَاتِ وَٱلْأَجْزَاءِ كَمَا فِي مُصْحَفِ مَدِينَةِ ٱلرَّسُولِ صَلَّى ٱللَّهُ عَلَيْهِ وَسَلَّمَ (٦٠٤ صَفْحَاتٍ).</p>
<p class="line">يُعْرَضُ ٱلنَّصُّ بِخَطِّ DigitalKhatt Madina Quranic، وَهُوَ خَطٌّ رَقْمِيٌّ مُوَلَّدٌ مِنْ خَطِّ مُصْحَفِ ٱلْمَدِينَةِ بِتَقْنِيَةِ OpenType.</p>
<hr class="sep"/>
<p class="line">نَصُّ ٱلْمُصْحَف: ٱلْنَصُّ ٱلرَّسْمِيُّ ٱلرَّسْمِيُّ لِمَشْرُوعِ DigitalKhatt (digitalkhatt.org)، مُطَابِقٌ لِمُصْحَفِ ٱلْمَدِينَةِ.</p>
<p class="line">ٱلْخَطُّ: DigitalKhatt Madina Quranic &#8212; ٱلرِّخْصَةُ: SIL Open Font License 1.1.</p>
<p class="credit" dir="ltr">Madinah Mushaf text &amp; DigitalKhatt Madina Quranic font &#8212; digitalkhatt.org</p>
"""
    return xhtml_doc("ar", "عن هذا المصحف", body)


def surah_xhtml(s, meta):
    en, ar = meta.get(s["no"], ("", ""))
    head = f'<p class="surah-head">{esc(s["header"])}</p>'
    parts = [head]
    prev_page = None
    for pno, ln in s["lines"]:
        if prev_page is not None and pno != prev_page:
            parts.append(f'<p class="page-num">ص {str(prev_page).translate(AR_DIGITS)}</p>')
        parts.append(f'<p class="line">{esc(ln)}</p>')
        prev_page = pno
    if prev_page is not None:
        parts.append(f'<p class="page-num">ص {str(prev_page).translate(AR_DIGITS)}</p>')
    title = f"{s['no']}. {en}"
    return title, xhtml_doc("ar", title, "\n".join(parts))


# ----------------------------------------------------------------------- EPUB
def build_epub(surahs, meta):
    book = OUT / "Madinah-Mushaf-DigitalKhatt.epub"
    uid = "urn:uuid:8f2b1c66-9c3a-4c2e-9a44-83158e11d479"

    manifest, spine, nav_ol, ncx_pts = [], [], [], []
    manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
    manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
    manifest.append('<item id="css" href="css/style.css" media-type="text/css"/>')
    manifest.append('<item id="font" href="fonts/digitalkhatt.otf" media-type="font/otf"/>')
    manifest.append('<item id="coverpage" href="text/cover.xhtml" media-type="application/xhtml+xml"/>')
    manifest.append('<item id="info" href="text/info.xhtml" media-type="application/xhtml+xml"/>')
    manifest.append(f'<item id="cover-image" href="images/cover.png" media-type="image/png" properties="cover-image"/>')
    spine.append('<itemref idref="coverpage"/>')
    spine.append('<itemref idref="info"/>')

    nav_ol.append(f'<li><a href="text/info.xhtml">عَنْ هَٰذَا ٱلْمُصْحَف</a></li>')
    ncx_pts.append((1, "عن هذا المصحف", "text/info.xhtml"))

    for s in surahs:
        en, ar = meta.get(s["no"], ("", ""))
        fname = f"text/s{s['no']:03d}.xhtml"
        title, doc = surah_xhtml(s, meta)
        manifest.append(f'<item id="s{s["no"]:03d}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="s{s["no"]:03d}"/>')
        nav_ol.append(f'<li><a href="{fname}">{esc(s["header"])} <span class="toc-en">{s["no"]}. {esc(en)} · ص{str(s["start_page"]).translate(AR_DIGITS)}</span></a></li>')
        ncx_pts.append((2, f"{s['no']}. {en} — {ar}", fname))

    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{LANG}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{uid}</dc:identifier>
    <dc:title>{BOOK_TITLE_AR} — Mushaf Al-Madinah</dc:title>
    <dc:language>{LANG}</dc:language>
    <dc:creator>مصحف المدينة النبوية</dc:creator>
    <dc:publisher>DigitalKhatt</dc:publisher>
    <dc:description>ٱلْقُرْآنُ ٱلْكَرِيمُ بِٱلرَّسْمِ ٱلْعُثْمَانِيِّ لِمُصْحَفِ ٱلْمَدِينَةِ (٦٠٤ صَفْحَةً)، بِخَطِّ DigitalKhatt Madina Quranic.</dc:description>
    <dc:rights>Quran text: digitalkhatt.org Madina text. Typeface: DigitalKhatt Madina Quranic, SIL OFL 1.1.</dc:rights>
    <meta property="dcterms:modified">2026-11-26T00:00:00Z</meta>
    <meta name="cover" content="cover-image"/>
  </metadata>
  <manifest>
    {chr(10).join('    ' + m for m in manifest)}
  </manifest>
  <spine toc="ncx">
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
        "OEBPS/css/style.css": CSS.replace('url("../fonts/digitalkhatt.otf")', 'url("../fonts/digitalkhatt.otf")'),
        "OEBPS/text/cover.xhtml": cover_xhtml(),
        "OEBPS/text/info.xhtml": info_xhtml(),
    }
    for s in surahs:
        _, doc = surah_xhtml(s, meta)
        files[f"OEBPS/text/s{s['no']:03d}.xhtml"] = doc

    with zipfile.ZipFile(book, "w") as zf:
        zf.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
        for name, content in files.items():
            zf.writestr(name, content, zipfile.ZIP_DEFLATED)
        zf.write(str(FONT_PATH), "OEBPS/fonts/digitalkhatt.otf", zipfile.ZIP_DEFLATED)
        cover_png = BUILD / "cover.png"
        if cover_png.exists():
            zf.write(str(cover_png), "OEBPS/images/cover.png", zipfile.ZIP_DEFLATED)
    print("EPUB written:", book, f"({book.stat().st_size/1e6:.1f} MB)")
    return book


# ----------------------------------------------------------------- single HTML
def build_standalone_html(surahs, meta):
    b64 = base64.b64encode(FONT_PATH.read_bytes()).decode()
    css = CSS.replace('url("../fonts/digitalkhatt.otf")', f'url("data:font/otf;base64,{b64}")')
    css += "\n@page { margin: 1cm; }\n@media print { p.page-num { break-before: auto; } }\n"

    body = ['<div class="cover"><p class="big">ٱلْقُرْآنُ ٱلْكَرِيم</p><p class="sub">مُصْحَفُ ٱلْمَدِينَةِ ٱلنَّبَوِيَّة</p><p class="eng">Madinah Mushaf — DigitalKhatt Madina Quranic typeface</p></div>']
    for s in surahs:
        en, _ = meta.get(s["no"], ("", ""))
        body.append(f'<h2 id="s{s["no"]}" class="surah-head">{esc(s["header"])}</h2>')
        prev_page = None
        for pno, ln in s["lines"]:
            if prev_page is not None and pno != prev_page:
                body.append(f'<p class="page-num">ص {str(prev_page).translate(AR_DIGITS)}</p>')
            body.append(f'<p class="line">{esc(ln)}</p>')
            prev_page = pno
        if prev_page is not None:
            body.append(f'<p class="page-num">ص {str(prev_page).translate(AR_DIGITS)}</p>')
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
<p class="credit">Text: digitalkhatt.org Madina mushaf text · Font: DigitalKhatt Madina Quranic (SIL OFL 1.1)</p>
</body>
</html>
"""
    out = OUT / "Mushaf.html"
    out.write_text(html, encoding="utf-8")
    print("HTML written:", out, f"({out.stat().st_size/1e6:.1f} MB)")


def main():
    pages = load_pages()
    meta = load_surah_meta()
    surahs = split_surahs(pages)
    print(f"pages: {len(pages)}, surahs: {len(surahs)}")
    build_epub(surahs, meta)
    build_standalone_html(surahs, meta)


if __name__ == "__main__":
    main()
