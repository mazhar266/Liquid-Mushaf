"""Screen an observed raster against a known Hafs word or publisher PDF crop.

Inputs are dark ink on a light background. Font sizes are physical *image*
pixels per em, including device scale or PDF raster resolution. A match means
the observed ink is consistent with the reference at the supplied resolution.
"""

from functools import lru_cache
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps
import pymupdf
import uharfbuzz as hb


FIRST_MARKER = 0xFC00
MARKER_COUNT = 286


def _positive_ink(image):
    if "A" in image.getbands():
        background = Image.new("RGBA", image.size, "white")
        background.alpha_composite(image.convert("RGBA"))
        image = background
    ink = ImageOps.invert(image.convert("L"))
    box = ink.point(lambda n: 255 if n >= 24 else 0).getbbox()
    return ink.crop(box) if box else Image.new("L", (0, 0))


def _axis_offsets(ref_mass, observed_mass):
    def center(mass):
        return np.dot(np.arange(len(mass)), mass) / mass.sum()

    size_diff = len(ref_mass) - len(observed_mass)
    centers = {0, size_diff, round(size_diff / 2), round(center(ref_mass) - center(observed_mass))}
    return sorted({c + delta for c in centers for delta in (-1, 0, 1)})


def _aligned(reference, observed):
    """Translate only. Cropping away a whole upper mark must not move the base."""
    rh, rw = reference.shape
    oh, ow = observed.shape
    x_offsets = _axis_offsets(reference.sum(axis=0), observed.sum(axis=0))
    y_offsets = _axis_offsets(reference.sum(axis=1), observed.sum(axis=1))
    best = (-1, 0, 0)
    for y in y_offsets:
        y1, y2 = max(0, y), min(rh, y + oh)
        if y1 >= y2:
            continue
        ref_rows = reference[y1:y2]
        obs_rows = observed[y1 - y:y2 - y]
        for x in x_offsets:
            x1, x2 = max(0, x), min(rw, x + ow)
            if x1 >= x2:
                continue
            shared = int(np.minimum(ref_rows[:, x1:x2], obs_rows[:, x1 - x:x2 - x]).sum())
            if shared > best[0]:
                best = (shared, x, y)
    _, x, y = best
    x0, y0 = min(0, x), min(0, y)
    shape = max(rh, y + oh) - y0, max(rw, x + ow) - x0
    ref, obs = np.zeros(shape, np.uint8), np.zeros(shape, np.uint8)
    ref[-y0:rh - y0, -x0:rw - x0] = reference
    obs[y - y0:y + oh - y0, x - x0:x + ow - x0] = observed
    return ref, obs


def _support(ink):
    # FreeType and browser antialiasers can put the same edge on adjacent pixels.
    return np.asarray(Image.fromarray(ink).filter(ImageFilter.MaxFilter(3))) >= 28


def _pixel_result(observed, reference, font_px):
    if not observed.getbbox() or not reference.getbbox():
        return {"status": "review", "distance": 1.0,
                "missing": int(np.count_nonzero(np.asarray(reference) >= 112)),
                "extra": int(np.count_nonzero(np.asarray(observed) >= 112)),
                "diagnostic": "No visible ink in observed crop or reference"}
    ref, obs = _aligned(np.asarray(reference), np.asarray(observed))
    # Subpixel origins and hinting are especially visible on the fine outer
    # strokes of an ornament. Smooth only the global score, keeping the local
    # missing/extra pixel check and the independent numeral comparison sharp.
    radius = max(1.05, font_px / 30)
    padded = [Image.fromarray(np.pad(ink, math.ceil(2 * radius))) for ink in (ref, obs)]
    smooth_ref, smooth_obs = (np.asarray(im.filter(ImageFilter.GaussianBlur(0.65))) for im in padded)
    shared = int(np.minimum(smooth_ref, smooth_obs).sum())
    distance = 1 - 2 * shared / (int(smooth_ref.sum()) + int(smooth_obs.sum()))
    # A numeral or small attached mark can change appreciably in one area
    # while every dark pixel remains within one pixel of some other stroke.
    density_ref, density_obs = (np.asarray(im.filter(ImageFilter.GaussianBlur(radius)), dtype=np.int16)
                                for im in padded)
    peak = int(np.max(np.abs(density_ref - density_obs)))
    missing = int(np.count_nonzero((ref >= 112) & ~_support(obs)))
    extra = int(np.count_nonzero((obs >= 112) & ~_support(ref)))
    # Count local residual ink in absolute pixels. A missing vowel on a long
    # word can be nearly invisible in a whole-word overlap percentage.
    reasons = []
    if font_px < 24:
        reasons.append("Small signs unresolved below 24 image pixels per em")
    if missing or extra:
        reasons.append(f"Unmatched ink pixels (reference {missing}, observed {extra})")
    if peak > 60:
        reasons.append("Concentrated change in local ink density")
    if distance > 0.18:
        reasons.append("Overall outlines differ")
    return {"status": "review" if reasons else "match", "distance": round(distance, 5),
            "missing": missing, "extra": extra, "local_difference": round(peak / 255, 5),
            "diagnostic": ". ".join(reasons) or "Ink consistent with reference at this resolution"}


def compare_ink(crop, reference_crop, font_px, *, reference_font_px=None):
    """Compare two raster crops, scaling by their known em sizes, without fitting shapes."""
    reference_font_px = font_px if reference_font_px is None else reference_font_px
    if not all(math.isfinite(n) and n > 0 for n in (font_px, reference_font_px)):
        raise ValueError("Both pixel sizes must be positive and finite")
    reference = _positive_ink(reference_crop)
    if reference.width and font_px != reference_font_px:
        scale = font_px / reference_font_px
        size = tuple(max(1, round(d * scale)) for d in reference.size)
        reference = reference.resize(size, Image.Resampling.LANCZOS)
    result = _pixel_result(_positive_ink(crop), reference, min(font_px, reference_font_px))
    result["reference"] = "raster"
    return result


