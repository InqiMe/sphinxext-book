"""Write pages as ODT that hold raw HTML, letters of other scripts, and what somebody else has sent."""

import base64
import gzip
import os
import time
import zipfile
from html import escape
from pathlib import Path

import odt_checks as checks
import pdfplumber
import pytest
from conftest import build, grey_picture, print_odt, print_pages, write_project
from odt_checks import NAMES, plain, q

from sphinxext.book.forms import FONTS, FORMS, POINT
from sphinxext.book.odt import finished, office

GREY = f"data:image/png;base64,{base64.b64encode(grey_picture(20, 20)).decode()}"
RAW = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">{}</svg>'


def drawing(inside):
    """Return a drawing as an address that holds it."""
    return "data:image/svg+xml;base64," + base64.b64encode(RAW.format(inside).encode()).decode()


# What a page can hold, with the paragraphs, the descriptions of pictures or the printed lines that the ODT has for it.
KEPT = {
    "a list of sections": ("```{contents} Localtitle\n:backlinks: none\n```", ["Localtitle"]),
    "a list of sections to which the headings lead back": ("```{contents} Secondtitle\n```", ["Secondtitle"]),
    "a cell that prints a line and shows words": (
        '<div class="cell"><div class="cell_input"><pre>cellcode</pre></div>\n'
        '<div class="cell_output"><pre>cellprint</pre><p>The <b>cellverdict</b> is here.</p></div></div>',
        ["cellcode", "cellprint", "The cellverdict is here."],
    ),
    "words beside a picture": (f'<div class="figure">wordsbefore <img src="{GREY}" alt="Alpha."> wordsbehind</div>', ["wordsbefore", "Alpha.", "wordsbehind"]),
    "words in the element of a picture": (f'<div class="figure"><p>innerwords <img src="{GREY}" alt="Beta."></p></div>', ["innerwords", "Beta."]),
    "a caption without a paragraph": (f'<div class="figure"><img src="{GREY}" alt="Gamma."><div class="caption">loosecaption</div></div>', ["Gamma.", "loosecaption"]),
    "two pictures in one link": (f'<div class="figure"><a href="https://example.org/both"><img src="{GREY}" alt="Delta."> <img src="{GREY}" alt="Epsilon."></a></div>', ["Delta.", "Epsilon."]),
    "an address with a character set": (f'<p><img alt="Zeta." src="data:image/svg+xml;charset=utf-8,{escape(RAW.format("").replace("#", "%23"))}"></p>', ["Zeta."]),
    "a file with a question behind its name": ('![Eta.](small.png)\n\n<p><img alt="Theta." src="_images/small.png?v=1"></p>', ["Eta.", "Theta."]),
    "a line break in code": ("<pre>firstrow<br>secondrow</pre>", ["firstrow\nsecondrow"]),
    "a list that counts down": ("<ol reversed><li>downone</li><li>downtwo</li><li>downthree</li></ol>", ["3. downone", "2. downtwo", "1. downthree"]),
    "a list with numbers of its own": ('<ol start="5"><li>upone</li><li value="9">uptwo</li><li>upthree</li></ol>', ["5. upone", "9. uptwo", "10. upthree"]),
    "a sign of its own before a list": ("<ul style=\"list-style-type: '– '\"><li>dashed</li></ul>", ["– dashed"]),
    "a longer sign": ("<ul style=\"list-style-type: '=> '\"><li>arrowed</li></ul>", ["=> arrowed"]),
    "a hidden word around a visible one": ('<p style="visibility: hidden">secretword <span style="visibility: visible">seenword</span></p>', ["seenword"]),
    "a table with a caption in a cell": ("<table><tr><td>outercell<table><caption>innercaption</caption><tr><td>innercell</td></tr></table></td></tr></table>", ["outercell", "innercaption", "innercell"]),
    "words of a stylesheet": (
        '<style>.hint::before { content: "Generated: "; } .hint::after { content: "attached \\22 words\\22 "; display: block; }</style>\n\n<p class="hint">ordinary</p>',
        ['Generated: ordinary attached "words"'],
    ),
    "words of fields": ('<p>Press <input type="button" value="buttonwords"> or type <input value="typedwords"> there.</p>', ["Press buttonwords or type typedwords there."]),
    "a footnote with two ways back": ("One[^two] and another.[^two]\n\n[^two]: Notewords.", ["[1] (1,2) Notewords."]),
    "quotation marks": (
        '<p>She said <q>outer <q>inner</q></q>.</p>\n\n<p lang="de-CH">Sie sagt <q>aussen <q>innen</q></q>.</p>',
        ["She said \u201couter \u2018inner\u2019\u201d.", "Sie sagt \u201eaussen \u201ainnen\u2018\u201c."],
    ),
    "a compressed drawing": ("![Iota.](packed.svgz)", ["Iota."]),
    "a word that nobody sees": ('<style>.clear { opacity: 0; }</style>\n\n<p>openword <span class="clear">transparentword</span></p>', ["openword"]),
    "a control character": ("```text\n\x1b[32mpassed\x1b[0m\n```", ["[32mpassed[0m"]),
}


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    """Print a page with all of them. Return it, and the print of its ODT."""
    folder = tmp_path_factory.mktemp("kept")
    page = "# A page\n\nThe lead.\n\n" + "".join(f"{source}\n\n" for source, _ in KEPT.values()) + "## A section\n\nIts words.\n"
    pages = {"index.md": page, "small.png": grey_picture(20, 20), "packed.svgz": gzip.compress(RAW.format("").encode())}
    document = print_pages(write_project(folder / "pages", pages), folder / "build", "book_odt=1", strict=False)
    return document, print_odt(document, folder)


