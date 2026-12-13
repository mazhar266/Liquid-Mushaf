"""Add the Liquid Mushaf Diwani cover and edition note to the QCF v4 PDF."""

import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import pymupdf
import uharfbuzz as hb

from add_qcf_pdf_index import PDF, draw_text
from make_epub import DATA
from qcf_edition import ABOUT_CSS, about_markup
from qcf_pdf import (
    ABOUT_LABEL, EDITION, FRONT_LABELS, INDEX_LABEL, MARGIN, PAGE_COUNT, mushaf_start, set_page_labels,
)


DIWANI = DATA / "cover" / "LaylaDiwani.ttf"
TITLE = "Liquid Mushaf"
SUBTITLE = "Optimized for e-readers"
BLACK = (0,)
WHITE = (1,)


def centered(page, text, y, size, face, color):
    width = pymupdf.get_text_length(text, fontname=face, fontsize=size)
    page.insert_text((page.rect.width / 2 - width / 2, y), text, fontsize=size, fontname=face, color=color)


def draw_cover(page):
    width, height = page.rect.width, page.rect.height
    middle = width / 2
    frame = pymupdf.Rect(MARGIN, MARGIN, width - MARGIN, height - MARGIN)
    page.draw_rect(page.rect, color=None, fill=WHITE)
    page.draw_rect(frame, color=BLACK, width=0.8)
    page.draw_rect(frame + (5, 5, -5, -5), color=BLACK, width=0.3)
    page.draw_line((middle - 19, 152), (middle + 19, 152), color=BLACK, width=0.5)
    page.draw_line((middle - 22, 353), (middle + 22, 353), color=BLACK, width=0.5)

    font_bytes = DIWANI.read_bytes()
    page.insert_font(fontname="IDX", fontbuffer=font_bytes)
    font = hb.Font(hb.Face(font_bytes))
    hb.ot_font_set_funcs(font)
    commands = "0 g\n" + draw_text(font, "المصحف الشريف", middle, height - 250, 81, "center")
    document = page.parent
    stream = document.get_new_xref()
    document.update_object(stream, "<<>>")
    document.update_stream(stream, commands.encode("ascii"))
    contents = " ".join(f"{xref} 0 R" for xref in [*page.get_contents(), stream])
    document.xref_set_key(page.xref, "Contents", f"[{contents}]")
    centered(page, TITLE, 310, 35, "tiro", BLACK)
    centered(page, SUBTITLE, 334, 13, "helv", BLACK)


def draw_about(page):
    css = ABOUT_CSS + """
    @font-face { font-family: "KFGQPC Hafs"; src: url(Hafs.ttf); }
    body { margin: 0; color: #0c251f; font-size: 13pt; }
    .about .label, .about .notes { color: #54594f; }
    .about .rule { width: 12%; margin-left: 44%; color: #758070; }
    .about .section { margin-top: 1.28em; }
    .about .prayer { padding: 0 11%; }
    """
    markup = about_markup(epub=False)
    area = page.rect + (25, 38, -25, -38)
    archive = pymupdf.Archive(str(DATA / "KFGQPC-Hafs"))
    _, scale = page.insert_htmlbox(area, markup, css=css, archive=archive)

    # The embedded font's shaped glyphs do not map back to Arabic on copy.
    # Supply the logical text of each Arabic line, as on the reading pages.
    arabic = [p.text for p in ElementTree.fromstring(markup).findall('.//p[@lang="ar"]')]
    font, = [f for f in page.get_fonts(full=True) if "KFGQPC" in f[3]]
    stream = font[-1]
    content = page.parent.xref_stream(stream)
    pattern = rb"/" + font[4].encode() + rb" ([\d.]+) Tf.*?(?=\n(?:ET|/F|[^\n]* rg))"
    runs = list(re.finditer(pattern, content, re.DOTALL))
    face = hb.Font(hb.Face((DATA / "KFGQPC-Hafs" / "Hafs.ttf").read_bytes()))
    for match, text in reversed(list(zip(runs, arabic, strict=True))):
        # The HTML form uses downward y coordinates. Draw the Arabic on
        # the same baseline with the index renderer's searchable text layer.
        baseline = float(re.search(rb"([\d.]+) Tm", match[0])[1])
        run = draw_text(face, text, area.width / (2 * scale), -baseline, float(match[1]), "center")
        run = run.replace("/IDX", "/" + font[4])
        marked = "ET q 1 0 0 -1 0 0 cm\n" + run + "\nQ BT"
        content = content[:match.start()] + marked.encode("ascii") + content[match.end():]
    page.parent.update_stream(stream, content)


def add_frontmatter(source, output):
    with pymupdf.open(source) as document:
        start = mushaf_start(document)
        end = start + PAGE_COUNT
        if len(document) < end or "QCF v4" not in (document.metadata.get("title") or ""):
            raise ValueError("Expected the complete QCF v4 A5 PDF")
        has_about = len(document) > end and document[end].get_label() == ABOUT_LABEL
        index = end + int(has_about)
        indexed = len(document) > index
        if indexed and not document[index].get_label().startswith(INDEX_LABEL):
            raise ValueError("Unexpected pages after the Mushaf")
        rect = document[start].rect
        toc = [[1, FRONT_LABELS[0], 1], [1, ABOUT_LABEL, PAGE_COUNT + 2]]
        for level, label, page, location in document.get_toc(simple=False):
            if start < page <= end:
                target = page - start + 1
            elif page > index:
                target = page - index + PAGE_COUNT + 2
            else:
                continue
            toc.append([level, label, target, location["to"].y])

        if has_about:
            document.delete_page(end)
        if start:
            document.delete_pages(0, start - 1)
        draw_cover(document.new_page(pno=0, width=rect.width, height=rect.height))
        draw_about(document.new_page(pno=PAGE_COUNT + 1, width=rect.width, height=rect.height))
        document.set_toc(toc)
        set_page_labels(document, 1, indexed, about=True)
        document.set_metadata({**document.metadata, "title": f"{TITLE} — QCF v4 Hafs ({EDITION})"})
        document.save(output, garbage=3, deflate=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=PDF)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.pdf
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        staged = Path(scratch) / output.name
        add_frontmatter(args.pdf, staged)
        staged.replace(output)
    print(f"Updated {output} with the Diwani cover and edition note")


if __name__ == "__main__":
    main()
