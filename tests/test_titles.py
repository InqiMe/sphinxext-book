"""Cross every markup and every changed character that a title can hold with every place whose words the package reads.

The package carries the words of a title to the contents, the bookmarks, the heads of the pages and the index, and it looks
for them on the page. Each side reads them from somewhere else, so any markup can make the two differ.
"""

import re

import pdfplumber
import pytest
from conftest import build, grey_picture, print_odt, print_pages, write_project
from odt_checks import Odt, plain, q

from sphinxext.book import numbers
from sphinxext.book.forms import FORMS
from sphinxext.book.printing import EDGE, outline

# Each markup in a title, the words that every list of titles has for it, and those on the page where they differ. "{w}" is a
# word that stands in this title alone. Mathematics is missing, because each formula stops the build with a message of its own.
MARKUP = {
    "code": ("Of `{w}` here", "Of {w} here", None),
    "letters": ("Of *{w}* and **strong** and ***both***", "Of {w} and strong and both", None),
    "abbreviation": ("{{abbr}}`{w} (long {w})` behind", "{w} (long {w}) behind", None),
    "link-start": ("[{w}](target.md) goes on", "{w} goes on", None),
    "link-middle": ("Before [{w}](target.md) behind", "Before {w} behind", None),
    "link-end": ("Before [{w}](target.md)", "Before {w}", None),
    "link-web": ("Before [{w}](https://example.org/{w}) behind", "Before {w} behind", None),
    "term": ("Before {{term}}`{w} <bucket>` behind", "Before {w} behind", None),
    "reference": ("Before {{ref}}`{w} <target>` and {{doc}}`the page <target>` behind", "Before {w} and the page behind", None),
    "tag": ("Run <python> {w}", "Run {w}", None),
    "break": ("Before<br>{w}", "Before {w}", None),
    "html": ("Before <b>{w}</b> behind", "Before {w} behind", None),
    "footnote": ("Before {w}[^note] behind", "Before {w} behind", "Before {w}[1] behind"),
    "picture": ("Before {w} ![A square.](small.png) behind", "Before {w} A square. behind", "Before {w} behind"),
    "raised": ("H{{sub}}`2`O{{sup}}`3` {w}", "H2O3 {w}", None),
    "keys": ("{{kbd}}`Ctrl+{w}` in {{file}}`/usr/{{name}}/lib` and {{samp}}`print({{it}})`", "Ctrl+{w} in /usr/name/lib and print(it)", None),
    "roles": (
        "{{guilabel}}`&Save` {{menuselection}}`Go --> On` {{command}}`make` {{dfn}}`thing` {{program}}`tool` {{manpage}}`ls(1)` {{pep}}`8` {{rfc}}`1149` {w}",
        "Save Go \u2023 On make thing tool ls(1) PEP 8 RFC 1149 {w}",
        None,
    ),
    "index": ("Before {{index}}`{w}` behind", "Before {w} behind", None),
    "apostrophe": ("Don't {w}", "Don\u2019t {w}", None),
    "quotes": ("\"Double {w}\" and 'single'", "\u201cDouble {w}\u201d and \u2018single\u2019", None),
    "dashes": ("Short -- long --- {w}...", "Short \u2013 long \u2014 {w}\u2026", None),
    "signs": ("This & that < {w} > none", "This & that < {w} > none", None),
    "space": ("Never\u00a0parted {w}", "Never parted {w}", None),
    "umlaut": ("Grüße {w}", "Grüße {w}", None),
    "coloured": ("Yes ✅ {w}", "Yes ✓ {w}", None),
    "escaped": ("A \\*star\\* {w}", "A *star* {w}", None),
}
# The title of the document has those that differ in kind, and a book has room for some of them on its cover.
IN_TITLE = {
    "book": ["code", "abbreviation", "tag", "footnote", "apostrophe", "quotes"],
    "report": ["code", "abbreviation", "link-middle", "tag", "break", "footnote", "picture", "apostrophe", "quotes", "dashes", "signs", "space", "coloured"],
}
PLACES = ("chapter", "section", "rubric", "caption", "term")
FILLER = "These words only take room.\n\n"


def titles_of(name, place):
    """Return the source of a title, its words in the lists, and its words on the page."""
    source, listed, shown = MARKUP[name]
    word = place + name.replace("-", "") if place != "title" else f"t{list(MARKUP).index(name)}"
    return tuple(" ".join(words.format(w=word).split(" ")) for words in (source, listed, shown or listed))


