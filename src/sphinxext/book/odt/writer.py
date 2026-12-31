"""Write the laid-out page as a flat ODF text document, which LibreOffice then finishes and saves as an ODT.

The two programs that write ODF from pages lose what this look needs: docutils' writer knows no index and no page
references, and pandoc drops the names of a glossary's entries, the marks of code and the notes in the margin. An element
that this program doesn't know stops the build, so that nothing is lost in silence.
"""

import base64
import re
from collections.abc import Iterator, Sequence
from dataclasses import replace
from itertools import takewhile
from xml.sax.saxutils import escape

from sphinxext.book.drawings import SVG, data_fault
from sphinxext.book.faults import NO_ODT, OURS, Fault, stop
from sphinxext.book.odt import look
from sphinxext.book.odt.covers import Covers
from sphinxext.book.odt.headings import Headings
from sphinxext.book.odt.look import STEP, attributes, encode
from sphinxext.book.odt.page import Element
from sphinxext.book.odt.pieces import (
    BLOCKS,
    IN_TEXT,
    INLINE,
    OF_TABLES,
    STRONG,
    WITHOUT_WORDS,
    Letters,
    OpenList,
    Paragraph,
    Place,
    holders_of,
    spaced,
    span,
)
from sphinxext.book.odt.tables import Tables

SPACES = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "svg": "urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0",
    "xlink": "http://www.w3.org/1999/xlink",
    "dc": "http://purl.org/dc/elements/1.1/",
    "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
    "config": "urn:oasis:names:tc:opendocument:xmlns:config:1.0",
    "ooo": "http://openoffice.org/2004/office",
    "ooow": "http://openoffice.org/2004/writer",
    "loext": "urn:org:documentfoundation:names:experimental:office:xmlns:loext:1.0",
}
# LibreOffice takes a file that names none of these for one of its oldest, and sets lines and spaces as it did then.
# Without "AddParaTableSpacing" the larger of two spaces counts, as on a web page, and not their sum.
SETTINGS = {
    "EmbedFonts": True, "EmbedOnlyUsedFonts": True, "EmbedLatinScriptFonts": True, "EmbedAsianScriptFonts": False, "EmbedComplexScriptFonts": False,
    "AddParaTableSpacing": False, "AddParaTableSpacingAtStart": True, "TabsRelativeToIndent": False, "TableRowKeep": True,
    "UseFormerLineSpacing": False, "UseFormerObjectPositioning": False, "UseFormerTextWrapping": False, "UseOldNumbering": False,
    "ConsiderTextWrapOnObjPos": False, "IgnoreFirstLineIndentInNumbering": False, "DoNotResetParaAttrsForNumFont": False,
    "AddExternalLeading": True, "AddParaSpacingToTableCells": True, "ClipAsCharacterAnchoredWriterFlyFrames": False,
    "UnxForceZeroExtLeading": False, "TabAtLeftIndentForParagraphsInList": True,
}  # fmt: skip
KEYWORDS, COMMENTS = {"k", "kn", "kc", "kd", "kr", "ow", "nt"}, {"c", "c1", "cm", "ch", "cs", "sd"}
WARNINGS = {"attention", "caution", "danger", "error", "warning"}
# The arrow of folded code, as the stylesheet draws it.
_ARROW = "<svg xmlns='http://www.w3.org/2000/svg' width='3mm' height='4.6mm' viewBox='0 0 30 46'><path d='M5 8v17h17M16 18l7 7-7 7' fill='none' stroke='#3d3d3d' stroke-width='3'/></svg>"
# The highest number that LibreOffice gives to an item of a list. The lowest one is 0.
MOST = 32767
# How many signs a tab reaches at most in a listing, as in the stylesheet.
TAB = 4

# What ODF has no named styles for: the columns of a section, and a table's row that never breaks.
_SECTIONS = '<style:style style:name="WholeRow" style:family="table-row"><style:table-row-properties fo:keep-together="always"/></style:style>' + "".join(
    f'<style:style style:name="{name}" style:family="section"><style:section-properties fo:margin-left="0mm" fo:margin-right="0mm" style:editable="false">'
    f'<style:columns fo:column-count="{count}" fo:column-gap="{gap}mm"/></style:section-properties></style:style>'
    for name, count, gap in (("TwoColumns", 2, 10), ("ThreeColumns", 3, 8))
)



