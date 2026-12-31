"""Write the paragraphs of the document: their words, links, numbers and pictures, and the style of each."""

import base64
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape

from sphinxext.book.drawings import SVG, drawing_in, embedded
from sphinxext.book.odt import look
from sphinxext.book.odt.look import BLANK, BOXES, COLUMN, NOTE, attributes, encode
from sphinxext.book.odt.page import Element
from sphinxext.book.odt.pieces import (
    CODE,
    EMPHASIS,
    HEAVY,
    IN_TEXT,
    OF_LABELS,
    PLAIN,
    STRONG,
    WITHOUT_WORDS,
    Letters,
    OpenList,
    Paragraph,
    Place,
    holders_of,
    span,
    tick_of,
    written,
)

_OTHER_LETTERS = {
    "sup": ("raised", {"style:text-position": "30% 100%"}),
    "sub": ("lowered", {"style:text-position": "-18% 100%"}),
    "del": ("struck out", {"style:text-line-through-style": "solid"}),
    "u": ("underlined", {"style:text-underline-style": "solid", "style:text-underline-width": "auto"}),
    "mark": ("marked", {"fo:background-color": "#ffff00"}),
}
_OTHER_LETTERS |= {"s": _OTHER_LETTERS["del"], "strike": _OTHER_LETTERS["del"], "ins": _OTHER_LETTERS["u"]}


