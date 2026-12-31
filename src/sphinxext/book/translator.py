"""Write the tree of the whole book as HTML that a stylesheet can lay out on pages."""

from __future__ import annotations

import json
import posixpath
import re
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from docutils import nodes
from sphinx import addnodes
from sphinx.util import logging
from sphinx.writers.html5 import HTML5Translator

from sphinxext.book.drawings import is_drawing, markup_of, millimetres
from sphinxext.book.faults import place
from sphinxext.book.markup import with_source
from sphinxext.book.structure import title_of

if TYPE_CHECKING:
    from sphinx.builders import Builder

    from sphinxext.book.builder import BookBuilder

logger = logging.getLogger(__name__)

_FIRST_TAG = re.compile(r"\s*<[A-Za-z][^\s/>]*")
_WITHOUT_LINE = (nodes.Text, nodes.section, addnodes.start_of_file, nodes.document)
_STYLESHEET = re.compile(r"(<style\b[^>]*(?<!/)>)(.*?)(</style\s*>)", re.S)
_TYPEFACE = re.compile(r"@font-face\s*\{[^}]*\}")
_FROM_THE_WEB = re.compile(r"""(?:url\(|@import)\s*["']?(?:https?:)?//""", re.I)


class BookTranslator(HTML5Translator):
    """Write the tree as HTML that a stylesheet can lay out on pages.

    A chapter is one section element: its title, and after it one element that holds its text. The sections inside
    a chapter leave no element of their own, so every block of a chapter is a child of the element that holds the
    text, and any of them can use the whole width.
    """

    builder: BookBuilder
    TEXT = '<div class="text">\n'

    def __init__(self, document: nodes.document, builder: Builder) -> None:
        super().__init__(document, builder)
        self._drawings = 0
        self._drawing_names: set[str] = set()

    def dispatch_visit(self, node: nodes.Node) -> None:
        """Write a node, and let the element of a block, a picture or raw HTML name the line on which it stands.

        The script of the page looks for that name where something doesn't fit or doesn't show. A section names none,
        because its first line would be a wrong answer for whatever stands further down.
        """
        begin = len(self.body)
        try:
            super().dispatch_visit(node)
        finally:
            # The visit of a node that is written as a whole ends with an exception.
            if isinstance(node, nodes.raw):
                # What the builder has added itself has no source.
                if node.source:
                    self.body[begin:] = [with_source(html, place(node, self.builder.srcdir)) for html in self.body[begin:]]
            elif not isinstance(node, _WITHOUT_LINE):
                # Within a sentence only a picture has a line of its own. Its block names that of the other pieces.
                if isinstance(node, nodes.image) or not isinstance(node.parent, nodes.TextElement):
                    self._name_line(node, begin)

    def _name_line(self, node: nodes.Node, begin: int) -> None:
        index = next((index for index in range(begin, len(self.body)) if self.body[index].strip()), None)
        if index is None:
            return
        found = _FIRST_TAG.match(self.body[index])
        if found:
            source = f' data-source="{escape(place(node, self.builder.srcdir), quote=True)}"'
            self.body[index] = found.group() + source + self.body[index][found.end() :]

    def visit_start_of_file(self, node: nodes.Element) -> None:
        self.docnames.append(node["docname"])

    def visit_section(self, node: nodes.section) -> None:
        self.section_level += 1
        if self._is_chapter(node):
            element = node.copy()
            if {"chapter", "part"} & set(node["classes"]):
                # In a report the element of a chapter or of the index can begin on the page before its title, and a link has to
                # lead to the title.
                title = title_of(node)
                title["ids"], element["ids"] = [*node["ids"], *title["ids"]], []
            self.body.append(self.starttag(element, "section", style=f"page: {self.builder.page_kind(node)}"))
            if self._has_title_block(node):
                self.body.append(self.TEXT)
        else:
            # The section's names move to its heading, so that links and bookmarks still find it.
            heading = node.next_node(nodes.title)
            if heading is not None:
                heading["ids"] = [*node["ids"], *heading["ids"]]
                if "page-break" in node["classes"]:
                    heading["classes"].append("page-break")

    def depart_section(self, node: nodes.section) -> None:
        self.section_level -= 1
        if self._is_chapter(node):
            self.body.append("</div>\n</section>\n")

    @staticmethod
    def _is_chapter(node: nodes.section) -> bool:
        return not isinstance(node.parent, nodes.section)

    def _has_title_block(self, node: nodes.section) -> bool:
        """Say whether the first page's title block already shows this section's title."""
        return "front" in node["classes"] and not self.builder.form.covers

    def visit_title(self, node: nodes.title) -> None:
        if isinstance(node.parent, nodes.section) and self._has_title_block(node.parent):
            raise nodes.SkipNode
        super().visit_title(node)

    def visit_index(self, node: nodes.Element) -> None:
        self.body.append(mark_element(node.get("marks")))
        raise nodes.SkipNode

    def depart_title(self, node: nodes.title) -> None:
        super().depart_title(node)
        if isinstance(node.parent, nodes.section) and self._is_chapter(node.parent):
            self.body.append(self.builder.chapter_address(node.parent))
            self.body.append(self.TEXT)

    def visit_figure(self, node: nodes.figure) -> None:
        # A figure element would become a second Figure tag around the picture's own, and that outer tag would
        # have no alternative text. A plain block holds the picture and its caption instead.
        self.body.append(self.starttag(node, "div", CLASS="figure"))

    def depart_figure(self, node: nodes.figure) -> None:
        if isinstance(node.children[-1], (nodes.caption, nodes.legend)):
            self.body.append("</div>\n")
        self.body.append("</div>\n")

    def visit_caption(self, node: nodes.caption) -> None:
        if not isinstance(node.parent, nodes.figure):
            super().visit_caption(node)
            return
        self.body.append('<div class="caption">\n' + self.starttag(node, "p", ""))
        self.add_fignumber(node.parent)
        self.body.append(self.starttag(node, "span", "", CLASS="caption-text"))

    def visit_entry(self, node: nodes.entry) -> None:
        if "group" not in node["classes"]:
            super().visit_entry(node)
            return
        # The row counts its columns in this attribute, which only docutils' own writer sets.
        row: Any = node.parent
        row.column += 1 + node.get("morecols", 0)
        self.body.append(self.starttag(node, "th", "", scope="rowgroup", colspan=node.get("morecols", 0) + 1))
        self.context.append("</th>\n")

    def starttag(self, node: nodes.Element, tagname: str, suffix: str = "\n", empty: bool = False, **attributes: Any) -> str:
        # Chromium leaves out the bookmarks of headings that say they are of the seventh level or a little deeper.
        attributes.pop("aria-level", None)
        # A heading right above such a table goes with it, since another kind of pages always begins a new page.
        block = node.next_node(descend=False, siblings=True) if isinstance(node, nodes.title) else node
        if isinstance(block, nodes.container) and "outset" in block["classes"] and self.builder.form.bound:
            # In a bound book a table of many columns has pages of its own kind, which shift for it. MyST replaces the
            # method that visits a container, so its element gets the pages here.
            chapter = node
            while not (isinstance(chapter, nodes.section) and self._is_chapter(chapter)):
                chapter = chapter.parent
            attributes["style"] = f"page: {self.builder.page_kind(chapter)}-table"
        return super().starttag(node, tagname, suffix, empty, **attributes)

    def visit_download_reference(self, node: nodes.Element) -> None:
        # The PDF comes without the file, and the link would lead to a file of the machine that built it.
        logger.warning(
            "%s is a file to download, which doesn't come with the PDF. So only the words of its link are printed.",
            node["reftarget"], location=node, type="book", subtype="download",
        )  # fmt: skip

    def depart_download_reference(self, node: nodes.Element) -> None:
        pass

    def visit_image(self, node: nodes.image) -> None:
        if not is_drawing(self.builder.srcdir, node["uri"]):
            super().visit_image(node)
            return
        self.body.append(self._drawing(node))
        raise nodes.SkipNode

    def _drawing(self, node: nodes.image) -> str:
        """Return an SVG file as an element of the page.

        Inside the page, a drawing's labels use the page's fonts, stay text that a search finds, and count for the
        check of their contrast. A picture that is only linked would draw its labels in whatever face the machine has.
        """
        self._drawings += 1
        markup = drawing_element(self.builder.srcdir, node["uri"], self._drawings, node)
        names = set(re.findall(r"""\bid=["']([^"']+)["']""", markup))
        for name in sorted(names & self._drawing_names):
            fresh = f"{name}-{len(self._drawing_names)}"
            markup = _rename(markup, name, fresh)
            names.add(fresh)
        self._drawing_names |= names
        end = markup.index(">")
        # The page's own description takes the place of the drawing's, as it does on a website.
        head = re.sub(r'\s(aria-label|aria-labelledby|role)="[^"]*"', "", markup[:end])
        head += f' role="img" aria-label="{escape(node["alt"], quote=True)}"'
        copied = self.builder.env.images.get(node.get("pixels"))
        if copied:
            # The builder copies the files that stand here.
            self.builder.images[node["pixels"]] = copied[1]
            head += f' data-pixels="{escape(posixpath.join(self.builder.imgpath, quote(copied[1])), quote=True)}"'
        if 'class="' in head:
            head = head.replace('class="', 'class="drawing ', 1)
        else:
            head += ' class="drawing"'
        return head + markup[end:]


