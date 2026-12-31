"""The head and the foot of the pages: the rules that Chromium prints them by, and the finishing of the printed file.

Every chapter has pages of its own kind, so the head can name the chapter. A chapter's first page shows the chapter's
title and needs no head that repeats it. Chromium knows no first page of a kind, so the head is taken off the printed
page afterwards. Chromium draws the heads and feet of a page before anything else and gives them no tag, which makes
them easy to find.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    Destination,
    DictionaryObject,
    FloatObject,
    NameObject,
    StreamObject,
    TextStringObject,
)

from sphinxext.book.forms import BOUND_REACH, BOUND_TABLE_INSET, COLUMN, OUTSET, PAGE_HEIGHT, PAGE_WIDTH, POINT, Form

_TEXT_OBJECT = re.compile(rb"BT\n.*?\nET\n", re.S)
_TEXT_PLACE = re.compile(rb"1 0 0 -1 (-?[\d.]+) (-?[\d.]+) Tm")
_FILLED_BOX = re.compile(rb"(?:[\d.]+ [\d.]+ [\d.]+ rg\n)?(-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) re\nf\*?\n")
# The page's text begins where the drawing is first limited to the area inside the margins.
_TEXT_AREA = re.compile(rb"q\n[-\d. ]+ re\nW\*? n\n")
_PIXEL = 25.4 / 96
# The parts of a book that use the whole width of the page. In a bound book their left pages shift like those of a table.
FULL_WIDTH = ("glossary", "index")


@dataclass(frozen=True)
class PageKind:
    """The pages of one kind, such as those of a chapter: their name, and the number and the title that their heads show."""

    name: str
    number: str
    title: str


def _quoted(text: str) -> str:
    """Return a text as a CSS string."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _book_rules(form: Form, plain: str, strong: str, nothing: str, kinds: list[PageKind], foot: str) -> list[str]:
    """Return the CSS rules of a book's pages.

    The area that the browser lays out is wider than the text, and the head and the foot stand inside it by their
    padding. The first page has the widest area of all, because Chromium shrinks the whole document when a later page
    holds something wider than the first.
    """
    top, right, bottom, left = form.margins
    at_top, at_foot = "vertical-align: bottom; padding-bottom: 9mm;", "vertical-align: top; padding-top: 9mm;"
    foot = _quoted(foot)
    rules = [f"@page {kind} {{ {nothing} }}" for kind in ("title", "rights", "empty", "back")]
    if not form.bound:
        inside = f"padding-left: {left - OUTSET}mm; padding-right: {right - OUTSET}mm;"
        rules.append(
            f"@page {{ size: A4; margin: {top}mm {OUTSET}mm {bottom}mm; "
            f"@bottom-left {{ content: {foot}; {plain} {at_foot} {inside} }} @bottom-right {{ content: counter(page); {strong} {at_foot} {inside} }} }}"
        )
        rules += [f"@page {kind.name} {{ @top-left {{ content: {_title_of(kind)}; {plain} {at_top} {inside} }} }}" for kind in kinds]
        rules += [f"@page {kind} {{ margin: 0; }}" for kind in ("title", "back")]
        return rules
    # A right page: the area begins so far left that the column stands at the inner margin. A left page mirrors it.
    reach, width = BOUND_REACH, COLUMN + 2 * BOUND_REACH
    start = left - reach
    end = PAGE_WIDTH - start - width
    outer, inner = right - end, reach
    rules.append(f"@page {{ size: A4; margin: {top}mm {end}mm {bottom}mm {start}mm; }}")
    rules.append(f"@page :left {{ margin-left: {end}mm; margin-right: {start}mm; }}")
    rules.append(
        f"@page :right {{ @bottom-right {{ content: counter(page); {strong} {at_foot} padding-right: {outer}mm; }} "
        f"@bottom-left {{ content: {foot}; {plain} {at_foot} padding-left: {inner}mm; }} }}"
    )
    rules.append(
        f"@page :left {{ @bottom-left {{ content: counter(page); {strong} {at_foot} padding-left: {outer}mm; }} "
        f"@bottom-right {{ content: {foot}; {plain} {at_foot} padding-right: {inner}mm; }} }}"
    )
    for kind in kinds:
        words = f"content: {_title_of(kind)}; {plain} {at_top}"
        rules.append(f"@page {kind.name}:right {{ @top-right {{ {words} padding-right: {outer}mm; }} }}")
        rules.append(f"@page {kind.name}:left {{ @top-left {{ {words} padding-left: {outer}mm; }} }}")
        # A table of many columns goes on over left and right pages, so these pages shift for it and not for the text.
        shift = OUTSET - (start + reach - (left - BOUND_TABLE_INSET))
        begin = start + shift
        shifted = kind.name if kind.name in FULL_WIDTH else f"{kind.name}-table"
        rules.append(f"@page {shifted}:right {{ @top-right {{ {words} padding-right: {outer}mm; }} }}")
        rules.append(
            f"@page {shifted}:left {{ margin-left: {begin}mm; margin-right: {PAGE_WIDTH - begin - width}mm; "
            f"@top-left {{ {words} padding-left: {right - begin}mm; }} @bottom-left {{ padding-left: {right - begin}mm; }} "
            f"@bottom-right {{ padding-right: {left - (PAGE_WIDTH - begin - width)}mm; }} }}"
        )
    sides = f"margin: 0 {PAGE_WIDTH - width}mm 0 0;"
    rules += [f"@page {kind}{side} {{ {sides} {nothing} }}" for kind in ("title", "back") for side in ("", ":left", ":right")]
    rules += [f"@page {kind}{side} {{ {nothing} }}" for kind in ("rights", "empty") for side in (":left", ":right")]
    return rules


