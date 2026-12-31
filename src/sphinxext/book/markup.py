"""Find what raw HTML takes away from a reader: names in angle brackets, tags that hide words, and what paper can't show.

Outside of code, Markdown takes "<name>" for HTML, and a browser shows nothing for a tag that it doesn't know. The tags
are read here from Sphinx's tree. Which names are unknown, the browser says, since it holds the list.
"""

from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path
from typing import TypedDict

from docutils import nodes
from sphinx.util import logging

from sphinxext.book.faults import Fault, place

logger = logging.getLogger(__name__)

# A browser shows nothing of the text behind these tags until they are closed, and most of them hide it then as well.
_HIDING = frozenset(
    "audio canvas datalist dialog iframe math noembed noframes noscript plaintext script select style svg template textarea "
    "title video xmp".split()
)
# Those of them that are no loss of words when they are closed. The browser looks for the frames and films on the page.
_SHOWN_OR_FOUND = frozenset("audio canvas iframe math script svg video".split())
# The names inside of these belong to drawings and formulas.
_DRAWN = frozenset(("svg", "math"))
WITHOUT_END = frozenset("area base br col embed frame hr img input link meta param source track wbr".split())
# HTML lets a writer leave out the ends of these.
_END_IS_OPTIONAL = frozenset("caption colgroup dd dt li optgroup option p rp rt tbody td tfoot th thead tr".split())
# A page has these already, so a browser passes over another one.
_ONCE = frozenset(("html", "head", "body", "frameset"))
_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


@dataclass(eq=False)
class Tag:
    """A tag in the pages: its name, how the page writes it, and where."""

    name: str
    written: str
    where: str
    node: nodes.raw
    # Whether it has no attribute with a value, as a name in angle brackets has none.
    plain: bool = True
    # Whether a reader misses it in any case, and not only where the browser doesn't know its name.
    lost: bool = False
    # Whether it is a picture that says neither what it shows nor that nobody has to know.
    silent: bool = False

    @property
    def inline(self) -> bool:
        """Whether the tag stands within a sentence."""
        return isinstance(self.node.parent, nodes.TextElement)


class ElementReport(TypedDict):
    """An element that paper can't show, as the script of the page reports it."""

    where: str
    tag: str
    # The address of a picture in a drawing, or nothing for every other element.
    address: str
    graphviz: bool


class LinkReport(TypedDict):
    """A link to a file, as the script of the page reports it."""

    where: str
    words: str
    address: str


class _Reader(HTMLParser):
    """Collect the tags of all raw HTML in the order of the pages. A tag can be closed in another piece of it."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.where = folder, ""
        # The piece that is read now.
        self.node: nodes.raw
        self.tags: list[Tag] = []
        self.open: list[Tag] = []
        # The tag that was opened right before, with nothing behind it yet.
        self.last: Tag | None = None
        # The headings with their words, and the words of the one that is open.
        self.headings: list[tuple[Tag, list[str]]] = []
        self.heading: list[str] | None = None
        super().__init__()

    def read(self, node: nodes.raw) -> None:
        self.heading = None
        if self.last is not None and node.previous_sibling() is not self.last.node:
            self.last = None
        self.node, self.where = node, place(node, self.folder)
        self.reset()
        self.feed(node.astext())
        self.close()
        text = node.astext()
        if text.rfind("<!--") > text.rfind("-->"):
            self.open.append(Tag("!--", "<!--", self.where, node))

    def _add(self, name: str, written: str, **more: bool) -> Tag:
        tag = Tag(name, " ".join(written.split()), self.where, self.node, **more)
        self.tags.append(tag)
        return tag

    def _in_drawing(self) -> bool:
        return any(tag.name in _DRAWN for tag in self.open)

    def handle_starttag(self, name: str, attributes: list[tuple[str, str | None]]) -> None:
        if self._in_drawing() and name not in _DRAWN:
            return
        if name in _HEADINGS:
            # Its words are collected until it ends, and nothing else about it matters.
            self.heading = []
            self.headings.append((Tag(name, f"<{name}>", self.where, self.node), self.heading))
            return
        plain = not any(value for _, value in attributes)
        if name in WITHOUT_END:
            # A picture without a file shows nothing, whatever else it says.
            named = {key for key, _ in attributes}
            nothing = plain or (name == "img" and not {"src", "srcset"} & named)
            silent = name == "img" and not nothing and not {"alt", "aria-label", "aria-hidden"} & named
            self._add(name, self.get_starttag_text() or "", lost=nothing and name not in ("br", "hr", "wbr"), silent=silent)
            self.last = None
            return
        self.last = self._add(name, self.get_starttag_text() or "", plain=plain)
        self.open.append(self.last)

    def handle_endtag(self, name: str) -> None:
        # The parser calls this for <br /> too.
        if name in WITHOUT_END or (self._in_drawing() and name not in _DRAWN):
            return
        if name in _HEADINGS:
            self.heading = None
            return
        last, self.last = self.last, None
        begin = next((tag for tag in reversed(self.open) if tag.name == name and self._is_closed_here(tag)), None)
        if begin is None:
            tag = self._add(name, f"</{name}>")
            tag.lost = tag.inline
            return
        self.open.remove(begin)
        if name in _HIDING:
            begin.lost = name not in _SHOWN_OR_FOUND and (name != "style" or begin.inline)
        elif begin.inline and begin.plain and (begin is last or name in _ONCE):
            begin.lost = True

    def _is_closed_here(self, tag: Tag) -> bool:
        """Say whether a tag may be closed where the reader is. One that hides words must not hide a paragraph."""
        if tag.name not in _HIDING or tag.node is self.node:
            return True
        if tag.node.parent is not self.node.parent:
            return False
        between = tag.node.parent.children[tag.node.parent.index(tag.node) : tag.node.parent.index(self.node)]
        return tag.inline or all(isinstance(node, nodes.raw) for node in between)

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.last = None
        if self.heading is not None:
            self.heading.append(data)

    def handle_decl(self, decl: str) -> None:
        self._add_declaration(f"<!{decl}>")

    def unknown_decl(self, data: str) -> None:
        self._add_declaration(f"<![{data}]]>")

    def handle_pi(self, data: str) -> None:
        self._add_declaration(f"<?{data}>")

    def _add_declaration(self, written: str) -> None:
        if not self._in_drawing():
            self._add("", written, lost=True)
            self.last = None


class _Marker(HTMLParser):
    """Find where the name of each element of some HTML ends."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.begins = [0, *(place + 1 for place, sign in enumerate(html) if sign == "\n")]
        self.ends: list[int] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, name: str, attributes: list[tuple[str, str | None]]) -> None:
        line, column = self.getpos()
        self.ends.append(self.begins[line - 1] + column + 1 + len(name))


