"""Render supplied Madinah folios and locate word ink in the publisher's Hafs v2 PDF."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
import hashlib
import math
from pathlib import Path
from statistics import median

import pymupdf
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
PDF_SHA256 = "c0d57c9f193e509272d17b9c5bbd6d6ca8077de15e1de6f775d8c7aca64d6406"
FONT_SHA256 = "d560bbbc7a90a4f4d416d206a5ac48bd8a1ad00273d64d232f16ca54941bd041"
MARKER_START = 622  # The Word PDF emits an Arabic-Indic digit ligature per ornament.


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class PdfWord:
    image: Image.Image
    font_px: float
    bbox_px: tuple
    status: str


@dataclass(frozen=True)
class Glyph:
    gid: int
    x: float
    y: float
    size: float


class PublisherFont:
    def __init__(self, path):
        import uharfbuzz as hb
        from fontTools.ttLib import TTFont

        if digest(path) != FONT_SHA256:
            raise ValueError("The PDF word locator requires the matching publisher v2 font")
        self.font = hb.Font(hb.Face(path.read_bytes()))
        with TTFont(path) as tt:
            self.units = tt["head"].unitsPerEm
            names = tt.getGlyphOrder()
            classes = tt["GDEF"].table.GlyphClassDef.classDefs
            self.marks = {i for i, name in enumerate(names) if classes.get(name) == 3}
            self.boxes = {}
            for i, name in enumerate(names):
                glyph = tt["glyf"][name]
                if glyph.numberOfContours:
                    self.boxes[i] = (glyph.xMin, glyph.yMin, glyph.xMax, glyph.yMax)

    @lru_cache(maxsize=16000)
    def shape(self, text):
        import uharfbuzz as hb

        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf)
        x = 0
        out = []
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            if info.codepoint in self.boxes:
                out.append((info.codepoint, x + pos.x_offset, pos.y_offset))
            x += pos.x_advance
        return out

    def painted_rect(self, glyph):
        left, bottom, right, top = self.boxes[glyph.gid]
        scale = glyph.size / self.units
        return pymupdf.Rect(glyph.x + left * scale, glyph.y - top * scale,
                            glyph.x + right * scale, glyph.y - bottom * scale)


class ReferencePDF:
    def __init__(self, path, offset=0, dpi=300, official_font=None):
        self.path = Path(path).resolve()
        self.offset = offset
        self.dpi = dpi
        if dpi < 300:
            raise ValueError("Use at least 300 dpi for the printed-reference evidence")
        self.sha256 = digest(self.path)
        # A renamed copy of a project output is still a dependent reference.
        generated = (
            "Madinah-Mushaf-DigitalKhatt.pdf",
            "Madinah-Mushaf-DigitalKhatt-Tajweed.pdf",
            "Madinah-Mushaf-KFGQPC-QCF-v4-A5-v7.pdf",
            "proofs/Madinah-Mushaf-Tajweed-width-test-6pct.pdf",
        )
        for name in generated:
            project_pdf = ROOT / "output" / name
            if not project_pdf.is_file():
                continue
            if (project_pdf.stat().st_size == self.path.stat().st_size
                    and digest(project_pdf) == self.sha256):
                raise ValueError(f"{project_pdf.name} is a project-generated PDF")
        self.font = None
        if self.sha256 == PDF_SHA256 and offset:
            raise ValueError("The publisher v2 PDF maps printed folio 1 to physical page 1")
        if official_font:
            if self.sha256 != PDF_SHA256:
                raise ValueError("The publisher v2 word map requires its 604-page PDF with offset zero")
            self.font = PublisherFont(Path(official_font))
        self.document = None

    def __enter__(self):
        self.document = pymupdf.open(self.path)
        return self

    def __exit__(self, *exc):
        self.document.close()

    def page(self, folio):
        physical = folio + self.offset
        if not 1 <= folio <= 604 or not 1 <= physical <= len(self.document):
            raise ValueError(f"Folio {folio} maps outside the reference at PDF page {physical}")
        return self.document[physical - 1]

    def _glyphs(self, page, number):
        native = []
        footer = []
        for span in page.get_texttrace():
            if "kfgqpc_hafs_uthmanic" in span["font"]:
                for _, gid, (x, y), _ in span["chars"]:
                    if gid in self.font.boxes:
                        native.append(Glyph(gid, x, y, span["size"]))
            elif "Uthman Taha" in span["font"]:
                for code, _, (x, y), _ in span["chars"]:
                    if 708 < y < 745 and chr(code).isdecimal():
                        footer.append((x, chr(code)))
        footer_digits = "".join(c for _, c in sorted(footer))
        if not footer_digits or int(footer_digits) != number:
            raise ValueError(f"Publisher PDF footer on folio {number} reads {footer_digits!r}")
        # Word can vertically offset the glyphs in a stacked letter. Use the
        # dominant baseline of each printed row before ordering bases by x.
        bases = [g for g in native if g.gid not in self.font.marks]
        modes = Counter(round(g.y) for g in bases)
        baselines = []
        for y, _ in modes.most_common():
            if all(abs(y - prior) > 16 for prior in baselines):
                baselines.append(y)
        bases.sort(key=lambda g: (min(baselines, key=lambda y: abs(y - g.y)), -g.x))
        marks = defaultdict(list)
        for g in native:
            if g.gid in self.font.marks:
                marks[g.gid].append(g)
        return bases, marks

    def _locate(self, page, number, rows):
        bases, marks = self._glyphs(page, number)
        gids = [b.gid for b in bases]
        actual_markers = [i for i, g in enumerate(gids) if MARKER_START < g <= MARKER_START + 286]
        expected_markers = [MARKER_START + row["aya_no"] for row in rows]
        if [gids[i] for i in actual_markers] != expected_markers:
            return {}, [f"Folio {number}: printed ornament sequence differs from supplied records"]
        located = {}
        issues = []
        begin = 0
        for row, end in zip(rows, actual_markers):
            key = row["sura_no"], row["aya_no"]
            tokens = row["aya_text"].split()
            # The data has a presentation-form code per number. Only our
            # search template uses the number visibly printed in the PDF.
            if tokens[-1] != chr(0xFBFF + key[1]):
                raise ValueError(f"Unexpected publisher number at {key}")
            shaped = [self.font.shape(t) for t in tokens[:-1]]
            target = []
            starts = []
            for shape in shaped:
                starts.append(len(target))
                target.extend(g for g, _, _ in reversed(shape) if g not in self.font.marks)
            starts.append(len(target))
            sequence = gids[begin:end]
            blocks = []
            aligned = {}
            if target and sequence[-len(target):] == target:
                blocks = [(0, len(sequence) - len(target), len(target))]
            else:
                # Only use a consecutive alignment which is unique within this
                # bounded ayah on both sides. Repeated isolated letters can
                # otherwise assign a word to the wrong printed position.
                matcher = SequenceMatcher(None, target, sequence, autojunk=False)
                for i, j, count in matcher.get_matching_blocks():
                    if count >= 3 and unique_run(target, i, count) and unique_run(sequence, j, count):
                        blocks.append((i, j, count))
                # Word and HarfBuzz sometimes select different joining
                # alternates from this same font. A length-preserving
                # replacement between identified neighbors can supply a
                # review crop. Its status must retain the disagreement.
                for tag, i, stop, j, end_j in matcher.get_opcodes():
                    if tag == "equal":
                        aligned.update((k, j + k - i) for k in range(i, stop))
                    if tag == "replace" and stop - i == end_j - j <= 2:
                        left = i == 0 or any(b + n == i and c + n == j for b, c, n in blocks)
                        right = stop == len(target) or any(b == stop and c == end_j for b, c, _ in blocks)
                        if left and right:
                            aligned.update((k, j + k - i) for k in range(i, stop))
            for ix, shape in enumerate(shaped, 1):
                first, last = starts[ix - 1], starts[ix]
                match = next(((j + first - i, j + last - i) for i, j, n in blocks
                              if i <= first < last <= i + n), None)
                alternate = False
                if match is None and first < last and all(i in aligned for i in range(first, last)):
                    j = aligned[first]
                    if (all(aligned[i] == j + i - first for i in range(first, last))
                            and sequence[j:j + last - first] != target[first:last]):
                        match = j, j + last - first
                        alternate = True
                if match is None:
                    issues.append(f"{key[0]}:{key[1]} word {ix}: PDF base glyph alignment unresolved")
                    continue
                segment = bases[begin + match[0]:begin + match[1]]
                rect, size, status = self._word_box(shape, segment, marks)
                located[key + (ix,)] = rect, size, "candidate" if alternate else status
                if alternate:
                    issues.append(f"{key[0]}:{key[1]} word {ix}: printed base glyph differs from shaped template")
            glyph = bases[end]
            located[key + (len(tokens),)] = self.font.painted_rect(glyph), glyph.size, "matched"
            begin = end + 1
        return located, issues

    def _word_box(self, shape, segment, marks):
        size = segment[0].size
        scale = size / self.font.units
        predicted_bases = [g for g in reversed(shape) if g[0] not in self.font.marks]
        dx = median(g.x - x * scale for g, (_, x, _) in zip(segment, predicted_bases))
        dy = median(g.y + y * scale for g, (_, _, y) in zip(segment, predicted_bases))
        rect = pymupdf.Rect()
        for glyph in segment:
            rect |= self.font.painted_rect(glyph)
        claimed = set()
        status = "matched"
        for gid, x, y in shape:
            if gid not in self.font.marks:
                continue
            at_x, at_y = dx + x * scale, dy - y * scale
            candidates = sorted(((math.hypot(g.x - at_x, g.y - at_y), i, g)
                                 for i, g in enumerate(marks[gid])
                                 if abs(g.x - at_x) <= 0.3 * size and abs(g.y - at_y) <= 0.6 * size
                                 and (gid, i) not in claimed), key=lambda t: t[0])
            if candidates:
                dist, i, glyph = candidates[0]
                rect |= self.font.painted_rect(glyph)
                claimed.add((gid, i))
                if len(candidates) > 1 and candidates[1][0] - dist < size * 0.08:
                    status = "candidate"
            else:
                # Keep the location of an unlocalized expected mark visible,
                # with room for Word's different placement. Never count that
                # expansion as positive evidence of a mark in the page image.
                guess = self.font.painted_rect(Glyph(gid, at_x, at_y, size))
                rect |= guess + (-size * .15, -size * .2, size * .15, size * .2)
                status = "candidate"
        return rect, size, status

    def folio(self, number, rows_for_folio, png_path=None):
        page = self.page(number)
        pix = page.get_pixmap(dpi=self.dpi, colorspace=pymupdf.csGRAY, alpha=False)
        if png_path is not None:
            path = Path(png_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            pix.save(str(path))
        if self.font is None:
            return {}, [f"Folio {number}: full image available for manual mapping"]
        located, issues = self._locate(page, number, rows_for_folio)
        raster = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        words = {}
        scale = self.dpi / 72
        for key, (rect, size, status) in located.items():
            rect = (rect + (-1, -1, 1, 1)) & page.rect
            bbox = tuple((rect * pymupdf.Matrix(scale, scale)).irect)
            words[key] = PdfWord(raster.crop(bbox), size * scale, bbox, status)
            if status == "candidate":
                issues.append(f"{key[0]}:{key[1]} word {key[2]}: PDF glyph geometry requires visual review")
        return words, issues


def unique_run(sequence, start, count):
    fragment = sequence[start:start + count]
    return all(i == start or sequence[i:i + count] != fragment
               for i, value in enumerate(sequence) if value == fragment[0])
