"""Append linked surah and juz indexes to the 604-page QCF v4 A5 PDF."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import pymupdf
import uharfbuzz as hb

from make_epub import AR_DIGITS, AYAH_MARKER_RE, BASMALA, DATA, HAFS_JSON, OUT, SURAH_RE
from make_print_pdf import shape_line
from qcf_pdf import FRONT_LABELS, INDEX_LABEL, MARGIN, PAGE_COUNT, mushaf_start, set_page_labels


PDF = OUT / "Madinah-Mushaf-KFGQPC-QCF-v4-A5.pdf"
INDEX_FONT = DATA / "compatibility" / "AmiriQuran.ttf"
SURAH_TITLE = "فهرس السور"
JUZ_TITLE = "فهرس الأجزاء"
SURAH_INDEX_PAGES = 3
SURAHS_PER_PAGE = 38
LINE_SOURCE = re.compile(rb"/ActualText <FEFF([0-9a-fA-F]+)> >> BDC\n"
                         rb"BT /\S+ [-\d.]+ Tf 3 Tr [-\d.]+ 0 0 1 [-\d.]+ ([-\d.]+) Tm")


@dataclass(frozen=True)
class Entry:
    number: int
    name: str
    page: int
    top: float
    ayah: int | None = None


def arabic_number(number):
    return str(number).translate(AR_DIGITS)


def ayah_destinations(document, wanted, body_start):
    """Use the verse markers and searchable text layer to locate exact start lines."""
    destinations = {}
    surah = verse = 0
    start = None
    for page in document.pages(body_start, body_start + PAGE_COUNT):
        rows = LINE_SOURCE.findall(page.read_contents())
        if not rows:
            raise ValueError(f"Missing source lines on PDF page {page.number + 1}")
        for encoded, baseline in rows:
            line = bytes.fromhex(encoded.decode()).decode("utf-16-be").rstrip("\n")
            if SURAH_RE.match(line):
                if start is not None:
                    raise ValueError(f"Unterminated ayah before {line}")
                surah += 1
                verse = 1
                continue
            if line == BASMALA and surah != 1:
                continue
            destination = (page.number - body_start + 1, max(0, page.rect.height - float(baseline) - 25))
            offset = 0
            for marker in AYAH_MARKER_RE.finditer(line):
                if start is None and line[offset:marker.start()].strip(" ۞"):
                    start = destination
                if start is None or int(marker[0][1:]) != verse:
                    raise ValueError(f"Unexpected ayah marker at {surah}:{verse}")
                if (surah, verse) in wanted:
                    destinations[surah, verse] = start
                verse += 1
                offset = marker.end()
                start = None
            if start is None and line[offset:].strip(" ۞"):
                start = destination
    if start is not None or destinations.keys() != wanted:
        raise ValueError("Couldn't locate every juz start in the PDF")
    return destinations


def index_entries(document, body_start):
    rows = json.loads(HAFS_JSON.read_text(encoding="utf-8-sig"))
    names = {row["sura_no"]: row["sura_name_ar"] for row in rows}
    starts = {}
    for row in rows:
        starts.setdefault(row["jozz"], row)
    if list(starts) != list(range(1, 31)):
        raise ValueError("Expected the metadata for all 30 juz")
    positions = ayah_destinations(document, {(row["sura_no"], row["aya_no"]) for row in starts.values()}, body_start)

    surahs = []
    for _, label, page, destination in document.get_toc(simple=False):
        if body_start < page <= body_start + PAGE_COUNT and SURAH_RE.match(label.split(". ", 1)[-1]):
            number = len(surahs) + 1
            surahs.append(Entry(number, names[number], page - body_start, destination["to"].y))
    if len(surahs) != 114:
        raise ValueError("Expected the 114 surah bookmarks from the QCF v4 PDF")

    juz = []
    for number, row in starts.items():
        surah, ayah = row["sura_no"], row["aya_no"]
        page, top = positions[surah, ayah]
        if page != row["page"]:
            raise ValueError(f"Juz {number} starts on PDF page {page}, expected {row['page']}")
        juz.append(Entry(number, names[surah], page, top, ayah))
    return surahs, juz


def draw_text(font, text, x, baseline, size, align="right", direction="rtl"):
    line = shape_line(font, text, size, direction)
    scale = size / font.face.upem
    width = sum(pos.x_advance for pos in line.positions) * scale
    left = x - width / (2 if align == "center" else 1)
    pen = left
    commands = ["/Span << /ActualText () >> BDC", f"BT /IDX {size} Tf"]
    for glyph, position in zip(line.infos, line.positions):
        gx = pen + position.x_offset * scale
        gy = baseline + position.y_offset * scale
        commands.append(f"1 0 0 1 {gx:.4f} {gy:.4f} Tm <{glyph.codepoint:04X}> Tj")
        pen += position.x_advance * scale
    space = font.get_nominal_glyph(32)
    space_scale = width / (font.get_glyph_h_advance(space) * scale)
    actual = (text + "\n").encode("utf-16-be").hex()
    commands.extend(("ET EMC", f"/Span << /ActualText <FEFF{actual}> >> BDC",
                     f"BT /IDX {size} Tf 3 Tr {space_scale:.5f} 0 0 1 {left:.4f} {baseline:.4f} Tm "
                     f"<{space:04X}> Tj 0 Tr ET EMC"))
    return "\n".join(commands)


def draw_index(page, entries, title, other_title, other_page, body_start, font, font_bytes):
    document = page.parent
    width, height = page.rect.width, page.rect.height
    page.insert_font(fontname="IDX", fontbuffer=font_bytes)
    commands = ["0 g", draw_text(font, title, width / 2, height - 60, 25, align="center")]
    margin, gutter = MARGIN, 16
    column_width = (width - 2 * margin - gutter) / 2
    column_count = (len(entries) + 1) // 2
    for ind, column in enumerate((entries[:column_count], entries[column_count:])):
        right = width - margin - ind * (column_width + gutter)
        left = right - column_width
        numbers_x, names_x, ayahs_x, pages_x = right - 12, right - 31, left + 53, left + 14
        commands.extend(("0.32 g", draw_text(font, "الرقم", numbers_x, height - 96, 11, "center"),
                         draw_text(font, "السورة", names_x, height - 96, 11)))
        if title == JUZ_TITLE:
            commands.append(draw_text(font, "الآية", ayahs_x, height - 96, 11, "center"))
        commands.extend((draw_text(font, "الصفحة", pages_x, height - 96, 11, "center"),
                         f"0.76 G 0.4 w {left:.3f} {height - 105:.3f} m {right:.3f} {height - 105:.3f} l S", "0 g"))
        for row, item in enumerate(column):
            y = 128 + row * 22
            commands.extend((draw_text(font, arabic_number(item.number), numbers_x, height - y, 13, "center", "ltr"),
                             draw_text(font, item.name, names_x, height - y, 15)))
            if item.ayah is not None:
                commands.append(draw_text(font, arabic_number(item.ayah), ayahs_x, height - y, 13, "center", "ltr"))
            commands.append(draw_text(font, arabic_number(item.page), pages_x, height - y, 13, "center", "ltr"))
            page.insert_link({"kind": pymupdf.LINK_GOTO, "page": body_start + item.page - 1,
                              "from": pymupdf.Rect(left, y - 16, right, y + 6),
                              "to": pymupdf.Point(0, item.top), "zoom": 0})
    commands.extend(("0.30 g", draw_text(font, other_title, width / 2, 31, 12, "center")))
    page.insert_link({"kind": pymupdf.LINK_GOTO, "page": other_page,
                      "from": pymupdf.Rect(width / 2 - 46, height - 48, width / 2 + 46, height - 22),
                      "to": pymupdf.Point(0, 0), "zoom": 0})
    xref = document.get_new_xref()
    document.update_object(xref, "<<>>")
    document.update_stream(xref, "\n".join(commands).encode("ascii"))
    page.set_contents(xref)


def add_indexes(source, output):
    with pymupdf.open(source) as document:
        body_start = mushaf_start(document)
        index_start = body_start + PAGE_COUNT
        if len(document) < index_start or "QCF v4" not in (document.metadata.get("title") or ""):
            raise ValueError("Expected the complete QCF v4 A5 PDF")
        surahs, juz = index_entries(document, body_start)
        if len(document) > index_start:
            if len(document) != index_start + SURAH_INDEX_PAGES + 1 or not any(
                entry["startpage"] == index_start and entry.get("prefix") == INDEX_LABEL
                for entry in document.get_page_labels()
            ):
                raise ValueError("Unexpected pages after the 604 Mushaf pages")
            document.delete_pages(index_start, len(document) - 1)

        font_bytes = INDEX_FONT.read_bytes()
        font = hb.Font(hb.Face(font_bytes))
        hb.ot_font_set_funcs(font)
        size = document[body_start].rect
        juz_page = index_start + SURAH_INDEX_PAGES
        for _ in range(SURAH_INDEX_PAGES + 1):
            document.new_page(width=size.width, height=size.height)
        groups = [surahs[start:start + SURAHS_PER_PAGE] for start in range(0, len(surahs), SURAHS_PER_PAGE)]
        for offset, entries in enumerate(groups):
            draw_index(document[index_start + offset], entries,
                       SURAH_TITLE, JUZ_TITLE, juz_page, body_start, font, font_bytes)
        draw_index(document[juz_page], juz, JUZ_TITLE, SURAH_TITLE, index_start, body_start, font, font_bytes)
        toc = [[1, label, page] for page, label in enumerate(FRONT_LABELS[:body_start], 1)]
        toc.extend([[1, SURAH_TITLE, index_start + 1], *([
            2, f"{arabic_number(row.number)}. سُورَةُ {row.name}", body_start + row.page, row.top
        ] for row in surahs), [1, JUZ_TITLE, juz_page + 1], *([
            2, f"الجزء {arabic_number(row.number)}", body_start + row.page, row.top
        ] for row in juz)])
        document.set_toc(toc)
        set_page_labels(document, body_start, indexed=True)
        document.save(output, garbage=3, deflate=True)

    with pymupdf.open(output) as document:
        assert document.get_toc() == [row[:3] for row in toc]
        for i, entries in enumerate([*groups, juz]):
            links = document[index_start + i].get_links()
            assert [link["page"] for link in links[:-1]] == [body_start + row.page - 1 for row in entries]
            assert all(abs(link["to"].y - row.top) < 0.01 for link, row in zip(links, entries))
            assert links[-1]["page"] == (index_start if i == SURAH_INDEX_PAGES else juz_page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=PDF)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.pdf
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        staged = Path(scratch) / output.name
        add_indexes(args.pdf, staged)
        staged.replace(output)
    print(f"Updated {output} with 114 numbered surah links and 30 juz links")


if __name__ == "__main__":
    main()
