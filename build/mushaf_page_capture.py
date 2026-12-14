"""Capture actual v7 EPUB chapter pixels for word-by-word visual review."""
from collections import Counter, OrderedDict
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from math import ceil, floor
import os
from pathlib import Path
import posixpath
import re
import shutil
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from fontTools.ttLib import TTFont
from PIL import Image
from playwright.sync_api import sync_playwright


@dataclass
class CapturedScreen:
    """Full reading column in document CSS coordinates. Image pixels include device scale."""
    top: int
    image: Image.Image
    left: int = 0


@dataclass
class CapturedWord:
    index: int
    text: str
    kind: str
    image: Image.Image
    box: tuple                 # DOM range, document CSS x0/y0/x1/y1
    crop_box: tuple            # Padded image bounds, same coordinate system
    font_px: float             # Physical screenshot pixels per em
    issues: list


@dataclass
class CapturedAyah:
    number: int
    text: str
    words: list[CapturedWord]
    screens: list[CapturedScreen]
    fonts: list[dict]
    issues: list[str]


MEASURE = r"""numbers => {
    const result = {};
    const requested = new Set(numbers);
    const verses = [...document.querySelectorAll(".quran-text .ayah")];
    const ctx = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas").getContext("2d");
    const rows = new Map();
    for (let v = 0; v < verses.length; v++) {
        const verse = verses[v], id = verse.id;
        // Include neighboring verses to find inter-word gaps across ayah boundaries.
        if (![id, verses[v-1]?.id, verses[v+1]?.id].some(i => requested.has(i))) continue;
        const walker = document.createTreeWalker(verse, NodeFilter.SHOW_TEXT);
        let text = "", node;
        const nodes = [];
        while ((node = walker.nextNode())) {
            if (node.length) nodes.push({node, start: text.length, end: text.length + node.length});
            text += node.data;
        }
        let first = 0;
        const words = [];
        for (const match of text.matchAll(/\S+/gu)) {
            const start = match.index, end = start + match[0].length;
            while (nodes[first].end <= start) first++;
            let last = first;
            while (nodes[last].end < end) last++;
            const range = new Range();
            range.setStart(nodes[first].node, start - nodes[first].start);
            range.setEnd(nodes[last].node, end - nodes[last].start);
            const parent = nodes[first].node.parentElement;
            const rects = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0);
            const box = rects.length ? [
                Math.min(...rects.map(r => r.left)) + window.scrollX,
                Math.min(...rects.map(r => r.top)) + window.scrollY,
                Math.max(...rects.map(r => r.right)) + window.scrollX,
                Math.max(...rects.map(r => r.bottom)) + window.scrollY
            ] : null;
            const kind = parent.closest(".ayah-number") ? "number" : /^[۞۩]+$/u.test(match[0]) ? "sign" : "word";
            const style = getComputedStyle(parent);
            const word = {text: match[0], kind, box, size: parseFloat(style.fontSize),
                          rows: new Set(rects.map(r => Math.round(r.top))).size};
            if (box) {
                // Bearings may extend beyond the advance on either side, especially for waqf signs.
                // Canvas supplies only a guide to the gap. Every crop pixel comes from the screen.
                ctx.font = style.font;
                ctx.direction = style.direction;
                ctx.textAlign = "right";
                const metrics = ctx.measureText(match[0]);
                word.ink = [box[2] - metrics.actualBoundingBoxLeft, box[2] + metrics.actualBoundingBoxRight];
                const row = Math.round(box[1]);
                if (!rows.has(row)) rows.set(row, []);
                rows.get(row).push(word);
            }
            words.push(word);
        }
        const selection = new Range();
        selection.selectNodeContents(verse);
        if (requested.has(id))
            result[id] = {text, words, selected: selection.toString(), rtl: getComputedStyle(verse).direction};
    }
    for (const row of rows.values()) {
        row.sort((a,b) => a.box[0] - b.box[0]);
        row.forEach((w,i) => {
            if (i) w.leftInk = row[i-1].ink[1];
            if (i+1 < row.length) w.rightInk = row[i+1].ink[0];
        });
    }
    return result;
}"""


def _resolve_browser(browser, chromium):
    if browser:
        return str(browser)
    if Path(chromium.executable_path).is_file():
        return chromium.executable_path
    for name in ("chromium", "chromium-browser", "google-chrome", "chrome", "msedge"):
        if path := shutil.which(name):
            return path
    for root in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if value := os.environ.get(root):
            for path in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
                if (Path(value) / path).is_file():
                    return str(Path(value) / path)
    return chromium.executable_path