def with_source(html: str, source: str) -> str:
    """Return raw HTML whose every element says on which line of the pages it stands, and that a writer has written it there.

    The outer one alone isn't enough: whatever stands beside it would get the line of a tag further up that is never closed.
    """
    ends = [0, *_Marker(html).ends, len(html)]
    pieces = [html[begin:end] for begin, end in pairwise(ends)]
    return f' data-source="{escape(source, quote=True)}" data-raw'.join(pieces)


def read_tags(raws: list[nodes.raw], folder: Path) -> tuple[list[Tag], list[Fault], list[Fault]]:
    """Return the tags in some pieces of raw HTML, a fault for each one that hides what stands behind it, and for each heading."""
    reader = _Reader(folder)
    for node in raws:
        if "html" in node.get("format", "").split():
            reader.read(node)
    faults = []
    for tag in reader.open:
        if tag.name in _HIDING or tag.name == "!--":
            message = (
                f"The text contains {_shortened(tag.written)}, which hides everything after it, because it is never closed or "
                "closed too late. Mark it as code, as in "
                f"`{_shortened(tag.written)}`, or close it within its paragraph."
            )
            faults.append(Fault(tag.where, message))
        elif tag.plain and (tag.inline or tag.name not in _END_IS_OPTIONAL):
            tag.lost = True
    return reader.tags, faults, [Fault(tag.where, _heading_message(tag, " ".join("".join(words).split()))) for tag, words in reader.headings]


def _heading_message(tag: Tag, words: str) -> str:
    if tag.inline:
        return f"The text contains {tag.written}, which the browser takes for a heading. Mark it as code, as in `{tag.written}`."
    named = f"The heading {words!r}" if words else "A heading without words"
    written = f"{'#' * int(tag.name[1])} {words or 'Its words'}"
    return f"{named} is written in HTML, so neither the contents nor the bookmarks have it. Write it as `{written}`."


def warn_of_tags(tags: list[Tag], unknown: set[str]) -> None:
    """Warn of each tag that a reader misses, and of each picture without a description. `unknown` holds the names that the
    browser doesn't know."""
    for tag in [tag for tag in tags if tag.silent]:
        logger.warning(
            "The picture %s has no description, so it means nothing to somebody who can't see it. Say what it shows in alt, "
            'or write alt="" where it is decoration alone.',
            _shortened(tag.written), location=_located(tag.where), type="book", subtype="html",
        )  # fmt: skip
    missed = {(tag.where, tag.name or tag.written): tag for tag in reversed(tags) if tag.lost or tag.name in unknown - _DRAWN}
    for tag in reversed(missed.values()):
        logger.warning(
            "The browser takes %s for a tag and shows nothing there, so a reader misses it. Mark it as code, as in `%s`.",
            _shortened(tag.written), _shortened(tag.written), location=_located(tag.where), type="book", subtype="html",
        )  # fmt: skip


def warn_of_elements(elements: list[ElementReport]) -> None:
    """Warn of each element of the page that prints as nothing or as an empty box.

    The script of the page lists them with their tag, their place and, for a picture in a drawing, its address.
    """
    for where, tag, address, graphviz in dict.fromkeys((e["where"], e["tag"], e["address"], e["graphviz"]) for e in elements):
        if address:
            logger.warning(
                "The picture %s in an <svg> isn't shown, because it is outside of that drawing. Embed it there as data.",
                address, location=_located(where), type="book", subtype="html",
            )  # fmt: skip
            continue
        logger.warning(
            "The page contains <%s>, and paper can't show it. Put a picture in its place, with a description.%s",
            tag, ' Graphviz draws one with graphviz_output_format = "png" in conf.py.' if graphviz else "",
            location=_located(where), type="book", subtype="html",
        )  # fmt: skip


def warn_of_links(links: list[LinkReport]) -> None:
    """Warn of each link to a file, which the script of the page has listed with its words and its address."""
    for where, words, address in dict.fromkeys((link["where"], link["words"], link["address"]) for link in links):
        logger.warning(
            "The link %r leads to the file %s, which doesn't come with the PDF, so only its words are printed. "
            "Let it lead to an address on the web.",
            words, address, location=_located(where), type="book", subtype="link",
        )  # fmt: skip


def _located(where: str) -> str | None:
    """Return a place as Sphinx's log takes it. It would read one without a line, such as "the pages", as a page's name."""
    return where if ":" in where else None


def _shortened(written: str) -> str:
    return written if len(written) <= 60 else f"{written[:57]}…"
