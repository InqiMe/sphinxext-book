"""Print small projects that hold what a report or a book may hold, and what the made-up documents don't."""

import http.server
import re
import threading
import time
from base64 import b64encode
from pathlib import Path

import pdfplumber
import pytest
from conftest import build, grey_picture, print_pages, write_project
from pdf_checks import heading_faults, tags
from pypdf import PdfReader

import sphinxext.book
from sphinxext.book import numbers
from sphinxext.book.drawings import fill_colour, markup_of
from sphinxext.book.forms import FORMS
from sphinxext.book.printing import EDGE, outline

DRAWING = '<svg xmlns="http://www.w3.org/2000/svg" {} width="60mm" height="20mm" viewBox="0 0 60 20" font-size="4">{}</svg>'
FILLER = "These words only take room.\n\n"


def test_ordinary_links_and_a_table_without_a_head_are_printed(tmp_path):
    row = "* - " + "\n  - ".join(["123,456"] * 10) + "\n"
    page = f"""# Links and numbers

The first is <https://example.org>, the second <https://example.org/Prüfung>, and the third
[https://example.org/a](https://www.example.org/a).

```{{list-table}}
{row * 3}```
"""
    document = print_pages(write_project(tmp_path / "pages", {"index.md": page}), tmp_path / "build")
    links = [link["address"] for link in numbers.links_of(document.pdf)]
    assert links == ["https://example.org/", "https://example.org/Pr%C3%BCfung", "https://www.example.org/a"]


def test_what_leads_out_of_the_pdf_leaves_its_words_and_a_warning(tmp_path):
    pages = {
        "conf.py": 'book_parts = {"index": "genindex"}\n',
        "index.md": "# A page\n\nTake {download}`the numbers <numbers.txt>` along.\n\nSee [the setup](setup.md) first.\n\n"
        "```{index} pair: air; warm\n```\n\n{index}`Warm air <warm air>` rises.\n",
        "numbers.txt": "1\n",
        "setup.md": "---\norphan: true\n---\n\n# The setup\n\nNobody prints this page.\n",
    }
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build")
    said = [line for line in done.stderr.splitlines() if "WARNING" in line]
    assert len(said) == 3, said
    for message, kind in (
        ("index.md:3: WARNING: numbers.txt is a file to download", "download"),
        ("index.md:5: WARNING: The link 'the setup' leads to a page that isn't printed", "link"),
        ("index.md:7: WARNING: The index leaves out 'air; warm'", "index"),
    ):
        assert [line for line in said if message in line and line.endswith(f"[book.{kind}]")], said
    (pdf,) = (tmp_path / "build" / "book").glob("*.pdf")
    # The one entry of the index is the only link that is left.
    assert [link["description"] for link in numbers.links_of(pdf)] == ["warm air, page 1"]
    with pdfplumber.open(str(pdf)) as document:
        text = document.pages[0].extract_text()
    assert "Take the numbers along." in text
    assert "See the setup first." in text


def test_what_a_website_has_beside_the_pages_gives_no_warning(tmp_path):
    """Sphinx's usual start page leads to its index and its search, and an extension links each function to its source."""
    line = "measure(" + "1 + " * 14 + "1)"
    pages = {
        "conf.py": "import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).parent))\n"
        'extensions += ["sphinx.ext.viewcode"]\n',
        "tool.py": 'def measure(room):\n    """Measure a room."""\n    return room\n',
        "index.md": "# A tool\n\n```{py:module} tool\n```\n\n```{py:function} measure(room)\nMeasure a room.\n```\n\n"
        # The second line fits the column alone, but not behind its number.
        f"```{{code-block}} python\n:linenos:\n\nshort = 1\n{line}\n```\n\n"
        "## Indices and tables\n\n- {ref}`genindex`\n- {ref}`modindex`\n- {ref}`search`\n",
    }
    assert 65 <= len(line) <= 67
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build")
    with pdfplumber.open(str(document.pdf)) as pdf:
        text = pdf.pages[0].extract_text()
    assert "1 short = 1\n2 measure(1" in text
    assert "Module Index" in text
    assert "[source]" not in text