class EpubCapture:
    """Use as a context manager. One browser and chapter layout are reused across requests."""

    def __init__(self, epub_path, browser=None, width=840, height=900, root_px=22, scale=1):
        if not (width > 0 and height > 0 and root_px > 0 and isinstance(scale, int) and scale >= 1):
            raise ValueError("Positive viewport/root size and an integral device scale are required")
        self.path = Path(epub_path)
        self.browser_executable = browser
        self.width, self.height, self.root_px, self.scale = width, height, root_px, scale
        self._chapter = None
        self.chapter_ayah_numbers = ()
        self.book_issues = []
        self.chapter_issues = []
        self._tiles = OrderedDict()
        self._rows = {}
        self._font_results = {}

    def __enter__(self):
        self._stack = ExitStack()
        try:
            self._book = self._stack.enter_context(ZipFile(self.path))
            rootfile = ET.fromstring(self._book.read("META-INF/container.xml")).find(".//{*}rootfile")
            opf = rootfile.attrib["full-path"]
            doc = ET.fromstring(self._book.read(opf))
            items = {}
            self._resources = {}
            for item in doc.findall("./{*}manifest/{*}item"):
                path = posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(item.attrib["href"])))
                if item.attrib["id"] in items or path in self._resources:
                    self.book_issues.append(f"Duplicate manifest ID or path: {item.attrib['id']} / {path}")
                items[item.attrib["id"]] = path
                self._resources[path] = item.attrib["media-type"]
            reading_order = []
            self._chapters = {}
            for item in doc.findall("./{*}spine/{*}itemref"):
                path = items.get(item.get("idref"))
                if path is None:
                    self.book_issues.append(f"Unresolved spine entry: {item.get('idref')}")
                elif m := re.search(r"(?:^|/)s(\d{3})\.xhtml$", path):
                    number = int(m[1])
                    reading_order.append(number)
                    self._chapters[number] = path
                    if item.get("linear") == "no" or path not in self._book.namelist():
                        self.book_issues.append(f"Nonlinear or missing reading chapter: {path}")
            self.spine_chapter_numbers = tuple(reading_order)
            if reading_order != list(range(1, 115)):
                self.book_issues.append("Reading spine does not contain surahs 1–114 exactly once in order")
            fonts = [p for p in self._resources if posixpath.basename(p) == "Hafs.ttf"]
            if len(fonts) != 1:
                raise ValueError("Expected one manifested v7 Hafs.ttf reading font")
            font_bytes = self._book.read(fonts[0])
            self.font_sha256 = sha256(font_bytes).hexdigest()
            with TTFont(BytesIO(font_bytes)) as face:
                self._expected_ps = face["name"].getDebugName(6)
            pw = self._stack.enter_context(sync_playwright())
            executable = _resolve_browser(self.browser_executable, pw.chromium)
            browser = pw.chromium.launch(executable_path=executable)
            self._stack.callback(browser.close)
            self.browser_version = browser.version
            context = browser.new_context(viewport={"width": self.width, "height": self.height},
                                          device_scale_factor=self.scale, color_scheme="light", locale="ar")
            self._stack.callback(context.close)
            context.route("**/*", self._serve)
            self._page = context.new_page()
            self._cdp = context.new_cdp_session(self._page)
            self._cdp.send("DOM.enable")
            self._cdp.send("CSS.enable")
            return self
        except BaseException:
            self._stack.close()
            raise

    def __exit__(self, *exc):
        self._stack.close()

    def _serve(self, route):
        url = urlsplit(route.request.url)
        path = unquote(url.path).lstrip("/")
        if url.netloc == "mushaf.test" and path in self._resources:
            route.fulfill(body=self._book.read(path), content_type=self._resources[path])
        else:
            self.chapter_issues.append(f"Unresolved chapter resource: {url.path}")
            route.abort()

    def _open_chapter(self, surah):
        if surah == self._chapter:
            return
        self.chapter_issues = list(self.book_issues)
        self._tiles.clear()
        self._rows.clear()
        self._font_results.clear()
        if surah not in self._chapters or self._chapters[surah] not in self._book.namelist():
            self.chapter_ayah_numbers = ()
            self.chapter_issues.append(f"Missing reading chapter for surah {surah}")
            self._chapter = surah
            return
        self._page.goto("http://mushaf.test/" + self._chapters[surah])
        state = self._page.evaluate("""async rootPx => {
            document.documentElement.style.fontSize = rootPx + "px";
            document.documentElement.getBoundingClientRect();
            await document.fonts.ready;
            const paragraphs = [...document.querySelectorAll(".quran-text")];
            const extra = [];
            for (const p of paragraphs) {
                const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
                let n;
                while ((n = walker.nextNode())) {
                    if (n.data.trim() && !n.parentElement.closest(".ayah")) extra.push(n.data.slice(0, 100));
                }
            }
            const brokenSeparators = paragraphs.some(p => p.textContent !==
                [...p.querySelectorAll(".ayah")].map(a => a.textContent).join(" "));
            return {ids: [...document.querySelectorAll(".quran-text .ayah")].map(e => e.id), extra, brokenSeparators,
                    direction: paragraphs.length ? getComputedStyle(paragraphs[0]).direction : "missing",
                    height: document.scrollingElement.scrollHeight, width: document.scrollingElement.scrollWidth,
                    faces: [...document.fonts].map(f => [f.family, f.status])};
        }""", self.root_px)
        if state["direction"] != "rtl" or state["width"] > self.width:
            self.chapter_issues.append(f"Chapter layout: {state['direction']}, content width {state['width']}")
        if not any(status == "loaded" for _, status in state["faces"]):
            self.chapter_issues.append("No loaded document font")
        if state["extra"]:
            self.chapter_issues.append(f"Unassigned text outside verse spans: {state['extra']}")
        if state["brokenSeparators"]:
            self.chapter_issues.append("Paragraph text differs from verses joined with their source separators")
        numbers = []
        for ident in state["ids"]:
            match = re.fullmatch(rf"s{surah:03}v(\d{{3}})", ident)
            if match:
                numbers.append(int(match[1]))
            else:
                self.chapter_issues.append(f"Malformed or foreign verse ID: {ident}")
        self.chapter_ayah_numbers = tuple(numbers)
        self._duplicates = {n for n, count in Counter(numbers).items() if count > 1}
        if numbers != list(range(1, len(numbers) + 1)):
            self.chapter_issues.append("Verse IDs are missing, duplicated or out of sequence")
        self._document_height = int(state["height"])
        # Get the CDP element ids once. The XHTML remains untouched by probes.
        self._text_parents = {}
        root = self._cdp.send("DOM.getDocument", {"depth": -1})["root"]
        pending = [(root, None)]
        while pending:
            node, ident = pending.pop()
            attrs = node.get("attributes", [])
            attrs = dict(zip(attrs[::2], attrs[1::2]))
            if "ayah" in attrs.get("class", "").split():
                ident = attrs.get("id")
            children = node.get("children", [])
            if ident and any(child["nodeType"] == 3 and child["nodeValue"].strip() for child in children):
                self._text_parents.setdefault(ident, []).append(node["nodeId"])
            pending.extend((child, ident) for child in children if child["nodeType"] == 1)
        self._chapter = surah

    def _fonts(self, ident):
        if ident not in self._font_results:
            seen = set()
            for node in self._text_parents.get(ident, []):
                painted = self._cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
                seen.update((f["familyName"], f["postScriptName"], f["isCustomFont"])
                            for f in painted if f["glyphCount"])
            self._font_results[ident] = [{"family": family, "postScriptName": ps, "embedded": custom}
                                         for family, ps, custom in sorted(seen)]
        return self._font_results[ident]

    def _screen(self, top):
        if top not in self._tiles:
            height = min(self.height, self._document_height - top)
            # Clip in document coordinates, including tiles below the original viewport.
            data = self._page.screenshot(clip={"x": 0, "y": top, "width": self.width, "height": height},
                                         full_page=True, scale="device")
            with Image.open(BytesIO(data)) as original:
                image = original.convert("L")
            if image.size != (self.width * self.scale, height * self.scale):
                raise ValueError(f"Unexpected screenshot dimensions at {top}: {image.size}")
            self._tiles[top] = CapturedScreen(top, image)
            if len(self._tiles) > 4:
                self._tiles.popitem(last=False)
        self._tiles.move_to_end(top)
        return self._tiles[top]

    def _screens_for(self, y0, y1):
        first = max(0, min(self._document_height - 1, floor(y0))) // self.height
        last = max(0, min(self._document_height - 1, ceil(y1) - 1)) // self.height
        return [self._screen(i * self.height) for i in range(first, last + 1)]

    def _row_ink(self, y0, y1, screens):
        key = y0, y1
        if key not in self._rows:
            s = self.scale
            row = Image.new("L", (self.width * s, (y1 - y0) * s), 255)
            for screen in screens:
                a = max(y0, screen.top)
                b = min(y1, screen.top + screen.image.height // s)
                if b > a:
                    strip = screen.image.crop((0, (a - screen.top) * s, row.width, (b - screen.top) * s))
                    row.paste(strip, (0, (a - y0) * s))
            self._rows[key] = bytes(row.point([255] * 245 + [0] * 11).getprojection()[0])
        return self._rows[key]

    def _gap(self, ink, left, right, issues):
        """Find a genuine white column between the predicted ink edges, in screenshot pixels."""
        s = self.scale
        mid = max(0, min(len(ink), round((left + right) * s / 2)))
        a = max(0, floor(min(left, right) * s) - 1)
        b = min(len(ink), ceil(max(left, right) * s) + 2)
        if a < b:
            # Start at the center of the inter-word gap, avoiding blank columns inside a letter.
            if a <= mid < b and not ink[mid]:
                return mid
            white = [x for x in range(a, b) if not ink[x]]
            if white:
                return min(white, key=lambda x: abs(x - mid))
        issues.append("Adjacent words have no clear white column between their projected ink edges")
        return mid

    def _crop_word(self, index, info, screens):
        issues = []
        box = info["box"]
        size = info["size"]
        if not box:
            return CapturedWord(index, info["text"], info["kind"], Image.new("L", (1, 1), 255),
                                (), (), size * self.scale, ["Word has no visible DOM range"])
        if info["rows"] > 1:
            issues.append("Word has fragments on multiple lines")
        # Use the empty columns between words in the actual reading view, including
        # at the transition into another ayah. A rectangle with fixed padding can
        # cut an overhanging high stop sign, or include ink from the adjacent word.
        pad = max(1, ceil(size * 0.06))
        y0, y1 = max(0, floor(box[1]) - pad), min(self._document_height, ceil(box[3]) + pad)
        s = self.scale
        x0 = max(0, floor(min(box[0], info["ink"][0]) * s) - s)
        x1 = min(self.width * s, ceil(max(box[2], info["ink"][1]) * s) + s)
        if y1 > y0:
            row_ink = self._row_ink(y0, y1, screens)
            if "leftInk" in info:
                x0 = self._gap(row_ink, info["leftInk"], info["ink"][0], issues)
            elif x0 == 0 and row_ink[0] and info["ink"][0] < -0.25:
                issues.append("Left viewport edge cuts painted ink")
            if "rightInk" in info:
                x1 = self._gap(row_ink, info["ink"][1], info["rightInk"], issues)
            elif x1 == len(row_ink) and row_ink[-1] and info["ink"][1] > self.width + 0.25:
                issues.append("Right viewport edge cuts painted ink")
        crop_box = x0 / s, y0, x1 / s, y1
        if x1 <= x0 or y1 <= y0:
            issues.append("Word lies outside the reading viewport")
            crop = Image.new("L", (1, 1), 255)
        else:
            crop = Image.new("L", (x1 - x0, (y1 - y0) * s), 255)
            for screen in screens:
                a = max(y0, screen.top)
                b = min(y1, screen.top + screen.image.height // s)
                if b > a:
                    cut = screen.image.crop((x0, (a - screen.top) * s, x1, (b - screen.top) * s))
                    crop.paste(cut, (0, (a - y0) * s))
            if crop.getextrema()[0] >= 245:
                issues.append("Word crop contains no dark ink")
        return CapturedWord(index, info["text"], info["kind"], crop, tuple(box), crop_box, size * self.scale, issues)

    def capture_surah(self, surah, ayah_numbers):
        """Return {ayah_number: CapturedAyah} in requested order, using the real reading view."""
        self._open_chapter(surah)
        numbers = list(dict.fromkeys(ayah_numbers))
        if not self.chapter_ayah_numbers:
            return {n: CapturedAyah(n, "", [], [], [], ["Missing ayah element", *self.chapter_issues]) for n in numbers}
        ids = [f"s{surah:03}v{n:03}" for n in numbers]
        measured = self._page.evaluate(MEASURE, ids)
        result = {}
        for number, ident in zip(numbers, ids):
            if ident not in measured:
                result[number] = CapturedAyah(number, "", [], [], [], ["Missing ayah element"])
                continue
            entry = measured[ident]
            info = entry["words"]
            issues = []
            if number in self._duplicates:
                issues.append("Duplicate ayah ID")
            if not entry["text"] or entry["selected"] != entry["text"] or entry["rtl"] != "rtl":
                issues.append("Verse selection, text or direction is invalid")
            markers = [w["text"] for w in info if w["kind"] == "number"]
            expected = str(number).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
            if markers != [expected] or not info or info[-1]["kind"] != "number":
                issues.append("Missing, incorrect or misplaced visible verse number")
            fonts = self._fonts(ident)
            if not fonts or any(not f["embedded"] or f["postScriptName"] != self._expected_ps for f in fonts):
                issues.append("Unexpected or unreported painted font")
            visible = [w for w in info if w["box"]]
            screens = []
            if visible:
                margin = 2 * max(w["size"] for w in visible)
                screens = self._screens_for(min(w["box"][1] for w in visible) - margin,
                                            max(w["box"][3] for w in visible) + margin)
            words = [self._crop_word(i, w, screens) for i, w in enumerate(info, 1)]
            for word in words:
                issues.extend(f"Word {word.index}: {msg}" for msg in word.issues)
            result[number] = CapturedAyah(number, entry["text"], words, screens, fonts, issues)
        return result
