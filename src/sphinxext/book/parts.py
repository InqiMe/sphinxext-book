"""What a book has beside its chapters: references that name a page, a glossary, an index, addresses and a code to scan.

A reference on paper needs a page. No page is known while the tree is built, so each place of a number gets the name
of its target here, and the builder fills it from a printed file.
"""

import io
import re
from dataclasses import dataclass
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote

from docutils import nodes
from sphinx import addnodes
from sphinx.environment import BuildEnvironment
from sphinx.util import logging

from sphinxext.book import faults
from sphinxext.book.structure import (
    TITLE_ANCHOR,
    TermNote,
    document_of,
    nearest,
    plain_title,
    sort_key,
    term_of,
    title_pieces,
    title_words,
)

logger = logging.getLogger(__name__)

_PLACE = re.compile(r'(data-page-of="([^"]*)">)\d*(</span>)')


@dataclass
class Place:
    """One place in the book that the index leads to."""

    entry: str
    anchor: str
    # The file and the line of the place, such as "index.md:12".
    where: str
    # The words of the place itself, in the pieces in which a check finds them on its page. A mark has none: it stands in
    # front of something, and its name lies on the very word or picture that is printed there.
    pieces: list[str]
    # Whether the place is the entry's explanation in the glossary.
    explains: bool = False
    # Whether the entry is the name of something that the pages document, such as a function.
    documented: bool = False


@dataclass(frozen=True)
class Reference:
    """A reference that names the page of its target."""

    anchor: str
    # What stands at the target: the title of a section, or the term of a note.
    words: str
    # The file and the line of the reference.
    where: str
    # The first name of the section to which it leads, or None where it leads to the title of a report.
    section: str | None


def _page_of(anchor: str) -> str:
    return f'<span class="page-of" data-page-of="{escape(anchor)}"></span>'


def name_pages(tree: nodes.document, notes: dict[str, TermNote], folder: Path, page: str, title: str) -> list[Reference]:
    """Let every reference to another part of the book name its page, and return each with what stands at its target.

    A reference inside the glossary leads to the note beside the text that explains the term, where the book has one, and not to
    the first page of the chapter. A term within the text gets no page, since its note stands beside it. A name whose page the
    book doesn't hold gets no number.

    `title` is that of the whole report, which stands in no section.
    """
    titles, headings = {TITLE_ANCHOR: title}, {}
    for section in tree.findall(nodes.section):
        titles.update(dict.fromkeys(section["ids"], plain_title(section)))
        headings.update(dict.fromkeys(section["ids"], section["ids"][0]))
    found = []
    for reference in list(tree.findall(nodes.reference)):
        inner = reference.next_node(nodes.inline)
        if inner is not None and "std-term" in inner["classes"]:
            continue
        anchor = reference.get("refuri", "")[1:]
        holder = nearest(reference, (nodes.title, nodes.rubric, nodes.term))
        # The words of a heading or of a term also stand in a list, where the page of another place would mislead.
        if anchor not in titles or isinstance(holder, (nodes.rubric, nodes.term)) or (holder is not None and isinstance(holder.parent, nodes.section)):
            continue
        words = titles[anchor]
        item = nearest(reference, nodes.definition_list_item)
        if item is not None and nearest(item, addnodes.glossary) is not None:
            for label in term_of(item)["ids"]:
                if label in notes:
                    anchor, words = notes[label].anchor, notes[label].term
                    reference["refuri"] = "#" + anchor
        reference += nodes.raw("", f'<span class="on-page"> ({page} {_page_of(anchor)})</span>', format="html")
        found.append(Reference(anchor, words, faults.place(reference, folder), headings.get(anchor)))
    return found


