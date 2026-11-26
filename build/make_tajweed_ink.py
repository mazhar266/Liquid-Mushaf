"""Build the optional COLR v0 word font with fonttools and uharfbuzz."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import uharfbuzz as hb
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.fontBuilder import FontBuilder
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
from fontTools.varLib.instancer import instantiateVariableFont

from make_epub import BUILD, FONT_PATH, load_pages
from tajweed import glyph_colors, ink_word_codes, load_tajweed, source_digest


INK_FONT = BUILD / "tajweed_ink.ttf"
INK_METADATA = BUILD / "tajweed_ink.json"
FAMILY = "Liquid Quran Tajweed Ink"
FOREGROUND = 0xFFFF


def shape_layers(word, runs, shaper, names, palette):
    buffer = hb.Buffer()
    buffer.add_str(word)
    buffer.direction, buffer.script, buffer.language = "rtl", "Arab", "ar"
    buffer.cluster_level = hb.BufferClusterLevel.CHARACTERS
    hb.shape(shaper, buffer)
    infos = buffer.glyph_infos

    inks = glyph_colors(word, infos, runs, palette)

    layers = {}
    pen = 0
    for info, pos in zip(infos, buffer.glyph_positions):
        bounds = shaper.get_glyph_extents(info.codepoint)
        if bounds and bounds.width and bounds.height:
            component = (names[info.codepoint], pen + pos.x_offset, pos.y_offset)
            layers.setdefault(inks.get(info.cluster, FOREGROUND), []).append(component)
        pen += pos.x_advance
    if FOREGROUND in layers:
        layers = {FOREGROUND: layers[FOREGROUND], **layers}
    return pen, layers


def composite(parts, outlines):
    glyph = Glyph()
    glyph.numberOfContours = -1
    glyph.components = []
    for name, x, y in parts:
        component = GlyphComponent()
        component.glyphName, component.x, component.y, component.flags = name, x, y, 0
        glyph.components.append(component)
    # Translations preserve each component's original outline bounds.
    glyph.xMin = min(outlines[n].xMin + x for n, x, y in parts)
    glyph.xMax = max(outlines[n].xMax + x for n, x, y in parts)
    glyph.yMin = min(outlines[n].yMin + y for n, x, y in parts)
    glyph.yMax = max(outlines[n].yMax + y for n, x, y in parts)
    return glyph


def build_font(path, word_codes, palette):
    shaper = hb.Font(hb.Face(FONT_PATH.read_bytes()))
    hb.ot_font_set_funcs(shaper)
    with TTFont(FONT_PATH, recalcTimestamp=False) as font:
        instantiateVariableFont(font, {"wght": 400}, inplace=True)
        for tag in ("GDEF", "GSUB", "GPOS", "STAT"):
            del font[tag]
        outlines, metrics = font["glyf"], font["hmtx"].metrics
        original = font.getGlyphOrder()[:]
        order = list(original)
        paints, layer_names, cmap = {}, {}, {}
        palette_indexes = {color: i for i, color in enumerate(palette)}
        for (word, runs), code in word_codes.items():
            advance, layers = shape_layers(word, runs, shaper, original, palette_indexes)
            word_name = f"w{code:X}"
            paints[word_name] = []
            for ink, components in layers.items():
                key = tuple(components)
                if key not in layer_names:
                    layer_name = f"layer{len(layer_names)}"
                    glyph = composite(key, outlines)
                    outlines[layer_name] = glyph
                    metrics[layer_name] = (0, glyph.xMin)
                    order.append(layer_name)
                    layer_names[key] = layer_name
                paints[word_name].append((layer_names[key], ink))
            # Also provide a conventional complete outline for monochrome
            # font renderers. Layer glyphs share the parent glyph's origin.
            glyph = composite([(layer, 0, 0) for layer, _ in paints[word_name]], outlines)
            outlines[word_name] = glyph
            metrics[word_name] = (advance, glyph.xMin)
            order.append(word_name)
            cmap[code] = word_name

        # CSS tests 1ch to detect a loaded paint font. Other faces render a
        # normal zero; this otherwise unused character has a 12-em advance.
        sentinel = "inkMetricZero"
        outlines[sentinel] = Glyph()
        metrics[sentinel] = (12 * shaper.face.upem, 0)
        order.append(sentinel)
        cmap[ord("0")] = sentinel
        if len(order) > 65535 or sum(map(len, paints.values())) > 65535:
            raise ValueError("Word font exceeds a TrueType or COLR v0 table limit")
        font.setGlyphOrder(order)
        FontBuilder(font=font).setupCharacterMap(cmap)
        colors = [tuple(c / 255 for c in bytes.fromhex(value[1:])) + (1.0,)
                  for value in palette.values()]
        font["CPAL"] = buildCPAL([colors])
        font["COLR"] = buildCOLR(paints, version=0, glyphMap=font.getReverseGlyphMap())
        font["post"].formatType = 3.0
        names = font["name"]
        for name_id in (1, 2, 3, 4, 6, 16, 17, 18, 21, 22, 25):
            names.removeNames(nameID=name_id)
        for name_id, value in {1: FAMILY, 2: "Regular", 3: FAMILY + " 1.0",
                               4: FAMILY, 6: "LiquidQuranTajweedInk-Regular"}.items():
            names.setName(value, name_id, 3, 1, 0x409)
            names.setName(value, name_id, 1, 0, 0)
        font.save(path)


def main():
    pages = load_pages()
    tajweed = load_tajweed(pages)
    words = ink_word_codes(pages, tajweed)
    with TemporaryDirectory(dir=BUILD) as scratch:
        path = Path(scratch) / INK_FONT.name
        build_font(path, words, tajweed.palette)
        metadata = {
            "sourceSha256": source_digest(pages),
            "annotationSha256": source_digest([tajweed.palette, tajweed.pages]),
            "baseFontSha256": hashlib.sha256(FONT_PATH.read_bytes()).hexdigest(),
            "inkSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "wordCount": len(words),
        }
        record = Path(scratch) / INK_METADATA.name
        record.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        path.replace(INK_FONT)
        record.replace(INK_METADATA)
    print(f"Built {INK_FONT.name} with {len(words):,} annotated words.")


if __name__ == "__main__":
    main()
