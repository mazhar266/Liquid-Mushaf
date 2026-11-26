"""Load DigitalKhatt's color ranges against their exact Unicode source lines."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path


ANNOTATIONS = Path(__file__).resolve().parents[1] / "data" / "digitalkhatt-tajweed.json"


def source_digest(pages):
    text = json.dumps(pages, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class Tajweed:
    palette: dict
    pages: list


def iter_colored_words(line, runs):
    """Keep space-delimited words and return their colors in word-local coordinates."""
    start = 0
    for word in line.split(" "):
        end = start + len(word)
        pattern = tuple((max(a, start) - start, min(b, end) - start, color)
                        for a, b, color in runs if a < end and b > start)
        yield word, pattern
        start = end + 1


def ink_word_codes(pages, tajweed):
    """Assign each distinct spelling and recitation pattern a stable paint glyph."""
    codes = {}
    for page, rows in zip(pages, tajweed.pages):
        for line, runs in zip(page, rows):
            for key in iter_colored_words(line, runs):
                if key[1] and key not in codes:
                    codes[key] = 0xF0000 + len(codes)
    return codes


def glyph_colors(text, infos, runs, palette):
    """Associate shaped glyph clusters with the colors of their visible characters."""
    labels = [None] * len(text)
    for start, end, name in runs:
        labels[start:end] = [name] * (end - start)
    starts = sorted({info.cluster for info in infos})
    colors = {}
    for start, end in zip(starts, starts[1:] + [len(text)]):
        # HarfBuzz can place a visible mark and an invisible CGJ in one cluster.
        names = {labels[i] for i in range(start, end) if text[i] != "\u034f"}
        if len(names) > 1:
            raise ValueError(f"Incompatible colors on a single glyph: {text[start:end]!r}")
        name = next(iter(names), None)
        if name is not None:
            colors[start] = palette[name]
    return colors


def load_tajweed(pages):
    data = json.loads(ANNOTATIONS.read_text(encoding="utf-8"))
    if data["source"]["inputSha256"] != source_digest(pages):
        raise ValueError("The tajweed annotations refer to a different Quran text.")
    palette = data["palette"]
    if not palette or any(not re.fullmatch(r"[a-z][a-z0-9]*", name)
                          or not re.fullmatch(r"#[0-9a-fA-F]{6}", color)
                          for name, color in palette.items()):
        raise ValueError("Invalid tajweed palette.")
    rows = data["pages"]
    if len(rows) != len(pages) or len(rows) != data["pageCount"]:
        raise ValueError("Tajweed page count does not match the source.")
    lines = ranges = labeled = 0
    for p, (page, page_rows) in enumerate(zip(pages, rows), 1):
        if len(page) != len(page_rows):
            raise ValueError(f"Tajweed line count does not match page {p}.")
        lines += len(page)
        for lno, (line, runs) in enumerate(zip(page, page_rows), 1):
            previous = 0
            for start, end, name in runs:
                if not previous <= start < end <= len(line) or name not in palette:
                    raise ValueError(f"Invalid tajweed range on page {p}, line {lno}.")
                previous = end
                ranges += 1
                labeled += end - start
    if (lines, ranges, labeled) != (data["lineCount"], data["runCount"], data["labeledCharacters"]):
        raise ValueError("Tajweed annotation totals do not match the export.")
    return Tajweed(palette, rows)