class Sentences(ABC):
    """What is written so far, and everything that a paragraph needs."""

    # Whether the document is a book with covers, and the language of its text.
    covers: bool
    language: str

    def __init__(self, page: Element, styles: look.Look) -> None:
        """Take the root of the page's tree, and the styles of the document."""
        self.page, self.look = page, styles
        self.body = page.find("body")[0]
        # Our own contents and index, which LibreOffice fills in. A page can hold others, whose words are words like any other.
        self.contents = self._part("book-contents", "nav")
        self.filled_in = [*self.contents, *self._part("book-index", "div", "index")]
        # The paragraphs and the elements around them, the styles of the tables, and the lists that are open.
        self.out: list[Paragraph | str] = []
        self.automatic: list[str] = []
        self.lists: list[OpenList] = []
        # How many things have got a name, the names that wait for a paragraph, and the names that are written.
        self.count, self.pending = 0, ""
        self.written: set[str] = set()
        # Whether the words before the next ones end with a space, so that no space is written twice.
        self.after_space = True
        # The numbers of the headings and of the captions as LibreOffice counts them.
        self.numbers, self.numbered = [0] * 6, False
        self.captions: defaultdict[str, int] = defaultdict(int)
        # Whether the next paragraph begins a page.
        self.new_page = False
        # Whether the next paragraph stands below the contents of a report.
        self.below_contents = False
        self.places = {one.attributes["id"] for one in self.body.walk() if "id" in one.attributes}
        # The notes by their names, and those that no paragraph has yet.
        self.notes = {one.attributes["id"]: one for one in page.find(name="term-note")}
        self.waiting = dict(self.notes)
        # The numbers of headings that LibreOffice counts, by the identities of their elements.
        self.counted: set[int] = set()
        # The pictures that LibreOffice has got, by the identities of their elements.
        self.drawn: set[int] = set()
        self._read_targets()

    @abstractmethod
    def blocks(self, children: Sequence[Element | str], place: Place) -> None:
        """Add the blocks among some children, such as those of a cell. The class that knows every block does it."""

    def _part(self, name: str, tag: str, kind: str | None = None) -> list[Element]:
        """Return the first element of a tag and a class in the section that has a name, on itself or on its title, as a list."""
        for one in self.page.walk():
            if one.attributes.get("id") == name:
                section = next(around for around in (one, *holders_of(one)) if around.tag == "section")
                return section.find(tag, kind)[:1]
        return []

    def _read_targets(self) -> None:
        """Find the places that need a bookmark, because a link or a page number leads there, and the entries of the index."""
        listed = {id(link) for part in self.filled_in for link in part.find("a")}
        links = [one.attributes.get("href", "") for one in self.page.find("a") if id(one) not in listed]
        self.targets = {link[1:] for link in links if link.startswith("#")}
        self.targets |= {one.attributes["data-page-of"] for one in self.page.find(name="page-of") if self.is_page_number(one)}
        self.entries: defaultdict[str, list[tuple[str, bool]]] = defaultdict(list)
        for entry in [entry for part in self.filled_in for entry in part.find(name="index-entry")]:
            words = entry.text()[: entry.text().index(", " + entry.find("a")[0].text())]
            for link in entry.find("a"):
                self.entries[link.attributes["href"][1:]].append((" ".join(words.split()), "index-main" in link.classes))


    def anchors(self, element: Element) -> str:
        """Return the bookmark and the index entries of an element's name."""
        name, found = element.attributes.get("id"), ""
        if name is None or name in self.written:
            return ""
        for entry, main in self.entries.get(name, ()):
            named = {"text:string-value": entry, **({"text:main-entry": "true"} if main else {})}
            found += f"<text:alphabetical-index-mark{attributes(named)}/>"
        if name in self.targets:
            found += f"<text:bookmark{attributes({'text:name': name})}/>"
        self.written.add(name)
        return found

    def all_anchors(self, element: Element) -> str:
        """Return those of an element and of everything inside it, for what is written by its words alone."""
        return "".join(map(self.anchors, element.walk()))

    def inline(self, children: Sequence[Element | str], letters: Letters = PLAIN) -> str:
        """Return the children of a paragraph as ODF."""
        self.after_space = True
        return "".join(self._pieces(children, letters)).rstrip(" ")

    def _pieces(self, children: Sequence[Element | str], letters: Letters) -> Iterator[str]:
        for child in children:
            if isinstance(child, str):
                yield self._words(child, letters)
                continue
            yield self.anchors(child)
            yield from self._piece(child, letters)

    def _words(self, text: str, letters: Letters) -> str:
        words = re.sub(r"[ \n\t\r\f]+", " ", text)
        if self.after_space:
            words = words.lstrip(" ")
        if not words:
            return ""
        self.after_space = words.endswith(" ")
        others = dict(_OTHER_LETTERS[tag] for tag in sorted(letters.others))
        style = self.look.letters(
            code=letters.code, strong=letters.strong and (letters.code or not letters.heavy), emphasis=letters.emphasis,
            label=letters.label, size=letters.size, more=others, language=letters.language,
        )  # fmt: skip
        return span(style, escape(words))

    def _piece(self, child: Element, letters: Letters) -> Iterator[str]:
        """Yield one element of a paragraph as ODF."""
        tag, classes = child.tag, child.classes
        language = child.attributes.get("lang", "")
        if language:
            letters = replace(letters, language=language)
        if "data-note" in child.attributes:
            yield self._note(child)
        elif tag == "br":
            self.after_space = True
            yield "<text:line-break/>"
        elif tag == "img":
            yield self.picture(child)
            self.after_space = False
        elif tag == "input":
            # The box before an item of a list of tasks.
            yield f"{tick_of(child)} "
            self.after_space = True
        elif tag in WITHOUT_WORDS or tag == "wbr":
            return
        elif "caption-number" in classes:
            yield self._caption_number(child)
        elif self.is_page_number(child):
            self.after_space = False
            named = {"text:reference-format": "page", "text:ref-name": child.attributes["data-page-of"]}
            yield f"<text:bookmark-ref{attributes(named)}>{escape(child.text())}</text:bookmark-ref>"
        elif "on-page" in classes:
            # The word and the number of the page stay on one line.
            words = [one.replace(" ", "\u00a0") if isinstance(one, str) else one for one in child.children]
            yield from self._pieces(words, letters)
        elif "section-number" in classes:
            yield span("Section number", escape(child.text()))
            self.after_space = False
        elif tag == "a":
            yield self._link(child, letters)
        elif tag in CODE:
            yield from self._pieces(child.children, replace(letters, code=True, strong=letters.strong or letters.heavy, size=letters.size if tag == "code" or letters.size > 10 else 9.5))
        elif tag in STRONG:
            yield from self._pieces(child.children, replace(letters, strong=True))
        elif tag in EMPHASIS:
            yield from self._pieces(child.children, replace(letters, emphasis=True))
        elif tag in _OTHER_LETTERS:
            yield from self._pieces(child.children, replace(letters, others=letters.others | {tag}))
        else:
            yield from self._pieces(child.children, letters)

    def is_page_number(self, element: Element) -> bool:
        """Say whether an element is the number of a page, which LibreOffice counts anew. Raw HTML can use that name too."""
        return "page-of" in element.classes and element.attributes.get("data-page-of") in self.places

    def _link(self, child: Element, letters: Letters) -> str:
        inside = "".join(self._pieces(child.children, letters))
        begin = self.begin_of_link(child)
        return f"{begin}{inside}</text:a>" if begin and inside else inside

    def begin_of_link(self, child: Element) -> str:
        """Return the tag that begins a link, or nothing where an element leads nowhere."""
        address = child.attributes.get("href", "")
        if not address or (address.startswith("#") and address[1:] not in self.places):
            return ""
        words = " ".join(child.text().split())
        style = "Internet Link"
        if "first-use" in child.classes:
            style = "Term"
        elif child.find(name="std-term") or child.holder.classes & {"cover-address"}:
            style = "Quiet link"
        elif unquote(words).rstrip("/") == unquote(address).rstrip("/"):
            style = "Address"
        named = encode(style)
        return f'<text:a xlink:type="simple"{attributes({"xlink:href": address})} text:style-name="{named}" text:visited-style-name="{named}">'

    def _caption_number(self, child: Element) -> str:
        """Return the number of a figure or a table, as a field that counts where LibreOffice counts as the page does."""
        words, self.after_space = " ".join(child.text().split()), True
        name, _, number = words.rpartition(" ")
        kind = "Table" if any(one.tag in ("caption", "table") for one in holders_of(child)) else "Figure"
        lead = f"{self.numbers[0]}-" if self.numbered else ""
        if number == f"{lead}{self.captions[kind] + 1}":
            self.captions[kind] += 1
            counted = f'<text:sequence text:name="{kind}" text:formula="ooow:{kind}+1" style:num-format="1">{number}</text:sequence>'
            return span("Caption number", f"{escape(name)} {counted}") + "\u2002"
        return span("Caption number", escape(words)) + "\u2002"

    def picture(
        self,
        image: Element,
        style: str = "Drawing",
        place: str = 'text:anchor-type="as-char"',
        size: tuple[float, float] | None = None,
    ) -> str:
        """Return a picture at the size that it has on the page, with the words that describe it."""
        self.count += 1
        self.drawn.add(id(image))
        width, height = size or (image.measure("width"), image.measure("height"))
        kind, data = self.data_of(image)
        described = f"<svg:title>{escape(image.attributes['alt'])}</svg:title>" if image.attributes.get("alt") else ""
        decorative = "" if described else ' loext:decorative="true"'
        return (
            f'<draw:frame draw:style-name="{encode(style)}" draw:name="Drawing {self.count}" {place} svg:width="{width}mm" svg:height="{height}mm"{decorative}>'
            f"<draw:image{attributes({'draw:mime-type': kind} if kind else {})}><office:binary-data>{base64.b64encode(data).decode()}</office:binary-data></draw:image>{described}</draw:frame>"
        )

    @staticmethod
    def data_of(image: Element) -> tuple[str, bytes]:
        """Return the kind of a picture, where its address says that or its bytes are a drawing, and its bytes."""
        address = image.attributes["src"]
        kind, data = embedded(address) or ("", Path(unquote(urlsplit(address).path)).read_bytes())
        drawn = drawing_in(data)
        return (kind, data) if drawn is None else (SVG, drawn)

    def _note(self, mark: Element) -> str:
        """Return the frame of a note, which hangs on the sign behind it. The browser has left a mark there."""
        note = self.waiting.pop(mark.attributes["data-note"])
        paragraph = note.find("p")[0]
        term, rest = paragraph.elements[0], paragraph.children[1:]
        before = self.after_space
        words = written("Marginalia term", self.anchors(note) + self.anchors(term) + self.inline(term.children, Letters(label=True, heavy=True)))
        words += written("Marginalia", self.inline(rest, Letters(label=True)))
        self.after_space = before
        # LibreOffice counts from a line upwards.
        down = float(mark.attributes["data-down"])
        return self.frame("Marginalia", NOTE, words, f' svg:y="{-down:.1f}pt"', "char")

    def frame(self, style: str, width: float, inside: str, more: str = "", anchor: str = "paragraph") -> str:
        self.count += 1
        return (
            f'<draw:frame draw:style-name="{encode(style)}" draw:name="{style} {self.count}" text:anchor-type="{anchor}" svg:width="{width}mm"{more}>'
            f'<draw:text-box fo:min-height="4mm">{inside}</draw:text-box></draw:frame>'
        )

    # Whole paragraphs.

    def put(self, style: str, inside: str, tag: str = "text:p", more: str = "", place: Place = IN_TEXT) -> None:
        """Add a paragraph with the names that wait for one."""
        self.out.append(Paragraph(style, self.pending + inside, tag, more, place.cell))
        self.pending = ""

    def style(self, name: str, place: Place, element: Element | None = None) -> str:
        """Return the name of a style for a block at its place. A style for each such difference keeps the document easy to change."""
        if place.box:
            bar, ground, ink = BOXES[place.box]
            box = {f"fo:border-{side}": f"1.2mm solid {bar}" for side in ("left", "right")} | {f"fo:border-{side}": f"0.05pt solid {ground}" for side in ("top", "bottom")}
            box |= {"fo:padding-left": "4mm", "fo:padding-right": "4mm", "fo:padding-top": "2.3mm", "fo:padding-bottom": "2.3mm", "fo:background-color": ground, "style:join-border": "true"}
            name = self.look.derive(name, f"in a {place.box}", {**box, **look.NEXT}, {"fo:color": ink} if name == "Title of a box" else {})
        if place.indent and not self.lists:
            name = self.look.derive(name, f"{place.indent:g} mm in", {"fo:margin-left": f"{self.look.left_of(name) + place.indent:g}mm"})
        if element is not None and "data-keep" in element.attributes and not name.startswith(("Text body before", "Heading", "Listing with")):
            name = self.look.derive(name, "with the next one", look.NEXT)
        first = element.attributes.get("data-first") if element is not None else None
        if first:
            lines = look.WHOLE if first == "whole" else {"fo:orphans": "3"}
            name = self.look.derive(name, "whole below a heading" if first == "whole" else "below a heading", lines)
        if self.below_contents:
            name, self.below_contents = self.look.derive(name, "below the contents", {"fo:margin-top": "28.3pt"}), False
        if self.new_page or (element is not None and "page-break" in element.classes):
            name, self.new_page = self.look.derive(name, "on a new page", {**look.NEW_PAGE, "fo:margin-top": "0pt"}), False
        if place.language:
            name = self.look.derive(name, f"in {place.language}", {}, look.language_of(place.language))
        if place.direction == "rtl":
            # LibreOffice 25.2 and 26.8 take "start" and "end" for opposite edges here, and both understand "right".
            name = self.look.derive(name, "from right to left", {"style:writing-mode": "rl-tb", "fo:text-align": "right"})
        return name

    def end_group(self, begin: int) -> None:
        """Give the last paragraph of a list, a quotation or a box the space that parts two paragraphs of the text."""
        if len(self.out) == begin:
            return
        last = next((one for one in reversed(self.out[begin:]) if isinstance(one, Paragraph)), None)
        if last is not None and not last.cell:
            last.style = self.look.derive(last.style, "the last one", {"fo:margin-bottom": f"{BLANK}pt", "fo:keep-with-next": "auto"})

    def high_enough(self, style: str, children: Sequence[Element | str]) -> str:
        """Return the name of a style whose lines are as high as the pictures among the children of its paragraph."""
        if not any(isinstance(one, Element) and (one.tag == "img" or one.find("img")) for one in children):
            return style
        return self.look.derive(style, "with a picture", {"fo:line-height": "auto", "style:line-height-at-least": "15.75pt"})

    def paragraph(
        self, children: Sequence[Element | str], place: Place, element: Element | None = None, base: str | None = None
    ) -> None:
        """Add a paragraph. A formula or a picture with a line of its own parts it."""
        base = base or place.base
        letters = Letters(label=place.label or base in OF_LABELS, heavy=base in HEAVY, size=9.5 if base == "Glossary text" else 10)
        run: list[Element | str] = []

        def flush(style: str = base) -> None:
            if any(not isinstance(one, str) or one.strip() for one in run):
                self.put(self.high_enough(self.style(style, place, element), run), self.inline(run, letters), place=place)
            run.clear()

        for child in children:
            if isinstance(child, Element) and "formula" in child.classes:
                flush("Text body before formula" if base == "Text body" else base)
                self.put(self.style("Line of a formula", place), escape(" ".join(child.text().split())), place=place)
            elif isinstance(child, Element) and (alone := _picture_alone(child)) is not None:
                flush()
                self.pending += self.anchors(child)
                self.place_picture(child, alone, place, "Place of a picture")
            else:
                run.append(child)
        flush()

    def place_picture(self, holder: Element, image: Element, place: Place, style: str) -> None:
        """Add a paragraph that holds one picture, which can be a link."""
        drawn = self.anchors(image) if image is not holder else ""
        drawn += self.picture(image)
        address = holder.attributes.get("href", "")
        if address:
            drawn = f'<draw:a xlink:type="simple"{attributes({"xlink:href": address})}>{drawn}</draw:a>'
        name = self.style(style, place)
        if image.measure("width") > COLUMN and not self.lists:
            name = self.look.derive(name, "wide", {"fo:margin-right": f"-{look.BESIDE}mm"})
        self.put(name, drawn, place=place)


def _picture_alone(element: Element) -> Element | None:
    """Return the picture of an element that shows nothing else, where the picture has a line of its own."""
    pictures = [one for one in element.walk() if one.tag == "img"]
    return pictures[0] if len(pictures) == 1 and "data-block" in pictures[0].attributes and not element.text().strip() else None
