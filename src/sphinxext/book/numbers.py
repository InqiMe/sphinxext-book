"""Compare every printed page number with the page that it leads to.

Everything is read from the finished PDF: the number that is printed, the page to which its link leads, and the words
that stand on that page.
"""

import itertools
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NotRequired, TypedDict
from urllib.parse import quote

import pdfplumber
from pypdf import PdfReader

from sphinxext.book.faults import OURS, Fault
from sphinxext.book.heads import page_of, tag_of

_NUMBER = re.compile(r"(?:^|\s)(\d+)\s?\)?$")


@dataclass(frozen=True)
class Expected:
    """A target whose page the book prints a number for."""

    # Where the number stands: in the "contents", in a "reference" or in the "index".
    kind: str
    anchor: str
    # What the number belongs to, as a message names it.
    words: str
    # What the page of the target has to hold. A mark of the index has none, since its name lies on what is printed there.
    pieces: list[str]
    # The file and the line that a message names.
    where: str


class Link(TypedDict):
    """A link of a PDF, with all of its lines."""

    page: int
    words: str
    # The words that a screen reader says in place of the printed ones, if it has any.
    description: str
    # The name of its target and the page of that, or the address on the web.
    target: str | None
    leads: int | None
    address: str | None
    # The number of its tag, by which its lines are known as one link.
    tag: int
    # Whether it has been compared with something that the book has printed a number for.
    used: NotRequired[bool]


def destination(anchor: str) -> str:
    """Return the name that a PDF gives to a target of the page."""
    return "/" + quote(anchor, safe="/:.-_~!$&'()*+,;=@")


def links_of(pdf: Path) -> list[Link]:
    """Return every link of a PDF: its page, its printed words, its description, the page it leads to and its address.

    A link has a rectangle for each of its lines, and one for each part with a style of its own. They are joined here.
    All of them have one tag, and two links that lead to one place have two.
    """
    reader = PdfReader(str(pdf))
    # pypdf says of a value in a PDF only that it is a PdfObject.
    trailer: Any = reader.trailer
    tags = trailer["/Root"]["/StructTreeRoot"]["/ParentTree"]
    destinations = {name: page_of(reader, place) for name, place in reader.named_destinations.items()}
    links: list[Link] = []
    with pdfplumber.open(str(pdf)) as document:
        for number, page in enumerate(reader.pages, 1):
            height = float(page.mediabox.height)
            characters = [c for c in document.pages[number - 1].chars if c["upright"]]
            before: Link | None = None
            notes: Any = page.get("/Annots", [])
            for note in notes:
                note = note.get_object()
                if note.get("/Subtype") != "/Link":
                    continue
                corners = [float(value) for value in note["/Rect"]]
                left, right = sorted((corners[0], corners[2]))
                bottom, top = sorted((height - corners[1], height - corners[3]), reverse=True)
                inside = [
                    c for c in characters
                    if left <= (c["x0"] + c["x1"]) / 2 <= right and top <= (c["top"] + c["bottom"]) / 2 <= bottom
                ]  # fmt: skip
                # The lines are taken in the order in which the page draws them, which is the order of reading. Their height
                # doesn't give it: a number beside a title in the contents stands centred, so between the title's lines.
                rows = itertools.groupby(inside, key=lambda c: round(c["bottom"] / 4))
                words = " ".join(_joined(list(row)) for _, row in rows)
                action = note.get("/A", {})
                action = action.get_object() if hasattr(action, "get_object") else action
                address = str(action["/URI"]) if "/URI" in action else None
                target = note.get("/Dest", action.get("/D"))
                target = str(target) if target is not None else None
                tag = tag_of(tags, note["/StructParent"]).indirect_reference.idnum
                if before is not None and before["tag"] == tag:
                    before["words"] = f"{before['words']}{'' if words.startswith(',') else ' '}{words}".strip()
                    continue
                before = {"page": number, "words": words, "description": str(note.get("/Contents", "")), "target": target, "leads": destinations.get(target or ""), "address": address, "tag": tag}
                links.append(before)
    return links


