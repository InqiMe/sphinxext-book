"""Read the printed review for the rules on where code, boxes and headings stand in a report."""

import pdfplumber
import pytest
from conftest import print_pages, write_project
from odt_checks import Odt
from pdf_checks import boxes_of

from sphinxext.book.forms import FORMS, POINT
from sphinxext.book.printing import outline

BLUE, AMBER = "note", "warning"


@pytest.fixture(scope="module", params=["printed_review", "odt_of_review"], ids=["pdf", "odt"])
def printed(request):
    """Return the review with its PDF, and with the print of its ODT in place of that."""
    return request.getfixturevalue(request.param)


@pytest.fixture(scope="module")
def lines(printed):
    """Return the lines of each page, without its foot."""
    with pdfplumber.open(str(printed.pdf)) as pdf:
        return [page.extract_text().splitlines()[:-1] for page in pdf.pages]


@pytest.fixture
def page_with(lines):
    """Return a function that finds the one page on which a line holds some words."""

    def find(words):
        (page,) = [number for number, page in enumerate(lines, 1) if any(words in line for line in page)]
        return page

    return find


def test_a_listing_just_below_a_pages_length_stands_on_one_page(page_with):
    sentence = page_with("It asks the module about each pair")
    first, last = page_with('"""Ask the module about every pair'), page_with('if __name__ == "__main__"')
    # The sentence has no room beside it, since the listing alone fills a page.
    assert first == last == sentence + 1


def test_a_short_listing_stands_with_the_sentence_before_it(page_with):
    filler = page_with("10 to 19: refused")
    assert page_with("in the end it prints") == filler + 1
    assert page_with("210 bookings") == page_with("27,510 right") == filler + 1


@pytest.mark.parametrize(
    ("before", "heading"),
    [
        ("then somebody has to look at each new booking", "How to try it again"),
        ("It needs less than a second", "The program that tried all pairs"),
    ],
)
def test_a_heading_with_page_break_begins_a_page(lines, page_with, before, heading):
    page = page_with(before)
    assert lines[page][0] == heading


def test_a_listing_inside_a_list_stands_between_its_sentences(printed, page_with):
    page = page_with("Ask for one booking by hand")
    with pdfplumber.open(str(printed.pdf)) as pdf:
        words = pdf.pages[page - 1].extract_text_lines()
        rules = [rule for rule in [*pdf.pages[page - 1].rects, *pdf.pages[page - 1].lines] if rule["height"] < 1 and rule["width"] > 100]
    item, first, last, after = (next(line for line in words if line["text"].startswith(begin)) for begin in ("2.", "from ", "accept(", "It says"))
    # The listing stands in the column of its item, between two rules like every other one.
    assert item["x0"] < first["x0"] < last["x0"] + 1
    assert [rule for rule in rules if item["bottom"] < rule["top"] < first["top"]]
    assert [rule for rule in rules if last["bottom"] - 1 < rule["top"] < after["top"]]
    left, right = (edge for edge in FORMS["report"].column_area())
    # LibreOffice gets some more room, because it sets the same text a little wider.
    assert all(left < rule["x0"] and rule["x1"] < right + 3 for rule in rules)


def test_both_boxes_can_be_read_and_look_alike(printed):
    boxes = {box.words.split()[0].lower(): box for box in boxes_of(printed.pdf)}
    assert set(boxes) == {BLUE, AMBER}
    for box in boxes.values():
        # The bars don't have to be read, but a reader has to see them.
        assert box.least_contrast >= 7
        assert box.bar_contrast >= 3
        assert box.left == pytest.approx(box.right)
        assert box.left * POINT > 0.8
    assert boxes[BLUE].left == pytest.approx(boxes[AMBER].left)
    red, _, blue = boxes[BLUE].bar
    assert blue > red
    red, _, blue = boxes[AMBER].bar
    assert red > blue


def test_a_verdict_before_the_first_heading_stands_below_the_title(lines, printed):
    with pdfplumber.open(str(printed.pdf)) as pdf:
        (line,) = [line for line in pdf.pages[0].extract_text_lines() if line["text"].startswith("Yes, it can.")]
    # It is a part of the text, so it keeps to the column.
    assert line["x1"] < FORMS["report"].column_area()[1] + 1
    text = [line for page in lines for line in page]
    title, verdict, first = (
        next(number for number, line in enumerate(text) if line.startswith(words))
        for words in ("Review of the check", "Yes, it can.", "Table 1 The findings")
    )
    assert title < verdict < first


@pytest.mark.parametrize(
    ("page", "headings"),
    [
        ("```{toctree}\nlater\n```", [(0, "A start"), (0, "1 Later")]),
        ("Words.\n\n# A second one\n\nMore.[^one]\n\n## Its part\n\n[^one]: Behind.", [(0, "A start"), (1, "A second one"), (2, "Its part")]),
    ],
    ids=["nothing-but-a-toctree", "two-headings-of-the-highest-level"],
)
def test_a_start_page_may_be_of_any_kind(tmp_path, page, headings):
    pages = {"index.md": f"# A start\n\n{page}\n"}
    if "toctree" in page:
        pages["later.md"] = "# Later\n\nText.\n"
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build")
    assert [(mark.depth, mark.title.replace("\xa0", " ")) for mark in outline(document.pdf)] == headings


def test_a_glossary_and_an_index_may_begin_at_the_head_of_a_page(tmp_path):
    """A report goes on without a new page, so the length of its text decides whether one of its parts begins there."""
    at_head = set()
    for length in (35, 36, 37):
        pages = {
            "conf.py": 'book_parts = {"glossary": "glossary", "index": "genindex"}\n',
            "index.md": "# A report\n\nWords.\n\n```{toctree}\n:hidden:\n\none\nglossary\n```\n",
            "one.md": "# One\n\n" + "These words only take room.\n\n" * length,
            "glossary.md": "# Glossary\n\n```{glossary}\nbucket\n  Holds water.\n```\n",
        }
        folder = tmp_path / str(length)
        document = print_pages(write_project(folder / "pages", pages), folder / "build", "book_odt=1")
        marks = [mark for mark in outline(document.pdf) if mark.title in ("Glossary", "Index")]
        assert len(marks) == 2
        # A heading has some room above its letters.
        at_head |= {mark.title for mark in marks if mark.top * POINT < FORMS["report"].margins[0] + 6}
        # LibreOffice fills in its own index where the page has ours.
        assert [line.partition(",")[0] for line in Odt(document).index] == ["B", "bucket"]
    assert at_head == {"Glossary", "Index"}