@pytest.mark.parametrize(
    ("before", "encoding"),
    [
        ('<?xml version="1.0"?>\n<?xml-stylesheet href="a.css"?>\n<!-- No <svg> yet. -->\n', "utf-8-sig"),
        ('<?xml version="1.0" encoding="windows-1252"?>\n<!-- Übersicht -->', "windows-1252"),
        ('<?xml version="1.0" encoding="UTF-16"?>\n<!-- Übersicht -->', "utf-16"),
        # What stands in quotation marks ends nothing, neither the document type nor its list of entities.
        ('<!DOCTYPE svg [<!ENTITY end "]><svg>"> <!-- ]> -->]>\n', "utf-8"),
    ],
)
def test_the_markup_of_a_drawing_begins_with_its_first_element(tmp_path, before, encoding):
    drawing = DRAWING.format("", "<title>Übersicht</title>")
    (tmp_path / "a.svg").write_bytes((before + drawing).encode(encoding))
    assert markup_of(tmp_path / "a.svg") == drawing


def test_brackets_in_the_document_type_do_not_hold_the_build_up(tmp_path):
    """A search for the end of the document type could take twice as long for each further bracket."""
    drawing = DRAWING.format("", "")
    (tmp_path / "a.svg").write_text(f'<!DOCTYPE svg SYSTEM "{"][" * 26}[">{drawing}', encoding="utf-8")
    start = time.process_time()
    assert markup_of(tmp_path / "a.svg") == drawing
    assert time.process_time() - start < 2


def test_two_drawings_that_share_a_name_keep_their_looks(tmp_path):
    """A box without its style is black, and then the build stops at the words on it."""
    styled = (
        "<title id='t'>The drawing's own title</title><style>#g .box {{ fill: #ffffff }} #g text {{ fill: #000000 }}</style>"
        '<rect class="box" x="1" y="1" width="50" height="16"/><text x="5" y="10">{}</text>'
    )
    pages = {
        "index.md": "# A page\n\n```{image} a.svg\n:alt: First.\n```\n\n```{image} b.svg\n:alt: Second.\n```\n",
        "a.svg": DRAWING.format('id="g" aria-labelledby="t"', styled.format("one")),
        "b.svg": DRAWING.format('id="g" aria-labelledby="t"', styled.format("two")),
    }
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build")
    _, descriptions, _ = tags(document.pdf, FORMS["report"])
    assert sorted(descriptions) == ["First.", "Second."]


def test_every_heading_has_a_bookmark_however_deep_it_lies(tmp_path):
    """Each page below another one takes its headings a level deeper, and HTML knows six."""
    pages = {f"page{number}.md": f"# Page {number}\n\n```{{toctree}}\npage{number + 1}\n```\n" for number in range(1, 5)}
    levels = "".join(f"{'#' * level} Level {level}\n\nText.\n\n" for level in range(1, 7))
    pages |= {"index.md": "# A start\n\nWords.\n\n```{toctree}\npage1\n```\n", "page5.md": levels}
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build")
    levels = [f"Level {level}" for level in range(1, 7)]
    assert [mark.title for mark in outline(document.pdf)] == ["A start", "1 Page 1", "1.1 Page 2", "Page 3", "Page 4", *levels]


def drawings_page(names):
    """Return a page that shows several drawings in one paragraph."""
    return "# A page\n\nA sentence.\n\n" + "\n".join(f"![A drawing.]({name})" for name in names) + "\n"


