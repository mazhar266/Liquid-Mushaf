"""Render the real sample chapter in Chromium and inspect the fonts Chromium painted."""
import argparse
import json
from pathlib import Path
import platform
from urllib.parse import unquote, urlsplit
import zipfile

from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright

from validate_compat import COMPAT, FONTS, SAMPLES, package, require, source_data


def render(browser, path, variant, references, expected):
    with zipfile.ZipFile(path) as book:
        _, resources, spine, _ = package(book)
        chapter = next(p for p in spine if p.endswith("/sample.xhtml"))
        context = browser.new_context(viewport={"width": 720, "height": 900}, device_scale_factor=1,
                                      color_scheme="light", locale="ar")

        def serve(route):
            url = urlsplit(route.request.url)
            name = unquote(url.path).lstrip("/")
            if url.netloc != "book.test" or name not in resources:
                route.abort()
            else:
                route.fulfill(body=book.read(name), content_type=resources[name])

        context.route("**/*", serve)
        page = context.new_page()
        logs = []
        page.on("console", lambda msg: logs.append(msg.text) if msg.type in ("warning", "error") else None)
        page.goto("http://book.test/" + chapter)
        client = context.new_cdp_session(page)
        client.send("DOM.enable")
        client.send("CSS.enable")
        document = client.send("DOM.getDocument")["root"]["nodeId"]
        expected_ps = set()
        if FONTS[variant] is not None:
            with TTFont(FONTS[variant]) as face:
                # Chromium may identify a variable instance by its PostScript prefix.
                names = face["name"]
                expected_ps = {names.getDebugName(6), names.getDebugName(25)} - {None}
        tests = []
        errors = []
        for root_size in (22, 34):
            info = page.evaluate("""async size => {
                document.documentElement.style.fontSize = size + 'px';
                await document.fonts.ready;
                const verses = [...document.querySelectorAll('.ayah')];
                const selected = verses.map(el => { const range = new Range();
                    range.selectNodeContents(el); return range.toString(); });
                const lines = new Set();
                for (const el of verses) {
                    for (const rect of el.getClientRects()) if (rect.width) lines.add(Math.round(rect.top));
                    for (const child of [el, ...el.querySelectorAll('*')]) {
                        if ([...child.childNodes].some(n => n.nodeType === 3 && n.data.trim()))
                            child.setAttribute('data-qa-font-node', '');
                    }
                }
                return {selected, lines: lines.size, width: document.documentElement.scrollWidth,
                        direction: getComputedStyle(verses[0]).direction,
                        versePx: parseFloat(getComputedStyle(verses[0]).fontSize)};
            }""", root_size)
            require(info.pop("selected") == expected, f"Desktop text selection changed in {path.name}")
            require(info["direction"] == "rtl" and info["width"] <= 721, f"RTL or viewport overflow in {path.name}")
            nodes = client.send("DOM.querySelectorAll", {"nodeId": document, "selector": "[data-qa-font-node]"})["nodeIds"]
            fonts = set()
            unexpected_verses = set()
            for node_id in nodes:
                painted = client.send("CSS.getPlatformFontsForNode", {"nodeId": node_id})["fonts"]
                used = {(f["familyName"], f["postScriptName"], f["isCustomFont"]) for f in painted if f["glyphCount"]}
                fonts.update(used)
                wrong = any((ps not in expected_ps or not custom) if expected_ps else custom for _, ps, custom in used)
                if wrong:
                    obj = client.send("DOM.resolveNode", {"nodeId": node_id})["object"]["objectId"]
                    result = client.send("Runtime.callFunctionOn", {"objectId": obj, "returnByValue": True,
                        "functionDeclaration": "function() {return this.closest('.ayah').id}"})
                    unexpected_verses.add(result["result"]["value"])
            require(fonts, f"No painted text reported for {path.name}")
            report = [{"family": family, "postScriptName": ps, "embedded": custom} for family, ps, custom in sorted(fonts)]
            info["paintedFonts"] = report
            if unexpected_verses:
                errors.append({"rootPx": root_size, "unexpectedFontOn": sorted(unexpected_verses)})
            if root_size == 22 and not path.name.endswith(".kepub.epub"):
                page.screenshot(path=references / f"{variant}.png", full_page=True)
            tests.append(info)
        require(tests[1]["versePx"] > tests[0]["versePx"] and tests[1]["lines"] > tests[0]["lines"],
                f"Font resizing did not reflow the verses in {path.name}")
        context.close()
        return {"sizes": tests, "browserWarnings": logs, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tests", type=Path, default=COMPAT / "tests")
    parser.add_argument("--references", type=Path, default=COMPAT / "references")
    parser.add_argument("--browser", type=Path, help="Path to an existing Chrome or Chromium executable.")
    args = parser.parse_args()
    args.references.mkdir(parents=True, exist_ok=True)
    _, _, verses = source_data()
    expected = [verses[key] for key in SAMPLES]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser)
        report = {"engine": "Chromium", "version": browser.version, "platform": platform.system(),
                  "viewportWidth": 720, "deviceScaleFactor": 1, "books": {}}
        for variant in FONTS:
            for ext in ("epub", "kepub.epub"):
                path = args.tests / f"{variant}.{ext}"
                try:
                    item = render(browser, path, variant, args.references, expected)
                except (ValueError, OSError, KeyError) as error:
                    item = {"errors": [str(error)]}
                report["books"][path.name] = item
                print(path.name, item["errors"] or item["sizes"][0]["paintedFonts"], flush=True)
        browser.close()
    (args.references / "chromium.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failed = [name for name, result in report["books"].items() if result["errors"]]
    require(not failed, f"Reference rendering failed for {failed}; see chromium.json")


if __name__ == "__main__":
    main()
