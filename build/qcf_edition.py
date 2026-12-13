"""Shared text and styling for the KFGQPC edition note."""

from qcf_pdf import ABOUT_LABEL, EDITION


ABOUT_AR = "التعريف بهذه الطبعة"
PREPARER = "Mazhar Ibn Nasir Ibn Naim"
PREPARER_AR = "مظهر بن ناصر بن نعيم"
EDITION_LINE = f"Digital Edition {EDITION.removeprefix('v')} · 2026"
ABOUT_CSS = """
.about { text-align: center; font-family: serif; margin: 0 auto; max-width: 34em; line-height: 1.3; }
.about h1, .about h2, .about p { font-weight: normal; text-align: center; text-indent: 0; margin: 0; }
.about h1 { font-size: 1.85em; }
.about h2 { font-size: 1.32em; }
.about .arabic { font-family: "KFGQPC Hafs", serif; font-size: 1.45em; line-height: 1.5; }
.about .section { margin-top: 1em; break-inside: avoid; }
.about .label { font-family: sans-serif; font-size: 0.81em; font-weight: bold; margin-bottom: 0.28em; }
.about .name { font-size: 1.2em; }
.about .small { font-size: 0.92em; }
.about .prayer { font-size: 0.94em; font-style: italic; margin: 0.72em auto 0; max-width: 26em; }
.about .notes { margin-top: 1.15em; font-size: 0.77em; font-family: sans-serif; line-height: 1.45; }
.about .rule { width: 3.2em; margin: 0.7em auto; border-top: 0.06em solid; }
"""


def about_markup(*, epub):
    technical = ("Hafs Uthmanic Data 2.0 and KFGQPC Hafs Uthmanic Script 2.2."
                 if epub else "QCF v4 Hafs font by Ahmad ElGharib.<br/>Glyph mapping by Mohamad Hajj Rabee.")
    return f"""<div class="about" dir="ltr" lang="en">
<h1>{ABOUT_LABEL}</h1>
<p class="arabic" dir="rtl" lang="ar">{ABOUT_AR}</p>
<div class="rule"></div>
<h2>The Holy Qur’an</h2>
<p>According to the narration of Ḥafṣ ʿan ʿĀṣim</p>
<p class="arabic" dir="rtl" lang="ar">برواية حفص عن عاصم</p>
<div class="section">
<p class="label">Quranic Text and Original Calligraphy</p>
<p>King Fahd Glorious Qur’an Printing Complex</p>
<p class="small">Madinah, Saudi Arabia</p>
</div>
<div class="section">
<p class="label">Calligrapher</p>
<p class="name">Shaykh Uthman Taha</p>
<p class="arabic" dir="rtl" lang="ar">الشيخ عثمان طه</p>
</div>
<div class="section">
<p class="label">Digital Preparation and Typesetting</p>
<p class="name">{PREPARER}</p>
<p class="arabic" dir="rtl" lang="ar">{PREPARER_AR}</p>
</div>
<div class="rule"></div>
<h2>Liquid Mushaf</h2>
<p>{EDITION_LINE}</p>
<p class="small">Optimized for e-readers</p>
<p class="prayer">May Allah accept this effort and make it beneficial to the readers of His Book.</p>
<div class="notes">
<p>{technical}</p>
<p>Cover lettering in Layla Diwani by Mohammed Isam.</p>
</div>
</div>"""
