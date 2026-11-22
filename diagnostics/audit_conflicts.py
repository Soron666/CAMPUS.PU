"""Does the corpus contradict itself?

Two official pages can disagree.  Presidency University's own site
carries a CSE fee table on more than one page, and the two tables do
not say the same thing: `academics-cse.html` puts the BSc in CSE day
batch total at 7,47,800/- and `academics-cse-programs.html` puts it at
7,29,800/-.  Both pages were fetched, both are labelled `official`, and
the assistant will answer with whichever one it retrieved first.

That is not a bug in the assistant -- it is a fact about the source --
but it is a fact the assistant ought to be able to *show*, because a
student comparing the fee with the admission office's figure deserves
to know that the website itself does not agree with the website.

This script looks for labelled values that carry different numbers in
different documents: the shape "Total Fee (BDT): 7,47,800/-" against
"Total Fee (BDT): 7,29,800/-".
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CORPUS = Path(__file__).resolve().parents[1] / "corpus"

#: "Label (Unit): 7,47,800/-" and "Label: 7,47,800" -- a label, then a
#: number.  The number has to carry a digit group, so that a bare year
#: or a course code is not mistaken for a fee.
VALUE = re.compile(
    r"([A-Za-z][A-Za-z0-9 /&'()\-]{3,60}?)\s*[:\-]\s*"
    r"(BDT|Tk\.?|৳)?\s*"
    r"(\d{1,3}(?:,\d{2,3})+(?:/\-)?|\d+(?:\.\d+)?\s*(?:%|percent)?)"
)

#: "Programs: BSc in CSE Day Batch; ..." and "Program: BSc in CSE; ..." --
#: the programme a labelled value belongs to.  Without it, "Per Credit
#: Fee: 2,500" and "Per Credit Fee: 4,700" look like a contradiction
#: when they are two different departments.
PROGRAMME = re.compile(r"Programs?\s*:\s*([^;]{3,80}?)\s*;")


def normalise(label: str) -> str:
    """A label key, so that the same label in two pages is one label."""

    label = label.lower()
    label = re.sub(r"\(.*?\)", " ", label)          # drop the unit in brackets
    label = re.sub(r"^per\s+credit\s+fee$", "per credit", label)
    label = re.sub(r"[^a-z0-9 ]+", " ", label)
    label = re.sub(r"\s+", " ", label).strip()
    return label


def normalise_programme(name: str) -> str:
    """A programme key.

    "BSc in CSE" and "BSc in CSE Day Batch" are the same programme: the
    day batch is the default, and the two pages name it differently.
    The weekend and evening batches are *not* the same programme and
    keep their names.
    """

    name = name.lower().strip()
    name = re.sub(r"\bday\s+batch\b", "", name)
    name = re.sub(r"\bday\b", "", name)
    name = re.sub(r"[^a-z0-9 &]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def normalise_number(value: str) -> str:
    """A number, with the way it is written taken out.

    "7,47,800/-" and "747,800/-" are the same number written with two
    different digit groupings, and they are not a contradiction.  The
    currency mark and the trailing "/-" are how the university writes
    "BDT 7,47,800" and mean nothing by themselves.
    """

    value = value.strip()
    value = value.replace("/-", "").replace("%", "").replace(",", "").strip()
    return value


def chunks():
    """The indexed chunks -- what the assistant actually reads.

    The corpus is audited through the index rather than through the raw
    HTML, because the index is where the loader has already resolved the
    tables into labelled pairs.  A disagreement between two *indexed*
    passages is a disagreement the assistant can actually produce.
    """

    from campus_pu.config import Settings
    from campus_pu.corpus.store import IndexStore

    store = IndexStore(Settings.from_env())
    if not store.exists():
        return
    index = store.load()
    for chunk in index.chunks:
        yield chunk.title, chunk.text


def main() -> int:
    # (programme, label) -> value -> {documents}
    seen: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )

    for title, text in chunks():
        text = re.sub(r"\s+", " ", text or "")
        # Where does each programme start and end?
        programmes = [(match.start(), match.end(), match.group(1))
                      for match in PROGRAMME.finditer(text)]

        for match in VALUE.finditer(text):
            label = normalise(match.group(1))
            value = normalise_number(match.group(3))
            if not label or len(label) < 4:
                continue
            if not any(character.isdigit() for character in value):
                continue
            # A number that is only a year is not a fee.
            if re.fullmatch(r"(19|20)\d{2}", value):
                continue
            # The programme this value belongs to: the last one that
            # started before it.
            programme = ""
            for start, _end, name in programmes:
                if start < match.start():
                    programme = name
                else:
                    break
            key = (normalise_programme(programme), label)
            seen[key][value].add(title)

    conflicts = []
    for (programme, label), values in seen.items():
        if len(values) < 2:
            continue
        # A labelled value with no programme is a table row fragment --
        # "12 years / semesters" -- and two programmes having different
        # durations is not a contradiction.
        if not programme:
            continue
        # Only a conflict if two *different documents* disagree.  The
        # same document listing a figure twice is not a contradiction.
        documents: dict[str, set[str]] = defaultdict(set)
        for value, files in values.items():
            for name in files:
                documents[value].add(name)
        if len(documents) < 2:
            continue
        overlap = set.intersection(*documents.values()) if documents else set()
        if overlap:
            continue
        conflicts.append((programme, label, dict(documents)))

    conflicts.sort(key=lambda item: (item[0], item[1]))

    if not conflicts:
        print("no contradictory labelled values found")
        return 0

    print(
        f"{len(conflicts)} programme/label pair(s) carry different values "
        "in different documents:\n"
    )
    for programme, label, values in conflicts:
        print(f"  {programme or '(no programme)'} — {label}")
        for value, files in sorted(values.items()):
            print(f"      {value:>14}   in {', '.join(sorted(files))}")
        print()

    print(
        "Each of these is a fact about the university's own website, not "
        "about the assistant: the pages were fetched on different days and "
        "the site changed one of them. The assistant answers with the page "
        "it retrieved and cites it, so the citation is where the "
        "disagreement becomes visible -- and it is worth checking the fee "
        "with the admission office before paying it."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
