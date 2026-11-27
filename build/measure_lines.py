"""Refresh the optional line metrics with Python and uharfbuzz (0.56.2 for the bundled cache)."""

import hashlib
import json

import uharfbuzz as hb

from make_epub import BUILD, READING_FONT, load_pages, source_digest


WIDTHS_JSON = BUILD / "madina_line_widths.json"


def measure(font, text):
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.direction = "rtl"
    buffer.script = "Arab"
    buffer.language = "ar"
    hb.shape(font, buffer)
    return sum(glyph.x_advance for glyph in buffer.glyph_positions)


def main():
    pages = load_pages()
    font_bytes = READING_FONT.read_bytes()
    face = hb.Face(font_bytes)
    font = hb.Font(face)
    font.scale = (face.upem, face.upem)
    hb.ot_font_set_funcs(font)
    widths = [[measure(font, line) for line in page] for page in pages]
    data = {
        "sourceSha256": source_digest(pages),
        "fontSha256": hashlib.sha256(font_bytes).hexdigest(),
        "harfBuzz": hb.version_string(),
        "unitsPerEm": face.upem,
        "widths": widths,
    }
    encoded = json.dumps(data, separators=(",", ":"))
    # One row per page keeps regenerated measurements comparable in Git.
    with WIDTHS_JSON.open("w", encoding="utf-8", newline="\n") as out:
        out.write(encoded.replace("],[", "],\n[") + "\n")
    print(f"Measured {sum(map(len, pages))} lines in {len(pages)} pages; wrote {WIDTHS_JSON.name}")


if __name__ == "__main__":
    main()