def page_rules(form: Form, kinds: list[PageKind], foot: str) -> str:
    """Return the CSS rules of every kind of page.

    `kinds` holds the kinds of pages that have a head. `foot` is the project's name with its version, which stands at the foot
    of each page.
    """
    face = '"Source Sans 3", "Iosevka"'
    plain = f"font: 400 9.5pt/1.3 {face}; color: var(--second-ink);"
    strong = f"font: 600 9.5pt/1.3 {face}; color: var(--ink);"
    nothing = "@top-left { content: none; border: 0; } @top-right { content: none; border: 0; } @bottom-left { content: none; border: 0; } @bottom-right { content: none; border: 0; }"
    return "\n".join(_book_rules(form, plain, strong, nothing, kinds, foot))


def _title_of(kind: PageKind) -> str:
    """Return the number and the title of a kind of pages as a CSS string."""
    return _quoted(f"{kind.number}\u2003{kind.title}" if kind.number else kind.title)


# pypdf says of a value in a PDF only that it is a PdfObject, whatever its key promises. So such a value is an Any here.
def _outline_items(outlines: Any) -> Iterator[Any]:
    """Yield the bookmarks of a PDF in their order."""
    item = outlines.get("/First")
    while item is not None:
        item = item.get_object()
        yield item
        yield from _outline_items(item)
        item = item.get("/Next")


def foot_of(form: Form) -> float:
    """Return how far up a page, in points, the last place lies at which no heading can begin."""
    return form.margins[2] / POINT + 1


def page_of(reader: PdfReader, target: Destination) -> int:
    """Return the number of the page to which a bookmark or a link leads. The first page is number 1."""
    index = reader.get_destination_page_number(target)
    assert index is not None
    return index + 1


def tag_of(tree: Any, number: int) -> Any:
    """Return what a PDF's number tree holds for a number."""
    for kid in tree.get("/Kids", []):
        low, high = kid.get_object()["/Limits"]
        if low <= number <= high:
            return tag_of(kid.get_object(), number)
    listed = tree["/Nums"]
    return listed[listed.index(number) + 1].get_object()


def _top_of(text: bytes) -> float:
    """Return how far down the page a piece of text stands, in the pixels of the browser."""
    found = _TEXT_PLACE.search(text)
    assert found is not None
    return float(found.group(2))


def finish(
    printed: Path,
    pdf: Path,
    form: Form,
    openings: set[int],
    headings: list[str],
    descriptions: dict[tuple[int, str], str],
) -> None:
    """Write the printed file again: its heads and feet marked as such, none on an opening page, whole words in bookmarks.

    The mark is the PDF's word for what is not part of the text. A screen reader passes over it. Chromium loses the
    space in a bookmark where the heading breaks into two lines, and it adds the marks of footnotes. So each bookmark gets the
    words that the contents have too.

    A number in the index is a link whose words don't say where it leads. `descriptions` holds words for such a link, by
    its page and its target. They go where a screen reader looks for them: into the link and into its tag.

    Chromium tags strong and emphasised words by names that only PDF 2.0 knows, in a file of an older version. A program
    that doesn't know a name may skip its words, so the file says which standard tag each of them stands for.
    """
    writer = PdfWriter(clone_from=str(printed))
    root: Any = writer.root_object
    roles = DictionaryObject({NameObject(name): NameObject("/Span") for name in ("/Strong", "/Em")})
    root["/StructTreeRoot"][NameObject("/RoleMap")] = roles
    for item, heading in zip(_outline_items(root.get("/Outlines", {})), headings, strict=True):
        item[NameObject("/Title")] = TextStringObject(" ".join(heading.split()))
        # A heading that begins a page can have its bookmark at the very foot of the page before.
        target, kind, left, up, *zoom = item["/Dest"]
        if up < foot_of(form):
            following = writer.pages[target.get_object().page_number + 1].indirect_reference
            item[NameObject("/Dest")] = ArrayObject([following, kind, left, FloatObject((PAGE_HEIGHT - form.margins[0]) / POINT), *zoom])
    limit = form.margins[0] / _PIXEL
    for number, page in enumerate(writer.pages, 1):
        contents = page.get_contents()
        data = contents.get_data() if contents is not None else b""
        area = _TEXT_AREA.search(data)
        begin = data.find(b"q\n")
        if area is None or begin < 0 or begin >= area.start():
            continue
        before, drawn, after = data[: begin + 2], data[begin + 2 : area.start()], data[area.start() :]
        end = drawn.rfind(b"Q\n")
        if end < 0:
            continue
        drawn, closing = drawn[:end], drawn[end:]
        if number in openings:
            drawn = _TEXT_OBJECT.sub(lambda found: b"" if _top_of(found.group()) < limit else found.group(), drawn)
            drawn = _FILLED_BOX.sub(lambda found: b"" if float(found.group(2)) < limit else found.group(), drawn)
        fresh = StreamObject()
        fresh.set_data(before + b"/Artifact BMC\n" + drawn + b"EMC\n" + closing + after)
        page[NameObject("/Contents")] = writer._add_object(fresh.flate_encode())
    if descriptions:
        tags = root["/StructTreeRoot"]["/ParentTree"]
        for number, page in enumerate(writer.pages, 1):
            annotations: Any = page.get("/Annots", [])
            for link in annotations:
                link = link.get_object()
                words = descriptions.get((number, str(link.get("/Dest"))))
                if words:
                    link[NameObject("/Contents")] = TextStringObject(words)
                    tag_of(tags, link["/StructParent"])[NameObject("/Alt")] = TextStringObject(words)
    writer.write(str(pdf))
