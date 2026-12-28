"""Read the lines of the contents, and the titles that they repeat."""

import pdfplumber
import pytest
from conftest import print_pages, write_project
from odt_checks import Odt
from pypdf import PdfReader

from sphinxext.book import numbers
from sphinxext.book.forms import FORMS, POINT
from sphinxext.book.printing import EDGE, outline

# Each line of the contents: the number of its chapter or section, and the lines that its title takes there. The page's
# number stands beside the middle of them, so between two lines or beside the second one of three.
ENTRIES = [
    ("1", ["Review of 2026"]),
    (
        "1.1",
        [
            "Which readings of the rain gauge the station keeps",
            "when two of its clocks disagree with each other, and",
            "who has to be told about that before the month ends",
        ],
    ),
    ("2", ["What the station measured in the long cold winter", "2026 compared with the years before"]),
    ("2.1", ["Method"]),
    ("2.2", ["What the wind, the rain and the warmth of the air", "tell us in the Review of 2026"]),
    (
        "3",
        [
            "How often the warmth of the air, the weight of the",
            "rain and the force of the wind have to be read before",
            "anybody can say that a month was unusual",
        ],
    ),
    ("3.1", ["The readings that nobody could explain, and what", "was done about them"]),
]
# It pushes each section onto a page of its own, so a number that belongs to another line is wrong.
FILLER = "These words only take room.\n\n" * 30
# The width of the columns for the section's number and the page's number, in points.
BEFORE_TITLE, BEHIND_TITLE = 11 / POINT, 12 / POINT


def title_lines(pdf, number):
    """Return the lines of each title in the contents on a page, without the numbers beside them, and the room above and
    below them in points."""
    page = PdfReader(str(pdf)).pages[number - 1]
    height = float(page.mediabox.height)
    with pdfplumber.open(str(pdf)) as document:
        for note in page["/Annots"]:
            left, lower, right, upper = (float(value) for value in note.get_object()["/Rect"])
            column = (left + BEFORE_TITLE - 1, height - upper, right - BEHIND_TITLE, height - lower)
            lines = document.pages[number - 1].crop(column).extract_text_lines()
            yield [line["text"] for line in lines], (lines[0]["top"] - column[1], column[3] - lines[-1]["bottom"])


def test_a_title_of_several_lines_in_the_contents_keeps_its_number_and_its_room(tmp_path):
    pages = {"index.md": "# A station\n\n```{toctree}\n:hidden:\n:numbered:\n\nchapter1\nchapter2\nchapter3\n```\n"}
    for number, lines in ENTRIES:
        title = " ".join(lines)
        if "." in number:
            pages[f"chapter{number.partition('.')[0]}.md"] += f"{FILLER}## {title}\n\nWords.\n\n"
        else:
            pages[f"chapter{number}.md"] = f"# {title}\n\n"
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build")
    marks = {mark.title.replace("\xa0", " "): mark.page for mark in outline(document.pdf)}
    headings = [f"{number} {' '.join(lines)}" for number, lines in ENTRIES]
    assert len({marks[heading] for heading in headings}) == len(ENTRIES)
    printed = list(title_lines(document.pdf, marks["Contents"]))
    assert [lines for lines, _ in printed] == [lines for _, lines in ENTRIES]
    links = numbers.links_of(document.pdf)
    listed = [link["words"] for link in links if link["page"] == marks["Contents"]]
    assert listed == [f"{heading} {marks[heading]}" for heading in headings]
    # Those of the chapters have larger letters than those of the sections. A link has whole pixels, which are 0.75 pt.
    for deep in (False, True):
        rooms = [room for (number, _), (_, room) in zip(ENTRIES, printed, strict=True) if ("." in number) == deep]
        assert rooms == [pytest.approx(rooms[0], abs=1)] * len(rooms)


# Each title of a chapter in Markdown, with its words in the contents, in the bookmarks and at the head of the pages.
TITLES = [
    ("Run <python> here", "Run here"),
    ("Chapter `two` of *it*", "Chapter two of it"),
    ("{abbr}`LIFO (last in, first out)` stacks", "LIFO (last in, first out) stacks"),
    ("Before<br>behind", "Before behind"),
]


def test_a_title_has_the_same_words_everywhere(tmp_path):
    names = [f"chapter{number}" for number in range(1, len(TITLES) + 1)]
    pages = {"index.md": "# A guide\n\n```{toctree}\n:hidden:\n\n" + "\n".join(names) + "\n```\n"}
    pages |= {f"{name}.md": f"# {title}\n\n{FILLER * 2}The last words.\n" for name, (title, _) in zip(names, TITLES, strict=True)}
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build", "book_odt=1", strict=False)
    # The page shows nothing where the tag stands, so the build has to say it.
    said = [line for line in document.log.splitlines() if "WARNING" in line]
    assert len(said) == 1, said
    assert "chapter1.md:1: WARNING: The browser takes <python> for a tag" in said[0]
    titles = [f"{number} {words}" for number, (_, words) in enumerate(TITLES, 1)]
    marks = {mark.title.replace("\xa0", " "): mark.page for mark in outline(document.pdf) if mark.page > 1}
    assert list(marks) == ["Contents", *titles]
    listed = [link["words"] for link in numbers.links_of(document.pdf) if link["page"] == marks["Contents"]]
    assert listed == [f"{title} {marks[title]}" for title in titles]
    with pdfplumber.open(str(document.pdf)) as pdf:
        for title in titles:
            following = pdf.pages[marks[title]]
            head = following.crop((0, 0, following.width, FORMS["book"].text_area()[1] - EDGE)).extract_text()
            assert head.split() == title.split()
    assert [" ".join(line.split()[:-1]) for line in Odt(document).contents] == titles


@pytest.mark.parametrize("level", [1, 2])
def test_a_rubric_that_is_a_heading_has_a_bookmark_and_no_line_in_the_contents(tmp_path, level):
    """One of the first level is a heading within its chapter too, since only a chapter's title begins a page."""
    rubric = f"```{{rubric}} Aside\n:heading-level: {level}\n```\n\n"
    pages = {
        "index.md": "# A guide\n\n```{toctree}\n:hidden:\n\none\n```\n",
        "one.md": f"# One\n\nWords.\n\n{rubric}{FILLER}## A section\n\nWords.\n",
    }
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build", "book_odt=1")
    marks = [(mark.depth, mark.title.replace("\xa0", " ")) for mark in outline(document.pdf)]
    assert marks == [(0, "A guide"), (0, "Contents"), (0, "1 One"), (1, "Aside"), (1, "1.1 A section")]
    assert [" ".join(line.split()[:-1]) for line in Odt(document).contents] == ["1 One", "1.1 A section"]
