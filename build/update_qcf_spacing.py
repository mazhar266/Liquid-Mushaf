"""Repaginate the QCF v4 A5 PDF without changing the source lines or embedded glyphs."""

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import pymupdf

from add_qcf_pdf_frontmatter import add_frontmatter
from add_qcf_pdf_index import PDF, add_indexes
from make_epub import BASMALA, OUT, SURAH_RE
from qcf_pdf import (
    ABOUT_LABEL, EDITION, INDEX_LABEL, LINE_HEIGHT, LINE_SOURCE, LINES_PER_PAGE, MARGIN, PAGE_COUNT, mushaf_start, set_page_labels,
)


LINE_START = b"/Span << /ActualText () >> BDC"
TEXT_MATRIX = re.compile(rb"([\d.]+) Tf (3 Tr )?([\d.]+) 0 0 1 ([-\d.]+) ([\d.]+) Tm")
FONT_NAME = re.compile(rb"/(Q\d+) [\d.]+ Tf")
# A hairline stroke keeps Poppler from skipping the wide basmala at some zoom levels.
BASMALA_TEXT = re.compile(rb"\nBT\n(/Q01 [^\n]+ <07C[239]> Tj)\nET")


@dataclass
class Line:
    text: str
    commands: bytes
    size: float
    left: float
    width: float
    above: float
    below: float
    centered: bool

    def render(self, page_width, size, baseline):
        # Justify the full lines to the ink edges. Short endings stay centered.
        scale_y = size / self.size
        scale_x = scale_y if self.centered else (page_width - 2 * MARGIN) / self.width
        left = (page_width - self.width * scale_x) / 2

        def resize(match):
            # Apply the same transform to the visible glyphs and the Arabic search layer.
            x = left + (float(match[4]) - self.left) * scale_x
            stretch = float(match[3]) * scale_x / scale_y
            mode = "3 Tr " if match[2] else ""
            return f"{size:.6f} Tf {mode}{stretch:.8f} 0 0 1 {x:.5f} {baseline:.5f} Tm".encode()

        return TEXT_MATRIX.sub(resize, self.commands)


def read_lines(page):
    stream = page.read_contents()
    chunks = stream.split(LINE_START)[1:]
    boxes = [box for kind, box in page.get_bboxlog() if kind == "fill-text"]
    for chunk, box in zip(chunks, boxes, strict=True):
        encoded, baseline = LINE_SOURCE.search(chunk).groups()
        label = bytes.fromhex(encoded.decode()).decode("utf-16-be").strip()
        match = TEXT_MATRIX.search(chunk)
        size = float(match[1])
        y = page.rect.height - float(baseline)
        # MuPDF adds one point around the glyph bounds in its bounding box log.
        left, top, right, bottom = pymupdf.Rect(box) + (1, 1, -1, -1)
        # In the source the shortest full line is 15.87 em, the longest short
        # ending is 14.16 em. Already justified lines keep their full width.
        centered = (right - left < page.rect.width - 2 * MARGIN - 0.1
                    and (right - left) / size < 15)
        commands = BASMALA_TEXT.sub(rb"\nq 0.001 w BT 2 Tr\n\1\nET Q", LINE_START + chunk.rstrip())
        yield Line(label, commands, size, left, right - left, y - top, bottom - y, centered)


def paginate(lines):
    start = 0
    while start < len(lines):
        end = min(start + LINES_PER_PAGE, len(lines))
        if SURAH_RE.match(lines[end - 1].text):
            end -= 1  # Keep the heading with the basmala or first verse.
        yield lines[start:end]
        start = end


def body_ratio(text):
    if SURAH_RE.match(text):
        return 1.2
    return 0.88 if text == BASMALA else 1


def write_page(document, rect, lines, fonts):
    page = document.new_page(width=rect.width, height=rect.height)
    first, last = lines[0], lines[-1]
    ascent = first.above * body_ratio(first.text) / first.size
    descent = last.below * body_ratio(last.text) / last.size
    # Fit the outermost marks to the same 4 mm inset as the two vertical edges.
    body = (rect.height - 2 * MARGIN) / (ascent + LINE_HEIGHT * (len(lines) - 1) + descent)
    top = rect.height - MARGIN - ascent * body
    content = [b"0 g"]
    for i, line in enumerate(lines):
        baseline = top - i * LINE_HEIGHT * body
        content.append(line.render(rect.width, body_ratio(line.text) * body, baseline))
    commands = b"\n".join(content)
    resources = " ".join(f"/{name} {fonts[name]} 0 R" for name in sorted(
        {match.decode() for match in FONT_NAME.findall(commands)}
    ))
    document.xref_set_key(page.xref, "Resources", f"<< /Font << {resources} >> >>")
    stream = document.get_new_xref()
    document.update_object(stream, "<<>>")
    document.update_stream(stream, commands)
    page.set_contents(stream)
    return page


def update_pdf(source, scratch):
    with pymupdf.open(source) as document:
        start = mushaf_start(document)
        end = next((label["startpage"] for label in document.get_page_labels()
                    if label.get("prefix") in (ABOUT_LABEL, INDEX_LABEL)), len(document))
        if end - start not in (604, PAGE_COUNT) or "QCF v4" not in document.metadata["title"]:
            raise ValueError("Expected a complete QCF v4 A5 PDF")
        rect = document[start].rect
        # Preserve the traditional eight-line opening spread.
        lines, fonts = [], {}
        for page in document.pages(start + 2, end):
            fonts.update({font[4]: font[0] for font in page.get_fonts()})
            lines.extend(read_lines(page))
        if len(lines) != 9030:
            raise ValueError("Expected the 9,030 source lines after the opening spread")

        document.set_toc([])
        document.delete_pages(start + 2, len(document) - 1)
        for group in paginate(lines):
            write_page(document, rect, group, fonts)
        if len(document) != start + PAGE_COUNT:
            raise ValueError("Unexpected number of reading pages")

        toc = []
        for page in document.pages(start, len(document)):
            for line in read_lines(page):
                if SURAH_RE.match(line.text):
                    baseline = float(LINE_SOURCE.search(line.commands)[2])
                    toc.append([1, line.text, page.number + 1, rect.height - baseline - line.above - 2])
        if len(toc) != 114:
            raise ValueError("Expected 114 surah headings")
        document.set_toc(toc)
        set_page_labels(document, start, indexed=False)
        document.set_metadata({**document.metadata, "title": f"Liquid Mushaf — QCF v4 Hafs ({EDITION})"})
        document.save(scratch / "body.pdf", garbage=3, deflate=True)
    add_frontmatter(scratch / "body.pdf", scratch / "edition.pdf")
    add_indexes(scratch / "edition.pdf", scratch / PDF.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=PDF)
    args = parser.parse_args()
    with TemporaryDirectory(dir=OUT) as directory:
        scratch = Path(directory)
        update_pdf(args.pdf, scratch)
        (scratch / PDF.name).replace(PDF)
    print(f"Updated {PDF} ({PAGE_COUNT} reading pages)")


if __name__ == "__main__":
    main()