def test_the_stylesheet_of_a_drawing_holds_for_that_drawing_alone(tmp_path):
    box = '<rect {} x="1" y="1" width="50" height="16"/>'
    outside = tmp_path / "outside.css"
    outside.write_text("p { display: none }\n", encoding="utf-8")
    drawn = {
        "red.svg": ("", "<style>.st0 { fill: #ff0000 }</style>" + box.format('class="st0"')),
        "blue.svg": ("", "<style><![CDATA[.st0 { fill: #0000ff }]]></style>" + box.format('class="st0"')),
        "by-element.svg": ("", "<style>svg { fill: #008000 }</style>" + box.format("")),
        "by-name.svg": ('id="own"', "<style>#own { fill: #800080 }</style>" + box.format("")),
        "by-root.svg": ("", "<style>:root { fill: #808000 }</style>" + box.format("")),
        "by-default.svg": ("", f'<style>@import url("{outside.as_uri()}");</style>' + box.format("")),
        # The quotation marks of a name may be of either kind.
        "used-grey.svg": ("", "<defs><rect id='r' width='9' height='9' fill='#777777'/></defs><use href='#r'/>"),
        "used-teal.svg": ("", "<defs><rect id='r' width='9' height='9' fill='#008080'/></defs><use href='#r'/>"),
    }
    pages = {name: DRAWING.format(*parts) for name, parts in drawn.items()}
    document = print_pages(write_project(tmp_path / "pages", {"index.md": drawings_page(drawn), **pages}), tmp_path / "build")
    with pdfplumber.open(str(document.pdf)) as pdf:
        boxes = [shape for page in pdf.pages for shape in page.rects if shape.get("tag") == "Figure"]
        colours = [bytes(fill_colour(box["non_stroking_color"])).hex() for box in boxes]
        assert "A sentence." in pdf.pages[0].extract_text()
    assert colours == ["ff0000", "0000ff", "008000", "800080", "808000", "000000", "777777", "008080"]


def test_a_drawing_may_have_a_typeface_of_its_own(tmp_path, listener):
    """One that lies in the drawing is used. One from the web isn't fetched, and a warning names the drawing."""
    web, asked = listener
    face = b64encode((Path(sphinxext.book.__file__).parent / "fonts" / "Iosevka-Bold.ttf").read_bytes()).decode()
    own = "<style>@font-face {{ font-family: {0}; src: url({1}); }} text {{ fill: #000000 }}</style>"
    own += '<text x="5" y="10" style="font-family: {0}">{0}</text>'
    pages = {
        "index.md": drawings_page(["inside.svg", "web.svg"]),
        "inside.svg": DRAWING.format("", own.format("within", f"data:font/ttf;base64,{face}")),
        "web.svg": DRAWING.format("", own.format("replaced", f"{web}/own.woff2")),
    }
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build")
    assert re.findall(r"WARNING: The drawing (\S+)", done.stderr) == ["web.svg"]
    assert asked == []
    (pdf,) = (tmp_path / "build" / "book").glob("*.pdf")
    with pdfplumber.open(str(pdf)) as document:
        faces = {word["text"]: word["fontname"] for word in document.pages[0].extract_words(extra_attrs=["fontname"])}
    assert "Iosevka-Bold" in faces["within"]
    assert "Iosevka-Bold" not in faces["replaced"]


@pytest.fixture
def listener():
    """Listen on this machine, and return the address with the list of what was asked for."""
    asked = []

    class Listener(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_error(404)

        def log_message(self, *_):
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Listener) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}", asked
        server.shutdown()




def test_a_large_picture_gets_as_small_as_its_place(tmp_path):
    """A photo has thousands of pixels, and a drawing that names no area of its own is cut where it gets smaller."""
    drawing = '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="200" font-size="40">{}</svg>'
    pages = {
        "index.md": """# A page

```{image} wide.png
:alt: One.
```

- An item with a picture:

  ```{image} wide.png
  :alt: Two.
  ```

[![Three.](wide.png)](https://example.org/)

Before the high one.

![Four.](high.png)

Behind the high one.

![Five.](no-area.svg)

![Six.](old.svg)
""",
        "wide.png": grey_picture(2000, 400),
        "high.png": grey_picture(400, 1600),
        "no-area.svg": drawing.format(2000, '<text x="20" y="100">begin</text><text x="1800" y="100">end</text>'),
        "old.svg": ('<?xml version="1.0" encoding="ISO-8859-1"?>\n' + drawing.format(400, '<text y="100">Grüße</text>')).encode("latin-1"),
    }
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build")
    left, top, _, bottom = FORMS["report"].text_area()
    right = FORMS["report"].column_area()[1]
    with pdfplumber.open(str(document.pdf)) as pdf:
        pictures = [picture for page in pdf.pages for picture in page.images]
        words = {word["text"]: word for page in pdf.pages for word in page.extract_words()}
        # No page is left empty before the high picture or behind it.
        assert all(page.images or len(page.extract_words()) > 5 for page in pdf.pages)
    # Each one is there once and in its own shape.
    assert [picture["width"] / picture["height"] for picture in pictures] == pytest.approx([5, 5, 5, 0.25], rel=0.02)
    for picture in pictures:
        assert left - 1 < picture["x0"] < picture["x1"] < right + 1
        assert top - 1 < picture["top"] < picture["bottom"] < bottom + 1
    assert left < words["begin"]["x0"] < words["end"]["x1"] < FORMS["report"].text_area()[2]
    assert "Grüße" in words