class WordInkRecognizer:
    """Shape independent official Unicode using the supplied, unmodified Hafs face."""

    def __init__(self, reference_font):
        path = Path(reference_font)
        self._font = hb.Font(hb.Face(path.read_bytes()))
        hb.ot_font_set_funcs(self._font)
        # A reusable page lets MuPDF draw HarfBuzz's positioned glyph IDs at
        # arbitrary resolutions. Its font resource retains the supplied bytes.
        self._document = pymupdf.open()
        self._page = self._document.new_page()
        self._page.insert_font(fontname="Hafs", fontfile=str(path))
        self._stream = self._document.get_new_xref()
        self._document.update_object(self._stream, "<<>>")
        self._document.update_stream(self._stream, b"")
        self._page.set_contents(self._stream)
        self._word = lru_cache(maxsize=4096)(self._render_word)
        self._marker_bank = lru_cache(maxsize=3)(self._make_marker_bank)

    def _render_word(self, word, font_px):
        if not word or not math.isfinite(font_px) or font_px <= 0:
            raise ValueError("A source word and a positive, finite font size are required")
        buf = hb.Buffer()
        buf.add_str(word)
        buf.direction, buf.script, buf.language = "rtl", "Arab", "ar"
        hb.shape(self._font, buf)
        scale = font_px / self._font.face.upem
        pieces = []
        boxes = []
        cursor = 0
        for glyph, pos in zip(buf.glyph_infos, buf.glyph_positions):
            if not glyph.codepoint:
                raise ValueError(f"Reference font lacks a glyph for {word!r}")
            x, y = cursor + pos.x_offset, pos.y_offset
            box = self._font.get_glyph_extents(glyph.codepoint)
            if box and box.width and box.height:
                left, top = x + box.x_bearing, y + box.y_bearing
                boxes.append((left, top + box.height, left + box.width, top))
                pieces.append((x, y, glyph.codepoint))
            cursor += pos.x_advance
        if not pieces:
            return Image.new("L", (1, 1), 255)
        left = min(box[0] for box in boxes)
        bottom = min(box[1] for box in boxes)
        width = math.ceil((max(box[2] for box in boxes) - left) * scale) + 6
        height = math.ceil((max(box[3] for box in boxes) - bottom) * scale) + 6
        self._page.set_mediabox(pymupdf.Rect(0, 0, width, height))
        commands = [f"BT /Hafs {font_px:.6f} Tf"]
        for x, y, gid in pieces:
            commands.append(f"1 0 0 1 {(x-left)*scale+3:.6f} {(y-bottom)*scale+3:.6f} Tm <{gid:04X}> Tj")
        self._document.update_stream(self._stream, ("\n".join(commands) + "\nET").encode("ascii"))
        pix = self._page.get_pixmap(colorspace=pymupdf.csGRAY)
        image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        ink = _positive_ink(image)
        return ImageOps.invert(ink) if ink.width else Image.new("L", (1, 1), 255)

    def template(self, expected, font_px):
        """Return a tight, grayscale, dark-on-white image for evidence galleries."""
        return self._word(expected, font_px).copy()

    @staticmethod
    def _center_window(ink, width, height, dx=0, dy=0):
        x = (ink.width - width) // 2 + dx
        y = (ink.height - height) // 2 + dy
        return np.asarray(ink.crop((x, y, x + width, y + height)), dtype=np.float32) / 255

    def _make_marker_bank(self, font_px):
        # All numbers share a frame. Only pixels that differ among official
        # markers should decide which number is inside that frame.
        w, h = max(3, round(font_px * 0.68)), max(3, round(font_px * 0.48))
        bank = np.stack([self._center_window(ImageOps.invert(self._word(chr(FIRST_MARKER + n), font_px)), w, h)
                         for n in range(MARKER_COUNT)])
        variable = np.ptp(bank, axis=0) > 0.15
        return w, h, variable, bank[:, variable]

    def compare(self, crop, expected, font_px):
        """Return reference-consistency status, residual pixel counts and diagnostics."""
        template = self._word(expected, font_px)
        observed = _positive_ink(crop)
        result = _pixel_result(observed, ImageOps.invert(template), font_px)
        result["reference"] = "font"
        if len(expected) != 1 or not FIRST_MARKER <= ord(expected) < FIRST_MARKER + MARKER_COUNT:
            return result
        if not observed.width:
            return result
        w, h, variable, bank = self._marker_bank(font_px)
        # Integer registration allows for a half-pixel origin difference. Rank
        # all numbers, including nonadjacent lookalikes, in the reference face.
        scores = np.full(MARKER_COUNT, np.inf)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                pixels = self._center_window(observed, w, h, dx, dy)[variable]
                scores = np.minimum(scores, np.mean(np.abs(bank - pixels), axis=1))
        first, second = np.argsort(scores)[:2]
        expected_no = ord(expected) - FIRST_MARKER + 1
        lead = float(scores[second] - scores[first])
        result.update(expected_marker=expected_no, closest_marker=int(first + 1), marker_margin=round(lead, 5))
        if first + 1 != expected_no or lead < 0.006:
            result.update(status="review", diagnostic=f"Ornament expected {expected_no}, closest template "
                          f"{first + 1}, runner-up {second + 1}, margin {lead:.4f}")
        return result