def text_of(document):
    with pdfplumber.open(str(document.pdf)) as pdf:
        # A typographic quotation mark shares its glyph with a letter, and pdfplumber gives the letter.
        return "\n".join(page.extract_text() for page in pdf.pages).replace("\u02bb", "\u2018").replace("\u02bc", "\u2019")


@pytest.mark.parametrize("name", KEPT)
def test_the_odt_holds_each_word_once(kept, name):
    odt = checks.Odt(kept[1])
    held = [plain(one, (q("draw:frame"),)).strip() for one in odt.body.iter(q("text:p"))]
    held += [plain(one) for one in odt.body.iter(q("svg:title"))]
    lines = ["".join(line.split()) for line in text_of(kept[1]).splitlines()]
    for words in KEPT[name][1]:
        assert (held.count(words) or lines.count("".join(words.split()))) == 1, words


def test_hidden_words_stand_in_neither_file(kept):
    printed, of_odt = kept
    assert "seenword" in text_of(printed)
    content = zipfile.ZipFile(of_odt.odt).read("content.xml").decode()
    for word in ("secretword", "transparentword"):
        assert word not in text_of(printed)
        assert word not in content


# A value that ends its attribute and begins a paragraph of its own, where nobody quotes it.
HOSTILE = '"><text:p>PLANTED</text:p><x y="&'
# Each attribute from which the ODT takes a value, with such a one.
ATTRIBUTES = {
    "start": f"<ol start='2{HOSTILE}'><li>item</li></ol>",
    "value": f"<ol><li value='2{HOSTILE}'>item</li></ol>",
    "list-style-type": "<ul style='list-style-type: \"" + HOSTILE.replace('"', '\\"') + "\"'><li>item</li></ul>",
    "lang": f"<p lang='de{HOSTILE}'>German</p><p>A <span lang='fr{HOSTILE}'>word</span></p>",
    "href": f"<p><a href='https://example.org/{HOSTILE}'>link</a></p>",
    "id": f"<p id='{HOSTILE}'>place</p><p><a href='#{HOSTILE}'>link</a></p>",
    "alt": f"<p><img src='{GREY}' alt='{HOSTILE}'></p>",
    "src": f"<p><img src='data:image/svg+xml;a={HOSTILE},{RAW.format('')}' alt='Parameters.'></p>",
    "colspan": f"<table><tr><td colspan='2{HOSTILE}' rowspan='1{HOSTILE}'>cell</td></tr><tr><td>one</td><td>two</td></tr></table>",
    "data-page-of": f"<p>See <span class='page-of' data-page-of='no {HOSTILE}'>{escape(HOSTILE)}</span></p>",
    "data-note": f"<p>A <span data-note='{HOSTILE}' data-down='{HOSTILE}'>word</span></p>",
    "data-rows": f"<pre data-rows='{HOSTILE}'>code</pre>",
    "data-gap": f"<table data-gap='{HOSTILE}' data-columns='{HOSTILE}'><tr><td data-column='{HOSTILE}'>cell</td></tr></table>",
    "data-pixels": f"<p><svg width='40' height='40' data-pixels='../secret.png{HOSTILE}'></svg></p>",
    "data-top": f"<p><span data-top='{HOSTILE}' data-keep='{HOSTILE}' data-first='{HOSTILE}'>word</span></p>",
}