def test_a_drawing_runs_no_script_and_reaches_neither_the_network_nor_other_files(tmp_path, listener):
    web, asked = listener
    outside = tmp_path / "outside.txt"
    outside.write_text("Nobody may read this.\n", encoding="utf-8")
    script = (
        f"new Image().src = '{web}/sent-by-script';"
        f"var frame = document.createElement('iframe'); frame.src = '{outside.as_uri()}';"
        "document.querySelector('p').after(frame);"
    )
    inside = (
        f'<rect style="fill: url({web}/colour#x)" width="5" height="5"/><text x="5" y="10">drawn</text>'
        f'<script>{script}</script><foreignObject width="60" height="20"><iframe src="{outside.as_uri()}"></iframe>'
        # Without the policy's word on it, the page's own pictures would be looked for in that folder.
        f'<base href="{tmp_path.as_uri()}/elsewhere/"/></foreignObject>'
    )
    pages = {
        "index.md": "# A page\n\n```{image} a.svg\n:alt: A drawing.\n```\n\n```{image} grey.png\n:alt: Grey.\n:width: 20mm\n```\n",
        "a.svg": DRAWING.format("", inside),
        "grey.png": grey_picture(),
    }
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build", strict=False)
    # The script changes nothing on paper, but the frame leaves an empty box in the drawing.
    assert re.findall(r"WARNING: The page contains <(\w+)>", document.log) == ["iframe"]
    with pdfplumber.open(str(document.pdf)) as pdf:
        words = "".join(page.extract_text() for page in pdf.pages)
        pictures = [picture for page in pdf.pages for picture in page.images]
    assert "drawn" in words
    assert "Nobody may read this" not in words
    assert asked == []
    # What the project itself brings along still shows, here in a width of 20 mm.
    assert [picture for picture in pictures if round(picture["width"]) == 57]


def test_a_drawing_that_leaves_the_page_reaches_no_network_and_stops_the_build(tmp_path, listener):
    """A content security policy doesn't cover a page that sends the browser elsewhere."""
    web, asked = listener
    inside = f'<meta http-equiv="refresh" content="0;url={web}/elsewhere"/>'
    pages = {"index.md": "# A page\n\n```{image} a.svg\n:alt: A drawing.\n```\n", "a.svg": DRAWING.format("", inside)}
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build")
    assert done.returncode != 0
    assert asked == []
    assert list(tmp_path.rglob("*.pdf")) == []


