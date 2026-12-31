"""Check the finished ODT before it gets its place: it holds every word and picture of the page in its order, and nothing comes
along that isn't text or a picture.

The writer and LibreOffice can both lose words without a sign, and raw HTML can hold more than anybody has thought of. So
this reads the file itself and trusts neither of them.
"""

import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path

from sphinxext.book.faults import OURS, Fault
from sphinxext.book.odt.covers import foot_of
from sphinxext.book.odt.page import Element
from sphinxext.book.odt.pieces import INLINE, WITHOUT_WORDS, tick_of
from sphinxext.book.odt.writer import Book

# The parts of an ODT that hold programs, or documents of other programs.
_PROGRAMS = ("Basic/", "Dialogs/", "Scripts/", "Object")
# The elements of ODF within a word. Every other one parts two words.
_WITHIN = frozenset("a alphabetical-index-mark bookmark bookmark-end bookmark-ref bookmark-start sequence soft-page-break span toc-mark".split())
# What LibreOffice fills in by itself, and a second description that nobody has written.
_FILLED_IN = frozenset("alphabetical-index desc sequence-decls table-of-content".split())
# Stand for the number of a page and for a picture on both sides. The pages of the ODT have numbers of their own, and a
# picture has no words that say whether it is there.
_NUMBER, PICTURE = "\ue000", "\ue001"


def faults_of(path: Path, book: Book) -> list[Fault]:
    """Return what is wrong with a finished ODT, whose page a writer has written."""
    with zipfile.ZipFile(path) as archive:
        found = strangers(archive)
        if found:
            advice = "Look for raw HTML that you haven't written yourself." if any("data-raw" in one.attributes for one in book.body.walk()) else OURS
            return [Fault("the pages", f"The ODT would bring {', '.join(found)} along, and only text and pictures may stand in it. {advice}")]
        content = ElementTree.fromstring(archive.read("content.xml"))
    page = _words(_of_page(book.body, book))
    words = [word for word, _ in page]
    faults: dict[int, Fault] = {}
    for place in losses(words, [word for word, _ in _words(_of_odt(content))]):
        word, element = page[place]
        advice = element.advice("Write the raw HTML there in another way, or leave out book_odt.")
        if word == PICTURE:
            described = element.attributes.get("alt")
            named = f"the picture that is described as {described!r}" if described else "a picture"
            message = f"The ODT would lose {named}. {advice}"
            if id(element) in book.drawn:
                message = f"LibreOffice can't read {named}, so the ODT would hold an empty frame there. Save the picture as a PNG file."
        else:
            before = " ".join(words[max(0, place - 3) : place]).replace(_NUMBER, "…").replace(PICTURE, "…")
            behind = f", behind {before!r}" if before else ""
            message = f"The ODT would lose the word {word!r}{behind}. {advice}"
        # A picture that is lost takes the words of its description along.
        faults.setdefault(id(element), Fault(element.where, message))
    return list(faults.values())


def strangers(archive: zipfile.ZipFile) -> list[str]:
    """Return the names of programs, of elements that start one, and of files outside, which an ODT holds or asks for."""
    held = archive.namelist()
    found = [name for name in held if name.startswith(_PROGRAMS)]
    for part in ("content.xml", "styles.xml"):
        for element in ElementTree.fromstring(archive.read(part)).iter():
            space, _, name = element.tag.removeprefix("{").partition("}")
            space = space.split(":")[-2] if space.count(":") > 1 else space
            if space == "script" or name in ("script", "event-listener", "event-listeners"):
                found.append(f"{space}:{name}")
                continue
            address = element.get("{http://www.w3.org/1999/xlink}href")
            # A link leads somewhere only when a reader follows it.
            if address and name != "a" and address not in held:
                found.append(address)
    return list(dict.fromkeys(found))


def losses(page: list[str], written: list[str]) -> list[int]:
    """Return the places of the words and pictures of the page that the ODT doesn't have there.

    The ODT may hold a word in several pieces, since a number of a line stands apart from its code. But two words of the page
    that are one in the ODT are lost, because nobody can read them. Behind the first lost word nothing can be compared any
    more. A picture is lost without its neighbours, so the comparison goes on behind it.
    """
    place = 0
    lost: list[int] = []
    for count, word in enumerate(page):
        if word == PICTURE:
            if written[place : place + 1] == [PICTURE]:
                place += 1
            else:
                lost.append(count)
            continue
        while word:
            piece = written[place] if place < len(written) else ""
            if not piece or not word.startswith(piece):
                return [*lost, count]
            word, place = word.removeprefix(piece), place + 1
    return lost


def _words[Holder](pieces: Iterable[tuple[str, Holder]]) -> list[tuple[str, Holder]]:
    """Return the words among pieces of text, each with the element in which it begins."""
    words: list[tuple[str, Holder]] = []
    goes_on = False
    for text, element in pieces:
        for run in re.findall(r"\s+|\S+", text):
            if run.isspace():
                goes_on = False
            elif goes_on:
                words[-1] = words[-1][0] + run, words[-1][1]
            else:
                words.append((run, element))
                goes_on = True
    return words


def _of_page(element: Element, book: Book) -> Iterator[tuple[str, Element]]:
    """Yield the text of an element of the page with the element that holds it, as a reader of the ODT should find it."""
    for child in element.children:
        if isinstance(child, str):
            yield child, element
            continue
        classes = child.classes
        # The browser has said which elements have lines of their own.
        apart = child.tag not in INLINE or child.tag in ("br", "img", "input") or "data-top" in child.attributes or bool(classes & {"linenos", "section-number"})
        if apart:
            yield " ", child
        if child.tag in WITHOUT_WORDS or child in book.filled_in or "term-note" in classes or id(child) in book.counted:
            # LibreOffice writes the contents, the index and its own numbers. A note stands where its mark is.
            pass
        elif "title-page" in classes and element is book.body:
            # The drawing and the foot of a cover hang on the title, and so they come first.
            yield from ((f" {PICTURE} ", one) for one in child.find("img"))
            for one in (*(one for line in foot_of(child) for one in line if one is not None), *child.find("h1"), *child.find(name="subtitle")):
                yield from ((" ", one), (one.text(), one), (" ", one))
        elif "data-note" in child.attributes:
            yield " ", child
            yield from _of_page(book.notes[child.attributes["data-note"]], book)
            yield " ", child
        elif book.is_page_number(child):
            yield _NUMBER, child
        elif child.tag == "img":
            yield f"{PICTURE} {child.attributes.get('alt', '')}", child
        elif child.tag == "input":
            yield tick_of(child), child
        else:
            yield from _of_page(child, book)
        if apart:
            yield " ", child


def _of_odt(element: ElementTree.Element) -> Iterator[tuple[str, None]]:
    """Yield the text of an element of the ODT."""
    for child in element:
        name = child.tag.rpartition("}")[2]
        apart = name not in _WITHIN
        if apart:
            yield " ", None
        if name == "bookmark-ref":
            yield _NUMBER, None
        elif name == "frame" and any(one.tag.endswith("}image") for one in child) and not _is_arrow(child):
            yield PICTURE, None
            yield from _of_odt(child)
        elif name not in _FILLED_IN:
            yield child.text or "", None
            yield from _of_odt(child)
        if apart:
            yield " ", None
        yield child.tail or "", None


def _is_arrow(frame: ElementTree.Element) -> bool:
    """Say whether a frame holds the arrow of folded code, which the writer draws itself."""
    return next((value for name, value in frame.items() if name.endswith("}name")), "").startswith("Arrow ")