def test_no_value_of_a_page_becomes_a_part_of_the_file(tmp_path):
    pages = {"index.md": "# A page\n\nThe lead.\n\n" + "\n\n".join(ATTRIBUTES.values()) + "\n"}
    odt = checks.Odt(print_pages(write_project(tmp_path / "pages", pages), tmp_path / "build", "book_odt=1", strict=False))
    paragraphs = [plain(one) for one in odt.body.iter(q("text:p"))]
    assert "The lead." in paragraphs
    assert "PLANTED" not in paragraphs
    # Those that are words, addresses or names come through as they are.
    assert f"See {HOSTILE}" in paragraphs
    assert HOSTILE in [plain(one) for one in odt.body.iter(q("svg:title"))]
    assert HOSTILE in [one.get(q("text:name")) for one in odt.body.iter(q("text:bookmark"))]


# What the PDF shows and the ODT can't hold as it is, each with the message that it stops the ODT with.
OUTSIDE = '<image href="{}"/>'
BOXED = '<foreignObject width="40" height="40"><p xmlns="http://www.w3.org/1999/xhtml">boxed</p></foreignObject>'
STOPS = [
    (f'<p><img alt="A." src="{drawing(OUTSIDE.format("file:///srv/secret.png"))}"></p>', "shows the picture 'file:///srv/secret.png', which lies outside of it"),
    (f'<p><img alt="B." src="{drawing(OUTSIDE.format(drawing(OUTSIDE.format("inner.png"))))}"></p>', "shows the picture 'inner.png', which lies outside of it"),
    ('<svg width="40" height="40"><image href="beside.png" width="9" height="9"/></svg>', "shows the picture 'beside.png', which lies outside of it"),
    (f'<p><img alt="C." src="{drawing(BOXED)}"></p>', "LibreOffice can't draw the words"),
    ('<ol start="-3"><li>minus</li></ol>', "LibreOffice counts no list from -3"),
    ('<ol style="list-style-type: lower-greek"><li>greek</li></ol>', "The ODT has no numbers or signs of the kind 'lower-greek'"),
    (f'<p><img alt="D." src="{drawing(OUTSIDE.format("data:image/png;base64," + base64.b64encode(RAW.format(OUTSIDE.format("deep.png")).encode()).decode()))}"></p>', "shows the picture 'deep.png', which lies outside of it"),
]


def test_what_only_the_odt_cannot_show_stops_it_and_leaves_the_pdf(tmp_path):
    page, lines = "# A page\n\nThe lead.\n\n", []
    for source, _ in STOPS:
        lines.append(page.count("\n") + 1)
        page += f"{source}\n\n"
    done = build(write_project(tmp_path / "pages", {"index.md": page}), tmp_path / "build", "book_odt=1", strict=False)
    assert done.returncode == 2, done.stderr
    assert "The PDF is printed, but no ODT is written, for 7 reasons:" in done.stderr
    for line, (_, message) in zip(lines, STOPS, strict=True):
        assert [one for one in done.stderr.splitlines() if one.startswith(f"index.md:{line}: ") and message in one], message
    assert [one.name for one in (tmp_path / "build" / "book").glob("A project.*")] == ["A project.pdf"]


