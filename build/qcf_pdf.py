"""Physical page offsets and labels shared by the QCF v4 builders."""

PDF_NAME = "Madinah-Mushaf-KFGQPC-QCF-v4-A5-v6.pdf"
PAGE_COUNT = 604
MARGIN = 4 * 72 / 25.4
FRONT_LABELS = ("Cover", "Credits")
INDEX_LABEL = "Index "


def mushaf_start(document):
    if len(document) >= len(FRONT_LABELS) and tuple(
        document[i].get_label() for i in range(len(FRONT_LABELS))
    ) == FRONT_LABELS:
        return len(FRONT_LABELS)
    return 0


def set_page_labels(document, start, indexed):
    labels = [{"startpage": number, "prefix": label} for number, label in enumerate(FRONT_LABELS[:start])]
    labels.append({"startpage": start, "style": "D"})
    if indexed:
        labels.append({"startpage": start + PAGE_COUNT, "prefix": INDEX_LABEL, "style": "D"})
    document.set_page_labels(labels)