def mark_element(names: list[str]) -> str:
    """Return an element with the names of a mark of the index. The script of the page takes it away again.

    The script puts the names onto what is printed behind it.
    """
    return f"<template data-marks='{json.dumps(names)}'></template>" if names else ""


def _rename(markup: str, name: str, fresh: str) -> str:
    """Give an element of a drawing another name, wherever the drawing uses it."""
    quoted = re.escape(name)
    markup = re.sub(rf'(\bid=["\']|url\(["\']?#|href=["\']#){quoted}(["\'\)])', rf"\g<1>{fresh}\g<2>", markup)
    # In a stylesheet the name stands before the brace that opens a rule. Behind it the same signs can be a colour.
    selector = re.compile(rf"#{quoted}(?![\w-])(?=[^{{}}]*\{{)")
    return re.sub(r"<style.*?</style>", lambda sheet: selector.sub(f"#{fresh}", sheet.group()), markup, flags=re.S)


def _missing_area(markup: str) -> str:
    """Return the area that a drawing shows as an attribute, or nothing where the drawing names it itself.

    Without the attribute a browser cuts off a drawing that gets smaller than its size, in place of shrinking it.
    """
    root = markup[: markup.index(">")]
    sides = [re.search(rf"""\s{side}\s*=\s*["']([^"']*)["']""", root) for side in ("width", "height")]
    width, height = (millimetres(side.group(1)) if side else None for side in sides)
    if "viewBox" in root or width is None or height is None:
        return ""
    # A drawing counts in pixels where it doesn't say something else.
    pixel = 25.4 / 96
    return f' viewBox="0 0 {width / pixel:g} {height / pixel:g}"'