# What the browser shows without having it in the text of the page, each with what the message says of it.
DRAWN = [
    ('<style>.counted::before { counter-increment: c; content: "No. " counter(c); }</style><p class="counted">words</p>', 'A stylesheet writes "No. " counter(c) here'),
    ('<p><input type="date"></p>', "The field <input type=date> shows something here"),
    ('<ul style="list-style-image: url(_images/small.png)"><li>item</li></ul>', "A stylesheet puts a picture here"),
    ('<div style="background: url(_images/small.png)">words</div>', "A stylesheet puts a picture here"),
    ('<ul><li style="list-style-type: square">item</li></ul>', "An item has another sign than its list"),
    ('<p><svg width="40" height="40"><use href="#sym"/></svg></p><svg width="0" height="0"><symbol id="sym"><text y="9">symbolwords</text></symbol></svg>', "The drawing uses #sym out of another drawing"),
    ('<p><svg width="40" height="40"><rect width="9" height="9" fill="url(#shade)"/></svg></p><svg width="0" height="0"><linearGradient id="shade"/></svg>', "The drawing uses #shade out of another drawing"),
    ('<div><template shadowrootmode="open">shadowwords</template></div>', "Words stand here in a tree of their own"),
]


def test_what_only_the_browser_draws_stops_the_odt(tmp_path):
    page, lines = "# A page\n\nThe lead.\n\n![Small.](small.png)\n\n", []
    for source, _ in DRAWN:
        lines.append(page.count("\n") + 1)
        page += f"{source}\n\n"
    source = write_project(tmp_path / "pages", {"index.md": page, "small.png": grey_picture(20, 20)})
    done = build(source, tmp_path / "build", "book_odt=1", strict=False)
    assert done.returncode == 2, done.stderr
    assert f"The PDF is printed, but no ODT is written, for {len(DRAWN)} reasons:" in done.stderr
    for line, (_, message) in zip(lines, DRAWN, strict=True):
        assert [one for one in done.stderr.splitlines() if one.startswith(f"index.md:{line}: {message}")], message


def test_a_picture_that_libreoffice_drops_stops_the_odt(tmp_path):
    """It leaves the frame with its description, so nobody would miss a word."""
    pixels = grey_picture(20, 20)
    icon = bytes([0, 0, 1, 0, 1, 0, 20, 20, 0, 0, 1, 0, 8, 0]) + len(pixels).to_bytes(4, "little") + (22).to_bytes(4, "little") + pixels
    page = "# A page\n\nThe lead.\n\n![An icon.](one.ico)\n\n![A picture.](small.png)\n\n![Another icon.](two.ico)\n\nThe end.\n"
    done = build(write_project(tmp_path / "pages", {"index.md": page, "one.ico": icon, "two.ico": icon, "small.png": pixels}), tmp_path / "build", "book_odt=1")
    assert done.returncode == 2, done.stderr
    assert "for 2 reasons:" in done.stderr
    for line, name in ((5, "An icon."), (9, "Another icon.")):
        assert f"index.md:{line}: LibreOffice can't read the picture that is described as {name!r}" in done.stderr
    assert [one.name for one in (tmp_path / "build" / "book").glob("A project.*")] == ["A project.pdf"]


