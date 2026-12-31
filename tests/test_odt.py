"""Read the ODT of the printed documents, and the pages that LibreOffice prints from it."""

import re
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import odt_checks as checks
import pdfplumber
import pytest
from conftest import build, grey_picture, print_odt, print_pages, write_project
from odt_checks import plain, q
from pdf_checks import is_marked
from source_words import losses_of, words_of
from sphinxext.kroki.render import render

from sphinxext.book import forms
from sphinxext.book.forms import FORMS, POINT
from sphinxext.book.odt import look
from sphinxext.book.odt.pieces import Letters

FIXTURES = {"report": "odt_of_review", "book": "odt_of_book"}
# Each check with the least number of things that it has to find in the report and in the book.
CHECKS = {
    checks.every_page_is_a4: (1, 5),
    checks.page_references_are_fields: (3, 8),
    checks.contents_lead_to_their_pages: (8, 15),
    checks.index_leads_to_its_pages: (0, 13),
    checks.inner_links_lead_somewhere: (8, 15),
    checks.addresses_are_links: (0, 5),
    checks.pictures_have_their_words_and_sizes: (2, 2),
    checks.listings_are_whole: (5, 3),
    checks.looks_come_from_named_styles: (60, 100),
    checks.headings_leave_out_no_level: (14, 22),
    checks.tables_have_heads: (2, 2),
    checks.letters_can_be_read: (4000, 5000),
    checks.no_style_is_called_like_a_tag: (50, 50),
    checks.links_have_words: (8, 15),
    checks.the_file_names_no_folder: (4, 4),
    checks.used_typefaces_are_embedded_unchanged: (6, 8),
    checks.a_screen_reader_finds_the_pictures: (2, 2),
    checks.nothing_lies_on_another: (700, 900),
    checks.headings_keep_their_text: (3, 5),
    checks.bookmarks_are_the_headings: (14, 22),
}


@pytest.fixture(params=FIXTURES)
def document(request):
    """Return a document whose PDF is the print of its ODT, with its form."""
    return request.getfixturevalue(FIXTURES[request.param]), FORMS[request.param]


@pytest.fixture(scope="module")
def odts():
    """Keep each ODT that a check has read, since every check reads the same two."""
    return {}


def test_no_word_is_lost_and_code_copies(document):
    printed, form = document
    losses = losses_of(printed)
    assert losses.seen["words"]
    assert losses.seen["lines of code"]
    assert not losses.words
    assert losses.lines_of_code == losses.groups == []
    assert bool(losses.seen["groups"]) == form.covers


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__)
def test_the_odt_holds_what_the_page_holds(document, odts, check):
    printed, form = document
    if printed.odt not in odts:
        odts[printed.odt] = checks.Odt(printed, form)
    faults, seen = check(odts[printed.odt])
    assert faults == []
    assert seen >= CHECKS[check][form.covers]


STYLED = '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="20mm" viewBox="0 0 60 20" font-size="4">'
STYLED += "<style>.ground { fill: #ffffff; } .word { fill: #004750; text-anchor: middle; }</style>"
STYLED += '<rect class="ground" width="60" height="20"/><text class="word" x="30" y="10">styledword</text></svg>'
# What a page can hold beside the things of the made-up documents.
KINDS = f"""# Every *kind* of `block`

The first paragraph has larger letters.

Plain **strongtext** and *slanted* and ***both*** and `codetext`, a <sub>low</sub> and a <sup>high</sup> word, <del>struck</del>,
<ins>added</ins>, <kbd>Keypress</kbd> and a line\\
broken here. An address is <https://example.org/one_two>, and [a name](https://example.org/three) hides another one.

1. First of three.

   Its second paragraph.

   | Head | **Strongcell** |
   | --- | --- |
   | `incell` | incolumn |

2. Second of three.

   > Quoted inside of the list.

   - inner bullet

     - deepest bullet

   ```text
   listed code
   ```

3. Third of three.

<!-- -->

7. Seventh begins anew.

> Quoted alone.
>
> - within the quotation
>
> > Quoted twice.

```{{rst-class}} language-fr
La salle est libre.
```

```{{eval-rst}}
Term of a list
   Its definition.

   Its second part.

| A line of verse
| and the next one

:Author: Somebody
:Date: Someday

.. topic:: A topic

   Topical words.

.. tip::

   - tippedbullet

   .. code-block:: python

      tippedcode = 1

+-------+-------+--------+
| tall  | widecell       |
|       +-------+--------+
|       | left  | right  |
+-------+-------+--------+
```

- [x] A task that is done

<details>
<summary>A summary</summary>

Behind the summary.

</details>

Words with ![A small picture.](small.png) one inside.

[![A linked one.](small.png)](https://example.org/linked)

![A drawing with a stylesheet.](styled.svg)

---

A text that names <strong>raw <name>unknown</name></strong> things.

```text
{"y" * 200} endoffold
\ttabbed
```
"""


