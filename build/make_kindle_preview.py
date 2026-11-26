"""Build a font-verified KPF with the Windows Store edition of Kindle Previewer 4."""

import argparse
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from make_epub import FONT_PATH, OUT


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


def verify_font(proof):
    font = FONT_PATH.read_bytes()
    with zipfile.ZipFile(proof) as book:
        for entry in book.infolist():
            if (entry.filename.startswith("resources/res/") and entry.file_size == len(font)
                    and book.read(entry) == font):
                return
    raise ValueError("The Kindle rendition did not retain the complete DigitalKhatt font.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tajweed", action="store_true",
                        help="convert the color-coded tajweed EPUB")
    parser.add_argument("--previewer-dir", type=Path,
                        help="installed folder containing KindlePreviewerCLI.exe and resources/")
    args = parser.parse_args()
    if os.name != "nt":
        parser.exit(1, "This converter uses Kindle Previewer for Windows.\n")
    source = args.previewer_dir or installed_previewer()
    if not (source / "KindlePreviewerCLI.exe").is_file():
        parser.error(f"KindlePreviewerCLI.exe was not found in {source}")
    name = "Madinah-Mushaf-DigitalKhatt-Tajweed" if args.tajweed else "Madinah-Mushaf-DigitalKhatt"
    book = OUT / (name + ".epub")
    proof = book.with_suffix(".kpf")
    if not book.is_file():
        parser.error(f"Build {book.name} first.")
    with tempfile.TemporaryDirectory(prefix="mushaf-kindle-") as folder:
        scratch = Path(folder)
        # In the WindowsApps install, Kindle can silently drop validated fonts
        # when FontValidator.exe cannot resolve its x86 Visual C++ runtime.
        app = scratch / "previewer"
        shutil.copytree(source, app)
        runtime = scratch / "runtime"
        runtime.mkdir()
        for name in ("MSVCR120.dll", "MSVCP120.dll"):
            shutil.copy2(app / "resources" / "KFXGen" / "lib" / name, runtime)
        env = os.environ.copy()
        env["PATH"] = str(runtime) + os.pathsep + env.get("PATH", "")
        # The CLI derives its own temp paths from the input basename.
        staged_book = scratch / (scratch.name + ".epub")
        shutil.copyfile(book, staged_book)
        converted = scratch / "converted"
        converted.mkdir()
        subprocess.run([app / "KindlePreviewerCLI.exe", staged_book, "--convert",
                        "--output", converted, "--locale", "en"], env=env, check=True)
        candidate = converted / "KPF" / (staged_book.stem + "_epub.kpf")
        verify_font(candidate)
        with tempfile.TemporaryDirectory(dir=OUT) as staging:
            staged = Path(staging) / proof.name
            shutil.copyfile(candidate, staged)
            staged.replace(proof)
    print(f"Verified DigitalKhatt in {proof}")


if __name__ == "__main__":
    main()