@pytest.mark.parametrize(
    ("source", "message"),
    [
        # A field of a form hides the method of that name, so the script of the page fails there.
        ('<form><input name="setAttribute"></form>', "index.md:5: The page can't be made ready for the ODT: TypeError: "),
        ('<table><colgroup><col id="spot"></colgroup><tr><td>cell</td></tr></table>\n\n<p><a href="#spot">link</a></p>', "index.md:5: A link leads to 'spot', and the ODT would lack that place."),
        ("<pre><div>onerow</div><div>otherrow</div></pre>", "index.md:5: The ODT would lose the word 'onerow'"),
    ],
)
def test_a_failure_of_the_odt_names_its_place(tmp_path, source, message):
    done = build(write_project(tmp_path / "pages", {"index.md": f"# A page\n\nThe lead.\n\n{source}\n"}), tmp_path / "build", "book_odt=1", strict=False)
    assert done.returncode == 2, done.stderr
    assert message in done.stderr
    assert "Traceback" not in done.stderr
    assert [one.name for one in (tmp_path / "build" / "book").glob("A project.*")] == ["A project.pdf"]


def test_a_note_stands_beside_a_table_without_a_paragraph(tmp_path):
    pages = {
        "index.md": "# Notes\n\n```{toctree}\n:hidden:\n\none\n```\n",
        "one.md": "# A chapter\n\n| Name | Meaning |\n| --- | --- |\n| {term}`acorn` | tablewords |\n",
        "terms.md": "---\norphan: true\n---\n\n# Terms\n\n```{glossary}\nacorn\n  The first explanation.\n```\n",
    }
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build", "book_odt=1")
    places = []
    for one in (document, print_odt(document, tmp_path)):
        with pdfplumber.open(str(one.pdf)) as pdf:
            found = {word["text"]: (page.page_number, word["top"] * POINT) for page in pdf.pages for word in page.extract_words()}
        (page, note), (other, table) = found["explanation."], found["tablewords"]
        assert page == other
        places.append(note - table)
    assert abs(places[0] - places[1]) < 3


def test_quotation_marks_are_those_of_the_pdf(kept):
    for words in KEPT["quotation marks"][1]:
        assert words in text_of(kept[0])


def test_other_scripts_keep_their_size_their_weight_and_their_direction(tmp_path):
    title, heading = "\u05e2\u05d1\u05e8\u05d9\u05ea", "\u65e5\u672c\u8a9e\u306e\u898b\u51fa\u3057"
    hebrew = "\u05d6\u05d4\u05d5 \u05de\u05e9\u05e4\u05d8 \u05d0\u05e8\u05d5\u05da. " * 9
    page = f'# {title} and Latin\n\nThe lead.\n\n## {heading}\n\nThe **\u05de\u05d5\u05d3\u05d2\u05e9** word.\n\n<p dir="rtl" lang="he">{hebrew}<br>{hebrew[4:12]}</p>\n'
    document = print_pages(write_project(tmp_path / "pages", {"index.md": page}), tmp_path / "build", "book_odt=1", strict=False)

    def look_of(one):
        """Return the sizes of the title's and the heading's letters, and how far to the right the shortest line of the last paragraph begins."""
        with pdfplumber.open(str(one.pdf)) as pdf:
            letters = pdf.pages[0].chars
        sizes = [{round(letter["size"], 1) for letter in letters if letter["text"] in words} for words in (title, heading)]
        rows = {}
        for letter in letters:
            rows.setdefault(round(letter["bottom"]), []).append(letter)
        # Only the last paragraph has this letter.
        begins = [max(letter["x1"] for letter in row) for row in rows.values() if any(letter["text"] == "\u05da" for letter in row)]
        assert len(begins) > 1
        return [max(sizes[0]), *sizes[1]], min(begins)

    (wanted, right), (sizes, edge) = look_of(document), look_of(print_odt(document, tmp_path))
    assert wanted == [27, 13.5]
    assert sizes == wanted
    assert abs(edge - right) * POINT < 5
    odt = checks.Odt(document)
    styles = {one.get(q("style:display-name"), one.get(q("style:name"))): one.find(q("style:text-properties")) for one in odt.styles.iter(q("style:style"))}
    for name in ("Heading 2", "Strong Emphasis"):
        assert {styles[name].get(q(f"style:font-weight-{script}")) for script in ("asian", "complex")} == {"bold"}, name


