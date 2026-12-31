"""Print the page with Chromium until its numbers and its pictures have settled.

Chromium writes no page number into a reference, and it leaves a gap before a picture that begins the next page. So the
page is printed as a draft, the draft says where everything stands, and the page is written and printed again.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import textwrap
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from html import escape, unescape
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import unquote

import pdfplumber
from pdfplumber.page import Page
from pypdf import PdfReader
from pypdf.generic import Destination

from sphinxext.book import heads, markup, parts, structure
from sphinxext.book.faults import NO_ODT, NO_PDF, OURS, Fault, Passage, fail, stop
from sphinxext.book.forms import PAGE_HEIGHT, POINT, Form

# How far text may stand outside the text area and still belong to it, in points. A head and a foot stand further out.
EDGE = 6
# The empty space at the foot of a page, in millimetres, from which on a picture on the next page lets text go first.
GAP = 16.0
# How far from the foot of a page, in millimetres, a block may begin that goes to the next page with its note.
FOOT = 25.0
# How many blocks a picture may let go first, and how often the build prints before it gives up. Each picture that waits
# and each note that takes its block along costs a few prints.
MOST_WAITING, MOST_PRINTS = 4, 100
# How many seconds the browser gets for one print.
PATIENCE = 600
# It stands behind the title of the page until the page's script has done all its work, so a PDF that still has it was
# printed too early.
UNFINISHED = " [the page isn't finished yet]"
# The number of pages from which on a report has a list of its contents, and that list on the page.
CONTENTS_FROM = 8
_CONTENTS = re.compile(r'<section[^>]*\bcontents-page\b.*?</section>', re.S)
# The commands of the browsers that can print, by the packages that install them.
BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable")
# What a block that is too wide is called in a message, by its element.
_BLOCKS = {"table": "table", "pre": "listing", "img": "picture", "svg": "picture"}


def browser_command(setting: str) -> list[str] | None:
    """Return the command that starts the browser with its arguments, or None where there is no such program.

    The setting names it. Without one, it is the first browser that the machine has.
    """
    command = shlex.split(setting) or [next(filter(shutil.which, BROWSERS), "")]
    return command if shutil.which(command[0]) else None


@dataclass
class Mark:
    """One bookmark: its level, its words, its page and how far down the page it leads, in points."""

    depth: int
    title: str
    page: int
    top: float


# Below a bookmark stands the list of those of the next level.
type Outline = Sequence[Destination | Outline]


def outline(pdf: Path) -> list[Mark]:
    """Return the PDF's bookmarks in their order."""
    reader = PdfReader(str(pdf))

    def walk(items: Outline, depth: int) -> Iterator[Mark]:
        for item in items:
            if not isinstance(item, Destination):
                yield from walk(item, depth + 1)
            else:
                page = heads.page_of(reader, item)
                height = float(reader.pages[page - 1].mediabox.height)
                title = " ".join(str(item.title).split())
                yield Mark(depth, title, page, height - float(item.top or height))

    return list(walk(reader.outline, 0))


def written(page: Page, area: tuple[float, float, float, float], figures: bool = False) -> list[dict[str, Any]]:
    """Return the characters of a page's text, without its head and its foot, and without the labels of drawings.

    The place tells a head and a foot. Their missing tag does not, because pdfplumber also loses the tag of every
    character that follows an apostrophe, for which Chromium opens a tag of its own.
    """
    return [
        character
        for character in page.chars
        if character["text"].strip()
        and character["top"] >= area[1] - EDGE
        and character["bottom"] <= area[3] + EDGE
        and (figures or character.get("tag") != "Figure")
    ]


def _places(pdf: Path) -> tuple[dict[str, int], dict[str, float]]:
    """Return the page of every target that a link of the PDF leads to, and how far up that page it stands, in points."""
    reader = PdfReader(str(pdf))
    places = {unquote(name).removeprefix("/"): place for name, place in reader.named_destinations.items()}
    pages = {name: heads.page_of(reader, place) for name, place in places.items()}
    return pages, {name: float(place.top or 0) for name, place in places.items()}