@pytest.mark.parametrize(("form", "heading"), [("report", "A start"), ("book", "Introduction")])
def test_a_link_back_to_the_start_page_leads_to_its_heading(tmp_path, form, heading):
    """In a report the title stands on the first page, and the contents push the text of the start page to a later one."""
    parts = "".join(f"\n## Part {number}\n\n{FILLER * 6}" for number in range(26))
    pages = {
        "index.md": "# A start\n\nThe first words.\n\n```{toctree}\n:hidden:\n\nlater\n```\n",
        "later.md": f"# Later\n\nBack to [the start](index.md) and to [its title](index.md#a-start).\n{parts}",
    }
    document = print_pages(write_project(tmp_path / "pages", pages, form=form), tmp_path / "build")
    # The title page of a book has a bookmark of its own, and it isn't what the link means.
    (mark,) = [mark for mark in outline(document.pdf) if mark.title == heading]
    links = [link for link in numbers.links_of(document.pdf) if link["words"].startswith(("the start", "its title"))]
    assert [link["words"].replace(" )", ")") for link in links] == [f"the start (page {mark.page})", f"its title (page {mark.page})"]
    reader = PdfReader(str(document.pdf))
    for link in links:
        assert link["leads"] == mark.page
        height = float(reader.pages[mark.page - 1].mediabox.height)
        # A page that the heading opens is shown from its top.
        above = mark.top - (height - float(reader.named_destinations[link["target"]].top))
        assert -1 < above < 100
    with pdfplumber.open(str(document.pdf)) as pdf:
        begins = next(page.page_number for page in pdf.pages if "The first words." in page.extract_text())
    assert (begins > mark.page) == (form == "report")


@pytest.fixture(scope="module")
def printed_guide(tmp_path_factory):
    """Print a book whose first chapter has pages below it, and one of those another one.

    The pages share the name of a section. The glossary is divided by subjects, one term begins with an umlaut, and the
    licence file has no line on the copyright.
    """
    pages = {
        "conf.py": 'extensions += ["sphinx.ext.autosectionlabel"]\nautosectionlabel_prefix_document = True\n'
        'book_parts = {"glossary": "glossary", "index": "genindex"}\nbook_licence_file = "UNLICENSE"\n',
        "UNLICENSE": "This is free software.\n\nAnyone may copy it.\n",
        "index.md": "# Watering\n\n```{toctree}\n:hidden:\n\nguide/index\nlast\nglossary\n```\n",
        "guide/index.md": "# The guide\n\nIt has two pages.\n\n```{toctree}\none\ntwo\n```\n\n## How to begin\n\nThe guide says this itself.\n",
        "guide/one.md": "# By hand\n\n"
        + FILLER * 12
        + "Take a {term}`bucket`.\n\n## Usage\n\nBuckets are carried.\n\n```{toctree}\ndeeper\n```\n",
        "guide/deeper.md": "# With two hands\n\n" + FILLER * 12 + "Then {term}`zinc` is too heavy.\n\n## Left\n\n### Two fingers\n\nThey hold the rim.\n",
        "guide/two.md": "# By hose\n\n"
        + FILLER * 12
        + "Take a {term}`funnel`. See {ref}`its use <guide/two:Usage>`.\n\n## Usage\n\nHoses are laid.\n",
        "last.md": "# Version 2\n\nSee [the start](index.md), [the hose](guide/two.md), [its use](guide/two.md#usage) and [two hands](guide/deeper.md).\n\n"
        "## Usage\n\nThis is another one.[^one] It is an {term}`Übung`.\n\n[^one]: Not of a hose.\n",
        "glossary.md": "# Glossary\n\n## Tools\n\n```{glossary}\nfunnel\n  Leads water.\n\nzinc\n  Makes a bucket.\n```\n\n"
        "## Words\n\n```{glossary}\nÜbung\n  A German exercise.\n\nbucket\n  Holds water.\n```\n",
    }
    folder = tmp_path_factory.mktemp("guide")
    return print_pages(write_project(folder / "pages", pages, form="book"), folder / "build")