@pytest.fixture(scope="module")
def kinds(tmp_path_factory):
    """Print a page with every kind of block. Return it with its PDF, and with the print of its ODT in place of that."""
    folder = tmp_path_factory.mktemp("kinds")
    settings = 'extensions += ["sphinx.ext.autosectionlabel"]\nmyst_enable_extensions = ["tasklist"]\nsuppress_warnings = ["book.html"]\n'
    pages = {"conf.py": settings, "index.md": KINDS, "small.png": grey_picture(40, 40), "styled.svg": STYLED}
    document = print_pages(write_project(folder / "pages", pages), folder / "build", "book_odt=1")
    return document, print_odt(document, folder)


def printed_words(document):
    """Return the words of a print with their typefaces, without those at the foot of the pages."""
    bottom = FORMS["report"].text_area()[3] + 5
    with pdfplumber.open(str(document.pdf)) as pdf:
        return [word for page in pdf.pages for word in page.extract_words(extra_attrs=["fontname"]) if word["top"] < bottom]


def test_the_odt_has_every_word_of_the_pdf(kinds):
    pdf, odt = (words_of(" ".join(word["text"] for word in printed_words(document))) for document in kinds)
    assert pdf["endoffold"] == pdf["styledword"] == pdf["unknown"] == 1
    # A row of the folded line ends where the program ends it.
    for words in (pdf, odt):
        assert sum(len(word) * words.pop(word) for word in list(words) if set(word) == {"y"}) == 200
    assert pdf - odt == odt - pdf == Counter()


@pytest.mark.parametrize(
    ("word", "face"),
    [
        ("strongtext", "SourceSerif4SmText-Semibold"),
        ("Strongcell", "SourceSans3-Semibold"),
        ("slanted", "SourceSerif4SmText-It"),
        ("codetext", "Iosevka-Regular"),
        ("incolumn", "SourceSans3-Regular"),
        ("styledword", "SourceSans3-Regular"),
        ("tippedcode", "Iosevka-Regular"),
    ],
)
def test_each_word_has_the_typeface_of_the_pdf(kinds, word, face):
    names = [next(one["fontname"].partition("+")[2] for one in printed_words(document) if one["text"].startswith(word)) for document in kinds]
    assert [checks.face(name) for name in names] == [checks.face(face)] * 2


def test_the_blocks_stand_where_the_pdf_has_them(kinds):
    """A list, a quotation and a table move in as far as in the PDF, whatever holds them. Only code in a box doesn't."""
    names = ("Quoted", "inner", "deepest", "listed", "incell", "within", "Term", "Somebody", "tippedbullet", "left", "right", "Behind", "styledword")
    pdf, odt = ({name: [round(word["x0"] * POINT, 1) for word in printed_words(document) if word["text"].endswith(name)] for name in names} for document in kinds)
    apart = {name: (pdf[name], odt[name]) for name in names if len(pdf[name]) != len(odt[name]) or not pdf[name]}
    assert apart == {}
    apart = {name: (pdf[name], odt[name]) for name in names if any(abs(one - other) > 1 for one, other in zip(pdf[name], odt[name], strict=True))}
    assert apart == {}


def test_a_list_goes_on_counting_behind_a_table(kinds):
    text = " ".join(word["text"] for word in printed_words(kinds[1]))
    assert re.search(r"\b1\. ?First.* 2\. ?Second.* 3\. ?Third.* 7\. ?Seventh", text)


def test_folded_code_has_its_arrows_and_stays_one_line(kinds):
    """The arrow is a drawing before each row on which the line goes on, so nobody copies it, and it moves with the row."""
    (listing,) = [one for one in checks.Odt(kinds[1]).body.iter(q("text:p")) if "endoffold" in plain(one)]
    assert plain(listing, (q("draw:frame"),)) == f"{'y' * 200} endoffold\n    tabbed"
    marked = []
    for document in kinds:
        with pdfplumber.open(str(document.pdf)) as pdf:
            rows = [(line["text"][:3], is_marked(page, line)) for page in pdf.pages for line in page.extract_text_lines()]
        marked.append([mark for begin, mark in rows if begin in ("yyy", "end", "tab")])
    assert marked == [[False, True, True, True, False]] * 2


def test_a_passage_keeps_its_language(kinds):
    odt = checks.Odt(kinds[1])
    (name,) = {one.get(q("text:style-name")) for one in odt.body.iter(q("text:p")) if plain(one) == "La salle est libre."}
    (style,) = [one for one in odt.styles.iter(q("style:style")) if one.get(q("style:name")) == name]
    assert style.find(q("style:text-properties")).get(q("fo:language")) == "fr"
    assert odt.language == "en"


