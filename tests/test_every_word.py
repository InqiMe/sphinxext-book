"""Look for each marked word of a page that holds nearly every directive and role of Sphinx in the PDF and in the ODT.

The words come from the source of the page. So a word that both files lack is missed as well, which no comparison of the
two files can see.
"""

import re

import pdfplumber
import pytest
from conftest import DOCUMENTS, grey_picture, print_pages, write_project
from odt_checks import Odt, plain
from pdf_checks import tags

from sphinxext.book.forms import FORMS
from sphinxext.book.printing import outline

SOURCE = DOCUMENTS / "every-word"
SETTINGS = 'numfig = True\nshow_authors = True\nsuppress_warnings = ["book.download", "ref.keyword"]\n'


def marked_words():
    """Return the words of the source that have to be printed. Each of them ends in "qq"."""
    text = "\n".join(path.read_text(encoding="utf-8") for path in SOURCE.iterdir())
    return set(re.findall(r"[A-Za-z]+qq\b", text))


@pytest.fixture(scope="module")
def texts(tmp_path_factory):
    """Return the text of the PDF and that of the ODT, with the descriptions of the pictures and without any space."""
    folder = tmp_path_factory.mktemp("every-word")
    pages = {path.name: path.read_bytes().decode() for path in SOURCE.iterdir()}
    source = write_project(folder / "pages", {**pages, "conf.py": SETTINGS, "small.png": grey_picture(20, 20)})
    document = print_pages(source, folder / "build", "book_odt=1")
    with pdfplumber.open(str(document.pdf)) as pdf:
        printed = "".join(page.extract_text() for page in pdf.pages) + " ".join(tags(document.pdf, FORMS["report"])[1])
    return {"PDF": "".join(printed.split()), "ODT": "".join(plain(Odt(document).body).split())}


def test_no_marked_word_is_a_part_of_another_one():
    """Such a word would be found where only the other one stands."""
    words = marked_words()
    # A word that somebody takes out of the page would be missed by nobody else.
    assert len(words) == 272
    assert [(word, other) for word in words for other in words if word != other and word in other] == []


@pytest.mark.parametrize("file", ["PDF", "ODT"])
def test_each_marked_word_of_the_source_is_printed(texts, file):
    assert sorted(word for word in marked_words() if word not in texts[file]) == []


def test_an_abbreviation_is_explained_at_its_first_use_alone(tmp_path):
    """The title explains one that the text never does, and a hidden note none. A star in a signature has an explanation of
    Sphinx's, which is no code."""
    page = (
        "# {abbr}`CI (continuous integration)` for {abbr}`QA (quality assurance)`\n\nA {abbr}`FIFO (first in, first out)` queue.\n\n"
        "```{todo}\nAsk about {abbr}`QA (quality assurance)`.\n```\n\nThe {abbr}`FIFO (first in, first out)` queue of {abbr}`QA (quality assurance)`.\n\n"
        "One {abbr}`MS (mass spectrometry)` and one {abbr}`MS (multiple sclerosis)`.\n\n```{py:function} read(path, *, mode)\nReads.\n```\n"
    )
    document = print_pages(write_project(tmp_path / "pages", {"conf.py": 'extensions += ["sphinx.ext.todo"]\n', "index.md": page}), tmp_path / "build", "book_odt=1")
    with pdfplumber.open(str(document.pdf)) as pdf:
        printed = " ".join(pdf.pages[0].extract_text().split())
    written = " ".join(plain(paragraph) for paragraph in Odt(document).body)
    title = "CI (continuous integration) for QA"
    assert [mark.title for mark in outline(document.pdf)] == [title]
    for words in (title, "A FIFO (first in, first out) queue.", "The FIFO queue of QA (quality assurance).", "One MS (mass spectrometry) and one MS (multiple sclerosis).", "read(path, *, mode)"):
        assert (words, printed.count(words), written.count(words)) == (words, 1, 1)
