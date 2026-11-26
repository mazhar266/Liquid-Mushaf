"""Build the 604-page print Mushaf with uharfbuzz, fonttools and PyMuPDF."""

import argparse
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from make_epub import AR_DIGITS, BASMALA, FONT_LICENSE, FONT_PATH, OUT, SURAH_RE, load_pages
from tajweed import glyph_colors, load_tajweed


# 5 × 8 inch portrait pages, with the reading edition's 13.04 em text
# measure and 1.44 em baseline spacing, expressed in PDF points.
PAGE_WIDTH, PAGE_HEIGHT = 360, 576
MARGIN = 19.5
TEXT_WIDTH = PAGE_WIDTH - 2 * MARGIN
FONT_SIZE = TEXT_WIDTH / 13.04
LEADING = 1.44 * FONT_SIZE
FIRST_BASELINE = 42.5  # distance from the top edge
OUTPUT = OUT / "Madinah-Mushaf-DigitalKhatt.pdf"
TAJWEED_OUTPUT = OUT / "Madinah-Mushaf-DigitalKhatt-Tajweed.pdf"


def regular_font():
    # Embed a conventional TrueType face. The source font's sole variable
    # axis is weight; its regular instance retains the Arabic layout tables.
    with TTFont(FONT_PATH) as source, BytesIO() as stream:
        instantiateVariableFont(source, {"wght": 400}, inplace=True)
        source.save(stream)
        return stream.getvalue()


def draw_line(font, text, baseline, size, centered=False, direction="rtl", runs=(), palette=None):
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
    upem = font.face.upem
    natural_em = sum(pos.x_advance for pos in positions) / upem
    if natural_em <= 0 or any(info.codepoint == 0 for info in infos):
        raise ValueError(f"Unsupported source line: {text!r}")

    centered = centered or natural_em < 10 or " " not in text
    if centered:
        stretch = min(1.0, TEXT_WIDTH / (natural_em * size))
        width = natural_em * size * stretch
        extra_space = 0
    else:
        stretch = min(1.0, 12.65 / (natural_em + 0.16))
        width = TEXT_WIDTH
        extra_space = (width - natural_em * size * stretch) / text.count(" ")

    left = (PAGE_WIDTH - width) / 2
    x = left
    scale_x, scale_y = size * stretch / upem, size / upem
    # Shaped glyphs are drawn at their precise positions, including marks
    # above/below the baseline. Give extractors the source characters once,
    # separately from these glyph IDs, which also include invisible joiners.
    commands = ["/Span << /ActualText () >> BDC", f"BT /DK {size:.5f} Tf 0 Tr"]
    ink = "0 g"
    for info, pos in zip(infos, positions):
        gx = x + pos.x_offset * scale_x
        gy = baseline + pos.y_offset * scale_y
        color = colors.get(info.cluster, "0 g")
        if color != ink:
            commands.append(color)
            ink = color
        commands.append(f"{stretch:.6f} 0 0 1 {gx:.4f} {gy:.4f} Tm <{info.codepoint:04X}> Tj")
        x += pos.x_advance * scale_x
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
            # Opening pages contain eight source lines. Center them as a block.
            top = FIRST_BASELINE + (15 - len(lines)) * LEADING / 2
            contents = []
            for index, line in enumerate(lines):
                from_top = top + index * LEADING
                heading = bool(SURAH_RE.match(line))
                if heading:
                    bookmarks.append([1, line, number, max(0, from_top - FONT_SIZE * 1.4)])
                size = FONT_SIZE * (1.08 if heading else 1)
                centered = number <= 2 or heading or line == BASMALA
                runs = tajweed.pages[number - 1][index] if tajweed is not None else ()
                contents.append(draw_line(font, line, PAGE_HEIGHT - from_top, size, centered,
                                          runs=runs, palette=palette))
            folio = str(number).translate(AR_DIGITS)
            # New Madina's standalone digits are drawn for use inside a verse
            # ornament and occupy 0.3 em. This gives the folio 7.5 pt of ink.
            contents.append(draw_line(font, folio, 12.5, 25, centered=True, direction="ltr"))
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
