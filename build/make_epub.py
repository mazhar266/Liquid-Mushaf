#!/usr/bin/env python3
"""Build the Madinah Mushaf HTML and EPUB using DigitalKhatt New Madina.

Sources:
  - build/madina_pages.json        : 604-page Madinah mushaf text (digitalkhatt.org official text)
  - data/LiquidMushafWide.ttf          : widened DigitalKhatt New Madina reading font
  - data/New-Madina-OFL.txt           : font copyright and license
  - data/UthmanicHafs_v2-0 data/hafsData_v2-0.json : surah name metadata (KFGQPC)

Outputs:
  - output/Madinah-Mushaf-DigitalKhatt.epub
  - output/Mushaf.html (standalone, font embedded as base64)
"""
import argparse
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

from tajweed import ink_word_codes, iter_colored_words, load_tajweed, source_digest

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DATA = ROOT / "data"
OUT = ROOT / "output"

FONT_PATH = DATA / "DigitalKhattNewMadina-VF.ttf"
READING_FONT = DATA / "LiquidMushafWide.ttf"
KOBO_READING_FONT = DATA / "compatibility" / "LiquidMushafRegular.ttf"
KOBO_FONT_SHA256 = "b46cbae4d9c08902c2f03feb2ccb6512a793f1151de53b091dabdf865d4d8aee"
WORD_WIDTH_FACTOR = 1.06
FONT_LICENSE = DATA / "New-Madina-OFL.txt"
PAGES_JSON = BUILD / "madina_pages.json"
AYAH_IMAGES = BUILD / "ayah_markers.zip"
INK_FONT = BUILD / "tajweed_ink.ttf"
HAFS_JSON = DATA / "UthmanicHafs_v2-0 data" / "hafsData_v2-0.json"

AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

FONT_FAMILY = "Liquid Mushaf Wide"
BOOK_TITLE_AR = "ٱلْمُصْحَفُ ٱلشَّرِيف"
BOOK_TITLE = "Mushaf Al-Madinah — DigitalKhatt Madina"
LANG = "ar"

SURAH_RE = re.compile(r"^سُورَةُ")
BASMALA = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"
AYAH_MARKER_RE = re.compile(r"۝[٠-٩]+")


