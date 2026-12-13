"""Physical page offsets and labels shared by the QCF v4 builders."""

import re


STEM = "Madinah-Mushaf-KFGQPC-QCF-v4"
EDITION = "v7"
PDF_NAME = f"{STEM}-A5-{EDITION}.pdf"
EPUB_NAME = f"Madinah-Mushaf-KFGQPC-Hafs-{EDITION}.epub"
LINE_HEIGHT = 2
LINES_PER_PAGE = 12
PAGE_COUNT = 755
MARGIN = 4 * 72 / 25.4
FRONT_LABELS = ("Cover",)
ABOUT_LABEL = "About This Edition"
INDEX_LABEL = "Index "
LINE_SOURCE = re.compile(rb"/ActualText <FEFF([0-9a-fA-F]+)> >> BDC\n"
                         rb"BT /\S+ [-\d.]+ Tf 3 Tr [-\d.]+ 0 0 1 [-\d.]+ ([-\d.]+) Tm")


def mushaf_start(document):
    if not len(document) or document[0].get_label() != FRONT_LABELS[0]:
        return 0
    # Older copies placed Credits between the cover and Al-Fatihah.
    return 2 if len(document) > 1 and document[1].get_label() == "Credits" else 1


def set_page_labels(document, start, indexed, about=False):
    labels = [{"startpage": 0, "prefix": FRONT_LABELS[0]}] if start else []
    if start == 2:
        labels.append({"startpage": 1, "prefix": "Credits"})
    labels.append({"startpage": start, "style": "D"})
    end = start + PAGE_COUNT
    if about:
        labels.append({"startpage": end, "prefix": ABOUT_LABEL})
    if indexed:
        labels.append({"startpage": end + int(about), "prefix": INDEX_LABEL, "style": "D"})
    document.set_page_labels(labels)
