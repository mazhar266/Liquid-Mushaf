"""Add the Liquid Mushaf Diwani cover and credits to the QCF v4 PDF."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
import uharfbuzz as hb

from add_qcf_pdf_index import PDF, draw_text
from make_epub import DATA
from qcf_pdf import FRONT_LABELS, INDEX_LABEL, MARGIN, PAGE_COUNT, mushaf_start, set_page_labels


DIWANI = DATA / "cover" / "LaylaDiwani.ttf"
TITLE = "Liquid Mushaf"
SUBTITLE = "Optimized for e-readers"
EDITOR = "Mazhar Ibn Nasir Ibn Naim"
GREEN = (0.047, 0.145, 0.122)
GOLD = (0.89, 0.79, 0.57)
IVORY = (0.97, 0.94, 0.86)
MUTED = (0.34, 0.35, 0.31)


def centered(page, text, y, size, face, color):
    width = pymupdf.get_text_length(text, fontname=face, fontsize=size)
    page.insert_text((page.rect.width / 2 - width / 2, y), text, fontsize=size, fontname=face, color=color)


def draw_cover(page):
    width, height = page.rect.width, page.rect.height
    middle = width / 2
    frame = pymupdf.Rect(MARGIN, MARGIN, width - MARGIN, height - MARGIN)
    page.draw_rect(page.rect, color=None, fill=GREEN)
    page.draw_rect(frame, color=GOLD, width=0.8)
    page.draw_rect(frame + (5, 5, -5, -5), color=GOLD, width=0.3)
    page.draw_line((middle - 19, 152), (middle + 19, 152), color=GOLD, width=0.5)
    page.draw_line((middle - 22, 353), (middle + 22, 353), color=GOLD, width=0.5)

    font_bytes = DIWANI.read_bytes()
    page.insert_font(fontname="IDX", fontbuffer=font_bytes)
    font = hb.Font(hb.Face(font_bytes))
    hb.ot_font_set_funcs(font)
    rgb = " ".join(str(channel) for channel in GOLD)
    commands = f"{rgb} rg\n" + draw_text(font, "المصحف الشريف", middle, height - 250, 81, "center")
    document = page.parent
    stream = document.get_new_xref()
    document.update_object(stream, "<<>>")
    document.update_stream(stream, commands.encode("ascii"))
    contents = " ".join(f"{xref} 0 R" for xref in [*page.get_contents(), stream])
    document.xref_set_key(page.xref, "Contents", f"[{contents}]")
    centered(page, TITLE, 310, 35, "tiro", IVORY)
    centered(page, SUBTITLE, 334, 13, "helv", GOLD)


def draw_credits(page):
    width = page.rect.width
    middle = width / 2
    centered(page, "Credits", 122, 31, "tiro", GREEN)
    page.draw_line((middle - 21, 148), (middle + 21, 148), color=MUTED, width=0.45)
    centered(page, "Mushaf source", 192, 11, "hebo", MUTED)
    centered(page, "King Fahd Glorious Qur'an Printing Complex", 224, 15, "tiro", GREEN)
    centered(page, "(KFGQPC), Madinah", 245, 15, "tiro", GREEN)
    for row, text in enumerate((
        "The Quranic text, Madinah Mushaf page layout,",
        "and original calligraphy are from the Complex.",
        "Calligraphy by Uthman Taha. QCF v4 Hafs font build",
        "by Ahmad ElGharib, with glyph mapping by Mohamad Hajj Rabee.",
    )):
        centered(page, text, 276 + row * 17, 11, "helv", GREEN)
    page.draw_line((middle - 21, 359), (middle + 21, 359), color=MUTED, width=0.45)
    centered(page, "Shompadona", 394, 11, "hebo", MUTED)
    centered(page, EDITOR, 426, 20, "tiro", GREEN)
    centered(page, "Cover lettering in Layla Diwani by Mohammed Isam.", 526, 9.5, "helv", MUTED)


def add_frontmatter(source, output):
    with pymupdf.open(source) as document:
        start = mushaf_start(document)
        if len(document) < start + PAGE_COUNT or "QCF v4" not in (document.metadata.get("title") or ""):
            raise ValueError("Expected the complete QCF v4 A5 PDF")
        indexed = any(label.get("prefix") == INDEX_LABEL for label in document.get_page_labels())
        rect = document[start].rect
        if start:
            document.delete_pages(0, start - 1)
        for number in range(len(FRONT_LABELS)):
            document.new_page(pno=number, width=rect.width, height=rect.height)
        draw_cover(document[0])
        draw_credits(document[1])
        existing = [[level, label, page, location["to"].y] for level, label, page, location
                    in document.get_toc(simple=False) if page > len(FRONT_LABELS)]
        front = [[1, label, number] for number, label in enumerate(FRONT_LABELS, 1)]
        document.set_toc(front + existing)
        set_page_labels(document, len(FRONT_LABELS), indexed)
        document.set_metadata({**document.metadata, "title": f"{TITLE} — QCF v4 Hafs"})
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
    print(f"Updated {output} with the Diwani cover and credits")


if __name__ == "__main__":
    main()