def _content_bottom(page: Page, area: tuple[float, float, float, float], span: tuple[float, float]) -> float:
    """Return how far down a page its content reaches, counting what begins between two vertical lines."""
    things = written(page, area, figures=True)
    shapes = [*page.rects, *page.curves, *page.lines, *page.images]
    things += [shape for shape in shapes if shape.get("tag") == "Figure"]
    return max((thing["bottom"] for thing in things if span[0] - 3 <= thing["x0"] < span[1]), default=0.0)


@dataclass(frozen=True)
class Heading:
    """A heading that the PDF has as a bookmark: its words, and the name of its section where a page is looked up by it."""

    words: str
    anchor: str = ""


@dataclass(frozen=True)
class Opening:
    """A part of a bound book that opens on a page whose number leaves a remainder when it is divided."""

    anchor: str
    divisor: int
    remainder: int


@dataclass(frozen=True)
class Note:
    """A note in the margin, by the names of three targets."""

    anchor: str
    # The block beside which it stands.
    block: str
    # The first of the headings right above it, or the block itself where text stands above.
    first: str


@dataclass
class Printable:
    """What the printer has to know of the page that it prints. Every name is that of a target on the page."""

    # The PDF's bookmarks have to be these headings, and the contents take their pages from them.
    headings: list[Heading]
    openings: list[Opening]
    # The name of each part of a book beside its chapters, by its kind, such as "glossary".
    own_parts: dict[str, str]
    # The names of the numbered figures, by their labels, such as "Figure 1".
    floats: dict[str, str]
    # What has a side of its own on a left page of a bound book.
    sided: set[str]
    notes: list[Note]
    # What the index leads to.
    places: list[parts.Place]
    # The signs that the typefaces lack, each with the lines on which it stands.
    signs: dict[str, list[str]]
    # The raw HTML of the pages, its tags, and a fault for each tag that hides what stands behind it.
    raw: list[Passage]
    tags: list[markup.Tag]
    open_tags: list[Fault]


class WideBlock(TypedDict):
    """A block that is wider than its room, as the script of the page reports it. The widths are in millimetres."""

    where: str
    element: str
    # The words with which the block begins.
    source: str
    needs: int
    has: int


class LostPicture(TypedDict):
    """A picture that the browser can't show, as the script of the page reports it."""

    where: str
    source: str