def test_the_notes_at_the_end_of_a_page_stand_clear(tmp_path):
    """LibreOffice stops a note at the edge of its page, and lets the next one lie on it."""
    names = ["acorn", "beech", "cedar", "daisy", "elder"]
    terms = "".join(f"{name}\n  The {name} has a note that goes on for a while, so that it fills more lines than one or two of them.\n\n" for name in names)
    used = "This one names {}.\n\n"
    cases = [f"# Case {lines}\n\n" + "Only a line.\\\n" * lines + "The last one.\n\n" + used.format(" and ".join(f"{{term}}`{name}`" for name in names[:4])) + used.format("the {term}`elder`") + "Behind it.\n\n" * 9 for lines in (18, 26, 32)]
    pages = {f"case{number}.md": case for number, case in enumerate(cases)}
    pages |= {"index.md": "# Notes\n\n```{toctree}\n:hidden:\n\ncase0\ncase1\ncase2\n```\n", "terms.md": f"---\norphan: true\n---\n\n# Terms\n\n```{{glossary}}\n{terms}```\n"}
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build", "book_odt=1")
    odt = checks.Odt(print_odt(document, tmp_path), FORMS["book"])
    notes = [plain(one) for one in odt.body.iter(q("text:p")) if one.get(q("text:style-name")) == "Marginalia"]
    assert len(notes) == 15
    assert checks.nothing_lies_on_another(odt)[0] == []


MERMAID = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="20mm" viewBox="0 0 60 20" font-size="4">'
    '<foreignObject width="60" height="20"><div xmlns="http://www.w3.org/1999/xhtml">boxed words</div></foreignObject></svg>'
)
DIAGRAM = "graph LR\n  A --> B"


def fill_cache_of_kroki(folder):
    """Let sphinxext-kroki fetch both pictures of the diagram and keep them in a folder, and return the address of the server.

    The server is one of this function's own and is gone when it returns. So a build with this address needs the cache.
    """
    pictures = {"svg": ("image/svg+xml", MERMAID.encode()), "png": ("image/png", grey_picture(60, 20))}

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            kind, data = pictures[self.path.rpartition("/")[2]]
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Server) as server:
        address = f"http://127.0.0.1:{server.server_port}"
        threading.Thread(target=server.serve_forever).start()
        try:
            for kind in pictures:
                render("mermaid", kind, DIAGRAM, server=address, cache_dir=folder, timeout=10)
        finally:
            server.shutdown()
    return address


def test_a_diagram_with_two_pictures_keeps_the_drawing_in_the_pdf_and_the_pixels_in_the_odt(tmp_path):
    address = fill_cache_of_kroki(tmp_path / "cache")
    settings = {"kroki_url": address, "kroki_cache_dir": str(tmp_path / "cache"), "kroki_html_fallback_formats": {"mermaid": "png"}}
    pages = {
        "conf.py": 'extensions += ["sphinxext.kroki"]\n' + "".join(f"{name} = {value!r}\n" for name, value in settings.items()),
        "index.md": f"# A page\n\n[The way](#way) is drawn.\n\n(way)=\n```{{kroki}} mermaid\n:alt: A diagram.\n\n{DIAGRAM}\n```\n",
    }
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build", "book_odt=1")
    with pdfplumber.open(str(document.pdf)) as pdf:
        assert "boxed words" in pdf.pages[0].extract_text()
        assert pdf.pages[0].images == []
    odt = checks.Odt(document)
    (frame,) = odt.body.iter(q("draw:frame"))
    assert plain(frame.find(q("svg:title"))) == "A diagram."
    assert [image.get(q("xlink:href")).rpartition(".")[2] for image in frame.iter(q("draw:image"))] == ["png"]


# A drawing whose words are shifted, and one that has its words in two languages, of which a browser shows one.
SHIFTED = """<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="30mm" viewBox="0 0 100 30" font-size="5">
<text x="5" y="8">firstword<tspan x="5" dy="7">secondword</tspan><tspan dx="5">thirdword</tspan></text><text x="5" y="25" dx="20 5">spread</text>
<switch><text x="60" y="25" systemLanguage="xx">foreignword</text><text x="60" y="25">switchedword</text></switch></svg>"""


def test_the_words_of_a_drawing_stand_where_the_pdf_has_them(tmp_path):
    pages = {"index.md": "# A page\n\n![A drawing.](shifted.svg)\n", "shifted.svg": SHIFTED}
    document = print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build", "book_odt=1")
    printed = printed_words(document), printed_words(print_odt(document, tmp_path))
    drawn = [{word["text"]: word["x0"] * POINT for word in words if word["text"] not in ("A", "page")} for words in printed]
    assert {"firstword", "secondword", "thirdword", "switchedword"} <= drawn[0].keys()
    assert drawn[1] == pytest.approx(drawn[0], abs=0.5)