class Book(Headings, Tables, Covers):
    """The document on its way from the laid-out page to ODF."""

    def __init__(self, page: Element) -> None:
        """Take the root of the page's tree."""
        body = page.find("body")[0]
        self.covers = "report" not in body.classes
        self.language = page.find("html")[0].attributes.get("lang", "en")
        foot = body.attributes.get("data-foot", "")
        numbered = {int(one.tag[1]) for one in body.walk() if re.fullmatch("h[1-6]", one.tag) and one.find(name="section-number")}
        # The parts of a book beside its chapters have a look of their own.
        numbered |= {1} if self.covers else set()
        styles = look.Look(self.covers, self.language, foot, _top_of_rights(page), bool(page.find(name="online")), numbered)
        super().__init__(page, styles)
        self.read_contents()

    def faults(self) -> list[Fault]:
        """Return a fault for each element that LibreOffice or this program has no way to show as the browser does."""
        known = BLOCKS | INLINE | OF_TABLES | WITHOUT_WORDS
        found = []
        for one in self.body.walk():
            message = ""
            if one is not self.body and one.tag not in known:
                message = f"The ODT has no way to hold <{one.tag}>, so its words would be lost. {one.advice('Write it without raw HTML, or leave out book_odt.')}"
            elif one.tag == "img":
                kind, data = self.data_of(one)
                message = data_fault(data, "The drawing", odt=True) if kind == SVG else ""
            elif one.attributes.get("data-marker", "none") not in look.MARKERS:
                message = f"The ODT has no numbers or signs of the kind {one.attributes['data-marker']!r} for a list. Choose another list-style-type, or leave out book_odt."
            elif one.tag in ("ol", "li"):
                number = one.number("start" if one.tag == "ol" else "value")
                if number is not None and not 0 <= number <= MOST:
                    message = f"LibreOffice counts no list from {number}, but only from 0 to {MOST}. Write the numbers as text, or leave out book_odt."
            if message:
                found.append(Fault(one.where, message))
        return found

    def write(self) -> str:
        """Return the whole document."""
        sections: list[Element] = []
        for element in self.body.elements:
            if element.classes & {"title-page"}:
                self.front_cover(element)
            elif element.classes & {"rights"}:
                self.rights(element)
            elif element.classes & {"title-block"}:
                self.title_block(element)
            elif element.classes & {"back-cover"}:
                self._sections(sections)
                sections = []
                self.back_cover(element)
            elif not element.text().strip() and not element.find("img"):
                continue
            else:
                sections.append(element)
        self._sections(sections)
        # A place behind the last words has no paragraph of its own.
        last = next(one for one in reversed(self.out) if isinstance(one, Paragraph))
        last.inside += self.pending
        lost = ((self.targets | self.entries.keys()) & self.places - self.written) | self.waiting.keys()
        where = {one.attributes["id"]: one.where for one in self.body.walk() if "id" in one.attributes}
        stop([Fault(where[name], f"A link leads to {name!r}, and the ODT would lack that place. {OURS}") for name in sorted(lost)], NO_ODT)
        settings = "".join(f'<config:config-item config:name="{name}" config:type="boolean">{str(value).lower()}</config:config-item>' for name, value in SETTINGS.items())
        counters = "".join(f'<text:sequence-decl text:display-outline-level="1" text:separation-character="-" text:name="{kind}"/>' for kind in ("Figure", "Table"))
        inside = "".join(map(str, self.out)).replace("@contents@", self.sources_of_contents())
        spaces = "".join(f' xmlns:{prefix}="{name}"' for prefix, name in SPACES.items())
        title = escape(" ".join(self.page.find("title")[0].text().split()))
        return (
            f'<?xml version="1.0" encoding="UTF-8"?><office:document{spaces} office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.text">'
            f"<office:meta><dc:title>{title}</dc:title><dc:language>{escape(self.language)}</dc:language></office:meta>"
            f'<office:settings><config:config-item-set config:name="ooo:configuration-settings">{settings}</config:config-item-set></office:settings>'
            f"{self.look.styles(_SECTIONS + ''.join(self.automatic))}"
            f"<office:body><office:text><text:sequence-decls>{counters}</text:sequence-decls>{inside}</office:text></office:body></office:document>"
        )


    # The blocks of a page.

    def _sections(self, sections: list[Element]) -> None:
        """Add the chapters and the other parts."""
        self.blocks(sections, IN_TEXT)

    def blocks(self, children: Sequence[Element | str], place: Place) -> None:
        """Add the blocks among some children. Words that stand in no block become a paragraph of their own."""
        run: list[Element | str] = []
        for child in children:
            if isinstance(child, str) or (child.tag not in BLOCKS and not any(one.tag in BLOCKS for one in child.find())):
                run.append(child)
                continue
            self._loose(run, place)
            self.block(child, place)
        self._loose(run, place)

    def _loose(self, run: list[Element | str], place: Place) -> None:
        if any(one.strip() if isinstance(one, str) else one.text().strip() or one.tag in ("img", "input") or one.find("img") for one in run):
            self.paragraph(run, place, next((one.parent for one in run if isinstance(one, Element)), None) if not place.cell else None)
        else:
            self.pending += "".join(self.all_anchors(one) for one in run if isinstance(one, Element))
        run.clear()

    def block(self, element: Element, place: Place) -> None:
        """Add one block with everything in it."""
        tag, classes = element.tag, element.classes
        if "term-note" in classes:
            # The browser has left a mark in the line beside which it stands.
            return
        self.pending += self.anchors(element)
        place = place.within(element)
        if "online" in classes:
            self.put("Address of the chapter", self.inline(element.children, Letters(label=True)))
        elif "admonition-title" in classes:
            self.paragraph(element.children, place, element, "Title of a box")
        elif tag == "p":
            self._text(element, place)
        elif re.fullmatch("h[1-6]", tag):
            self.heading(element, place)
        elif element in self.contents:
            self.out.append("@contents@")
            self.below_contents = not self.covers
        elif tag == "div" and "page-break" in classes and not element.children:
            # The browser had no room for a note and its paragraph here.
            self.new_page = True
        elif "cell" in classes:
            self._cell(element, place)
        elif tag == "pre":
            self._listing(element, place)
        elif "code-block-caption" in classes:
            self.put(self.style("Caption of a listing", place), self.inline(element.children, Letters(label=True)), place=place)
        elif "figure" in classes:
            self._figure(element, place)
        elif tag == "table":
            self.table(element, place)
        elif tag in ("ul", "ol"):
            self._list(element, place)
        elif tag == "li":
            # Raw HTML can hold an item without its list.
            self.blocks(element.children, place)
        elif tag == "blockquote":
            self._moved_in(element, replace(place, base="Text in a quotation") if not place.label else place)
        elif tag == "dl":
            self._definitions(element, place)
        elif "admonition" in classes:
            self._box(element, place)
        elif classes & {"footnote", "citation"} and element.elements and "label" in element.elements[0].classes:
            self._footnote(element, place)
        elif "line-block" in classes:
            self._line_block(element, place)
        elif element in self.filled_in:
            self.index()
        elif tag == "hr":
            self.put(self.style("Rule between texts", place), "", place=place)
        else:
            self.blocks(element.children, place)

    def _text(self, element: Element, place: Place) -> None:
        if "place-of-note" in element.classes:
            self.put(self.style("Place of a note", place), self.inline(element.children), place=place)
            return
        base = None
        around = [one for one in element.holder.elements if "term-note" not in one.classes]
        following = around[around.index(element) + 1 :][:1]
        if place.base == "Text body" and "text" in element.holder.classes:
            if "lead" in element.classes:
                base = "Lead"
            elif following and following[0].tag in ("ul", "ol"):
                base = "Text body before a list"
            elif "part" in element.holder.holder.classes and element.holder.find("dl", "glossary"):
                base = "Text body on wide page"
        self.paragraph(element.children, place, element, base)

    def _open_list(self, style: str, start: float) -> None:
        """Begin a list, inside of the open one where there is one."""
        self.count += 1
        name = f"list{self.count}"
        self.out.append(f'<text:list text:style-name="{encode(style)}"' + ("" if self.lists else f' xml:id="{name}"') + ">")
        self.lists.append(OpenList(style, name, start))

    def _close_list(self) -> None:
        self.out.append("</text:list>")
        self.lists.pop()

    def _list(self, element: Element, place: Place) -> None:
        begin, outer = len(self.out), not self.lists
        counts = element.tag == "ol"
        start = place.indent if outer else self.lists[0].start
        self._open_list(self.look.list_style(element.attributes.get("data-marker", "none"), start, bool(place.box), element.attributes.get("data-sign")), start)
        number = element.number("start") if counts else None
        inner = replace(place, base=place.base if place.label else "Text of a box" if place.box else "Text in a list")
        for item in element.elements:
            given = item.number("value") if counts else None
            number = number if given is None else given
            self.out.append(f"<text:list-item{attributes({} if number is None else {'text:start-value': number})}>")
            self.lists[-1].item, number = "text:list-item", None
            self.pending += self.anchors(item)
            before = len(self.out)
            blocks = [one for one in item.children if not isinstance(one, str) or one.strip()]
            if not blocks or (isinstance(blocks[0], Element) and (blocks[0].tag == "table" or "table-holder" in blocks[0].classes)):
                # The marker of an item stands before a paragraph, and a table is none.
                self.put(self.style(inner.base, inner), "", place=inner)
            self.blocks(item.children, inner)
            if len(self.out) == before:
                self.put(self.style(inner.base, inner), "", place=inner)
            self.out.append(f"</{self.lists[-1].item}>")
        self._close_list()
        if outer and not place.nested:
            self.end_group(begin)

    def _moved_in(self, element: Element, place: Place) -> None:
        """Add the blocks of an element that stand one step further in. Inside a list that is a list without markers."""
        begin = len(self.out)
        if self.lists:
            start = self.lists[0].start
            self._open_list(self.look.list_style("none", start, bool(place.box)), start)
            self.out.append("<text:list-header>")
            self.lists[-1].item = "text:list-header"
            self.blocks(element.children, place)
            self.out.append(f"</{self.lists[-1].item}>")
            self._close_list()
        else:
            self.blocks(element.children, replace(place, indent=place.indent + STEP))
            if place.indent == 0 and not place.cell:
                self.end_group(begin)

    def _definitions(self, element: Element, place: Place) -> None:
        classes = element.classes
        if "field-list" in classes:
            self._fields(element, place)
        elif "glossary" in classes:
            self._glossary(element)
        else:
            for one in element.elements:
                self.pending += self.anchors(one)
                if "sig" in one.classes:
                    self.put(self.style("Signature", place), self._signature(one), place=place)
                elif one.tag == "dt":
                    self.paragraph(one.children, place, None if place.cell else one, None if place.label else "Term of a definition")
                elif "py" in classes:
                    self.blocks(one.children, place)
                else:
                    self._moved_in(one, place if place.label else replace(place, base="Text of a definition"))

    def _signature(self, element: Element) -> str:
        parts = []

        def add(children: Sequence[Element | str]) -> None:
            for one in children:
                if isinstance(one, str):
                    parts.append(escape(re.sub(r"\s+", " ", one)))
                    continue
                if "sig-name" in one.classes:
                    parts.append(self.all_anchors(one) + span("Signature name", escape(one.text())))
                    continue
                parts.append(self.anchors(one))
                if one.tag == "br":
                    # A template of C++ has a line of its own.
                    parts.append("<text:line-break/>")
                else:
                    # The parameters of a long signature stand in a list of their own, and its last bracket below them.
                    parts.append("<text:line-break/>" if one.tag == "dd" else "")
                    add(one.children)
                    parts.append("<text:line-break/>" if one.tag == "dl" else "")

        add(element.children)
        # A browser shows no empty line where the last one ends.
        return re.sub(r"(\s*<text:line-break/>)+\s*$", "", "".join(parts)).strip()

    def _fields(self, element: Element, place: Place) -> None:
        name = None
        for one in element.elements:
            if one.tag == "dt":
                self.pending += self.all_anchors(one)
                name = span("Field name", escape(one.text().strip())) + "<text:tab/>"
                continue
            for value in _entries_of(one):
                if isinstance(value, Element) and value.tag not in ("p", "li") and (value.tag in BLOCKS or value.tag == "img" or value.find("img")):
                    if name:
                        # No block can stand in the line of the name, so it stands below.
                        self.put(self.look.derive(self.style("Field with name", place), "with the next one", look.NEXT), name, place=place)
                        name = None
                    self.blocks([value], replace(place, base="Text of a definition", indent=place.indent + 21))
                    continue
                children = value.children if isinstance(value, Element) else [value]
                letters = Letters(label=True)
                in_list = isinstance(value, Element) and any(around.tag == "li" for around in (value, *holders_of(value)))
                self.pending += self.anchors(value) if isinstance(value, Element) else ""
                inside = "".join(self._names_of_parameters(children, letters) if in_list else [self.inline(children, letters)])
                style = self.high_enough(self.style("Field with name" if name else "Field", place), children)
                self.put(style, (name or "") + inside, place=place)
                name = None
            if name:
                self.put(self.style("Field with name", place), name, place=place)
                name = None

    def _names_of_parameters(self, children: Sequence[Element | str], letters: Letters) -> Iterator[str]:
        """Yield the words of a field's entry, whose strong words are names of code."""
        self.after_space = True
        for child in children:
            if isinstance(child, Element) and child.tag in STRONG:
                yield from self._pieces([child], replace(letters, code=True, size=9.5))
            else:
                yield from self._pieces([child], letters)

    def _glossary(self, element: Element) -> None:
        self.count += 1
        self.out.append(f'<text:section text:style-name="TwoColumns" text:name="Glossary {self.count}">')
        for one in element.elements:
            self.pending += self.anchors(one)
            if one.tag == "dt":
                self.put("Glossary term", self.inline(one.children, Letters(label=True, heavy=True)))
            else:
                self.blocks(one.children, Place("Glossary text", label=True, cell=True))
        self.out.append("</text:section>")

    def _box(self, element: Element, place: Place) -> None:
        begin = len(self.out)
        kind = "warning" if element.classes & WARNINGS else "note"
        self.blocks(element.children, replace(place, base="Text of a box", box=kind))
        self.end_group(begin)

    def _footnote(self, element: Element, place: Place) -> None:
        # A footnote that several places lead to has a way back to each of them, in the line of its label.
        line = list(takewhile(lambda one: one.tag not in BLOCKS, element.elements))
        rest = element.elements[len(line) :]
        first = rest.pop(0).children if rest and rest[0].tag == "p" else []
        children = [part for one in line for part in (one, " ")]
        self.paragraph([*children, *first], place, element, None if place.label else "Text of a footnote")
        self.blocks(rest, replace(place, base="Text of a footnote") if not place.label else place)

    def _line_block(self, element: Element, place: Place) -> None:
        lines = [one for one in element.find() if "line" in one.classes]
        children = []
        for line in lines:
            children += [line, Element("br", {})]
        self.paragraph(children[:-1], place, element)

    def _figure(self, element: Element, place: Place) -> None:
        captions = element.find(name="caption")
        run: list[Element | str] = []
        for one in element.children:
            pictures = [inner for inner in one.walk() if inner.tag == "img"] if isinstance(one, Element) else []
            if isinstance(one, Element) and "caption" in one.classes:
                self.blocks(run, place)
                # What stands in its first paragraph is the caption, and the legend follows.
                self.blocks(one.children, replace(place, base="Caption", label=True))
            elif isinstance(one, Element) and len(pictures) == 1 and not one.text().strip():
                self.blocks(run, place)
                self.pending += self.all_anchors(one)
                holder = next((link for link in one.walk() if link.tag == "a"), pictures[0])
                self.place_picture(holder, pictures[0], place, "Place of a figure" if captions else "Place of a picture")
            else:
                # Raw HTML can hold words beside its picture, and more pictures than one.
                run.append(one)
                continue
            run = []
        self.blocks(run, place)

    def _cell(self, element: Element, place: Place) -> None:
        """Add a cell of a notebook. A rule parts its code from what it printed, where it printed nothing but lines."""
        listings = element.find("pre")
        plain = len(listings) == 2 and not element.find("img") and element.text().split() == (listings[0].text() + " " + listings[1].text()).split()
        if plain and element.find(name="cell_output"):
            self._listing(listings[0], place, "Listing with output")
            self._listing(listings[1], place)
        else:
            self.blocks(element.children, place)

    def _listing(self, listing: Element, place: Place, style: str | None = None) -> None:
        """Add a listing as one paragraph. A row on which a line goes on gets an arrow, which hangs on a sign of that row."""
        # Each piece with the style of its letters, or with None where it is ODF already.
        parts: list[tuple[str, str | None]] = []
        arrows: set[int] = set()
        length = 0

        def add(element: Element, style: str) -> None:
            nonlocal length
            rows = [int(row) for row in element.attributes.get("data-rows", "").split()]
            ends = [*rows[1:], len(element.text().rstrip("\n"))]
            arrows.update(length + min(row + 3, end - 1) for row, end in zip(rows, ends, strict=False))
            for child in element.children:
                if isinstance(child, str):
                    parts.append((child, style))
                    length += len(child)
                    continue
                link = self.begin_of_link(child) if child.tag == "a" and child.text().strip() else ""
                parts.append((self.anchors(child) + link, None))
                kind = "Code keyword" if child.classes & KEYWORDS else "Code comment" if child.classes & COMMENTS else style
                numbers = "linenos" in child.classes
                add(child, "Line number" if numbers else kind)
                parts.append(("</text:a>" if link else "", None))
                if numbers:
                    # Two signs part the number from the code.
                    parts.append(("  ", ""))
                    length += 2

        self.pending += self.anchors(listing)
        add(listing, "")
        text = "".join(words for words, style_ in parts if style_ is not None)
        end = len(text.rstrip("\n"))
        inside, at, column = [], 0, 0
        for words, look_ in parts:
            if look_ is None:
                inside.append(words)
                continue
            begin, words = at, words[: max(0, end - at)]
            at += len(words)
            cuts = sorted({begin, at, *(place_ for place_ in arrows if begin <= place_ < at)})
            for first, last in zip(cuts, cuts[1:], strict=False):
                if first in arrows:
                    inside.append(self._arrow())
                piece, column = _without_tabs(words[first - begin : last - begin], column)
                inside.append(span(look_, spaced(piece)))
        name = style or ("Listing in a list" if place.nested and not place.cell else "Listing")
        if any("wide" in around.classes for around in holders_of(listing)) and not self.lists:
            name = self.look.derive(name, "wide", {"fo:margin-right": f"-{look.BESIDE}mm"})
        holder = next((one for one in holders_of(listing) if "data-keep" in one.attributes), listing)
        self.put(self.style(name, place, holder), "".join(inside), place=place)

    def _arrow(self) -> str:
        self.count += 1
        data = base64.b64encode(_ARROW.encode()).decode()
        return (
            f'<draw:frame draw:style-name="Arrow" draw:name="Arrow {self.count}" text:anchor-type="char" svg:x="0.5mm" svg:y="0mm" svg:width="3mm" svg:height="4.6mm" loext:decorative="true">'
            f'<draw:image draw:mime-type="image/svg+xml"><office:binary-data>{data}</office:binary-data></draw:image></draw:frame>'
        )


def _top_of_rights(page: Element) -> float:
    """Return where the words on the page of rights begin, in millimetres. They stand as low as they can."""
    for rights in page.find(name="rights"):
        first = next(one for one in rights.walk() if one.tag in ("img", "p"))
        top = first.measure("top") if first.tag == "p" else first.holder.measure("top") + 1.5 * 72 / 25.4
        return round(30 + (top - rights.measure("top")) * 25.4 / 72, 1)
    return 30


def _entries_of(element: Element) -> Iterator[Element | str]:
    """Yield what a field of a reference holds: its paragraphs, the items of its lists, words without a block, and other blocks."""
    for child in element.children:
        if isinstance(child, str):
            if child.strip():
                yield child
        elif child.tag in ("ul", "ol", "li") and any(one.tag in BLOCKS for one in child.elements):
            yield from _entries_of(child)
        else:
            yield child


def _without_tabs(text: str, column: int) -> tuple[str, int]:
    """Return a piece of code with spaces in place of its tabs, and the column in which it ends."""
    found = []
    for sign in text:
        if sign == "\n":
            column = 0
        elif sign == "\t":
            sign = " " * (TAB - column % TAB)
            column += len(sign)
        else:
            column += 1
        found.append(sign)
    return "".join(found), column
