"""Read the page that the browser has laid out into a tree of elements.

The browser closes every element that a writer left open, so the tree is what a reader sees.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path

from sphinxext.book.faults import OURS
from sphinxext.book.markup import WITHOUT_END

# The signs that no XML file may hold, such as the one before a colour in the output of a program. The PDF has a small box there.
_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\ufffe\uffff]")


class Element:
    """One element of the page: its tag, its attributes, and its children, which are elements and strings."""

    def __init__(self, tag: str, attributes: dict[str, str], parent: Element | None = None) -> None:
        self.tag, self.attributes, self.parent = tag, attributes, parent
        self.children: list[Element | str] = []

    @property
    def classes(self) -> set[str]:
        return set(self.attributes.get("class", "").split())

    @property
    def elements(self) -> list[Element]:
        return [child for child in self.children if isinstance(child, Element)]

    @property
    def holder(self) -> Element:
        """The element around this one. Every element of the body has one."""
        assert self.parent is not None
        return self.parent

    def measure(self, name: str) -> float:
        """Return one of the lengths that the browser has measured. It measures only blocks and pictures."""
        return float(self.attributes[f"data-{name}"])

    def number(self, name: str) -> int | None:
        """Return an attribute as a whole number, read as a browser reads it, or None where it begins with none."""
        found = re.match(r"[ \t\n\f\r]*([+-]?[0-9]{1,9})", self.attributes.get(name, ""))
        return int(found[1]) if found else None

    @property
    def where(self) -> str:
        """The line of the pages on which this element stands, such as "index.md:12"."""
        block = self._block()
        return block.attributes["data-source"] if block is not None else "the pages"

    def _block(self) -> Element | None:
        """Return the nearest element that names its line."""
        around: Element | None = self
        while around is not None and "data-source" not in around.attributes:
            around = around.parent
        return around

    def advice(self, words: str) -> str:
        """Return words for whoever has written raw HTML where this element stands, or that the fault is ours where none does."""
        block = self._block()
        return words if block is not None and any("data-raw" in one.attributes for one in block.walk()) else OURS

    def walk(self) -> Iterator[Element]:
        """Yield this element and all elements below it, in the order of the page."""
        yield self
        for child in self.elements:
            yield from child.walk()

    def find(self, tag: str | None = None, name: str | None = None) -> list[Element]:
        """Return the elements below this one with a tag, a class or both."""
        return [one for one in self.walk() if one is not self and tag in (None, one.tag) and (name is None or name in one.classes)]

    def text(self) -> str:
        return "".join(child if isinstance(child, str) else child.text() for child in self.children)


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = self.here = Element("page", {})

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        element = Element(tag, {name: value or "" for name, value in attributes}, self.here)
        self.here.children.append(element)
        if tag not in WITHOUT_END:
            self.here = element

    def handle_endtag(self, tag: str) -> None:
        if tag not in WITHOUT_END:
            self.here = self.here.holder

    def handle_data(self, data: str) -> None:
        self.here.children.append(data)


def read_page(path: Path) -> Element:
    """Return the root of the page's tree."""
    reader = _Reader()
    reader.feed(_FORBIDDEN.sub("", path.read_text(encoding="utf-8")).replace("\f", " "))
    reader.close()
    return reader.root