def drawing_element(folder: Path, name: str, mark: int | str, node: nodes.Node | None = None) -> str:
    """Return an SVG file as an element whose stylesheet holds for this drawing alone.

    `mark` tells the drawing apart from the others of the page. `node` is where a page shows it.
    """
    markup = markup_of(folder / name)
    markup = markup.replace("<svg", f'<svg data-drawing="{mark}"{_missing_area(markup)}', 1)
    if any(_FROM_THE_WEB.search(rules) for _, rules, _ in _STYLESHEET.findall(markup)):
        logger.warning(
            "The drawing %s asks the web for a typeface or a stylesheet, and it is printed without that. Embed it in the drawing.",
            name, location=node, type="book", subtype="drawing",
        )  # fmt: skip

    own = f'[data-drawing="{mark}"]'

    def scoped(sheet: re.Match[str]) -> str:
        # A typeface can't be named inside a scope.
        begin, rules, end = sheet.groups()
        faces = "".join(_TYPEFACE.findall(rules))
        # The element of the drawing is the root of its file, but not of the page.
        rules = _TYPEFACE.sub("", rules).replace(":root", own)
        # A plain rule reaches what lies below the element where a scope begins, but not that element. So the scope
        # begins around the drawing, and it leaves out whatever else stands there.
        return f"{begin}{faces}@scope (:has(> {own})) to (:scope > :not({own})) {{{rules}}}{end}"

    return _STYLESHEET.sub(scoped, markup)
