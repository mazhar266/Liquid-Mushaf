"""Measure font retention in local Kindle Previewer conversions of the test suite."""

import argparse
import hashlib
import json
import os
from io import BytesIO
from pathlib import Path
from subprocess import CalledProcessError, run
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from make_compatibility_tests import CONTROLS, TESTS
from make_epub import BUILD
from make_kindle_preview import convert_epub, installed_previewer, rendition_fonts, stage_previewer


def webfont_control(source, work, flavor):
    """Wrap C's OpenType tables for a local format probe; preserve all chapter bytes."""
    from fontTools.ttLib import TTFont

    path = work / f"C-{flavor}.epub"
    with ZipFile(source) as src, ZipFile(path, "w") as dest:
        for entry in src.infolist():
            data = src.read(entry)
            if entry.filename == "OEBPS/fonts/sample.ttf":
                with TTFont(BytesIO(data), recalcTimestamp=False) as face:
                    face.flavor = flavor
                    encoded = BytesIO()
                    face.save(encoded)
                    data = encoded.getvalue()
                entry.filename = f"OEBPS/fonts/sample.{flavor}"
            elif entry.filename.endswith((".css", ".opf")):
                data = data.replace(b"sample.ttf", f"sample.{flavor}".encode())
                data = data.replace(b"font/ttf", f"font/{flavor}".encode())
                data = data.replace(b'format("truetype")', f'format("{flavor}")'.encode())
            dest.writestr(entry, data)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previewer-dir", type=Path)
    parser.add_argument("--tests", type=Path, default=TESTS)
    parser.add_argument("--webfonts", action="store_true", help="test scratch WOFF/WOFF2 versions of C")
    parser.add_argument("--java", default=os.environ.get("JAVA") or "java", help="EPUBCheck JVM for --webfonts")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    source = args.previewer_dir or installed_previewer()
    results = {}
    with TemporaryDirectory(prefix="mushaf-font-probe-") as root:
        work = Path(root)
        cli, env = stage_previewer(source, work)
        if args.webfonts:
            books = [webfont_control(args.tests / "C.epub", work, kind) for kind in ("woff", "woff2")]
        else:
            books = [args.tests / f"{key}.epub" for key in CONTROLS]
        for book in books:
            key = book.stem
            if args.webfonts:
                jar = BUILD / "tools/epubcheck-5.1.0/epubcheck.jar"
                run([args.java, "-jar", jar, "--failonwarnings", book], check=True)
            with ZipFile(book) as package:
                font = next((name for name in package.namelist() if name.startswith("OEBPS/fonts/")), None)
                expected = package.read(font) if font else None
            with TemporaryDirectory(prefix=f"probe-{key}-", dir=root) as folder:
                scratch = Path(folder)
                try:
                    proof = convert_epub(book, scratch, cli, env)
                except CalledProcessError as exc:
                    results[key] = {"conversionExitCode": exc.returncode}
                    continue
                if not proof.is_file():
                    results[key] = {"conversionProducedKpf": False}
                    continue
                doc, fonts = rendition_fonts(proof, book, scratch)
                results[key] = {
                    "testEpubSha256": hashlib.sha256(book.read_bytes()).hexdigest(),
                    "linkedFontCount": len(fonts),
                    "exactTestFontLinked": any(data == expected for _, data in fonts) if expected else None,
                    "documentMentionsCssFamily": b"sample face" in doc.lower(),
                    "convertedFontSha256": [hashlib.sha256(data).hexdigest() for _, data in fonts],
                }
                print(key, results[key], flush=True)
    filename = "kindle-webfonts.json" if args.webfonts else "kindle.json"
    report = args.report or TESTS.parent / "references" / filename
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
