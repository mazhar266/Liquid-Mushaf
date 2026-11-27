"""Create a processed Kobo EPUB with kepubify (tested with v5.0.0)."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def convert_kepub(source, destination, executable=None):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or not destination.name.endswith(".kepub.epub"):
        raise ValueError("Supply a separate output path ending in .kepub.epub")
    program = shutil.which(str(executable or os.environ.get("KEPUBIFY_PATH") or "kepubify"))
    if not program:
        raise FileNotFoundError("Install kepubify, set KEPUBIFY_PATH or pass --kepubify PATH")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        staged = Path(scratch) / destination.name
        # Keep source punctuation verbatim. A synthetic title page would add an
        # uncontrolled difference when comparing a paired EPUB and KEPUB.
        subprocess.run([program, "--smarten-punctuation=false", "--no-add-dummy-titlepage",
                        "--output", str(staged), str(source)], check=True)
        with ZipFile(staged) as book:
            if not any(b'class="koboSpan"' in book.read(name) for name in book.namelist()
                       if name.lower().endswith((".xhtml", ".html"))):
                raise ValueError("Expected Kobo reading-location spans in converted content")
        staged.replace(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--kepubify", help="path to the kepubify executable")
    args = parser.parse_args()
    convert_kepub(args.source, args.destination, args.kepubify)
