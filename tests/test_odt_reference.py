"""Write the reference of a program as ODT, and read what a build says of words and pictures that the ODT would lose."""

import pdfplumber
import pytest
from conftest import build, grey_picture, print_odt, print_pages, write_project
from odt_checks import Odt, plain, q

from sphinxext.book.forms import POINT

REFERENCE = """A reference
===========

The lead.

.. |mark| image:: small.png
   :alt: Markpicture.

.. cpp:function:: template<typename T> std::vector<T> sorted(const T &first)

   Cppwords.

.. py:function:: read(path, mode)

   Pywords.

   :param path: Before |mark| behind.
   :param mode: Modewords.

      .. image:: small.png
         :alt: Fieldpicture.

   :Example:

      .. code-block:: python

         examplecode = 1

   :Values:

      ======== ========
      onecell  twocell
      ======== ========

.. parsed-literal::

   listed `linkedcode <https://example.org/code>`_ behindcode
"""


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    """Print the page. Return it, and the print of its ODT."""
    folder = tmp_path_factory.mktemp("reference")
    pages = {"index.rst": REFERENCE, "small.png": grey_picture(60, 60)}
    document = print_pages(write_project(folder / "pages", pages), folder / "build", "book_odt=1")
    return document, print_odt(document, folder)


def test_signatures_and_fields_have_the_words_of_the_pdf_in_its_order(reference):
    odt = Odt(reference[1])
    paragraphs = [plain(one, (q("draw:frame"),)).strip() for one in odt.body.iter(q("text:p"))]
    assert "template<typename T>\nstd::vector<T> sorted(const T &first)" in paragraphs
    fields = paragraphs[paragraphs.index("Pywords.") + 1 :]
    assert [words for words in fields if words] == [
        "Parameters\tpath – Before  behind.",
        "mode –",
        "Modewords.",
        "Example",
        "examplecode = 1",
        "Values",
        "onecell",
        "twocell",
        "listed linkedcode behindcode",
    ]
    assert [plain(one) for one in odt.body.iter(q("svg:title"))] == ["Markpicture.", "Fieldpicture."]


def test_the_blocks_of_a_field_stand_where_the_pdf_has_them(reference):
    places = []
    for document in reference:
        with pdfplumber.open(str(document.pdf)) as pdf:
            (page,) = pdf.pages
            words = {word["text"]: word["x0"] * POINT for word in page.extract_words()}
            # A line that is lower than its picture would cut it off.
            assert [round(picture["height"] / picture["width"], 1) for picture in page.images] == [1, 1]
        places.append([words[name] for name in ("Example", "examplecode", "onecell", "Modewords.")])
    assert places[1] == pytest.approx(places[0], abs=1.5)


def test_a_link_in_a_listing_leads_somewhere(reference):
    links = {plain(link): link.get(q("xlink:href")) for link in Odt(reference[1]).links}
    assert links == {"linkedcode": "https://example.org/code"}


# A fault of our own, which the `conf.py` of the project plants, and a page with raw HTML that the writer has no way to hold.
PLANTED = "from sphinxext.book.odt import writer\n\nwriter.Book.{} = lambda self, *_: {}\n"
OURS = "This is a fault of sphinxext-book and not of your pages, so please report it."


@pytest.mark.parametrize(
    ("planted", "page", "message"),
    [
        (PLANTED.format("_text", None), "Lostwords.", f"The ODT would lose the word 'Lostwords.', behind '1 January 2026'. {OURS}"),
        (PLANTED.format("picture", "''"), "![Lostpicture.](small.png)", f"The ODT would lose the picture that is described as 'Lostpicture.'. {OURS}"),
        ("", "<pre><div>onerow</div><div>otherrow</div></pre>", "The ODT would lose the word 'onerow', behind '1 January 2026'. Write raw HTML that stands there in another way, or leave out book_odt."),
        # The raw HTML around a paragraph doesn't make a fault in it one of the page.
        (PLANTED.format("_text", None), "<div>\n\nLostwords.\n\n</div>", f"The ODT would lose the word 'Lostwords.', behind '1 January 2026'. {OURS}"),
    ],
    ids=["words", "picture", "raw", "within-raw"],
)
def test_a_message_blames_raw_html_only_where_some_stands(tmp_path, planted, page, message):
    source = write_project(tmp_path / "pages", {"conf.py": planted, "index.md": f"# A page\n\n{page}\n", "small.png": grey_picture(20, 20)})
    done = build(source, tmp_path / "build", "book_odt=1", strict=False)
    assert done.returncode == 2, done.stderr
    said = [line.partition(": ")[2] for line in done.stderr.splitlines() if line.startswith("index.md:")]
    assert said == [message]
