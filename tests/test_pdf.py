"""Read the printed documents as somebody who has nothing else than the PDF."""

import pickle
import re

import pdfplumber
import pytest
from conftest import build, print_pages, write_project
from docutils import nodes
from pdf_checks import binding_faults, box_faults, heading_faults, languages, pale_or_small_letters, tags
from source_words import losses_of, pages_of, text_of
from sphinx import addnodes

from sphinxext.book import numbers
from sphinxext.book.forms import FORMS, POINT
from sphinxext.book.printing import outline

REVIEW = [
    (0, "Review of the check for double bookings"),
    (0, "Contents"),
    (1, "The findings"),
    (1, "What was reviewed"),
    (1, "The findings one by one"),
    (2, "1. Two groups get the same room (critical)"),
    (2, "2. The kitchen blocks the hall (important)"),
    (2, "3. No group can follow another (important)"),
    (2, "4. A booking may end before it begins (minor)"),
    (1, "The change"),
    (1, "What was not checked"),
    (1, "How to try it again"),
    (1, "The program that tried all pairs"),
    (1, "What came out"),
]
CHAPTERS = ["1 Your first reading", "2 How the station measures", "3 The interface", "4 Raw sums of 2025"]
BOOK = [
    (0, "Garden station"),
    (0, "Contents"),
    (0, "Preface"),
    (0, CHAPTERS[0]),
    (1, "1.1 Read the box"),
    (1, "1.2 Keep what you read"),
    (0, CHAPTERS[1]),
    (1, "2.1 The air"),
    (1, "2.2 The rain"),
    (1, "2.3 The soil"),
    (1, "2.4 What the board does with a voltage"),
    (2, "Why sixteen"),
    (2, "Why it leaves some out"),
    (2, "What a mark means"),
    (2, "When to change the battery"),
    (0, CHAPTERS[2]),
    (0, CHAPTERS[3]),
    (1, "4.1 Season by season"),
    (0, "Glossary"),
    (0, "Index"),
    (0, "Quick reference"),
    (1, "The marks"),
    (1, "The calls"),
]
FIXTURES = {"report": "printed_review", "book": "printed_book", "bound-book": "printed_bound_book"}


@pytest.fixture(params=FIXTURES)
def printed(request):
    """Return a printed document with its form."""
    return request.getfixturevalue(FIXTURES[request.param]), FORMS[request.param]


def test_every_page_number_leads_to_its_target(printed):
    document, _ = printed
    named = [link for link in numbers.links_of(document.pdf) if "(page " in link["words"]]
    wrong = [link for link in named if int(re.search(r"\(page (\d+)", link["words"])[1]) != link["leads"]]
    assert not wrong
    trees = pages_of(document).values()
    # Sphinx reads a link within a page at once, and leaves one to another page for later.
    references = [node for tree in trees for node in tree.findall(nodes.reference) if "refid" in node]
    elsewhere = [node for tree in trees for node in tree.findall(addnodes.pending_xref)]
    # A term has its note beside it, and a name of Python's own library stands in no page of the book.
    references += [node for node in elsewhere if node["reftype"] != "term" and node.get("refdomain") != "py"]
    assert references
    assert len(named) == len(references)


@pytest.mark.parametrize("form", ["book", "bound-book"])
def test_every_number_of_the_contents_and_of_the_index_leads_to_its_page(request, form):
    document = request.getfixturevalue(FIXTURES[form])
    pages = {mark.title: mark.page for mark in outline(document.pdf)}
    links = numbers.links_of(document.pdf)
    listed = [link["words"].rpartition(" ") for link in links if link["page"] == pages["Contents"]]
    # The contents list the parts and the sections of the chapters, and nothing below them.
    chapters = [title for depth, title in BOOK[2:] if depth < 2 and title not in ("The marks", "The calls")]
    assert [(title, int(page)) for title, _, page in listed] == [(title, pages[title]) for title in chapters]

    index = [link for link in links if pages["Index"] <= link["page"] < pages["Quick reference"]]
    assert all(int(link["words"]) == link["leads"] for link in index)
    entries = {link["description"].rpartition(",")[0] for link in index}
    assert {"threshold", "place, wettest", "capacitor", "Station (class in garden)"} <= entries


def test_nothing_overlaps_and_every_heading_keeps_its_text(printed):
    document, form = printed
    crossing, rules = box_faults(document.pdf, form)
    alone, headings = heading_faults(document.pdf, form)
    assert rules
    assert headings
    assert crossing + alone == []


def test_a_note_stands_on_the_page_of_its_term(printed):
    """A browser lets a note begin the next page alone, where it has no room beside the last lines of a page."""
    document, form = printed
    found = 0
    trees = [pickle.loads(path.read_bytes()) for path in (document.folder / "doctrees").glob("*.doctree")]
    terms = {term.astext().split()[0] for tree in trees for term in tree.findall(nodes.term)}
    with pdfplumber.open(str(document.pdf)) as pdf:
        for page in pdf.pages:
            left, right = form.column_area(page.page_number)
            words = page.extract_words(extra_attrs=["fontname"])
            # A term is in italics at its first use, and it is the strong word above its note, which begins 8 mm beside the
            # text or, on a left page, 56 mm before it.
            used = " ".join(word["text"].strip(".,") for word in words if word["fontname"].endswith("-It"))
            for word in words:
                beside = min(abs(word["x0"] - right - 8 / POINT), abs(word["x0"] - left + 56 / POINT)) < 1
                if beside and word["fontname"].endswith("SourceSans3-Semibold") and word["text"] in terms:
                    found += 1
                    assert word["text"] in used, f"page {page.page_number}: {word['text']!r} is explained and not used"
    assert found