def mark_subjects(
    env: BuildEnvironment,
    shown: list[nodes.Element],
    title: nodes.title,
    renamed: dict[tuple[str, str], str],
    folder: Path,
) -> list[Place]:
    """Return every place that the index lists: the terms, the names of the interface and the marks of the pages.

    A glossary term needs no mark, because each page already says where it uses one. A name of the interface is marked
    by Sphinx, and a page marks any other subject with the index directive or role. Such a mark gets a name of its own for
    each entry, and the script of the page puts these names onto what is printed behind it.

    `shown` holds what is printed: the tree, and before it the title that a book has on its cover. `title` is that of the document.
    It is printed by itself and as words alone, so whatever it holds is a mark in front of it.
    """
    held = [node for part in shown for node in part.findall(nodes.Element)]
    marks = [node for node in held if isinstance(node, addnodes.index)]
    places: list[Place] = []

    def mark(node: nodes.Element, entry: str) -> None:
        """Give the place of a node a name that the script of the page puts onto what is printed there."""
        name = f"mark:{len(places) + 1}"
        holder = title if nearest(node, nodes.title) is title else node
        holder["marks"] = [*holder.get("marks", []), name]
        places.append(Place(entry, name, faults.place(node, folder), []))

    signatures = {name for signature in held if isinstance(signature, addnodes.desc_signature) for name in signature["ids"]}
    labels = {label: name for (kind, name), (_, label) in env.domains.standard_domain.objects.items() if kind == "term"}
    # The terms of the glossary by their names in the index. A term can hold another mark for the index too.
    terms: dict[str, tuple[nodes.term, str]] = {}
    for node in marks:
        term = nearest(node, nodes.term)
        if term is None:
            continue
        for _, value, target, *_ in node["entries"]:
            if renamed.get((document_of(node), target), target) in term["ids"]:
                # Sphinx keeps the source of a term with its tags and its straight quotation marks. The index prints what the
                # page shows. A term that is nothing but a tag shows nothing, and it keeps its source.
                terms[value] = term, title_words(term, explained=False) or value
    for count, reference in enumerate((node for node in held if isinstance(node, nodes.reference)), 1):
        inner = reference.next_node(nodes.inline)
        if inner is None or "std-term" not in inner["classes"]:
            continue
        # A link on a cover still names the page before its target.
        name = labels.get(reference.get("refuri", "").rpartition("#")[2])
        if name is None:
            continue
        entry = terms[name][1] if name in terms else name
        if nearest(reference, nodes.title) is title:
            mark(reference, entry)
            continue
        # No heading gives its section a name with a colon.
        reference["ids"].append(f"use:{count}")
        places.append(Place(entry, f"use:{count}", faults.place(reference, folder), [reference.astext()]))
    for node in marks:
        for kind, value, target, *_ in node["entries"]:
            if kind == "pair" and value.startswith("module; "):
                # Sphinx marks each Python module so. Its members stand in the index, and each entry names the module.
                continue
            if kind != "single":
                logger.warning(
                    "The index leaves out %r, because it is an entry of the kind %r. Write it as a single one.",
                    value, kind, location=node, type="book", subtype="index",
                )  # fmt: skip
                continue
            anchor = renamed.get((document_of(node), target), target)
            term, name = terms.get(value, (None, ""))
            if term is not None and anchor in term["ids"]:
                places.append(Place(name, anchor, faults.place(node, folder), title_pieces(term), explains=True))
                continue
            entry = re.sub(r"\s*;\s*", ", ", value)
            if anchor in signatures:
                # The signature shows the name without the words that Sphinx adds to it, such as "(in module reader)".
                name, bracket, _ = entry.partition("(")
                places.append(Place(entry, anchor, faults.place(node, folder), [name] if bracket else [], documented=True))
                continue
            mark(node, entry)
    return places


def without_lost_places(places: list[Place], lost: set[str]) -> list[Place]:
    """Return the places that the page holds, and warn of each other one. `lost` holds the names that the page doesn't have."""
    for place in places:
        if place.anchor in lost:
            logger.warning(
                "The index leaves out %r for this place, because nothing of it is printed.",
                place.entry, location=place.where, type="book", subtype="index",
            )  # fmt: skip
    return [place for place in places if place.anchor not in lost]