def write_pages(form):
    names = [f"page-{name}" for name in MARKUP]
    title = " ".join(titles_of(name, "title")[0] for name in IN_TITLE[form])
    pages = {
        "conf.py": 'book_parts = {"glossary": "glossary", "index": "genindex"}\n',
        "index.md": f"# {title}\n\nThe first words.\n\n[^note]: Of the title.\n\n```{{toctree}}\n:hidden:\n\n" + "\n".join([*names, "target", "glossary"]) + "\n```\n",
        "target.md": "(target)=\n\n# The target\n\nWords.\n",
        "small.png": grey_picture(20, 20),
    }
    terms = "~~~{glossary}\nbucket\n  Holds water.\n\n"
    for name in MARKUP:
        chapter, section, rubric, caption, term = (titles_of(name, place)[0] for place in PLACES)
        pages[f"page-{name}.md"] = (
            f"# {chapter}\n\n{FILLER * 26}## {section}\n\n{FILLER}~~~{{rubric}} {rubric}\n:heading-level: 3\n~~~\n\n{FILLER}"
            f"~~~{{figure}} small.png\n\n{caption}\n~~~\n" + ("\n[^note]: Of a chapter.\n" if name == "footnote" else "")
        )
        terms += f"{term}\n  Explained.\n\n"
    pages["glossary.md"] = f"# Glossary\n\n{terms}~~~\n\n[^note]: Of a term.\n"
    return pages


def squeezed(text):
    """Return a text without its spaces. A quotation mark can share its glyph with a letter, and pdfplumber gives the letter."""
    return re.sub(r"\s", "", text).translate({0x2BB: "\u2018", 0x2BC: "\u2019"})


class Read:
    """The words of a print at each place that lists titles."""

    def __init__(self, document, form):
        self.document = document
        self.marks = outline(document.pdf)
        with pdfplumber.open(str(document.pdf)) as pdf:
            pages = [squeezed("".join(letter["text"] for letter in page.chars)) for page in pdf.pages]
            top = FORMS[form].text_area()[1] - EDGE
            self.heads = [squeezed(page.crop((0, 0, page.width, top)).extract_text()) for page in pdf.pages]
        # A link in a caption names its page behind its words.
        self.pdf = re.sub(r"\(page\d+\)", "", "".join(pages))
        begin, end = (next(number for number, mark in enumerate(self.marks) if words in mark.title) for words in ("Contents", "chaptercode"))
        links = numbers.links_of(document.pdf)
        self.contents = [squeezed(link["words"]) for link in links if self.marks[begin].page <= link["page"] <= self.marks[end].page and link["words"][0].isdigit()]
        self.index = pages[self.marks[-1].page - 1 :]
        odt = Odt(document)
        self.odt = re.sub(r"\(page\d+\)", "", squeezed(plain(odt.body, (q("svg:title"),))))
        self.odt_contents = [squeezed(line) for line in odt.contents]


@pytest.fixture(scope="module", params=["book", "report"])
def read(request, tmp_path_factory):
    folder = tmp_path_factory.mktemp(f"titles-{request.param}")
    source = write_project(folder / "pages", write_pages(request.param), form=request.param)
    return request.param, Read(print_pages(source, folder / "build", "book_odt=1", strict=False), request.param)


def missing(place, found):
    """Return the markups whose title at a place isn't in some texts, with the words that were looked for."""
    return {name: words for name in MARKUP for words in [titles_of(name, place)[1]] if not any(squeezed(words) in text for text in found)}


@pytest.mark.parametrize("place", PLACES)
def test_every_title_stands_on_the_page_in_both_files(read, place):
    _, one = read
    wanted = {name: squeezed(titles_of(name, place)[2]) for name in MARKUP}
    assert {name: words for name, words in wanted.items() if words not in one.pdf} == {}
    assert {name: words for name, words in wanted.items() if words not in one.odt} == {}


@pytest.mark.parametrize("place", ["chapter", "section"])
def test_every_title_stands_in_the_contents_of_both_files(read, place):
    _, one = read
    assert missing(place, one.contents) == {}
    # LibreOffice fills in its own contents, with the mark of a footnote and without a picture.
    wanted = {name: squeezed(titles_of(name, place)[2]) for name in MARKUP}
    assert {name: words for name, words in wanted.items() if not any(words in line for line in one.odt_contents)} == {}