class Printer:
    """Print one HTML page to a PDF, and keep what the print said about where everything stands.

    `printable` says what is on the page, and `form` how its pages are laid out. `browser` is the command that prints it, `page` the
    HTML page, and `pdf` the file to print to.
    """

    def __init__(self, browser: list[str], form: Form, printable: Printable, page: Path, pdf: Path) -> None:
        self.browser, self.form, self.printable, self.page, self.pdf = browser, form, printable, page, pdf
        self.original = page.read_text(encoding="utf-8")
        # These two begin as the page has them. A short report loses its contents, and the index the places that print nothing.
        self.headings, self.places = printable.headings, printable.places
        # The page of every target, what stands on a left page, and the number of blank pages before a part.
        self.pages: dict[str, int] = {}
        self.left: set[str] = set()
        self.blanks: dict[str, int] = {}
        # How many blocks each picture lets go first, and the places whose numbers the index prints.
        self.moves: dict[str, int] = {}
        self.index_places: list[parts.Place] = []
        # The notes that begin a new page together with their blocks.
        self.breaks: list[str] = []
        # How far up its page every target stands, in points.
        self.heights: dict[str, float] = {}

    def print_settled(self) -> None:
        """Print until no picture leaves a gap that text could fill, and every number, side and blank page is settled.

        A picture that would leave a gap waits for the next block of its section. One that has waited for four blocks
        and still leaves a gap takes the place with the smallest gap.

        A draft has a last page with a link to every target, because Chromium writes the page of a name only where a link
        needs it. In a bound book the same places say which notes stand on a left page, and where a blank page has to
        go, because Chromium does not begin a chapter on a right page by itself.

        A note in the margin that has no room beside the last lines of a page would stand on the next page without them,
        and one whose block goes to the next page would stay behind. So both begin the next page together.
        """
        if not self.form.covers:
            self._drop_short_contents()
        gaps: dict[str, dict[int, float]] = {}
        settled: set[str] = set()
        for _ in range(MOST_PRINTS):
            self._write_page(draft=True)
            self._print()
            before = (self.pages, self.left, self.blanks)
            self.pages, self.heights = _places(self.pdf)
            if self.form.bound:
                self.left = {name for name in self.printable.sided if self.pages.get(name, 1) % 2 == 0}
                self.blanks = self._blank_pages()
            if before != (self.pages, self.left, self.blanks):
                continue
            late = self._picture_after_gap(settled)
            if late is None:
                # Each one moves what follows it, so only the first is taken.
                parted = next((note for note in self.printable.notes if self._are_parted(note)), None)
                if parted is None:
                    break
                self.breaks.append(parted.anchor)
                continue
            label, gap = late
            name = self.printable.floats[label]
            seen = gaps.setdefault(name, {})
            seen[self.moves.get(name, 0)] = gap
            if len(seen) <= MOST_WAITING:
                self.moves[name] = self.moves.get(name, 0) + 1
            else:
                self.moves[name] = min(seen, key=seen.__getitem__)
                settled.add(label)
        else:
            fail([Fault("the pages", f"The pages didn't settle in {MOST_PRINTS} prints. {OURS}")])
        self._write_page()
        self._print()
        marks = outline(self.pdf)
        if len(marks) != len(self.headings):
            fail([Fault("the pages", f"The PDF has {len(marks)} bookmarks for {len(self.headings)} headings. {OURS}")])
        moved = [
            heading.words
            for mark, heading in zip(marks, self.headings, strict=True)
            if heading.anchor and mark.page + (PAGE_HEIGHT / POINT - mark.top < heads.foot_of(self.form)) != self.pages[heading.anchor]
        ]
        if moved:
            fail([Fault("the pages", f"These headings moved to another page in the last print: {', '.join(moved)}. {OURS}")])

    def _are_parted(self, note: Note) -> bool:
        """Say whether a note and its block should begin the next page together, because they stand on two pages now.

        A block that stands higher on its page keeps its place, though the last one of its many notes stands on the next
        page. The gap that it would leave is worse.
        """
        if note.anchor in self.breaks or self.pages[note.anchor] == self.pages[note.block]:
            return False
        # Chromium counts the height of a target without the margin at the top of the page.
        top, _, bottom, _ = self.form.margins
        room = self.heights[note.block] * POINT - top - bottom
        return self.pages[note.anchor] < self.pages[note.block] or room < FOOT

    def page_count(self) -> int:
        """Return the number of the PDF's pages."""
        return len(PdfReader(str(self.pdf)).pages)

    def opening_pages(self) -> set[int]:
        """Return the pages on which a chapter, the contents or the introduction begins.

        Without covers only the first page is one, since everything else goes on where the page has room.
        """
        return {mark.page for mark in outline(self.pdf) if mark.depth == 0} if self.form.covers else {1}

    def column_area(self, number: int) -> tuple[float, float]:
        """Return where the text of a page begins and ends, in points. The glossary and the index use the whole width."""
        begins = {part: self.pages[anchor] for part, anchor in self.printable.own_parts.items()}
        full = min((page for part, page in begins.items() if part in heads.FULL_WIDTH), default=number + 1)
        if full <= number < begins.get("quick-reference", number + 1):
            left, _, right, _ = self.form.text_area(number)
            return left, right
        return self.form.column_area(number)

    def _chromium(self, *arguments: str, missing: str = NO_PDF) -> str:
        """Run the browser, and return what it wrote. `missing` says which file isn't there when it fails.

        A headless shell hints its fonts unless it is told not to. The hinted widths of letters are rounded, so its lines
        would be longer than those of the full browser.

        The browser finds no address at all. The page's own policy lets it load files alone, but doesn't hold where a
        drawing sends the browser to another page.
        """
        command = [*self.browser, "--headless", "--disable-gpu"]
        command += ["--host-resolver-rules=MAP * ~NOTFOUND", "--font-render-hinting=none"]
        command += ["--virtual-time-budget=10000", *arguments]
        # A renderer is a program of its own. It must not load this process's Python packages in place of its own.
        outside = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
        try:
            done = subprocess.run(command, capture_output=True, encoding="utf-8", check=False, timeout=PATIENCE, env=outside)
        except subprocess.TimeoutExpired:
            message = (
                f"The browser {command[0]} hasn't finished after {PATIENCE} second{'s' if PATIENCE > 1 else ''}, so it was ended. "
                "A drawing with very many shapes can hold it up, and then a pixel picture of it helps. Otherwise try "
                "another browser with book_chromium."
            )
            fail([Fault("the pages", message)], missing)
        if done.returncode != 0:
            message = f"The browser {command[0]} ended with status {done.returncode} and said:\n{done.stderr[-2000:]}"
            if "--no-sandbox" in done.stderr:
                message += f'\nThe setting book_chromium takes such an argument, as in "{command[0]} --no-sandbox".'
            fail([Fault("conf.py", message)], missing)
        return done.stdout

    def _print(self) -> None:
        """Print the page. A print that came too early is made once more, since a busy machine can be the cause."""
        for _ in range(2):
            # An earlier print must not stand in for one that the browser leaves out.
            self.pdf.unlink(missing_ok=True)
            self._chromium(
                "--no-pdf-header-footer",
                "--generate-pdf-document-outline",
                f"--print-to-pdf={self.pdf}",
                self.page.as_uri(),
            )
            if self.pdf.exists() and not self._title().endswith(UNFINISHED):
                return
        message = (
            "The browser printed the page twice before it was finished, or not at all, so words would be missing. Start the "
            "build again when the machine is less busy. If that doesn't help, please report it to the makers of sphinxext-book."
        )
        fail([Fault("the pages", message)])

    def _title(self) -> str:
        metadata = PdfReader(str(self.pdf)).metadata
        return (metadata.title if metadata is not None else None) or ""

    def layout_faults(self) -> list[Fault]:
        """Return what the laid-out page says about itself: blocks that are too wide, pictures that don't show,
        and signs that no typeface has. Warn of what else leaves nothing on paper, and of links to files.
        """
        self._write_page()
        page = self._chromium("--dump-dom", self.page.as_uri())
        if "</html>" not in page:
            message = (
                f"The program {self.browser[0]}, which has to print the pages, didn't give the page back. Name the "
                "command of Chromium, Google Chrome or Microsoft Edge in book_chromium."
            )
            return [Fault("conf.py", message)]
        report = re.search(r'data-report="([^"]*)"', page)
        if report is None:
            # The script of the page may lie behind such a tag, and then the browser doesn't see it.
            return self.printable.open_tags or [
                Fault(
                    "the pages",
                    "The browser didn't read the page to its end. A drawing or raw HTML can send it elsewhere, for instance "
                    'by <meta http-equiv="refresh">. Take that out.',
                )
            ]
        report = json.loads(unescape(report.group(1)))
        markup.warn_of_tags(self.printable.tags, set(report["unknown"]))
        markup.warn_of_elements(report["elements"])
        markup.warn_of_links(report["links"])
        self.places = parts.without_lost_places(self.places, set(report["lost"]))
        return [
            *self.printable.open_tags,
            *self._width_faults(report["wide"]),
            *self._picture_faults(report["pictures"]),
            *self._sign_faults(report["signs"]),
        ]

    def _from_top(self, name: str) -> float:
        """Return how far a target stands below the head of its page, in points.

        Chromium counts the height of a target without the margin at the top of the page.
        """
        return PAGE_HEIGHT / POINT - self.heights[name]

    def write_odt_page(self, path: Path) -> None:
        """Write the page as the ODT needs it: laid out by the browser, with the numbers and the places of the last print."""
        # LibreOffice lets a note hang over the foot of its page. So each one that begins a page in the PDF does so there too.
        breaks = [note.anchor for note in self.printable.notes if self._from_top(note.first) * POINT < 1]
        # The page of each note, and how far it stands below the top of its block in points, as if the pages were one.
        places = {}
        for note in self.printable.notes:
            over = (self.pages[note.anchor] - self.pages[note.block]) * self.form.height / POINT
            places[note.anchor] = self.pages[note.anchor], round(over + self._from_top(note.anchor) - self._from_top(note.block), 1)
        faults = []
        # A busy machine can be the cause of a page that came too early, as with a print.
        for _ in range(2):
            self._write_page(more=f"data-odt data-notes='{json.dumps(places)}'", breaks=breaks)
            page = self._chromium("--dump-dom", self.page.as_uri(), missing=NO_ODT)
            self._write_page()
            found = re.search(r'<html[^>]*\sdata-odt-faults="([^"]*)"', page)
            for one in json.loads(unescape(found.group(1))) if found else []:
                advice = "Take out any raw HTML there. " if one.get("raw") else ""
                failed = f"The page can't be made ready for the ODT: {one.get('error')}. {advice}{OURS}"
                faults.append(Fault(one["where"], one.get("message", failed)))
            stop(faults, NO_ODT)
            if "data-report=" in page and f"{UNFINISHED}</title>" not in page:
                path.write_text(page, encoding="utf-8")
                return
        message = "The browser gave the page for the ODT back twice before it was finished. Start the build again when the machine is less busy."
        fail([Fault("the pages", message)], NO_ODT)

    def _width_faults(self, wide: list[WideBlock]) -> list[Fault]:
        faults = []
        for block in wide:
            name, needs, has = _BLOCKS.get(block["element"]), block["needs"], block["has"]
            if name is None:
                begin = textwrap.shorten(block["source"], 40, placeholder=" …")
                name = f"block that begins with {begin!r}" if begin else "block"
            advice = "Take a column out, or shorten its longest words." if name == "table" else "Make it narrower."
            faults.append(
                Fault(
                    block["where"],
                    f"The {name} needs {needs} mm and has {has} mm, so {needs - has} mm are missing. {advice}",
                )
            )
        return faults

    def _picture_faults(self, pictures: list[LostPicture]) -> list[Fault]:
        faults = []
        for picture in pictures:
            address = picture["source"]
            message = f"The picture {address} can't be shown. Look whether the file is there and holds a picture."
            if re.match(r"(https?:)?//", address):
                message = (
                    f"The picture {address} is on the web, and the browser prints without a network. "
                    "Save it beside the page, and name that file."
                )
            elif any(re.search(rf"""=\s*["']?{re.escape(address)}["'\s>]""", passage.words) for passage in self.printable.raw):
                message = (
                    f"The picture {address} is in raw HTML, and Sphinx doesn't copy files for that. "
                    f"Write it as a picture of the page, in Markdown as ![What it shows]({address})."
                )
            faults.append(Fault(picture["where"], message))
        return faults

    def _sign_faults(self, signs: list[str]) -> list[Fault]:
        faults = []
        for sign in signs:
            for where in dict.fromkeys(self.printable.signs[sign]):
                message = (
                    f"The sign {sign} (U+{ord(sign):04X}) is in no typeface of the book or of this machine, so an empty box "
                    "would stand there. Write a word in its place, or install a typeface that has it."
                )
                faults.append(Fault(where, message))
        return faults

    def _drop_short_contents(self) -> None:
        """Take the contents off a report that prints on so few pages that nobody needs them."""
        whole, self.original = self.original, _CONTENTS.sub("", self.original, count=1)
        self._write_page()
        self._print()
        contents = [heading for heading in self.headings if heading.anchor == structure.CONTENTS_ANCHOR]
        title, *others = [heading for heading in self.headings if heading not in contents]
        if self.page_count() < CONTENTS_FROM:
            self.headings = [title, *others]
        else:
            # The title stands above the contents, though the list of the headings begins with them.
            self.original, self.headings = whole, [title, *contents, *others]

    def _picture_after_gap(self, settled: set[str]) -> tuple[str, float] | None:
        """Return the number of a picture that begins a page although text could go before it, and the gap in millimetres.

        Notes in the margin don't count, because the gap that a reader sees is the one in the column of the text.
        """
        area = self.form.text_area()
        openings = self.opening_pages()

        def is_text(thing: dict[str, Any]) -> bool:
            return thing["object_type"] != "char" or (thing.get("tag") != "Figure" and thing["top"] >= area[1] - EDGE)

        with pdfplumber.open(str(self.pdf)) as document:
            for page, following in zip(document.pages, document.pages[1:], strict=False):
                gap = (area[3] - _content_bottom(page, area, self.column_area(page.page_number))) * POINT
                if following.page_number in openings or gap < GAP:
                    continue
                label = " ".join(word["text"] for word in following.filter(is_text).extract_words()[:2])
                if label in self.printable.floats and label not in settled:
                    return label, gap
        return None

    def _blank_pages(self) -> dict[str, int]:
        """Return how many blank pages go before each part of a bound book, by the part's name."""
        blanks: dict[str, int] = {}
        shift = inserted = 0
        for opening in self.printable.openings:
            name = opening.anchor
            inserted += self.blanks.get(name, 0)
            page = self.pages[name] - inserted + shift
            blanks[name] = (opening.remainder - page) % opening.divisor
            shift += blanks[name]
        return {name: count for name, count in blanks.items() if count}

    def _write_page(self, draft: bool = False, more: str = "", breaks: list[str] | None = None) -> None:
        """Write the page with its numbers and with what its script has to do.

        The script moves the pictures that wait, sets what stands on a left page to its other side, and puts the blank
        pages in. `more` is another attribute that asks it for something, and `breaks` holds other notes than those of the
        print that begin a new page.
        """
        printable = self.printable
        index, self.index_places = parts.index_page(self.places, self.pages)
        text = self.original.replace("<!--index-->", index)
        if draft:
            wanted = parts.wanted_pages(text) | printable.sided | {place.anchor for place in self.places}
            wanted |= {name for note in printable.notes for name in (note.anchor, note.block, note.first)}
            wanted |= {heading.anchor for heading in self.headings if heading.anchor}
            wanted |= {opening.anchor for opening in printable.openings}
            text = text.replace("<!--places-->", parts.list_of_places(wanted))
        text = parts.write_pages(text, self.pages)
        requests = (
            f"data-later='{json.dumps(self.moves)}' data-left='{json.dumps(sorted(self.left))}' "
            f"data-blank='{json.dumps(self.blanks)}' data-breaks='{json.dumps(self.breaks if breaks is None else breaks)}' data-signs='{json.dumps(sorted(printable.signs))}' "
            f"data-tags='{escape(json.dumps(sorted({tag.name for tag in printable.tags})))}' "
            f"data-places='{escape(json.dumps([place.anchor for place in self.places]))}' {more}"
        )
        text = text.replace("</title>", f"{UNFINISHED}</title>", 1).replace("<body ", f'<body data-unfinished="{UNFINISHED}" {requests} ', 1)
        self.page.write_text(text, encoding="utf-8")