@pytest.mark.parametrize(("page", "setting", "status"), [("Words.", "book_odt=0", 0), ("<ruby>Words<rt>w</rt></ruby>.", "book_odt=1", 2)], ids=["switched-off", "stopped"])
def test_the_build_names_an_odt_that_it_does_not_replace(tmp_path, page, setting, status):
    """Somebody may have gone on writing in it, so it stays."""
    old = tmp_path / "build" / "book" / "A project.odt"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"edited")
    done = build(write_project(tmp_path / "pages", {"index.md": f"# A page\n\n{page}\n"}), tmp_path / "build", setting)
    assert done.returncode == status, done.stderr
    assert "A project.odt is from an earlier build, and this one has written none, so it stays as it is." in done.stdout
    assert old.read_bytes() == b"edited"


# LibreOffice itself.


def write_office(folder, script, *modules):
    """Write a program with the name and the folders of LibreOffice, whose installed modules are given."""
    program = folder / "libreoffice" / "program" / "soffice"
    program.parent.mkdir(parents=True)
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(0o755)
    registry = folder / "libreoffice" / "share" / "registry"
    registry.mkdir(parents=True)
    for module in ("main", *modules):
        (registry / f"{module}.xcd").touch()
    (folder / "bin").mkdir()
    (folder / "bin" / "soffice").symlink_to(program)
    return f"{folder / 'bin'}{os.pathsep}{os.environ['PATH']}"


PAGE = '<!DOCTYPE html><html lang="en"><head><title>A page</title></head><body class="report"><section><div class="text"><p>Words.</p></div></section></body></html>'