@pytest.mark.parametrize("place", ["chapter", "section", "rubric"])
def test_every_title_is_a_bookmark(read, place):
    _, one = read
    titles = [mark.title.replace("\xa0", " ") for mark in one.marks]
    assert [name for name in MARKUP if not any(title.endswith(titles_of(name, place)[1].replace("\xa0", " ")) for title in titles)] == []


def test_every_chapter_names_itself_at_the_head_of_its_second_page(read):
    form, one = read
    if form == "report":
        pytest.skip("A report has no heads.")
    pages = {name: next(mark.page for mark in one.marks if f"chapter{name.replace('-', '')}" in mark.title) for name in MARKUP}
    assert {name: one.heads[page] for name, page in pages.items() if squeezed(titles_of(name, "chapter")[1]) not in one.heads[page]} == {}


def test_every_term_stands_in_the_index(read):
    _, one = read
    # The page of the glossary explains an abbreviation, and its entry is the term itself.
    index = "".join(one.index)
    assert "termabbreviationbehind" in index
    assert {name: words for name, words in missing("term", [index]).items() if name != "abbreviation"} == {}


def test_the_title_of_the_document_is_the_same_everywhere(read):
    form, one = read
    title = squeezed(" ".join(titles_of(name, "title")[1] for name in IN_TITLE[form]))
    assert squeezed(one.marks[0].title) == title
    # A book has it on both covers.
    assert one.pdf.count(title) == {"book": 2, "report": 1}[form]
    assert title in one.odt


def test_what_a_title_cannot_show_gives_a_warning(read):
    form, one = read
    said = [re.sub("^.*/pages/", "", line) for line in one.document.log.splitlines() if "WARNING" in line]
    tags = [line for line in said if "<python>" in line]
    assert {"index.md:1", "page-tag.md:1"} <= {line.partition(": WARNING")[0] for line in tags}
    # The chapter, the section, the rubric and the caption, and the term, whose line MyST counts from the beginning of its glossary.
    assert [line.partition(":")[0] for line in tags] == ["index.md", *["page-tag.md"] * 4, "glossary.md"]
    signs = [line for line in said if "The sign ✅" in line]
    assert len(signs) == 1
    marks = [line.partition(", so")[0] for line in said if line not in tags + signs]
    assert marks == [
        "index.md:1: WARNING: The title of the document contains the mark of a footnote",
        "index.md:1: WARNING: The title of the document contains a picture",
    ][: len({"footnote", "picture"} & set(IN_TITLE[form]))]


def test_code_in_a_heading_is_as_large_as_the_heading(read):
    form, one = read
    with pdfplumber.open(str(one.document.pdf)) as pdf:
        letters = [letter for page in pdf.pages for letter in page.chars]
    text = "".join(letter["text"][0] for letter in letters)
    # The contents and the heads of the pages show the words without code.
    for word, size in (("chaptercode", 27 if form == "book" else 16), ("sectioncode", 13.5)):
        sizes = {round(letters[found.start()]["size"] / size, 2) for found in re.finditer(word, text) if "Iosevka" in letters[found.start()]["fontname"]}
        assert sizes == {0.95}
        assert f"Source_20_Text_20_{round(size * 0.95, 1):g}" in Odt(one.document).archive.read("styles.xml").decode()


def test_a_formula_in_the_title_of_a_book_stops_the_build(tmp_path):
    """The title leaves the text for the cover, and the raw code would stand there."""
    done = build(write_project(tmp_path / "pages", {"index.md": "# Of {math}`x^2`\n\nWords.\n"}, form="book"), tmp_path / "build")
    assert done.returncode == 2
    assert "index.md:1: The formula 'x^2' would be printed as its raw code." in done.stderr


def test_a_title_of_two_lines_stays_on_the_back_cover_of_the_odt(read, tmp_path):
    form, one = read
    if form == "report":
        pytest.skip("A report has no covers.")
    with pdfplumber.open(str(print_odt(one.document, tmp_path).pdf)) as pdf:
        assert squeezed(pdf.pages[-1].extract_text()) == squeezed(one.marks[0].title)


def test_a_term_with_a_bracket_is_no_name_of_a_function_in_the_index(read):
    _, one = read
    with pdfplumber.open(str(one.document.pdf)) as pdf:
        faces = {word["fontname"].partition("+")[2] for page in pdf.pages[one.marks[-1].page - 1 :] for word in page.extract_words(extra_attrs=["fontname"]) if word["text"].startswith("Ctrl")}
    # In a report the glossary ends on the same page, and there the keys are code.
    assert "SourceSans3-Regular" in faces
