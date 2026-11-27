"""Build Liquid Mushaf Wide Regular from DigitalKhatt New Madina (fontTools 4.66.1)."""

import hashlib
from copy import copy

from fontTools.misc.fixedTools import otRound
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables
from fontTools.varLib.instancer import instantiateVariableFont

from make_epub import FONT_FAMILY, FONT_PATH, READING_FONT, WORD_WIDTH_FACTOR

SOURCE_SHA256 = "9daf0806fc7f1b79acdfbd23f3e3ec5c31b6e006329117590e7f239b9a62753b"


def wide(value):
    return otRound(value * WORD_WIDTH_FACTOR)


def preserve_glyphs(font):
    # The numbered ligatures use both standalone outlines and shared components.
    glyf = font["glyf"]
    saved = {n for n in font.getGlyphOrder() if n.startswith(("endofaya", "space"))}
    saved.update((".notdef", "linefeed"))
    pending = list(saved)
    while pending:
        glyph = glyf[pending.pop()]
        if glyph.isComposite():
            for component in glyph.components:
                if component.glyphName not in saved:
                    saved.add(component.glyphName)
                    pending.append(component.glyphName)
    return saved


def widen_outlines(font, saved):
    glyf = font["glyf"]
    metrics = font["hmtx"].metrics
    for name in font.getGlyphOrder():
        if name in saved:
            continue
        glyph = glyf[name]
        if glyph.isComposite():
            # This release uses translation-only components. Their outlines
            # are widened once under their own glyph names.
            for component in glyph.components:
                component.x = wide(component.x)
        elif glyph.numberOfContours:
            for i, (x, y) in enumerate(glyph.coordinates):
                glyph.coordinates[i] = wide(x), y
        advance, bearing = metrics[name]
        metrics[name] = wide(advance), wide(bearing)
    os2 = font["OS/2"]
    for field in ("xAvgCharWidth", "ySubscriptXSize", "ySubscriptXOffset",
                  "ySuperscriptXSize", "ySuperscriptXOffset"):
        setattr(os2, field, wide(getattr(os2, field)))


def wide_position(value, glyph, saved):
    if value is None or glyph in saved:
        return value
    result = copy(value)
    for field in ("XPlacement", "XAdvance"):
        if hasattr(result, field):
            setattr(result, field, wide(getattr(result, field)))
    return result


def widen_positioning(font, saved):
    # Walk extension and nested lookup tables so mark-to-base, mark-to-mark,
    # and cursive anchors follow the outlines in every contextual alternate.
    pending = [font["GPOS"].table]
    seen = set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, otTables.Anchor):
            node.XCoordinate = wide(node.XCoordinate)
        elif isinstance(node, otTables.SinglePos) and node.ValueFormat & 5:
            names = node.Coverage.glyphs
            # Some SinglePos records cover both letters and ayah ornaments.
            values = [node.Value] * len(names) if node.Format == 1 else node.Value
            node.Value = [wide_position(v, n, saved) for n, v in zip(names, values)]
            node.Format = 2
        elif isinstance(node, otTables.PairPos) and (node.ValueFormat1 | node.ValueFormat2) & 5:
            for first, pairs in zip(node.Coverage.glyphs, node.PairSet):
                for pair in pairs.PairValueRecord:
                    pair.Value1 = wide_position(pair.Value1, first, saved)
                    pair.Value2 = wide_position(pair.Value2, pair.SecondGlyph, saved)
        pending.extend(entry.value for entry in node.iterSubTables())


def rename(font):
    names = font["name"]
    replacements = {
        1: FONT_FAMILY, 2: "Regular", 3: "LiquidMushafWide-Regular-1.000",
        4: FONT_FAMILY + " Regular", 5: "Version 1.000", 6: "LiquidMushafWide-Regular",
        8: "Liquid Mushaf project", 16: FONT_FAMILY, 17: "Regular", 21: FONT_FAMILY, 22: "Regular",
    }
    for record in list(names.names):
        if record.nameID in replacements:
            names.setName(replacements[record.nameID], record.nameID, record.platformID,
                          record.platEncID, record.langID)
    names.setName("Derived from DigitalKhatt New Madina by Amine Anane and Tarteel Inc. "
                  "The Liquid Mushaf project widened the lettering by six percent.",
                  10, 3, 1, 0x409)
    names.removeNames(nameID=25)  # Variable PostScript name prefix
    names.removeUnusedNames(font)
    font["head"].fontRevision = 1.0


def main():
    if hashlib.sha256(FONT_PATH.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the unmodified DigitalKhatt fonts-v0.1.0 release")
    with TTFont(FONT_PATH, recalcTimestamp=False) as font:
        instantiateVariableFont(font, {"wght": 400}, inplace=True)
        del font["STAT"]
        saved = preserve_glyphs(font)
        widen_outlines(font, saved)
        widen_positioning(font, saved)
        rename(font)
        font.save(READING_FONT)
    print(f"Wrote {READING_FONT.name}")


if __name__ == "__main__":
    main()
