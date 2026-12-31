"""What the document is made of: its paragraphs, where they stand, and how their letters look."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from xml.sax.saxutils import escape

from sphinxext.book.odt.look import encode
from sphinxext.book.odt.page import Element

# Many of them only hold other things. A name in angle brackets can be one of these too, such as <output>.
BLOCKS = frozenset(
    "address article aside blockquote center dd details div dl dt fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header "
    "hgroup hr legend li main menu nav object ol p pre search section summary table ul".split()
)
INLINE = frozenset(
    "a abbr acronym b bdi bdo big br button cite code data del dfn em font i img input ins kbd label map mark output picture q s "
    "samp slot small span strike strong sub sup time tt u var wbr".split()
)
OF_TABLES = frozenset("caption col colgroup tbody td tfoot th thead tr".split())
# They print as nothing or as an empty box, of which the build has warned.
WITHOUT_WORDS = frozenset("audio canvas embed iframe source track video".split())
CODE, STRONG, EMPHASIS = frozenset(("code", "kbd", "samp", "tt")), frozenset(("b", "strong")), frozenset(("cite", "dfn", "em", "i", "var"))
# The styles of paragraphs whose letters are in the face of the labels, and those whose letters are strong already.
OF_LABELS = frozenset(("Title of a box", "Caption", "Glossary text", "Table Contents", "Table Heading"))
HEAVY = frozenset(("Title of a box", "Table Heading", "Table number heading", "Table group"))


def written(style: str, inside: str, tag: str = "text:p", more: str = "") -> str:
    """Return a paragraph as ODF."""
    return f'<{tag} text:style-name="{encode(style)}"{more}>{inside}</{tag}>'


def span(style: str, inside: str) -> str:
    """Return a part of a paragraph in a style of its own, or as it is where it has none."""
    return f'<text:span text:style-name="{encode(style)}">{inside}</text:span>' if style and inside else inside


def tick_of(field: Element) -> str:
    """Return the sign for a field of a form, such as the box before an item of a list of tasks."""
    return "\u2713" if "checked" in field.attributes else "\u25a1"


def spaced(text: str) -> str:
    """Return text whose runs of spaces and line breaks ODF would otherwise shorten."""
    text = re.sub(r"  +|^ ", lambda run: f'<text:s text:c="{len(run.group())}"/>', escape(text), flags=re.M)
    return text.replace("\n", "<text:line-break/>")


def holders_of(element: Element) -> Iterator[Element]:
    """Yield every element around another one, from the inside to the outside."""
    while element.parent is not None:
        element = element.parent
        yield element


@dataclass
class Paragraph:
    """A paragraph of the document, which can still get another style."""

    style: str
    inside: str
    tag: str = "text:p"
    more: str = ""
    # Whether it stands in a cell of a table or in a column.
    cell: bool = False

    def __str__(self) -> str:
        return written(self.style, self.inside, self.tag, self.more)


@dataclass
class OpenList:
    """A list that isn't finished: its style and its name, where the outermost one begins, and the element of its open item."""

    style: str
    name: str
    # In millimetres.
    start: float
    item: str = ""


@dataclass(frozen=True)
class Place:
    """Where a block stands: the style of its text, how far it is moved in, and the box around it."""

    base: str = "Text body"
    # In millimetres. A list moves its text in by itself.
    indent: float = 0
    box: str = ""
    # Whether the text is in the face of the labels, as in a table.
    label: bool = False
    language: str = ""
    # "rtl" where the lines run from right to left.
    direction: str = ""
    # Whether the block stands in a cell of a table or in a column.
    cell: bool = False

    def within(self, element: Element) -> Place:
        """Return this place inside of an element, which can have a language and a direction of its own."""
        language, direction = (element.attributes.get(name) for name in ("lang", "data-direction"))
        return replace(self, language=language or self.language, direction=direction or self.direction)

    @property
    def nested(self) -> bool:
        """Whether the block stands inside a list, a quotation or a box, where the spaces are smaller."""
        return self.base != "Text body"


@dataclass(frozen=True)
class Letters:
    """How the letters of a part of a paragraph look, beside the style of the paragraph."""

    code: bool = False
    strong: bool = False
    emphasis: bool = False
    label: bool = False
    # Whether the paragraph's own letters are strong already.
    heavy: bool = False
    # The size of code in points.
    size: float = 10
    language: str = ""
    others: frozenset[str] = frozenset()


# The letters of the text, and a block that stands in the text itself.
PLAIN, IN_TEXT = Letters(), Place()
