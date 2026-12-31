"""Write the headings, and the contents and the index, which LibreOffice fills in and keeps right while somebody writes."""

import re
from dataclasses import replace

from sphinxext.book.odt import look
from sphinxext.book.odt.look import FIRST_KIND, KIND, KIND_LEVELS, KIND_ON_NEW_PAGE, encode
from sphinxext.book.odt.page import Element
from sphinxext.book.odt.pieces import Letters, Paragraph, Place, holders_of
from sphinxext.book.odt.sentences import Sentences

# What stands between the head and the foot of a page, in points.
_PAGE = 240 * 72 / 25.4


class Headings(Sentences):
    """The headings of a document with their numbers, and the lists that lead to them."""

    def read_contents(self) -> None:
        """Read which headings the contents list, how deep, and the words above each group of them."""
        self.depths: dict[str, int] = {}
        self.kinds: dict[str, tuple[str, int]] = {}
        # The level in the contents of each style of headings, or None where the contents don't list it.
        self.listed: dict[str, int | None] = {}
        for nav in self.contents:
            for line in nav.find(name="contents-line"):
                depth, around = 0, line
                while around is not nav:
                    around = around.holder
                    depth += around.tag == "ul"
                self.depths[line.attributes["href"][1:]] = min(depth, FIRST_KIND - 1)
            begins = next(one for one in holders_of(nav) if one.tag == "section").measure("top")
            for words, group in zip(nav.elements, nav.elements[1:], strict=False):
                if "contents-kind" not in words.classes:
                    continue
                # A group stays whole, as in the PDF, so one that would reach over the foot of the page begins a new one.
                level = KIND if self.kinds else FIRST_KIND
                if self.covers and group.measure("top") + group.measure("height") - begins > _PAGE:
                    level, begins = KIND_ON_NEW_PAGE, words.measure("top")
                first = group.find(name="contents-line")[0].attributes["href"][1:]
                self.kinds[first] = (words.text().strip(), level)

    def heading(self, element: Element, place: Place) -> None:
        level, number, numbered = int(element.tag[1]), "", None
        for child in element.elements:
            if "section-number" in child.classes:
                number, numbered = child.text().strip(), child
        rest = [one for one in element.children if one is not numbered]
        self.numbered = bool(number) if level == 1 else self.numbered
        section = element.holder
        names = [one.attributes["id"] for one in (section, *element.walk()) if "id" in one.attributes]
        listed = next((one for one in names if one in self.depths), "")
        depth = self.depths.get(listed)
        self.new_page = self.new_page or "page-break" in element.classes
        # LibreOffice counts only the headings of one style for each level. Every other heading has its number as a text.
        name = f"Heading {level}"
        same = number and (not self.new_page or self._end_page()) and (not self.depths or self.listed.setdefault(name, depth) == depth)
        counts = self._counted(level, number) if same else ""
        if counts:
            self.counted.add(id(numbered))
        elif level in self.look.numbered:
            name += " without number"
        if level == 1:
            self.captions.clear()
            if "contents-page" in section.classes:
                name = "Heading of the contents"
            elif "part" in section.classes and self.covers and (section.find(name="glossary") or section.find(name="index")):
                name = "Heading 1 on wide page"
        if not counts:
            name = self.style(name, replace(place, indent=0))
            name = self._listed(name, depth) if self.depths else name
        if listed in self.kinds:
            # The words above a group of chapters stand in the contents alone, so a mark brings them there. It hangs on the
            # paragraph before, because LibreOffice moves the title of a chapter down for it.
            words, depth = self.kinds[listed]
            last = next(one for one in reversed(self.out) if isinstance(one, Paragraph))
            last.inside += f"<text:toc-mark{look.attributes({'text:string-value': words, 'text:outline-level': depth})}/>"
        # The large letters of a chapter's title are of a face of their own, and all others are strong labels.
        # Code is as large beside its neighbours as in the text.
        size = round(0.95 * float(self.look.paragraphs[f"Heading {level}"].text["fo:font-size"].removesuffix("pt")), 1)
        plain = Letters(size=size) if self.covers and level == 1 else Letters(label=True, heavy=True, size=size)
        inside = self.inline(rest if counts or not numbered else element.children, plain)
        more = f' text:outline-level="{level}"' + (counts or ' text:is-list-header="true"')
        self.put(name, inside, "text:h", more)

    def _end_page(self) -> bool:
        """Let the page end behind the last paragraph, and say whether that is possible, which it isn't behind a table."""
        last = self.out[-1]
        if not isinstance(last, Paragraph):
            return False
        last.style, self.new_page = self.look.derive(last.style, "the last one of its page", {"fo:break-after": "page", "fo:keep-with-next": "auto"}), False
        return True

    def _counted(self, level: int, number: str) -> str:
        """Return the attributes with which LibreOffice gives a heading its number by itself, or nothing where it can't."""
        parts = [int(part) for part in number.split(".")] if re.fullmatch(r"\d+(\.\d+)*", number) else []
        if len(parts) != level or parts[:-1] != self.numbers[: level - 1]:
            return ""
        following = parts[-1] == self.numbers[level - 1] + 1
        self.numbers = [*parts, *[0] * (6 - level)]
        return " " if following else f' text:restart-numbering="true" text:start-value="{parts[-1]}"'

    def _listed(self, name: str, depth: int | None) -> str:
        """Return the style of a heading by its line in the contents, which LibreOffice fills by the styles of the headings."""
        if self.listed.setdefault(name, depth) == depth:
            return name
        name = self.look.derive(name, f"on level {depth} of the contents" if depth else "not in the contents")
        self.listed[name] = depth
        return name

    def sources_of_contents(self) -> str:
        """Return the contents, which LibreOffice fills by the styles of the headings and by the marks for the groups."""

        def link(inside: str) -> str:
            return f"<text:index-entry-link-start/>{inside}<text:index-entry-link-end/>"

        left = '<text:index-entry-tab-stop style:type="left" style:position="11mm" style:leader-char=" "/>'
        right = '<text:index-entry-tab-stop style:type="right" style:leader-char=" "/>'
        line = link(f"<text:index-entry-chapter/>{left}<text:index-entry-text/>{right}<text:index-entry-page-number/>")
        templates = sources = ""
        # A report can have no heading of the first level yet, and somebody may add one.
        listed = {"Heading 1": 1, **self.listed}
        for level in range(1, KIND_LEVELS[-1] + 1):
            inside = "<text:index-entry-text/>" if level in KIND_LEVELS else line
            templates += f'<text:table-of-content-entry-template text:outline-level="{level}" text:style-name="{encode(f"Contents {level}")}">{inside}</text:table-of-content-entry-template>'
            names = "".join(f'<text:index-source-style text:style-name="{encode(name)}"/>' for name, depth in listed.items() if depth == level)
            sources += f'<text:index-source-styles text:outline-level="{level}">{names}</text:index-source-styles>' if names else ""
        return (
            f'<text:table-of-content text:name="Contents" text:protected="true"><text:table-of-content-source text:outline-level="{KIND_LEVELS[-1]}" text:use-outline-level="false" text:use-index-marks="true" '
            f'text:use-index-source-styles="true" text:relative-tab-stop-position="false"><text:index-title-template text:style-name="Standard"/>{templates}{sources}</text:table-of-content-source><text:index-body/></text:table-of-content>'
        )

    def index(self) -> None:
        entry = "<text:index-entry-text/><text:index-entry-span>, </text:index-entry-span><text:index-entry-page-number/>"
        # The heading stands above it as one of the text, where a link and the bookmarks find it.
        templates = f'<text:index-title-template text:style-name="Standard"/><text:alphabetical-index-entry-template text:outline-level="separator" text:style-name="{encode("Index Separator")}"><text:index-entry-text/></text:alphabetical-index-entry-template>'
        templates += f'<text:alphabetical-index-entry-template text:outline-level="1" text:style-name="{encode("Index 1")}">{entry}</text:alphabetical-index-entry-template>'
        self.out.append(
            f'<text:alphabetical-index text:style-name="ThreeColumns" text:name="Index" text:protected="true"><text:alphabetical-index-source text:main-entry-style-name="{encode("Main index entry")}" '
            'text:alphabetical-separators="true" text:combine-entries="true" text:combine-entries-with-dash="false" text:combine-entries-with-pp="false" text:ignore-case="true"'
            f'{look.attributes(look.language_of(self.language))} text:sort-algorithm="alphanumeric">{templates}</text:alphabetical-index-source><text:index-body/></text:alphabetical-index>'
        )
