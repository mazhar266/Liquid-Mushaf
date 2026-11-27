"""Build the 604-page print Mushaf with uharfbuzz, fonttools and PyMuPDF."""

import argparse
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from make_epub import (
    AR_DIGITS, BASMALA, FONT_LICENSE, FONT_PATH, OUT, SURAH_RE,
    WORD_WIDTH_FACTOR, load_pages,
)
from tajweed import glyph_colors, load_tajweed


# PDF points. Keep the 5 inch page width and 15 source lines on a full page.
PAGE_WIDTH, PAGE_HEIGHT = 360, 702
MARGIN = 19.5
TEXT_WIDTH = PAGE_WIDTH - 2 * MARGIN
FONT_SIZE = 23.5
MIN_LEADING = 1.65 * FONT_SIZE
MIN_INK_GAP = 4
TOP_MARGIN = 12
FOLIO_GAP = 10
FOLIO_BASELINE = 12.5  # from bottom edge
OUTPUT = OUT / "Madinah-Mushaf-DigitalKhatt.pdf"
TAJWEED_OUTPUT = OUT / "Madinah-Mushaf-DigitalKhatt-Tajweed.pdf"


def regular_font():
    # Embed a conventional TrueType face. The source font's sole variable
    # axis is weight; its regular instance retains the Arabic layout tables.
    with TTFont(FONT_PATH) as source, BytesIO() as stream:
        instantiateVariableFont(source, {"wght": 400}, inplace=True)
        source.save(stream)
        return stream.getvalue()


@dataclass
class ShapedLine:
    text: str
    size: float
    infos: list
    positions: list
    colors: dict
    ascent: float
    descent: float


def shape_line(font, text, size, direction="rtl", runs=(), palette=None):
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.direction, buffer.script, buffer.language = direction, "Arab", "ar"
    if runs:
        # Keep each combining mark's source offset even when mark reordering
        # places its glyph before another letter or mark.
        buffer.cluster_level = hb.BufferClusterLevel.CHARACTERS
    hb.shape(font, buffer)
    infos, positions = buffer.glyph_infos, buffer.glyph_positions
    colors = glyph_colors(text, infos, runs, palette) if runs else {}
    # Measure positioned ink, including mark offsets and ornaments. Font-wide
    # ascender metrics cannot describe the stacked marks on individual lines.
    top = bottom = 0
    for info, pos in zip(infos, positions):
        if info.codepoint == 0:
            raise ValueError(f"Missing glyph in source line: {text!r}")
        box = font.get_glyph_extents(info.codepoint)
        if box and box.width and box.height:
            ymax = pos.y_offset + box.y_bearing
            top = max(top, ymax)
            bottom = min(bottom, ymax + box.height)
    scale = size / font.face.upem
    return ShapedLine(text, size, infos, positions, colors, top * scale, -bottom * scale)


def page_baselines(lines, folio, opening):
    """Fit measured lines between the top margin and the printed folio."""
    steps = [max(MIN_LEADING, upper.descent + lower.ascent + MIN_INK_GAP)
             for upper, lower in zip(lines, lines[1:])]
    body_height = lines[0].ascent + sum(steps) + lines[-1].descent
    body_bottom = PAGE_HEIGHT - FOLIO_BASELINE - folio.ascent - FOLIO_GAP
    spare = body_bottom - TOP_MARGIN - body_height
    if spare < 0:
        raise ValueError(f"Insufficient page height for source line: {lines[0].text!r}")
    baseline = TOP_MARGIN + lines[0].ascent
    if opening:
        baseline += spare / 2
    else:
        steps = [step + spare / len(steps) for step in steps]
    baselines = [baseline]
    for step in steps:
        baselines.append(baselines[-1] + step)
    return baselines


