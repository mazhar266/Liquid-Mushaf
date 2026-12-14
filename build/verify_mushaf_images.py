"""Screen the displayed Hafs v7 EPUB word by word, grouped by the 604 Madinah folios."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
from html import escape
from importlib.metadata import version
from itertools import groupby, repeat, zip_longest
import json
from pathlib import Path
import tempfile

from PIL import Image, ImageOps

from mushaf_ink_recognition import WordInkRecognizer, compare_ink
from mushaf_page_capture import EpubCapture
from mushaf_review import write_word_inspector
from qcf_pdf import EPUB_NAME


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "data/UthmanicHafs_v2-0 data/hafsData_v2-0.json"
DEFAULT_FONT = ROOT / "data/KFGQPC-Hafs/Hafs.ttf"
STYLE = """body {font: 16px/1.5 system-ui; color:#202622; margin:2em auto; max-width:76em; padding:0 1em}
a {color:#185440} th,td {padding:.3em .8em; text-align:left; vertical-align:top}
table {border-collapse:collapse} tr {border-bottom:1px solid #ddd} img {max-width:100%;height:auto}
figure {margin:0 0 1em} .screens {display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,24em),1fr));gap:1em}
code {overflow-wrap:anywhere}"""


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_html(path, title, body):
    path.write_text(f'<!doctype html><html lang="en"><meta charset="utf-8">'
                    f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                    f'<title>{escape(title)}</title><style>{STYLE}</style><main><h1>{escape(title)}</h1>'
                    f'{body}</main></html>', encoding="utf-8")


def input_info(path):
    with path.open("rb") as handle:
        return {"name": path.name, "sha256": hashlib.file_digest(handle, "sha256").hexdigest()}


def select_folios(value):
    if value == "all":
        return list(range(1, 605))
    folios = set()
    for spec in value.split(","):
        bounds = spec.strip().split("-")
        if not (1 <= len(bounds) <= 2 and all(s.isascii() and s.isdecimal() for s in bounds)):
            raise argparse.ArgumentTypeError("Use all or folios such as 1,3,49-50")
        start, end = int(bounds[0]), int(bounds[-1])
        if not 1 <= start <= end <= 604:
            raise argparse.ArgumentTypeError("Folio ranges must be within 1–604 and in ascending order")
        folios.update(range(start, end + 1))
    return sorted(folios)


def reference_data(path):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    folios, chapters = defaultdict(list), defaultdict(list)
    last_surah = 0
    last_page = 0
    for row in rows:
        s, a, p = (row[k] for k in ("sura_no", "aya_no", "page"))
        if (s not in (last_surah, last_surah + 1) or not 1 <= s <= 114
                or a != len(chapters[s]) + 1 or p not in (last_page, last_page + 1)
                or row["aya_text"].split()[-1] != chr(0xFBFF + a)):
            raise ValueError(f"Unexpected reference order or verse marker at {s}:{a}, folio {p}")
        folios[p].append(row)
        chapters[s].append(a)
        last_page, last_surah = p, s
    if len(rows) != 6236 or len(chapters) != 114 or list(folios) != list(range(1, 605)):
        raise ValueError("Expected 6,236 numbered ayahs, 114 surahs and 604 source folios")
    return folios, chapters


def aligned_tokens(expected, observed):
    """Keep insertions and omissions local so a missing word cannot shift an entire ayah."""
    for _, i, j, k, l in SequenceMatcher(None, expected, observed, autojunk=False).get_opcodes():
        yield from zip_longest(range(i, j), range(k, l))


def example_strip(images):
    # Display all three specimens at the same em size after trimming the
    # reading-view margins. Keep relative glyph sizes visible to the reviewer.
    normalized = []
    for image, em in images:
        if image is None:
            normalized.append(None)
            continue
        gray = image.convert("L")
        box = ImageOps.invert(gray).point(lambda n: 255 if n > 20 else 0).getbbox()
        if not box:
            normalized.append(None)
            continue
        tight = gray.crop(box)
        size = tuple(max(1, round(d * 88 / em)) for d in tight.size)
        normalized.append(tight.resize(size, Image.Resampling.LANCZOS))
    zoom = min([1.5] + [min(230 / im.width, 92 / im.height) for im in normalized if im is not None])
    tiles = []
    for image in normalized:
        tile = Image.new("RGB", (240, 100), "white")
        if image is not None:
            thumb = image.resize(tuple(max(1, round(d * zoom)) for d in image.size), Image.Resampling.LANCZOS)
            tile.paste(thumb, ((240 - thumb.width) // 2, (100 - thumb.height) // 2))
        tiles.append(tile)
    strip = Image.new("RGB", (242 * len(tiles) - 2, 100), "#ccd4ce")
    for idx, tile in enumerate(tiles):
        strip.paste(tile, (242 * idx, 0))
    return strip


def screen_ayah(row, ayah, recognizer, pdf_words, pdf_requested, folder, examples, totals):
    s, a = row["sura_no"], row["aya_no"]
    expected = row["aya_text"].split()
    digits = str(a).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    encoded = expected[:-1] + [digits]
    totals["expected_tokens"] += len(expected)
    entry = {"ayah": f"{s}:{a}", "official_lines": [row["line_start"], row["line_end"]],
             "expected_tokens": len(expected), "issues": [], "findings": [], "locations": []}
    if ayah is None:
        entry["issues"].append("Ayah missing from EPUB")
        return entry
    observed = [word.text for word in ayah.words]
    entry["issues"].extend(ayah.issues)
    entry["fonts"] = ayah.fonts
    # The v7 builder replaces the single source ornament plus its separator
    # with a NBSP and Arabic-Indic digit run. Preserve every earlier code point.
    if row["aya_text"][:-2] + "\u00a0" + digits != ayah.text or encoded != observed:
        entry["issues"].append("EPUB code points or token boundaries differ from the publisher data")
        entry["reference_text"] = row["aya_text"]
        entry["epub_text"] = ayah.text
    else:
        totals["ayahs_matching_text"] += 1
    for ref, actual in aligned_tokens(encoded, observed):
        finding = {"word": ref + 1 if ref is not None else None,
                   "epub_word": actual + 1 if actual is not None else None}
        word = ayah.words[actual] if actual is not None else None
        image = word.image if word is not None else None
        printed = pdf_words.get((s, a, ref + 1)) if ref is not None else None
        entry["locations"].append([finding["word"], finding["epub_word"], list(word.box) if word else None,
                                   list(printed.bbox_px) if printed else None, printed.status if printed else None])
        if ref is not None and actual is not None:
            text_ok = encoded[ref] == observed[actual]
            finding["template"] = recognizer.compare(image, expected[ref], word.font_px)
            template_ok = finding["template"]["status"] == "match"
            totals["template_compared"] += 1
            totals["template_matches"] += int(template_ok)
            pdf_ok = not pdf_requested
            if printed is not None:
                finding["pdf"] = compare_ink(image, printed.image, word.font_px, reference_font_px=printed.font_px)
                finding["pdf"]["location"] = printed.status
                finding["pdf"]["box_px"] = list(printed.bbox_px)
                pdf_ok = printed.status == "matched" and finding["pdf"]["status"] == "match"
                totals["pdf_compared"] += 1
                totals["pdf_matches"] += int(pdf_ok)
                totals["pdf_candidate_locations"] += int(printed.status != "matched")
            if pdf_requested and printed is None:
                finding["pdf"] = {"status": "unmapped"}
            if text_ok and template_ok and pdf_ok:
                continue
        finding["expected"] = encoded[ref] if ref is not None else None
        finding["observed"] = word.text if word is not None else None
        if word is not None:
            finding["epub_box_css"] = list(word.box)
        if len(examples) < 8:
            template = recognizer.template(expected[ref], word.font_px) if word is not None and ref is not None else None
            em = word.font_px if word is not None else 1
            strip = example_strip([(image, em), (template, em),
                                   (printed.image, printed.font_px) if printed is not None else (None, 1)])
            filename = f"sample-{len(examples) + 1}.png"
            strip.save(folder / filename)
            examples.append((f"{s}:{a} · word {finding['word'] or 'extra'}", filename))
        entry["findings"].append(finding)
    return entry


def process_folio(number, rows, capture, chapters, recognizer, pdf_words, pdf_requested, run_dir,
                  pdf_image=None, pdf_issues=()):
    folder = run_dir / f"folio-{number:03}"
    folder.mkdir()
    totals = Counter(dict.fromkeys(("ayahs_matching_text", "expected_tokens", "template_compared", "template_matches",
                                    "pdf_compared", "pdf_matches", "pdf_candidate_locations"), 0))
    entries, issues, examples, screenshots = [], list(pdf_issues), [], {}
    for surah, group in groupby(rows, key=lambda row: row["sura_no"]):
        group = list(group)
        verses = capture.capture_surah(surah, [row["aya_no"] for row in group])
        if tuple(chapters[surah]) != capture.chapter_ayah_numbers:
            issues.append(f"Surah {surah} has missing, extra or out-of-order ayah IDs")
        issues.extend(capture.chapter_issues)
        for row in group:
            verse = verses.get(row["aya_no"])
            entry = screen_ayah(row, verse, recognizer, pdf_words, pdf_requested, folder, examples, totals)
            entry["screens"] = []
            if verse is not None:
                for screen in verse.screens:
                    name = f"s{surah:03}-y{screen.top}.png"
                    if name not in screenshots:
                        screen.image.save(folder / name)
                        screenshots[name] = f"Surah {surah} at {screen.top} CSS pixels"
                    entry["screens"].append(name)
            entries.append(entry)
    flagged = sum(len(e["findings"]) for e in entries)
    count_issues = len(issues) + sum(len(e["issues"]) for e in entries)
    summary = {"folio": number, "ayahs": len(entries), **totals, "flagged_tokens": flagged,
               "issues": count_issues, "status": "review" if flagged or count_issues else "no flags"}
    save_json(folder / "folio.json", {"summary": summary, "issues": issues, "ayahs": entries,
                                     "location_columns": ["source_word", "epub_word", "epub_box_css",
                                                          "pdf_box_px", "pdf_location_status"],
                                     "reference_image": pdf_image})
    def figure(path, caption):
        return (f'<figure><a href="{escape(path)}"><img loading="lazy" src="{escape(path)}" '
                f'alt="{escape(caption)}"></a><figcaption>{escape(caption)}</figcaption></figure>')
    write_word_inspector(folder, capture.scale, capture.height)
    html = (f'<p><a href="../index.html">All folios</a> · <a href="words.html">Inspect individual words</a> · '
            f'<a href="folio.json">Detailed findings (JSON)</a></p>'
            f'<p>Ayahs {entries[0]["ayah"]} through {entries[-1]["ayah"]}. '
            f'{flagged} flagged tokens, {count_issues} other findings.</p>')
    for issue in issues:
        html += f'<p>{escape(str(issue))}</p>'
    if examples:
        html += ('<h2>Flagged words</h2><p>Each row shows the EPUB, publisher-font template, and mapped PDF '
                 'crop from left to right. An empty cell indicates an unavailable image.</p>')
        html += "".join(figure(name, label) for label, name in examples)
    if flagged or any(entry["issues"] for entry in entries):
        html += "<h2>Ayahs to review</h2>"
        for entry in entries:
            if not entry["issues"] and not entry["findings"]:
                continue
            html += f'<details><summary>{entry["ayah"]} · {len(entry["findings"])} flagged tokens</summary>'
            for issue in entry["issues"]:
                html += f'<p>{escape(str(issue))}</p>'
            for item in entry["findings"]:
                source = escape(item["expected"] or "—")
                displayed = escape(item["observed"] or "—")
                results = [f'{key}: {escape(str(item[key].get("diagnostic", item[key]["status"])))}'
                           for key in ("template", "pdf") if key in item]
                html += (f'<p>Word {item["word"] or "extra"} · reference <bdi>{source}</bdi> · '
                         f'EPUB <bdi>{displayed}</bdi> · {" · ".join(results)}</p>')
            html += "</details>"
    html += '<h2>Page evidence</h2><div class="screens">'
    if pdf_image:
        html += figure(pdf_image, f"Supplied PDF · folio {number}")
    html += "".join(figure(name, label) for name, label in screenshots.items()) + "</div>"
    save_html(folder / "index.html", f"Madinah folio {number}", html)
    return summary


def write_index(run_dir, report):
    save_json(run_dir / "report.json", report)
    rows = "".join(f'<tr><td><a href="folio-{p["folio"]:03}/index.html">{p["folio"]}</a></td>'
                   f'<td>{p["ayahs"]}</td><td>{p["template_matches"]}/{p["expected_tokens"]}</td>'
                   f'<td>{p["pdf_matches"]}/{p["pdf_compared"]}</td><td>{p["status"]}</td></tr>'
                   for p in report["folios"])
    summary = ""
    if "totals" in report:
        total = report["totals"]
        summary = (f'<p><strong>{total["ayahs_matching_text"]:,} of {total["ayahs"]:,} ayahs matched the '
                   f'publisher text.</strong> The EPUB and font-template comparison covered '
                   f'{total["template_compared"]:,} of {total["expected_tokens"]:,} expected tokens. ')
        if report["reference_pdf"]:
            summary += (f'The supplied PDF provided {total["pdf_compared"]:,} comparison crops. '
                        f'{total["pdf_matches"]:,} matched at confidently located positions. ')
        summary += f'{total["flagged_tokens"]:,} tokens are flagged for review.</p>'
    html = (f'<p>{escape(report["epub"]["name"])} · {escape(report["engine"])} · {escape(report["state"])}</p>'
            f'{summary}'
            f'<p>{len(report["folios"])} of {len(report["requested_folios"])} requested folios processed. '
            'Counts include verse numbers. A match describes the ink at this rendering size. '
            'Flagged shapes and unmapped words need visual review.</p>'
            '<p><a href="report.json">Run settings and results (JSON)</a></p>'
            '<table><thead><tr><th>Folio</th><th>Ayahs</th><th>Template matches / expected</th>'
            f'<th>PDF matches / compared</th><th>Screening</th></tr></thead><tbody>{rows}</tbody></table>')
    save_html(run_dir / "index.html", "Mushaf image verification", html)


def screen_batch(args, numbers, run_dir):
    folios, chapters = reference_data(args.data)
    summaries = []
    recognizer = WordInkRecognizer(args.font)
    with ExitStack() as stack:
        capture = stack.enter_context(EpubCapture(args.epub, browser=args.browser, width=args.width,
                                                   root_px=args.root_px, scale=args.scale))
        metadata = {"engine": f"Chromium {capture.browser_version}", "book_issues": capture.book_issues,
                    "embedded_font_sha256": capture.font_sha256}
        reference = None
        if args.reference_pdf:
            from mushaf_reference_pdf import ReferencePDF
            reference = stack.enter_context(ReferencePDF(args.reference_pdf, offset=args.pdf_offset,
                                                         dpi=args.dpi, official_font=args.pdf_font))
        for number in numbers:
            pdf_words, pdf_image, pdf_issues = {}, None, []
            if reference is not None:
                # Word coordinates must come from the supplied PDF. A page with an
                # ambiguous mapping remains available to review in the original raster.
                directory = run_dir / "reference"
                directory.mkdir(exist_ok=True)
                path = directory / f"folio-{number:03}.png"
                pdf_words, pdf_issues = reference.folio(number, folios[number], path)
                pdf_image = "../reference/" + path.name
            item = process_folio(number, folios[number], capture, chapters, recognizer, pdf_words,
                                 reference is not None, run_dir, pdf_image, pdf_issues)
            summaries.append(item)
            print(f'Folio {number}: {item["template_matches"]}/{item["expected_tokens"]} template matches, '
                  f'{item["pdf_matches"]}/{item["pdf_compared"]} PDF matches, {item["flagged_tokens"]} flags',
                  flush=True)
    return metadata, summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epub", type=Path, default=ROOT / "output" / EPUB_NAME)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Publisher Hafs v2 verse JSON")
    parser.add_argument("--font", type=Path, default=DEFAULT_FONT, help="Publisher font for expected ink")
    parser.add_argument("--reference-pdf", type=Path, help="Publisher PDF with 604 Madinah folios")
    parser.add_argument("--pdf-font", type=Path, help="Companion uthmanic_hafs_v20.ttf for publisher PDF word locations")
    parser.add_argument("--pdf-offset", type=int, default=0, help="Physical PDF page minus printed folio (one-based)")
    parser.add_argument("--dpi", type=int, default=300, help="PDF raster resolution")
    parser.add_argument("--pages", type=select_folios, default=select_folios("all"), metavar="FOLIOS",
                        help="Official folios, e.g. 1,3,49-50 or all (default)")
    parser.add_argument("--out", type=Path, help="Empty run directory (default: new directory under output/verification)")
    parser.add_argument("--browser", type=Path, help="Chromium executable")
    parser.add_argument("--width", type=int, default=840, help="Reading column width in CSS pixels")
    parser.add_argument("--root-px", type=int, default=22, help="Reader base font size in CSS pixels")
    parser.add_argument("--scale", type=int, default=2, help="Screenshot device pixel ratio")
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent batches of folios for a full run")
    args = parser.parse_args()
    if min(args.dpi, args.width, args.root_px, args.scale, args.jobs) < 1:
        parser.error("DPI, width, font size, device scale and job count must be positive")
    if args.pdf_font and not args.reference_pdf:
        parser.error("--pdf-font requires --reference-pdf")
    if args.out:
        run_dir = args.out.resolve()
        run_dir.mkdir(parents=True, exist_ok=True)
        if any(run_dir.iterdir()):
            parser.error(f"Choose an empty output directory. {run_dir} already contains files.")
    else:
        parent = ROOT / "output/verification"
        parent.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="hafs-", dir=parent))
    print(f"Evidence: {run_dir}", flush=True)
    report = {"state": "incomplete", "started_utc": datetime.now(timezone.utc).isoformat(),
              "epub": input_info(args.epub), "data": input_info(args.data), "font": input_info(args.font),
              "reference_pdf": input_info(args.reference_pdf) if args.reference_pdf else None,
              "pdf_offset": args.pdf_offset, "dpi": args.dpi, "viewport": [args.width, 900],
              "root_px": args.root_px, "device_scale": args.scale, "requested_folios": args.pages,
              "engine": "Chromium", "folios": []}
    report["versions"] = {name: version(name) for name in
                          ("playwright", "Pillow", "numpy", "PyMuPDF", "uharfbuzz", "fonttools")}
    if args.pdf_font:
        report["pdf_font"] = input_info(args.pdf_font)
    write_index(run_dir, report)
    batch_size = 24 if args.jobs > 1 else len(args.pages)
    batches = [args.pages[i:i + batch_size] for i in range(0, len(args.pages), batch_size)]
    with ExitStack() as stack:
        if len(batches) > 1:
            pool = stack.enter_context(ProcessPoolExecutor(max_workers=min(args.jobs, len(batches))))
            results = pool.map(screen_batch, repeat(args), batches, repeat(run_dir))
        else:
            results = [screen_batch(args, batches[0], run_dir)]
        for metadata, summaries in results:
            report.update(metadata)
            report["folios"].extend(summaries)
            write_index(run_dir, report)
    report["embedded_font_matches_reference_font"] = report["embedded_font_sha256"] == report["font"]["sha256"]
    report["state"] = "screening complete"
    totals = Counter()
    for folio in report["folios"]:
        totals.update({k: v for k, v in folio.items() if isinstance(v, int) and k != "folio"})
    report["totals"] = dict(totals)
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    write_index(run_dir, report)


if __name__ == "__main__":
    main()
