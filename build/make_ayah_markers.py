"""Regenerate ayah_markers.zip with uharfbuzz 0.56.2 and Pillow 12.3.0."""

import hashlib
import io
import zipfile
from pathlib import Path

import uharfbuzz as hb
from PIL import Image


BUILD = Path(__file__).resolve().parent
FONT = BUILD.parent / "data" / "DigitalKhattNewMadina-VF.ttf"
FONT_SHA256 = "9daf0806fc7f1b79acdfbd23f3e3ec5c31b6e006329117590e7f239b9a62753b"
OUTPUT = BUILD / "ayah_markers.zip"
SIZE = (128, 168)
ARABIC_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def marker_png(font, raster, number):
    buffer = hb.Buffer()
    buffer.add_str("۝" + str(number).translate(ARABIC_INDIC))
    buffer.direction, buffer.script, buffer.language = "rtl", "Arab", "ar"
    hb.shape(font, buffer)
    glyph, = buffer.glyph_infos
    position, = buffer.glyph_positions
    # The EPUB sets width, height and baseline from these metrics (1000 units/em).
    if (font.get_glyph_extents(glyph.codepoint) != (0, 885, 864, -1134)
            or (position.x_advance, position.x_offset, position.y_offset) != (864, 0, 0)):
        raise ValueError(f"Unexpected metrics for ayah {number}")

    raster.draw_glyph(font, glyph.codepoint)
    bitmap = raster.render()
    mask = Image.frombytes("L", SIZE, bitmap.buffer, "raw", "L", bitmap.extents.stride, -1)
    # One dark ink with 16 coverage levels preserves antialiasing on EPUB
    # themes. Kindle Previewer composites transparent pixels onto white.
    indexed = mask.point([round(alpha * 15 / 255) for alpha in range(256)], "P")
    indexed.putpalette([255, 255, 255] + [27, 27, 27] * 15)
    png = io.BytesIO()
    indexed.save(png, format="PNG", bits=4, transparency=bytes(range(0, 256, 17)), optimize=True)
    return png.getvalue()


def main():
    data = FONT.read_bytes()
    if hashlib.sha256(data).hexdigest() != FONT_SHA256:
        raise ValueError("Expected DigitalKhatt New Madina from the fonts-v0.1.0 release")
    font = hb.Font(hb.Face(data))
    raster = hb.RasterDraw()
    scale = SIZE[0] / 864
    raster.transform = (scale, 0, 0, scale, 0, 249 * scale)
    raster.extents = hb.RasterExtents(0, 0, *SIZE)

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as out:
        for number in range(1, 287):
            # ZipInfo defaults to a fixed 1980 timestamp and stored compression.
            entry = zipfile.ZipInfo(f"ayah-{number:03}.png")
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            out.writestr(entry, marker_png(font, raster, number))
    OUTPUT.write_bytes(archive.getvalue())
    print(f"Wrote {OUTPUT.name} with 286 numbered ayah markers")


if __name__ == "__main__":
    main()