def test_no_word_is_lost_and_code_copies(printed):
    document, form = printed
    losses = losses_of(document)
    assert losses.seen["words"]
    assert losses.seen["lines of code"]
    assert not losses.words
    assert losses.lines_of_code == losses.groups == []
    assert bool(losses.seen["groups"]) == form.covers


def test_a_screen_reader_finds_its_way(printed):
    document, form = printed
    names, descriptions, missing = tags(document.pdf, form)
    assert missing == []
    assert {"H1", "H2", "P", "Table", "TH", "Link", "Figure", "L"} <= set(names)
    images = [node["alt"] for tree in pages_of(document).values() for node in tree.findall(nodes.image)]
    assert images
    assert sorted(images) == sorted(text for text in descriptions if not text.startswith("A code to scan"))
    codes = [text for text in descriptions if text.startswith("A code to scan")]
    assert codes == (["A code to scan. It leads to https://docs.example.org/garden-station/"] if form.covers else [])
    assert [(mark.depth, mark.title) for mark in outline(document.pdf)] == (BOOK if form.covers else REVIEW)


def test_a_bound_book_opens_each_chapter_on_a_right_page(printed_bound_book):
    faults, blank = binding_faults(printed_bound_book.pdf, FORMS["bound-book"], CHAPTERS)
    assert faults == []
    opened = {mark.page for mark in outline(printed_bound_book.pdf) if mark.title in CHAPTERS}
    assert opened & {page + 1 for page in blank}


def test_every_letter_can_be_read(printed):
    document, _ = printed
    found, letters = pale_or_small_letters(document.pdf)
    assert letters
    assert found == []


# A small review with a reference, a drawing and a note, for tests that print it anew.
SMALL = {
    "index.md": "# A review\n\nTimes are full hours. See [the end](#the-end).\n\n```{image} rooms.svg\n:alt: Two rooms.\n```\n\n"
    "## The end\n\nIt is an {term}`important` one.\n",
    "terms.md": "---\norphan: true\n---\n\n# Terms\n\n```{glossary}\nimportant\n  It hinders people.\n```\n",
    "rooms.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="20mm" viewBox="0 0 60 20" font-size="4">'
    '<text x="5" y="10">kitchen</text></svg>',
}


def test_the_language_of_the_text_and_of_a_passage_is_marked(tmp_path):
    pages = {**SMALL, "index.md": SMALL["index.md"] + "\n```{rst-class} language-fr\nLa salle est libre.\n```\n"}
    source = write_project(tmp_path / "review", pages)
    # The text isn't English here, because Chromium names English by itself where a page names no language.
    assert languages(print_pages(source, tmp_path / "build", "language=de").pdf) == {"de", "fr"}


def test_a_wrong_number_stops_the_build(tmp_path):
    change = """
import re

from sphinxext.book import parts

write_pages = parts.write_pages


def write_one_wrong_page(text, pages):
    return re.sub(r"(<span class=.page-of.[^>]*>)(\\d+)", lambda n: f"{n[1]}{int(n[2]) + 1}", write_pages(text, pages), count=1)


parts.write_pages = write_one_wrong_page
"""
    done = build(write_project(tmp_path / "review", {**SMALL, "conf.py": change}), tmp_path / "build")
    assert done.returncode == 2
    assert "index.md:3: The PDF says page 2 for 'The end', which stands on page 1." in done.stderr
    assert list(tmp_path.rglob("*.pdf")) == []


def test_the_files_have_their_names_whatever_the_project_is_called(tmp_path):
    pages = {("book.md" if name == "index.md" else name): text for name, text in SMALL.items()}
    source = write_project(tmp_path / "Prüfung 1", pages)
    document = print_pages(source, tmp_path / "Gedrucktes für später", "root_doc=book", "project=A/B Prüfung", "book_odt=1")
    assert document.pdf.name == "A-B Prüfung.pdf"
    assert document.odt.name == "A-B Prüfung.odt"
    assert document.page.is_file()


def test_a_second_build_equals_a_fresh_one(tmp_path):
    before = {
        **SMALL,
        "index.md": f"{SMALL['index.md']}\n```{{toctree}}\n:hidden:\n\nlater\n```\n",
        "later.md": "# A page that goes\n\nIt stands here at first.\n",
    }
    source = write_project(tmp_path / "review", before)
    first = print_pages(source, tmp_path / "again")
    assert "It stands here at first" in text_of(first)

    after = {
        "index.md": SMALL["index.md"].replace("full hours", "full {term}`hours <hour>`"),
        "rooms.svg": SMALL["rooms.svg"].replace("kitchen", "cellar"),
        "terms.md": SMALL["terms.md"].replace("important\n", "hour\n  Sixty minutes.\n\nimportant\n"),
    }
    write_project(source, after)
    (source / "later.md").rename(tmp_path / "later.md")
    # A setting that changes is no reason to read the pages again, and it still has to show.
    again, fresh = (print_pages(source, tmp_path / name, "book_subtitle=Read once more") for name in ("again", "fresh"))
    assert "Read once more" in text_of(fresh)
    assert "Sixty minutes" in text_of(fresh)
    assert "cellar" in text_of(fresh)
    assert text_of(again) == text_of(fresh)