def load_pages():
    with io.open(PAGES_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def load_surah_meta():
    """sura_no -> (english name, arabic name) from KFGQPC data."""
    with io.open(HAFS_JSON, encoding="utf-8-sig") as fh:
        rows = json.load(fh)
    meta = {}
    for r in rows:
        meta.setdefault(r["sura_no"], (r["sura_name_en"], r["sura_name_ar"]))
    return meta


def split_surahs(pages, tajweed=None):
    """Keep each source page start attached to its first heading or text line."""
    surahs = []
    cur = None
    for pno, pg in enumerate(pages, 1):
        for line_index, ln in enumerate(pg):
            runs = tajweed.pages[pno - 1][line_index] if tajweed else ()
            if SURAH_RE.match(ln):
                cur = {
                    "no": len(surahs) + 1,
                    "header": ln,
                    "header_runs": runs,
                    "start_page": pno,
                    "starts_page": line_index == 0,
                    "lines": [],
                }
                surahs.append(cur)
            elif cur is not None:
                cur["lines"].append((pno if line_index == 0 else None, ln, runs))
            else:
                # text before the first header (should not happen)
                raise SystemExit(f"unexpected text before first surah: {ln!r}")
    if len(surahs) != 114:
        raise ValueError(f"expected 114 surahs, got {len(surahs)}")
    return surahs


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def colored_word(word, runs, codes):
    """Keep native colored Unicode for selection, accessibility and reader fallback."""
    if not runs:
        # Separate shaped words with real, justifiable spaces. Some readers
        # leave one large margin when a whole Arabic run shares a text node.
        return f"<span>{esc(word)}</span>"
    parts = []
    cursor = 0
    for left, right, color in runs:
        parts.append(esc(word[cursor:left]))
        parts.append(f'<span class="tj-{color}">{esc(word[left:right])}</span>')
        cursor = right
    parts.append(esc(word[cursor:]))
    if codes is None:
        return '<span>' + "".join(parts) + '</span>'
    ink = chr(codes[word, runs])
    return ('<span class="tj-word"><span class="tj-native"><span class="tj-text">' + "".join(parts)
            + f'</span></span><span class="tj-ink" dir="ltr" aria-hidden="true" data-ink="{ink}"></span></span>')


def palette_css(tajweed, paint=True):
    if not tajweed:
        return ""
    rules = "\n".join(f".tj-{name} {{ color: {color}; }}" for name, color in tajweed.palette.items())
    if not paint:
        return "\n" + rules + "\n"
    return "\n" + rules + """
@font-face {
  font-family: "Liquid Quran Tajweed Ink";
  src: url("../fonts/tajweed_ink.ttf") format("truetype");
}
.tj-ink { display: none; }
/* This face gives ASCII zero a 12em advance. The two clips follow its
   measured width, so a reader that drops embedded fonts shows native Arabic. */
@supports font-tech(color-COLRv0) and (clip-path: inset(0 max(0px, 1ch) 0 0)) {
  .tj-word { position: relative; display: inline-block; }
  .tj-native, .tj-ink { font-family: "Liquid Quran Tajweed Ink", serif; }
  .tj-native {
    display: inline-block;
    clip-path: inset(-3em max(-2em, calc(8ch - 16em)) -3em -2em);
  }
  .tj-text { font-family: "%(family)s", serif; }
  .tj-ink {
    display: block; position: absolute; inset: 0;
    text-align: left; text-align-last: left;
    clip-path: inset(-3em max(-2em, calc(100% + 5em - 2ch)) -3em -2em);
    pointer-events: none; user-select: none;
  }
  .tj-ink::before { content: attr(data-ink); }
}
""".replace("%(family)s", FONT_FAMILY)


def load_ink_font(pages, tajweed, codes):
    font = INK_FONT.read_bytes()
    metadata = json.loads(INK_FONT.with_suffix(".json").read_text(encoding="utf-8"))
    expected = {"sourceSha256": source_digest(pages),
                "annotationSha256": source_digest([tajweed.palette, tajweed.pages]),
                "baseFontSha256": hashlib.sha256(READING_FONT.read_bytes()).hexdigest(),
                "inkSha256": hashlib.sha256(font).hexdigest(), "wordCount": len(codes)}
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise ValueError("The tajweed paint font is out of date. Run build/make_tajweed_ink.py.")
    return font


# --------------------------------------------------------------------------- CSS
CSS = """
@font-face {
  font-family: "%(family)s";
  font-weight: normal;
  font-style: normal;
  src: url("../fonts/%(filename)s") format("truetype");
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
  /* Leave room for Quranic marks above and below adjacent lines as the text reflows. */
  line-height: 2;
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
  text-justify: inter-word;
  hyphens: none;
  container-type: inline-size;
  overflow-x: clip;
}
.ayah-ending, .ayah-marker { white-space: nowrap; }
@container (max-width: 7em) {
  .ayah-ending { white-space: normal; }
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
""" % {"family": FONT_FAMILY, "filename": READING_FONT.name}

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


def reader_css(profile):
    if profile == "modern":
        return CSS
    # Let the reader control size, leading, margins, and theme. Kindle expects
    # the primary face on body. The Kobo experiment also names it on the text.
    return f"""
@font-face {{
  font-family: "{FONT_FAMILY}";
  src: url("../fonts/{READING_FONT.name}") format("truetype");
  font-weight: normal;
  font-style: normal;
}}
body {{ font-family: "{FONT_FAMILY}", serif; }}
.quran-text {{ text-align: justify; text-indent: 0; margin: 0; }}
.surah-head, .basmala, .title, .cover {{ text-align: center; font-weight: normal; }}
""" + (f'.quran-text, .surah-head, .basmala, .mushaf span {{ font-family: "{FONT_FAMILY}", serif; }}\n'
       if profile in ("compatible", "kobo") else "")


def sample_font_css(filename, inherited=False):
    rules = ["body { line-height: 2; }",
             "h1, h2 { font-weight: normal; }",
             "p { margin: 0 0 1em; text-align: start; }"]
    if filename:
        fmt = "opentype" if filename.endswith(".otf") else "truetype"
        rules.insert(0, '@font-face { font-family: "Sample Face"; '
                     f'src: url("../fonts/{filename}") format("{fmt}"); '
                     'font-style: normal; font-weight: normal; }')
        target = "body" if inherited else "body, h1, h2, p, .ayah, .koboSpan"
        rules.append(f'{target} {{ font-family: "Sample Face", serif; }}')
    return "\n".join(rules) + "\n"


# ------------------------------------------------------------------ XHTML parts
def xhtml_doc(lang_dir, title, body, *, explicit_body_direction=False):
    body_direction = ' dir="rtl"' if explicit_body_direction else ''
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{lang_dir}" lang="{lang_dir}" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <title>{esc(title)}</title>
  <link rel="stylesheet" type="text/css" href="../css/style.css"/>
</head>
<body{body_direction}>
{body}
</body>
</html>
"""


def cover_xhtml(tajweed=None):
    body = """
<div class="cover">
  <p class="big">ٱلْقُرْآنُ ٱلْكَرِيم</p>
  <p class="sub">مُصْحَفُ ٱلْمَدِينَةِ ٱلنَّبَوِيَّة</p>
  <p class="eng" dir="ltr" lang="en">Madinah Mushaf &#8212; DigitalKhatt New Madina</p>
</div>
"""
    if tajweed:
        body = body.replace("</div>", '<p class="sub">طبعة التجويد الملوّن</p>\n</div>')
    return xhtml_doc("ar", "ٱلْقُرْآنُ ٱلْكَرِيم", body)


def font_license_markup(font_name=FONT_FAMILY):
    lines = FONT_LICENSE.read_text(encoding="utf-8").splitlines()
    license_text = esc("\n".join(line.rstrip() for line in lines))
    return ('<details class="font-license" dir="ltr" lang="en">'
            '<summary>Font license and credits</summary>'
            f'<p>{font_name} is derived from DigitalKhatt New Madina by Amine Anane and Tarteel Inc.</p>'
            f'<pre style="white-space: pre-wrap">{license_text}</pre></details>')


def info_xhtml(profile="modern", font_name=FONT_FAMILY):
    body = """
<h1 class="title">عن هذا المصحف</h1>
<p>يعرض هذا الكتاب نصّ مصحف المدينة النبوية بالرسم العثماني بخطّ DigitalKhatt.
يمكنك تغيير حجم الخطّ في تطبيق القراءة، والانتقال من الفهرس إلى أيّ سورة أو صفحة من صفحات المصحف الأصلية.</p>
<hr class="sep"/>
<p class="credit" dir="ltr" lang="en">Text and typeface from DigitalKhatt. Surah names from the King Fahd Glorious Qur’an Printing Complex.</p>
<p class="credit" dir="ltr" lang="en">DigitalKhatt New Madina is distributed under the SIL Open Font License, Version 1.1.</p>
"""
    if profile != "modern":
        body += """
<p>لرؤية الخطّ المضمّن اختر خطّ الناشر أو الخطّ الافتراضي للمستند من إعدادات القراءة.</p>
<p dir="ltr" lang="en">Select Publisher Font or Document Default in the reader.
"""
        if font_name == FONT_FAMILY:
            body += "Compare the vowel marks and letterforms with the desktop reference before using this test edition."
        body = body.rstrip() + "</p>\n"
    return xhtml_doc("ar", "عن هذا المصحف", body + font_license_markup(font_name))


def page_anchor(page, epub):
    label = str(page).translate(AR_DIGITS)
    epub_type = ' epub:type="pagebreak"' if epub else ''
    return (f'<span id="page-{page}" class="pagebreak"{epub_type} role="doc-pagebreak"'
            f' aria-label="صفحة {label}" title="{label}"></span>')


def surah_markup(surah, epub, codes=None):
    heading = "h1" if epub else "h2"
    anchor = page_anchor(surah["start_page"], epub) if surah["starts_page"] else ""
    header = " ".join(colored_word(word, pattern, codes)
                      for word, pattern in iter_colored_words(surah["header"], surah["header_runs"]))
    parts = [f'<{heading} id="s{surah["no"]}" class="surah-head">'
             f'{anchor}{header}</{heading}>']
    paragraph = []
    for page_start, text, runs in surah["lines"]:
        anchor = page_anchor(page_start, epub) if page_start is not None else ""
        if text == BASMALA:
            if paragraph:
                parts.append(f'<p class="quran-text">{" ".join(paragraph)}</p>')
                paragraph.clear()
            marked = " ".join(colored_word(word, pattern, codes)
                              for word, pattern in iter_colored_words(text, runs))
            parts.append(f'<p class="basmala">{anchor}{marked}</p>')
            continue

        # A printed line or page can begin with the preceding word's ornament.
        for word, pattern in iter_colored_words(text, runs):
            if AYAH_MARKER_RE.fullmatch(word):
                if epub:
                    number = int(word[1:])
                    marker = (f'<img class="ayah-ornament" src="../images/ayah/ayah-{number:03d}.png"'
                              f' alt="{word}"/>')
                else:
                    marker = f'<span class="ayah-marker">{word}</span>'
                marker = anchor + marker
                if paragraph:
                    paragraph[-1] = f'<span class="ayah-ending">{paragraph[-1]} {marker}</span>'
                else:
                    paragraph.append(marker)
            else:
                paragraph.append(anchor + colored_word(word, pattern, codes))
            anchor = ""
    if paragraph:
        parts.append(f'<p class="quran-text">{" ".join(paragraph)}</p>')
    return '<div class="reading-column"><section class="mushaf">\n' + "\n".join(parts) + '\n</section></div>'


def kobo_surah_markup(surah):
    # Match the C fixture's heading, flowing ayah spans and native ornaments.
    number = surah["no"]
    anchor = page_anchor(surah["start_page"], epub=True) if surah["starts_page"] else ""
    parts = [f'<h2 class="surah-head">{anchor}{esc(surah["header"])}</h2>']
    lines = surah["lines"]
    if lines and lines[0][1] == BASMALA:
        page = lines[0][0]
        anchor = page_anchor(page, epub=True) if page is not None else ""
        parts.append(f'<p class="basmala">{anchor}{BASMALA}</p>')
        lines = lines[1:]

    text = " ".join((page_anchor(page, epub=True) if page is not None else "") + esc(line)
                    for page, line, _ in lines)
    verses = []
    start = 0
    for verse, marker in enumerate(AYAH_MARKER_RE.finditer(text), 1):
        end = marker.end()
        if int(marker[0][1:]) != verse or text[end:end + 1] not in ("", " "):
            raise ValueError(f"Invalid ayah ending at {number}:{verse}")
        verses.append(f'<span class="ayah" id="s{number:03d}v{verse:03d}">{text[start:end]}</span>')
        start = end + 1
    if start != len(text) + 1:
        raise ValueError(f"Incomplete ayah text in surah {number}")
    parts.append(f'<p class="quran-text">{" ".join(verses)}</p>')
    return '<section class="mushaf">' + "".join(parts) + '</section>'


# ----------------------------------------------------------------------- EPUB
def profile_epub_path(profile, tajweed):
    suffix = "-Tajweed" if tajweed else ""
    return OUT / "compatibility" / profile / f"Liquid-Mushaf-{profile}{suffix}.epub"


def build_epub(surahs, meta, tajweed=None, codes=None, ink_font=None, *,
               profile="modern", destination=None, kepub=False):
    suffix = "-Tajweed" if tajweed else ""
    if destination is not None:
        book = destination
    elif profile == "modern":
        book = OUT / f"Madinah-Mushaf-DigitalKhatt{suffix}.epub"
    else:
        book = profile_epub_path(profile, tajweed)
    kobo_static = profile == "kobo" and not tajweed
    reading_font = KOBO_READING_FONT if kobo_static else READING_FONT
    font_bytes = reading_font.read_bytes()
    if kobo_static and hashlib.sha256(font_bytes).hexdigest() != KOBO_FONT_SHA256:
        raise ValueError(f"{reading_font.name} differs from the Kobo C reference font")
    if kobo_static:
        css = sample_font_css(reading_font.name)
        # Kobo can override paragraph spacing. Let the verse spans use the font's native leading.
        css += "\n.quran-text .ayah, .quran-text .koboSpan { line-height: normal; }\n"
    else:
        css = reader_css(profile) + EPUB_MARKER_CSS + palette_css(tajweed, ink_font is not None)
    book.parent.mkdir(parents=True, exist_ok=True)
    uid = ("urn:uuid:7e500d27-f500-4562-a324-c64e08f4f29b" if tajweed
           else "urn:uuid:8f2b1c66-9c3a-4c2e-9a44-83158e11d479")
    title = f"{BOOK_TITLE_AR} — Mushaf Al-Madinah"
    if tajweed:
        title += " — التجويد الملوّن (Tajweed)"
    if profile != "modern":
        label = f"{profile.title()} {'KEPUB' if kepub else 'EPUB'}"
        if kobo_static:
            label += " · New Madina"
        title += f" — {label}"
        uid = uuid5(NAMESPACE_URL, f"https://github.com/mazhar266/Liquid-Mushaf/{label}/{suffix or 'mono'}").urn

    manifest, spine, nav_ol, ncx_pts = [], [], [], []
    page_links = []
    chapters = {}
    manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
    manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
    manifest.append('<item id="css" href="css/style.css" media-type="text/css"/>')
    manifest.append(f'<item id="font" href="fonts/{reading_font.name}" media-type="font/ttf"/>')
    if ink_font is not None:
        manifest.append('<item id="tajweed-ink" href="fonts/tajweed_ink.ttf" media-type="font/ttf"/>')
    manifest.append(f'<item id="font-license" href="licenses/{FONT_LICENSE.name}" media-type="text/plain" fallback="info"/>')
    manifest.append('<item id="coverpage" href="text/cover.xhtml" media-type="application/xhtml+xml"/>')
    manifest.append('<item id="info" href="text/info.xhtml" media-type="application/xhtml+xml"/>')
    manifest.append(f'<item id="cover-image" href="images/cover.png" media-type="image/png" properties="cover-image"/>')
    ayah_images = {}
    if not kobo_static:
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
        body = kobo_surah_markup(s) if kobo_static else surah_markup(s, epub=True, codes=codes)
        chapters[f"OEBPS/{fname}"] = xhtml_doc("ar", f"{s['no']}. {en}", body, explicit_body_direction=kobo_static)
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

    modified = "2026-11-26T00:00:00Z" if profile == "modern" else "2026-11-27T00:00:00Z"
    if kobo_static:
        modified = "2026-12-01T20:59:09Z"
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{LANG}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{uid}</dc:identifier>
    <dc:title>{title}</dc:title>
    <dc:language>{LANG}</dc:language>
    <dc:publisher>Liquid Quran</dc:publisher>
    <dc:description>مصحف المدينة النبوية بالرسم العثماني بخطّ DigitalKhatt New Madina.</dc:description>
    <dc:source>DigitalKhatt New Madinah Mushaf</dc:source>
    <meta property="dcterms:modified">{modified}</meta>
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
  <docTitle><text>{esc(BOOK_TITLE)}{" — Tajweed" if tajweed else ""}</text></docTitle>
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
        "OEBPS/css/style.css": css,
        "OEBPS/text/cover.xhtml": cover_xhtml(tajweed),
        "OEBPS/text/info.xhtml": info_xhtml(profile, "Liquid Mushaf Regular" if kobo_static else FONT_FAMILY),
    }
    files.update(chapters)
    if ink_font is not None:
        files["OEBPS/fonts/tajweed_ink.ttf"] = ink_font
    files.update({f"OEBPS/images/ayah/{name}": png for name, png in ayah_images.items()})

    with zipfile.ZipFile(book, "w") as zf:
        zf.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
        for name, content in files.items():
            zf.writestr(name, content, zipfile.ZIP_DEFLATED)
        zf.writestr(f"OEBPS/fonts/{reading_font.name}", font_bytes, zipfile.ZIP_DEFLATED)
        zf.write(FONT_LICENSE, f"OEBPS/licenses/{FONT_LICENSE.name}", zipfile.ZIP_DEFLATED)
        cover_png = BUILD / "cover.png"
        if cover_png.exists():
            zf.write(str(cover_png), "OEBPS/images/cover.png", zipfile.ZIP_DEFLATED)
    print("EPUB written:", book, f"({book.stat().st_size/1e6:.1f} MB)")
    return book


# ----------------------------------------------------------------- single HTML
def build_standalone_html(surahs, tajweed=None, codes=None, ink_font=None):
    b64 = base64.b64encode(READING_FONT.read_bytes()).decode()
    css = CSS.replace(f'url("../fonts/{READING_FONT.name}")', f'url("data:font/ttf;base64,{b64}")')
    css += "\n@page { margin: 1cm; }\n"
    css += palette_css(tajweed)
    if tajweed:
        encoded = base64.b64encode(ink_font).decode("ascii")
        css = css.replace('../fonts/tajweed_ink.ttf', f'data:font/ttf;base64,{encoded}')

    body = ['<div class="cover"><p class="big">ٱلْقُرْآنُ ٱلْكَرِيم</p><p class="sub">مُصْحَفُ ٱلْمَدِينَةِ ٱلنَّبَوِيَّة</p><p class="eng" dir="ltr" lang="en">Madinah Mushaf — DigitalKhatt New Madina</p></div>']
    if tajweed:
        body[0] = body[0].replace("</div>", '<p class="sub">طبعة التجويد الملوّن</p></div>')
    body.extend(surah_markup(s, epub=False, codes=codes) for s in surahs)
    html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{BOOK_TITLE}{" — Tajweed" if tajweed else ""}</title>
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
    out = OUT / ("Mushaf-Tajweed.html" if tajweed else "Mushaf.html")
    out.write_text(html, encoding="utf-8")
    print("HTML written:", out, f"({out.stat().st_size/1e6:.1f} MB)")


def main():
    parser = argparse.ArgumentParser(description="Build the reflowable Madinah Mushaf.")
    parser.add_argument("--tajweed", action="store_true", help="build the separate DigitalKhatt tajweed color edition")
    parser.add_argument("--profile", choices=("modern", "compatible", "kobo", "kindle", "test"), default="modern",
                        help="modern builds the release; other profiles write local compatibility editions")
    parser.add_argument("--kepubify", type=Path, help="kepubify executable for the kobo and test profiles")
    args = parser.parse_args()
    if args.kepubify and args.profile not in ("kobo", "test"):
        parser.error("--kepubify applies to the kobo and test profiles")
    if args.profile == "test":
        if args.tajweed:
            parser.error("the controlled font suite uses identical monochrome text in every test")
        from make_compatibility_tests import build_suite
        build_suite(kepubify=args.kepubify)
        return
    OUT.mkdir(exist_ok=True)
    pages = load_pages()
    meta = load_surah_meta()
    tajweed = load_tajweed(pages) if args.tajweed else None
    codes = ink_word_codes(pages, tajweed) if tajweed and args.profile == "modern" else None
    ink_font = load_ink_font(pages, tajweed, codes) if codes else None
    surahs = split_surahs(pages, tajweed)
    print(f"pages: {len(pages)}, surahs: {len(surahs)}")
    if args.profile == "modern":
        build_epub(surahs, meta, tajweed, codes, ink_font)
        build_standalone_html(surahs, tajweed, codes, ink_font)
        return

    if args.profile == "kobo":
        from kobo_convert import convert_kepub
        book = profile_epub_path(args.profile, tajweed)
        kepub = book.with_suffix(".kepub.epub")
        book.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=book.parent) as staging:
            scratch = Path(staging)
            source = scratch / book.name
            build_epub(surahs, meta, tajweed, profile="kobo", destination=source, kepub=True)
            converted = convert_kepub(source, scratch / kepub.name, executable=args.kepubify)
            build_epub(surahs, meta, tajweed, profile="kobo", destination=source)
            source.replace(book)
            converted.replace(kepub)
        print("Kobo books written:", book, kepub)
    else:
        build_epub(surahs, meta, tajweed, profile=args.profile)


if __name__ == "__main__":
    main()