def draw_line(font, line, baseline, centered=False):
    text, size = line.text, line.size
    upem = font.face.upem
    natural_em = sum(pos.x_advance for pos in line.positions) / upem
    if natural_em <= 0:
        raise ValueError(f"Source line has no advance: {text!r}")

    centered = centered or natural_em < 10 or " " not in text
    if centered:
        stretch = min(1.0, TEXT_WIDTH / (natural_em * size))
        width = natural_em * size * stretch
        extra_space = 0
    else:
        stretch = min(1.0, (TEXT_WIDTH / size - 0.39) / (natural_em + 0.16))
        width = TEXT_WIDTH
        extra_space = (width - natural_em * size * stretch) / text.count(" ")

    # Give Arabic letters and their attached marks more width. Keep the
    # justified spaces, circular ayah ornaments and printed folios at the
    # original scale, and center the resulting line on its existing baseline.
    factors = []
    for info in line.infos:
        char = text[info.cluster]
        fixed = char in " \u06dd" or "\u0660" <= char <= "\u0669"
        factors.append(1.0 if fixed else WORD_WIDTH_FACTOR)
    scale_x, scale_y = size * stretch / upem, size / upem
    width += sum(pos.x_advance * (factor - 1) for pos, factor in
                 zip(line.positions, factors)) * scale_x
    left = (PAGE_WIDTH - width) / 2
    x = left
    # Shaped glyphs are drawn at their precise positions, including marks
    # above/below the baseline. Give extractors the source characters once,
    # separately from these glyph IDs, which also include invisible joiners.
    commands = ["/Span << /ActualText () >> BDC", f"BT /DK {size:.5f} Tf 0 Tr"]
    ink = "0 g"
    for info, pos, factor in zip(line.infos, line.positions, factors):
        glyph_stretch = stretch * factor
        gx = x + pos.x_offset * scale_x * factor
        gy = baseline + pos.y_offset * scale_y
        color = line.colors.get(info.cluster, "0 g")
        if color != ink:
            commands.append(color)
            ink = color
        commands.append(f"{glyph_stretch:.6f} 0 0 1 {gx:.4f} {gy:.4f} Tm <{info.codepoint:04X}> Tj")
        x += pos.x_advance * scale_x * factor
        if pos.x_advance and text[info.cluster] == " ":
            x += extra_space

    # A single invisible space gives the original Unicode line a selectable
    # bounding box matching its printed width. The visible glyphs remain
    # vector text, and the extraction layer includes the original ayah signs.
    space = font.get_nominal_glyph(ord(" "))
    text_scale = width / (font.get_glyph_h_advance(space) * scale_y)
    source = (text + "\n").encode("utf-16-be").hex()
    commands.extend([
        "ET EMC",
        f"/Span << /ActualText <FEFF{source}> >> BDC",
        f"BT /DK {size:.5f} Tf 3 Tr {text_scale:.6f} 0 0 1 {left:.4f} {baseline:.4f} Tm",
        f"<{space:04X}> Tj 0 Tr ET EMC",
    ])
    if ink != "0 g":
        commands.append("0 g")
    return "\n".join(commands)


def build_pdf(pages, destination, tajweed=None):
    font_bytes = regular_font()
    font = hb.Font(hb.Face(font_bytes))
    hb.ot_font_set_funcs(font)
    bookmarks = []
    palette = {}
    if tajweed is not None:
        for name, color in tajweed.palette.items():
            channels = bytes.fromhex(color.removeprefix("#"))
            palette[name] = " ".join(f"{channel / 255:.6f}" for channel in channels) + " rg"
    with pymupdf.open() as document:
        for number, lines in enumerate(pages, 1):
            page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            page.insert_font(fontname="DK", fontbuffer=font_bytes)
            shaped = []
            for index, line in enumerate(lines):
                size = FONT_SIZE * (1.08 if SURAH_RE.match(line) else 1)
                runs = tajweed.pages[number - 1][index] if tajweed is not None else ()
                shaped.append(shape_line(font, line, size, runs=runs, palette=palette))
            # New Madina's standalone digits are drawn for use inside a verse
            # ornament and occupy 0.3 em. This gives the folio 7.5 pt of ink.
            folio = shape_line(font, str(number).translate(AR_DIGITS), 25, direction="ltr")
            contents = []
            for line, from_top in zip(shaped, page_baselines(shaped, folio, number <= 2)):
                heading = bool(SURAH_RE.match(line.text))
                if heading:
                    bookmarks.append([1, line.text, number, max(0, from_top - line.ascent - 2)])
                centered = number <= 2 or heading or line.text == BASMALA
                contents.append(draw_line(font, line, PAGE_HEIGHT - from_top, centered))
            contents.append(draw_line(font, folio, FOLIO_BASELINE, centered=True))
            stream = document.get_new_xref()
            document.update_object(stream, "<<>>")
            document.update_stream(stream, "\n".join(contents).encode("ascii"))
            page.set_contents(stream)

        if len(pages) != 604 or len(bookmarks) != 114:
            raise ValueError("Expected the complete 604-page Madinah Mushaf with 114 surahs")
        document.set_toc(bookmarks)
        title = "المصحف الشريف — مصحف المدينة"
        if tajweed is not None:
            title += " بألوان التجويد"
        document.set_metadata({"title": title, "author": "Liquid Quran",
                               "subject": "Madinah Mushaf typeset in DigitalKhatt New Madina"})
        catalog = document.pdf_catalog()
        document.xref_set_key(catalog, "Lang", "(ar)")
        document.xref_set_key(catalog, "ViewerPreferences", "<< /Direction /R2L /DisplayDocTitle true >>")
        document.embfile_add(FONT_LICENSE.name, FONT_LICENSE.read_bytes(),
                             desc="DigitalKhatt New Madina copyright and font license")
        document.save(destination, garbage=3, deflate=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tajweed", action="store_true", help="build the color-coded tajweed PDF")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    pages = load_pages()
    output = OUTPUT
    tajweed = None
    if args.tajweed:
        tajweed = load_tajweed(pages)
        output = TAJWEED_OUTPUT
    # A failed rebuild must leave the previously generated book readable.
    with TemporaryDirectory(dir=OUT) as scratch:
        staged = Path(scratch) / output.name
        build_pdf(pages, staged, tajweed)
        with pymupdf.open(staged) as pdf:
            for number, (page, source_lines) in enumerate(zip(pdf, pages), 1):
                expected = [*source_lines, str(number).translate(AR_DIGITS)]
                if page.get_text().splitlines() != expected:
                    raise ValueError(f"Source text mismatch on PDF page {number}")
        staged.replace(output)
    print(f"PDF written: {output} ({len(pages)} pages, {sum(map(len, pages))} source lines)")


if __name__ == "__main__":
    main()