def test_a_libreoffice_that_hangs_ends_with_everything_it_has_started(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("PATH", write_office(tmp_path, f"sleep 60 &\necho $! > {tmp_path}/number\nwait", "writer"))
    monkeypatch.setattr(office, "PATIENCE", 0.5)
    (tmp_path / "page.html").write_text(PAGE)
    began = time.monotonic()
    with pytest.raises(SystemExit):
        office.write_odt(tmp_path / "page.html", FONTS, tmp_path / "page.odt")
    # The build must not wait until the inner program has ended by itself.
    assert time.monotonic() - began < 10
    assert "LibreOffice hasn't finished after 0.5 seconds, so it was ended." in caplog.text
    number = int((tmp_path / "number").read_text())
    # The system needs some milliseconds to wind up an ended program, which can keep its number behind that as a "Z". One that
    # was left behind would run for a minute.
    limit = time.monotonic() + 5
    while time.monotonic() < limit:
        try:
            state = Path(f"/proc/{number}/stat").read_text().rpartition(")")[2].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return
        if state == "Z":
            return
        time.sleep(0.01)
    pytest.fail("The program that LibreOffice had started was still running.")


def test_only_a_missing_writer_is_called_missing(tmp_path, monkeypatch, caplog):
    source = write_project(tmp_path / "pages", {"index.md": "# A page\n\nWords.\n"})
    path = os.environ["PATH"]
    monkeypatch.setenv("PATH", write_office(tmp_path / "without", "exit 0"))
    done = build(source, tmp_path / "build", "book_odt=1")
    assert done.returncode == 2
    assert "conf.py: LibreOffice is there without its Writer, which book_odt needs." in done.stderr
    assert list((tmp_path / "build").rglob("*.pdf")) == []

    monkeypatch.setenv("PATH", path)
    monkeypatch.setenv("PATH", write_office(tmp_path / "with", "echo something went wrong", "writer"))
    (tmp_path / "page.html").write_text(PAGE)
    with pytest.raises(SystemExit):
        office.write_odt(tmp_path / "page.html", FONTS, tmp_path / "page.odt")
    assert "LibreOffice has written no ODT. It said:\nsomething went wrong" in caplog.text
    assert "Writer" not in caplog.text


# The finished file.

SPACES = "".join(f' xmlns:{prefix}="{name}"' for prefix, name in {**NAMES, "script": "urn:oasis:names:tc:opendocument:xmlns:script:1.0", "presentation": "urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"}.items())
CONTENT = f'<office:document-content{SPACES}>{{}}<office:body><office:text><text:p>Words.</text:p>{{}}</office:text></office:body></office:document-content>'
LINK = 'xlink:type="simple" xlink:href="{}"'


@pytest.mark.parametrize(
    ("head", "inside", "more", "found"),
    [
        ("<office:scripts/>", f"<draw:image {LINK.format('Pictures/a.png')}/><text:p><text:a {LINK.format('https://example.org/')}>w</text:a></text:p>", ("Pictures/a.png",), []),
        ("<office:scripts><office:script/></office:scripts>", "", (), ["office:script"]),
        ("", f"<office:event-listeners><script:event-listener {LINK.format('macro:x')}/></office:event-listeners>", (), ["office:event-listeners", "script:event-listener"]),
        ("", f"<draw:image {LINK.format('http://example.org/a.png')}/>", (), ["http://example.org/a.png"]),
        ("", f"<draw:image {LINK.format('../a.png')}/>", (), ["../a.png"]),
        ("", f"<text:section><text:section-source {LINK.format('file:///etc/hostname')}/></text:section>", (), ["file:///etc/hostname"]),
        ("", "", ("Basic/Standard/Module1.xml",), ["Basic/Standard/Module1.xml"]),
        ("", "", ("Scripts/python/a.py",), ["Scripts/python/a.py"]),
        ("", "", ("Object 1/content.xml",), ["Object 1/content.xml"]),
    ],
)
def test_a_program_or_an_outside_file_in_the_odt_is_found(tmp_path, head, inside, more, found):
    with zipfile.ZipFile(tmp_path / "a.odt", "w") as archive:
        archive.writestr("content.xml", CONTENT.format(head, inside))
        archive.writestr("styles.xml", CONTENT.format("", ""))
        for name in more:
            archive.writestr(name, "")
    with zipfile.ZipFile(tmp_path / "a.odt") as archive:
        assert finished.strangers(archive) == found


@pytest.mark.parametrize(
    ("page", "written", "lost"),
    [
        ("one two three", "one two three", ""),
        # The page can part a word of the ODT nowhere, but a word of the page can stand there in pieces.
        ("1first", "1 first", ""),
        ("one two", "onetwo", "one"),
        ("one two three", "one three", "two"),
        ("one two", "two one", "one"),
        ("one two", "one", "two"),
        ("one two", "one one two", "two"),
        # A picture is lost without the words behind it, so the comparison goes on.
        (f"one {finished.PICTURE} two {finished.PICTURE} three", f"one two {finished.PICTURE} tree", f"{finished.PICTURE} three"),
    ],
)
def test_lost_words_and_pictures_are_found(page, written, lost):
    words = page.split()
    assert [words[place] for place in finished.losses(words, written.split())] == lost.split()


def test_a_heading_by_hand_looks_like_those_of_the_page(odt_of_review):
    """Its look has the name that LibreOffice offers, and the contents of a document without numbers list that one."""
    odt = checks.Odt(odt_of_review, FORMS["report"])
    names = {one.get(q("text:style-name")) for one in odt.body.iter(q("text:h"))}
    assert {"Heading_20_2", "Heading_20_3"} <= names
    assert not [name for name in names if "without" in name and "contents" not in name]
    outline = {one.get(q("text:level")): one.get(q("style:num-format")) for one in odt.styles.iter(q("text:outline-level-style"))}
    assert [outline[level] for level in "123"] == [""] * 3
    sources = [one.get(q("text:style-name")) for one in odt.body.iter(q("text:index-source-style"))]
    assert {"Heading_20_1", "Heading_20_2"} <= set(sources)
