"""Open the controlled EPUB archives in epub.js and test RTL pagination with Chromium."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright

from validate_compat import COMPAT, FONTS, require


VIEWPORT = {"width": 420, "height": 650}
READER = """<!doctype html><meta charset="utf-8">
<style>html, body, #reader { margin:0; width:100%; height:100%; overflow:hidden }</style>
<script src="/jszip.js"></script><script src="/epub.js"></script><div id="reader"></div>
<script>
const book = ePub("/book.epub");
const rend = book.renderTo("reader", {width:"100%", height:"100%", flow:"paginated", spread:"none"});
const ready = (async () => {
  await book.ready; await book.loaded.navigation;
  await rend.display(book.navigation.toc[0].href);
  await rend.getContents()[0].document.fonts.ready;
})();
const snapshot = () => ({...rend.currentLocation().start.displayed, x:rend.manager.container.scrollLeft});
</script>"""


def painted_fonts(client):
    root = client.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
    frame = client.send("DOM.querySelector", {"nodeId": root, "selector": "iframe"})["nodeId"]
    child = client.send("DOM.describeNode", {"nodeId": frame, "depth": 1, "pierce": True})["node"]["contentDocument"]
    child_id = client.send("DOM.pushNodesByBackendIdsToFrontend",
                           {"backendNodeIds": [child["backendNodeId"]]})["nodeIds"][0]
    nodes = client.send("DOM.querySelectorAll", {"nodeId": child_id, "selector": ".ayah, .ayah .koboSpan"})["nodeIds"]
    fonts = set()
    for node in nodes:
        used = client.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
        fonts.update((f["postScriptName"], f["isCustomFont"]) for f in used if f["glyphCount"])
    return sorted(fonts)


def read_book(browser, archive, font, scripts):
    files = {"/": ("text/html", READER), "/book.epub": ("application/epub+zip", archive.read_bytes()),
             **scripts}
    context = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)

    def serve(route):
        item = files.get(urlsplit(route.request.url).path)
        if item:
            route.fulfill(content_type=item[0], body=item[1])
        else:
            route.abort()

    context.route("http://reader.test/**", serve)
    page = context.new_page()
    client = context.new_cdp_session(page)
    client.send("DOM.enable")
    client.send("CSS.enable")
    try:
        page.goto("http://reader.test/")
        page.evaluate("ready")
        config = page.evaluate("""() => [book.spine.items.length, book.navigation.toc.length,
            book.package.metadata.direction, rend.manager.settings.direction,
            rend.getContents()[0].window.getComputedStyle(rend.getContents()[0].document.body).direction]""")
        require(config == [1, 7, "rtl", "rtl", "rtl"], f"Reader/spine direction or TOC mismatch in {archive}")
        expected = set()
        if font:
            with TTFont(font) as face:
                expected = {face["name"].getDebugName(i) for i in (6, 25)} - {None}
        results = []
        total = 0
        for percent in (125, 200):
            page.evaluate("""async z => {
                rend.themes.fontSize(z + "%");
                await rend.display(book.navigation.toc[0].href);
                await rend.getContents()[0].document.fonts.ready;
            }""", percent)
            page.wait_for_function("""previous => snapshot().page === 1 && snapshot().total > previous &&
                Math.abs(document.querySelector('iframe').getBoundingClientRect().width -
                         snapshot().total * innerWidth) < 1""", arg=total)
            size = page.evaluate("""() => parseFloat(rend.getContents()[0].window.getComputedStyle(
                rend.getContents()[0].document.querySelector('.ayah')).fontSize)""")
            require(size == percent * 16 / 100, f"Reader font size did not apply in {archive}")
            fonts = painted_fonts(client)
            require(fonts and all(custom and ps in expected if font else not custom for ps, custom in fonts),
                    f"Unexpected painted fonts in {archive}: {fonts}")
            first = page.evaluate("snapshot()")
            page.evaluate("rend.next()")
            page.wait_for_function("snapshot().page === 2 && snapshot().x === -innerWidth")
            page.evaluate("rend.prev()")
            page.wait_for_function("snapshot().page === 1 && snapshot().x === 0")
            toc_pages = {}
            for index in range(config[1]):
                verse_id = page.evaluate("""async i => {
                    const href = book.navigation.toc[i].href;
                    await rend.display(href);
                    return href.split('#')[1].replace(/^toc-/, '');
                }""", index)
                page.wait_for_function("""id => {
                    const f = document.querySelector('iframe'), d = f.contentDocument;
                    const n = d.createTreeWalker(d.getElementById(id), 4).nextNode();
                    const r = d.createRange(); r.setStart(n, 0); r.setEnd(n, 1);
                    const rect = r.getBoundingClientRect(), x = rect.left + f.getBoundingClientRect().left;
                    const loc = snapshot();
                    return x >= 0 && x < innerWidth && rect.top < innerHeight && rect.bottom > 0
                           && loc.x === -(loc.page - 1) * innerWidth;
                }""", arg=verse_id)
                toc_pages[verse_id] = page.evaluate("snapshot().page")
            total = first["total"]
            results.append({"fontPx": size, "pages": total, "tocFirstLetterPages": toc_pages,
                            "painted": [{"postScript": ps, "embedded": custom} for ps, custom in fonts]})
        return results
    finally:
        context.close()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--epub-js", type=Path, required=True, help="epubjs 0.3.93 dist/epub.min.js")
    cli.add_argument("--jszip", type=Path, required=True, help="jszip 3.10.1 dist/jszip.min.js")
    cli.add_argument("--browser", type=Path, help="Chromium executable, defaults to the Playwright install")
    cli.add_argument("--output", type=Path, default=COMPAT / "references" / "epubjs.json")
    args = cli.parse_args()
    scripts = {}
    for url, path, digest in (
        ("/epub.js", args.epub_js, "06eae15745107b4aa508c95538275251f69bfb9f1175621fc458d9f42ed082d4"),
        ("/jszip.js", args.jszip, "acc7e41455a80765b5fd9c7ee1b8078a6d160bbbca455aeae854de65c947d59e"),
    ):
        data = path.read_bytes()
        require(sha256(data).hexdigest() == digest, f"Expected the published minified library at {path}")
        scripts[url] = ("application/javascript", data)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser)
        report = {"epubjs": "0.3.93", "jszip": "3.10.1", "chromium": browser.version,
                  "viewport": VIEWPORT, "readerDirection": "rtl", "pageTurns": [1, 2, 1],
                  "scrollOffsetsPx": [0, -VIEWPORT["width"], 0], "sourcesSha256": {}, "books": {}}
        for key, font in FONTS.items():
            for ext in ("epub", "kepub.epub"):
                name = f"{key}.{ext}"
                archive = COMPAT / "tests" / name
                report["sourcesSha256"][name] = sha256(archive.read_bytes()).hexdigest()
                report["books"][name] = read_book(browser, archive, font, scripts)
                print(name, [s["pages"] for s in report["books"][name]], flush=True)
        browser.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
