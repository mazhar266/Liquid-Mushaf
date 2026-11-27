"""Rebuild the same-design C and B1 control faces (fontTools 4.66.1)."""

from hashlib import sha256
from pathlib import Path

from fontTools.cffLib.CFF2ToCFF import convertCFF2ToCFF
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from make_epub import FONT_PATH


DIRECTORY = Path(__file__).resolve().parent.parent / "data" / "compatibility"
VARIABLE_SHA = "9daf0806fc7f1b79acdfbd23f3e3ec5c31b6e006329117590e7f239b9a62753b"
CFF2_SHA = "9853e6c1eeba83cfb2303eba5c59a0533906e4d1b47b9cb94798801dc6d78f1c"


def rename(font, family, description):
    names = font["name"]
    ps_name = family.replace(" ", "")
    replacements = {1: family, 2: "Regular", 3: ps_name + "-1.0", 4: family,
                    6: ps_name, 10: description, 16: family, 17: "Regular",
                    21: family, 22: "Regular"}
    for record in list(names.names):
        if record.nameID in replacements:
            names.setName(replacements[record.nameID], record.nameID,
                          record.platformID, record.platEncID, record.langID)
    names.removeNames(nameID=25)


def main():
    cff2 = DIRECTORY / "madina.otf"
    if sha256(cff2.read_bytes()).hexdigest() != CFF2_SHA or (
        sha256(FONT_PATH.read_bytes()).hexdigest() != VARIABLE_SHA
    ):
        raise ValueError("Expected the unmodified DigitalKhatt fonts-v0.1.0 inputs")
    with TTFont(FONT_PATH, recalcTimestamp=False) as font:
        axes = [(axis.axisTag, axis.defaultValue) for axis in font["fvar"].axes]
        if axes != [("wght", 400)]:
            raise ValueError(f"Unexpected regular instance: {axes}")
        instantiateVariableFont(font, dict(axes), inplace=True)
        del font["STAT"]
        rename(font, "Liquid Mushaf Regular", "Static regular instance of DigitalKhatt New Madina.")
        font["name"].removeUnusedNames(font)
        font.save(DIRECTORY / "LiquidMushafRegular.ttf")

    # CFF1 uses CID glyph names; retain the source bounds and the original
    # GIDs in the OpenType shaping tables while re-encoding the same curves.
    with TTFont(cff2, recalcTimestamp=False, recalcBBoxes=False) as font:
        convertCFF2ToCFF(font)
        del font["DSIG"]
        family = "Liquid Mushaf CFF1"
        rename(font, family, "CFF1 conversion of the static DigitalKhatt New Madina OTF.")
        cff = font["CFF "].cff
        cff.fontNames = [family.replace(" ", "")]
        top = cff.topDictIndex[0]
        top.FamilyName = top.FullName = family
        top.FontBBox = [getattr(font["head"], name) for name in ("xMin", "yMin", "xMax", "yMax")]
        font.save(DIRECTORY / "LiquidMushafCFF1.otf")


if __name__ == "__main__":
    main()