def index_page(places: list[Place], pages: dict[str, int]) -> tuple[str, list[Place]]:
    """Return the index as HTML with the numbers that are known, and the places whose numbers it prints."""
    entries: dict[str, list[Place]] = {}
    for place in places:
        entries.setdefault(place.entry, []).append(place)
    letters: dict[str, list[str]] = {}
    printed: list[Place] = []
    for entry in sorted(entries, key=lambda entry: (sort_key(entry), entry)):
        numbers, seen = [], set()
        for place in sorted(entries[entry], key=lambda place: (pages.get(place.anchor, 0), not place.explains)):
            page = pages.get(place.anchor, "")
            if (page, place.explains) in seen:
                continue
            seen.add((page, place.explains))
            number = f'<span data-page-of="{escape(place.anchor)}">{page}</span>'
            numbers.append(f'<a class="{"index-main" if place.explains else "index-page"}" href="#{escape(place.anchor)}">{number}</a>')
            printed.append(place)
        name, bracket, rest = entry.partition("(")
        # A term of the glossary and a mark can have a bracket too, and they are no names of functions.
        coded = bracket and any(place.documented for place in entries[entry])
        words = f"<code>{escape(name)}</code>{escape(bracket + rest)}" if coded else escape(entry)
        letters.setdefault(sort_key(entry)[0].upper(), []).append(f'<div class="index-entry">{words}, {", ".join(numbers)}</div>')
    groups = [
        f'<div class="index-letter"><div class="index-start"><p class="index-head">{letter}</p>{lines[0]}</div>{"".join(lines[1:])}</div>'
        for letter, lines in letters.items()
    ]
    return "".join(groups), printed


def write_pages(text: str, pages: dict[str, int]) -> str:
    """Return the HTML page with the number of every place whose page is known."""
    return _PLACE.sub(lambda place: f"{place.group(1)}{pages.get(unescape(place.group(2)), '')}{place.group(3)}", text)


def wanted_pages(text: str) -> set[str]:
    """Return the names of all targets whose pages the HTML page needs."""
    return {unescape(anchor) for _, anchor, _ in _PLACE.findall(text)}


def list_of_places(anchors: set[str]) -> str:
    """Return a last page that links to every name. Chromium writes the page of a name only where a link needs it."""
    links = "".join(f'<a href="#{quote(anchor, safe="/:.-_")}">.</a>' for anchor in sorted(anchors))
    return f'<div class="places">{links}</div>'


def online_address(base: str, docname: str | None = None) -> str:
    """Return the address of a page of the online documentation, or of its first page."""
    if not base:
        return ""
    base = base.rstrip("/") + "/"
    return base if docname is None else f"{base}{docname}.html"


def scan_code(address: str, width: float, words: str) -> str:
    """Return a code to scan as an SVG element of a width in millimetres, dark on light, with its quiet margin."""
    # Only a book with an address needs the package.
    import segno

    drawn = io.BytesIO()
    segno.make(address, error="m", micro=False).save(drawn, kind="svg", border=4, dark="#000000", light="#ffffff", xmldecl=False, svgns=True, omitsize=True)
    described = escape(f"{words} {address}", quote=True)
    return drawn.getvalue().decode().replace("<svg ", f'<svg role="img" aria-label="{described}" style="width: {width}mm" ', 1)


def licence_paragraphs(text: str) -> tuple[str, str, list[str]]:
    """Return a licence's heading, its copyright line, if it has one, and its other paragraphs."""
    blocks = [" ".join(block.split()) for block in text.split("\n\n") if block.strip()]
    line = next((block for block in blocks if block.startswith("Copyright")), "")
    return blocks[0], line, [block for block in blocks[1:] if block != line]