def _joined(characters: list[dict[str, Any]]) -> str:
    """Return the characters of a line as words, with a space where a gap is."""
    characters.sort(key=lambda c: c["x0"])
    text = ""
    for before, c in zip([None, *characters], characters, strict=False):
        if before is not None and c["x0"] - before["x1"] > 0.12 * c["size"] and not text.endswith(" ") and c["text"] != " ":
            text += " "
        text += c["text"]
    return text.strip()


def _squeezed(text: str) -> str:
    # The typeface of a chapter's title shares the glyphs of the single quotation marks with two letters.
    return re.sub(r"[\s\u00ad‐-]", "", text).translate({0x2BB: 0x2018, 0x2BC: 0x2019}).lower()


def compare(pdf: Path, expected: list[Expected], page_word: str) -> tuple[list[str], list[Fault]]:
    """Return the report on the printed numbers, and the faults.

    `expected` lists what the builder printed a number for. Every one of them has to be found among the PDF's links.
    """
    faults = []

    def add(where: str, message: str) -> None:
        faults.append(Fault(where, f"{message} {OURS}"))

    reader = PdfReader(str(pdf))
    pages = {}

    def text_of(number: int) -> str:
        if number not in pages:
            with pdfplumber.open(str(pdf)) as document:
                # The page draws its characters in the order of reading. Their heights don't give it, since code in a title
                # is smaller than the letters around it.
                pages[number] = _squeezed("".join(c["text"] for c in document.pages[number - 1].chars))
        return pages[number]

    # The printed number of each link, the page to which it leads, and the link itself, by the name of the target.
    found: dict[str | None, list[tuple[int, int, Link]]] = {}
    for link in links_of(pdf):
        printed = f"{pdf.name}:page {link['page']}"
        if link["address"]:
            continue
        leads = link["leads"]
        if leads is None:
            faults.append(
                Fault(
                    printed,
                    f"The link {link['words']!r} leads to a place that the PDF doesn't have. "
                    "Correct the name of its target, or take the link out.",
                )
            )
            continue
        printed_number = _NUMBER.search(link["words"])
        if printed_number:
            found.setdefault(link["target"], []).append((int(printed_number.group(1)), leads, link))

    compared: dict[str, int] = {}
    numbered = set()
    for entry in expected:
        name, kind = destination(entry.anchor), entry.kind
        numbered.add(name)
        candidates = [pair for pair in found.get(name, []) if not pair[2].get("used") and _kind_fits(kind, pair[2], page_word)]
        if not candidates:
            add(entry.where, f"The PDF says no page for {entry.words!r} in its {kind}.")
            continue
        number, leads, link = candidates[0]
        link["used"] = True
        compared[kind] = compared.get(kind, 0) + 1
        if number != leads:
            add(entry.where, f"The PDF says page {number} for {entry.words!r}, which is on page {leads}.")
        elif not all(_squeezed(piece) in text_of(leads) for piece in entry.pieces):
            add(entry.where, f"The PDF says page {number} for {entry.words!r}, and these words don't stand there.")
    # A footnote's link is a bare number as well, but nothing printed a page's number for its target.
    unused = [
        link
        for name, pairs in found.items()
        for _, _, link in pairs
        if name in numbered and not link.get("used") and _kind_fits(None, link, page_word)
    ]
    for link in unused:
        add(f"{pdf.name}:page {link['page']}", f"Nothing says whether the number in {link['words']!r} is right.")
    lines = [
        "printed page numbers compared with the pages they lead to: " + (", ".join(f"{kind} {count}" for kind, count in compared.items()) or "none"),
        f"numbers and links that are wrong: {len(faults)}; pages: {len(reader.pages)}",
    ]
    return lines, faults


def _kind_fits(kind: str | None, link: Link, page_word: str) -> bool:
    """Say whether a link is of a kind: an index prints a number alone, a reference the word "page" before it."""
    alone = link["words"].isdigit()
    named = f"({page_word} " in link["words"]
    if kind is None:
        return alone or named
    return alone if kind == "index" else named if kind == "reference" else not alone and not named
