"""Build a font-verified KPF with the Windows Store edition of Kindle Previewer 4."""

import argparse
import os
import shutil
import sqlite3
import subprocess
import tempfile
import zipfile
from pathlib import Path

from make_epub import FONT_FAMILY, OUT, READING_FONT


def installed_previewer():
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         "(Get-AppxPackage -Name KindlePreviewerApp).InstallLocation"],
        check=True, capture_output=True, text=True,
    )
    location = result.stdout.strip()
    if not location:
        raise SystemExit("Install Kindle Previewer 4 or pass --previewer-dir.")
    return Path(location) / "KindlePreviewerApp"


def rendition_fonts(proof, source, scratch):
    """Read the document metadata and its linked font binaries from the local conversion."""
    with zipfile.ZipFile(proof) as book:
        if book.read("book.epub") != source.read_bytes():
            raise ValueError("The KPF contains a different source EPUB.")
        data = book.read("resources/book.kdf")
        # Previewer 4 inserts a 1024-byte record after the first KiB and
        # every MiB of SQLite data thereafter. Inspect the converted book.
        marker = bytes.fromhex("fa500a5f01000040")
        parts = []
        start = 0
        for offset in range(1024, len(data), 1024 * 1024 + 1024):
            if not data.startswith(marker, offset):
                break
            parts.append(data[start:offset])
            start = offset + 1024
        database = scratch / "rendition.sqlite"
        database.write_bytes(b"".join([*parts, data[start:]]))
        db = sqlite3.connect(database)
        try:
            document = db.execute(
                "SELECT payload_value FROM fragments WHERE id='document_data'"
            ).fetchone()
            resources = db.execute("""
                SELECT font.payload_value, resource.payload_value
                FROM fragment_properties AS type
                JOIN fragments AS font ON font.id = type.id
                JOIN fragment_properties AS child ON child.id = font.id AND child.key = 'child'
                JOIN fragments AS resource ON resource.id = child.value AND resource.payload_type = 'path'
                WHERE type.key = 'element_type' AND type.value = 'font'
            """)
            fonts = [(metadata, book.read("resources/" + path.decode())) for metadata, path in resources]
            return document[0] if document else b"", fonts
        finally:
            db.close()


def verify_rendition(proof, source, scratch):
    document, fonts = rendition_fonts(proof, source, scratch)
    family = FONT_FAMILY.lower().encode("utf-8")
    if family not in document.lower():
        raise ValueError(f"The Kindle document does not select {FONT_FAMILY} as its default font.")
    expected = READING_FONT.read_bytes()
    if not any(family in metadata.lower() and data == expected for metadata, data in fonts):
        raise ValueError(f"The Kindle rendition did not retain the complete {FONT_FAMILY} font.")


def stage_previewer(source, scratch):
    # The WindowsApps font validator needs its x86 Visual C++ runtime on PATH.
    app = scratch / "previewer"
    shutil.copytree(source, app)
    runtime = scratch / "runtime"
    runtime.mkdir()
    for name in ("MSVCR120.dll", "MSVCP120.dll"):
        shutil.copy2(app / "resources" / "KFXGen" / "lib" / name, runtime)
    env = os.environ.copy()
    env["PATH"] = str(runtime) + os.pathsep + env.get("PATH", "")
    return app / "KindlePreviewerCLI.exe", env


def convert_epub(book, scratch, cli, env):
    # The CLI derives its own temp paths from the input basename.
    staged_book = scratch / (scratch.name + ".epub")
    shutil.copyfile(book, staged_book)
    converted = scratch / "converted"
    converted.mkdir()
    subprocess.run([cli, staged_book, "--convert", "--output", converted, "--locale", "en"],
                   env=env, check=True)
    return converted / "KPF" / (staged_book.stem + "_epub.kpf")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    edition = parser.add_mutually_exclusive_group()
    edition.add_argument("--tajweed", action="store_true", help="convert the release tajweed EPUB")
    edition.add_argument("--epub", type=Path, help="convert a Liquid Mushaf EPUB with the wide publisher font")
    parser.add_argument("--previewer-dir", type=Path,
                        help="installed folder containing KindlePreviewerCLI.exe and resources/")
    args = parser.parse_args()
    if os.name != "nt":
        parser.exit(1, "This converter uses Kindle Previewer for Windows.\n")
    source = args.previewer_dir or installed_previewer()
    if not (source / "KindlePreviewerCLI.exe").is_file():
        parser.error(f"KindlePreviewerCLI.exe was not found in {source}")
    name = "Madinah-Mushaf-DigitalKhatt-Tajweed" if args.tajweed else "Madinah-Mushaf-DigitalKhatt"
    book = args.epub.resolve() if args.epub else OUT / (name + ".epub")
    proof = book.with_suffix(".kpf")
    if book.suffix.lower() != ".epub" or not book.is_file():
        parser.error(f"Expected an existing EPUB file: {book}")
    with tempfile.TemporaryDirectory(prefix="mushaf-kindle-") as folder:
        scratch = Path(folder)
        cli, env = stage_previewer(source, scratch)
        candidate = convert_epub(book, scratch, cli, env)
        verify_rendition(candidate, book, scratch)
        with tempfile.TemporaryDirectory(dir=proof.parent) as staging:
            staged = Path(staging) / proof.name
            shutil.copyfile(candidate, staged)
            staged.replace(proof)
    print(f"Verified {FONT_FAMILY} and the source EPUB in {proof}")


if __name__ == "__main__":
    main()