def test_the_pages_below_a_chapter_are_part_of_it(printed_guide):
    form = FORMS["book"]
    marks = [mark for mark in outline(printed_guide.pdf) if mark.page > 1]
    at = {mark.title.replace("\xa0", " "): mark for mark in marks}
    assert [(mark.depth, title) for title, mark in at.items() if not title.endswith("Usage")] == [
        (0, "Contents"),
        (0, "1 The guide"),
        (1, "1.1 How to begin"),
        (1, "1.2 By hand"),
        (2, "With two hands"),
        (3, "Left"),
        (4, "Two fingers"),
        (1, "1.3 By hose"),
        (0, "2 Version 2"),
        (0, "Glossary"),
        (0, "Index"),
    ]
    links = numbers.links_of(printed_guide.pdf)
    listed = [link["words"].rpartition(" ")[0] for link in links if link["page"] == at["Contents"].page]
    assert listed == [title for title in at if title not in ("Contents", "Usage", "Left", "Two fingers")]
    # A page below a chapter goes on where the page before it ends.
    assert at["1.2 By hand"].page == at["1 The guide"].page

    leading = {link["words"].partition(" (")[0]: link for link in links if "(page " in link["words"]}
    assert {words: link["leads"] for words, link in leading.items() if words != "its use"} == {
        # This start page holds no text for the book, and the contents are what is left of it.
        "the start": at["Contents"].page,
        "the hose": at["1.3 By hose"].page,
        "two hands": at["With two hands"].page,
    }
    with pdfplumber.open(str(printed_guide.pdf)) as pdf:
        # Four sections have one name. Both links to the hose's lead to the page that holds its text.
        uses = [link["leads"] for link in links if link["words"].startswith("its use")]
        assert len(uses) == 2
        assert all("Hoses are laid" in pdf.pages[page - 1].extract_text() for page in uses)

        for term, sentence in (("bucket", "Take"), ("zinc", "Then"), ("funnel", "Take")):
            beside = [
                (word, first)
                for page in pdf.pages
                for word in page.extract_words()
                for first in page.extract_words()
                if word["text"] == term and word["x0"] > form.column_area()[1] and first["text"] == sentence
                if abs(word["top"] - first["top"]) < 10
            ]
            assert beside, f"the note on {term} doesn't stand beside its sentence"

        # The deepest headings aren't smaller than a note. The covers have sizes of their own.
        assert min(letter["size"] for page in pdf.pages[1:-1] for letter in page.chars) > 9.4

        chapter = range(at["1 The guide"].page + 1, at["2 Version 2"].page)
        assert len(chapter) > 1
        for number in chapter:
            page = pdf.pages[number - 1]
            head = page.crop((0, 0, page.width, form.text_area(number)[1] - EDGE)).extract_text()
            assert head.split() == ["1", "The", "guide"]


def test_a_glossary_and_an_index_sort_an_umlaut_with_its_letter(printed_guide):
    pages = {mark.title: mark.page for mark in outline(printed_guide.pdf)}
    with pdfplumber.open(str(printed_guide.pdf)) as pdf:
        for part in ("Glossary", "Index"):
            words = [word["text"].strip(",") for word in pdf.pages[pages[part] - 1].extract_words(use_text_flow=True)]
            assert [word for word in words if word in ("bucket", "funnel", "Übung", "zinc")] == ["bucket", "funnel", "Übung", "zinc"]
        # In the index, which was read last, the entry stands below the letter without its mark.
        assert "U" in words
        assert "Ü" not in words


def test_a_licence_without_a_copyright_line_is_printed(printed_guide):
    with pdfplumber.open(str(printed_guide.pdf)) as pdf:
        assert "This is free software.\nAnyone may copy it." in pdf.pages[1].extract_text()


def test_a_heading_goes_to_the_next_page_with_its_text(tmp_path):
    """Each chapter is a case: a heading behind so many lines, with one long paragraph or with short ones below it."""
    texts = ["These words go on for a while, so that they fill some lines. " * 8, "One short line.\n\n" * 6]
    cases = [(lines, text) for lines in range(24, 36) for text in texts]
    names = [f"case{number}" for number in range(1, len(cases) + 1)]
    pages = {"index.md": "# Headings\n\n```{toctree}\n:hidden:\n\n" + "\n".join(names) + "\n```\n"}
    for name, (lines, text) in zip(names, cases, strict=True):
        filler = "\\\n".join([*["This line takes room."] * (lines - 1), f"The last of {name}."])
        pages[f"{name}.md"] = f"# A case\n\n{filler}\n\n## The heading\n\n{text}\n"
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build")
    marks = outline(document.pdf)
    opened = [mark.page for mark in marks if mark.title.endswith("A case")]
    headed = [mark.page for mark in marks if mark.title.endswith("The heading")]
    assert len(opened) == len(headed) == len(cases)
    with pdfplumber.open(str(document.pdf)) as pdf:
        for name, page in zip(names, opened, strict=True):
            assert f"The last of {name}." in pdf.pages[page - 1].extract_text()
    # The cases reach over the point from which on a heading no longer stands on the page of the lines before it.
    assert {after - before for before, after in zip(opened, headed, strict=True)} == {0, 1}
    faults, seen = heading_faults(document.pdf, FORMS["book"])
    assert seen
    assert faults == []