def test_what_the_odt_cannot_hold_stops_the_build(tmp_path):
    """Its words would be lost without a sign."""
    pages = {"index.md": "# A page\n\n![A diagram.](diagram.svg)\n", "diagram.svg": MERMAID}
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build", "book_odt=1")
    assert done.returncode == 2
    assert "index.md:3: LibreOffice can't draw the words in the drawing diagram.svg" in done.stderr
    assert 'kroki_html_fallback_formats = {"mermaid": "png"}' in done.stderr
    assert list(tmp_path.rglob("*.pdf")) == []

    write_project(tmp_path / "pages", {"index.md": "# A page\n\nText.\n\nA word with <ruby>signs<rt>above</rt></ruby> it.\n"})
    done = build(tmp_path / "pages", tmp_path / "build", "book_odt=1")
    assert done.returncode == 2
    assert "index.md:5: The ODT has no way to hold <ruby>" in done.stderr
    assert "index.md:5: The ODT has no way to hold <rt>" in done.stderr
    # Only the page that the browser has laid out shows this, and by then the PDF has its place.
    assert [one.name for one in tmp_path.rglob("A project.*")] == ["A project.pdf"]


def rules_of_the_stylesheet():
    """Return what each selector of the stylesheet says, with the values of its variables."""
    text = re.sub(r"/\*.*?\*/", "", (Path(forms.__file__).parent / "theme" / "book" / "static" / "book.css").read_text(encoding="utf-8"), flags=re.S)
    rules = {}
    for selector, inside in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
        said = dict(re.findall(r"([\w-]+):\s*([^;]+)", inside))
        # "600 13.5pt/19pt" holds the size and the height of a line.
        short = re.search(r"([\d.]+pt)(?:/([\d.]+pt))?", said.get("font", ""))
        if short:
            said |= {"font-size": short[1], "line-height": short[2]}
        for one in selector.split(","):
            rules.setdefault(" ".join(one.split()), {}).update(said)
    root = {f"var({name})": value.strip() for name, value in rules[":root"].items()}
    return {selector: {name: root.get(value, value) for name, value in said.items()} for selector, said in rules.items()}


# Each rule of the stylesheet with the style that stands for it, in a book or in a report.
SAME_LOOK = [
    ("body", "Text body", True),
    ("div.text > p.lead", "Lead", True),
    ("h2", "Heading 2", True),
    ("h3", "Heading 3", True),
    ("body.report section > h1", "Heading 1", False),
    ("header.title-page h1", "Title", True),
    ("header.title-page .subtitle", "Subtitle", True),
    ("header.title-block h1", "Title", False),
    ("header.title-block .subtitle", "Subtitle", False),
    (".edition", "Edition", False),
    ("p.online", "Address of the chapter", True),
    (".back-name", "Back cover", True),
    (".rights", "Rights", True),
    (".term-note p", "Marginalia", True),
    (".admonition-title", "Title of a box", True),
    ("div.caption", "Caption", True),
    ("table caption", "Table caption", True),
    ("table", "Table Contents", True),
    ("dt.sig", "Signature", True),
    ("dl.field-list", "Field", True),
    ("dl.glossary", "Glossary text", True),
    ("div.index", "Index 1", True),
    (".index-head", "Index Separator", True),
    ("p.contents-kind", f"Contents {look.FIRST_KIND}", True),
]
SAME_COLOURS = {
    "--ink": look.INK, "--second-ink": look.SECOND, "--rule": look.RULE, "--faint": look.FAINT, "--accent": look.ACCENT, "--paper": look.PAPER,
    **{f"--{box}-{part}": colour for box, colours in look.BOXES.items() for part, colour in zip(("bar", "ground", "ink"), colours, strict=True)},
}  # fmt: skip


def test_the_odt_has_the_sizes_and_the_colours_of_the_stylesheet():
    rules = rules_of_the_stylesheet()
    assert {name: rules[":root"][name] for name in SAME_COLOURS} == SAME_COLOURS
    looks = {covers: look.Look(covers, "en").paragraphs for covers in (True, False)}

    def value(styles, name, kind, attribute):
        while attribute not in getattr(styles[name], kind):
            name = styles[name].parent
        return float(getattr(styles[name], kind)[attribute].removesuffix("pt"))

    for selector, name, covers in SAME_LOOK:
        for said, kind, attribute in (("font-size", "text", "fo:font-size"), ("line-height", "paragraph", "fo:line-height")):
            wanted = float(rules[selector][said].removesuffix("pt"))
            assert (selector, said, value(looks[covers], name, kind, attribute)) == (selector, said, wanted)
    assert float(rules["code"]["font-size"].removesuffix("pt")) == Letters().size