def test_a_footnote_stands_in_its_chapter(printed_guide):
    with pdfplumber.open(str(printed_guide.pdf)) as pdf:
        (page,) = [page for page in pdf.pages if "This is another one" in page.extract_text()]
        assert "Not of a hose." in page.extract_text()


def test_every_number_of_an_index_says_where_it_leads(printed_guide):
    index = next(mark.page for mark in outline(printed_guide.pdf) if mark.title == "Index")
    links = numbers.links_of(printed_guide.pdf)
    numbered = [link for link in links if link["page"] == index and link["words"].isdigit()]
    # Each of the four terms has its entry in the glossary and one use.
    assert len(numbered) == 8
    for link in numbered:
        entry, _, page = link["description"].rpartition(", page ")
        assert entry in ("bucket", "funnel", "Übung", "zinc")
        assert page == link["words"] == str(link["leads"])


def test_the_numbers_that_sphinx_gives_stand_everywhere(tmp_path):
    """Sphinx numbers in the order of the toctrees, so a section behind a toctree has a higher number than its pages."""
    figure = "```{{figure}} box.svg\n:alt: A box.\n:name: {0}\n\nThe caption of {0}.\n```\n\n"
    table = "```{table} The caption of a table.\n:name: a-table\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n```\n\n"
    code = "```{code-block} python\n:caption: The caption of some code.\n:name: some-code\n\nprint(1)\n```\n\n"
    pages = {
        "conf.py": 'numfig = True\nbook_parts = {"glossary": "terms"}\n',
        "index.md": "# Numbers\n\n```{toctree}\n:hidden:\n:numbered:\n\none\nterms\ntwo/index\n```\n",
        "one.md": "# One\n\n(a-part)=\n\n## A part\n\n" + figure.format("first") + table + code,
        "terms.md": "# Terms\n\n```{glossary}\nbox\n  It holds something.\n```\n",
        "two/index.md": "# Two\n\n```{toctree}\nbelow\n```\n\n## Behind\n\nWords.\n\n" + FILLER * 30,
        "two/below.md": "# Below\n\n" + figure.format("second").replace("box.svg", "../box.svg")
        + "See {numref}`first`, {numref}`second`, {numref}`a-table`, {numref}`some-code` and {numref}`a-part`.\n",
        "box.svg": DRAWING.format("", '<rect width="50" height="16"/>'),
    }
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build")
    marks = {mark.title.replace("\xa0", " "): mark.page for mark in outline(document.pdf) if mark.page > 1}
    titles = ["1 One", "1.1 A part", "3 Two", "3.1 Below", "3.2 Behind", "2 Terms"]
    assert list(marks) == ["Contents", *titles]
    listed = [link["words"] for link in numbers.links_of(document.pdf) if link["page"] == marks["Contents"]]
    assert listed == [f"{title} {marks[title]}" for title in titles]
    with pdfplumber.open(str(document.pdf)) as pdf:
        text = " ".join(" ".join(page.extract_text().split()) for page in pdf.pages)
        last = pdf.pages[marks["2 Terms"] - 2]
        assert last.crop((0, 0, last.width, FORMS["book"].text_area()[1] - EDGE)).extract_text().split() == ["3", "Two"]
    for caption in (
        "Fig. 1.1 The caption of first.",
        "Fig. 3.1 The caption of second.",
        "Table 1.1 The caption of a table.",
        "Listing 1.1 The caption of some code.",
    ):
        assert caption in text
    assert f"See Fig. 1.1, Fig. 3.1, Table 1.1, Listing 1.1 and Section 1.1 (page {marks['1.1 A part']})." in text
