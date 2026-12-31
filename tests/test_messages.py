"""Read what a build says: what stops it, what it only warns of, and that it says nothing of a clean page."""

import base64
import gzip
import re
from collections import Counter

import pdfplumber
import pytest
from conftest import SETTINGS, build, grey_picture, print_pages, write_project
from odt_checks import Odt, plain, q
from pdf_checks import is_marked, tags
from pypdf import PdfReader, PdfWriter

from sphinxext.book.forms import FORMS, POINT
from sphinxext.book.printing import outline

DRAWING = '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="20mm" viewBox="0 0 60 20" font-size="4">{}</svg>'
OUTSIDE = DRAWING.format('<image href="../photo.png" width="5" height="5"/>').encode()
WORD = "ThisWordHasNoSignBehindWhichItCouldBreak"
# No typeface has a sign for this number, since nobody has given it one yet.
NO_SIGN = "\U00050000"

# The blocks of two pages, each with the message that it stops the build with.
FIRST = [
    ("# A page", None),
    ("```{image} words.svg\n```", "The picture words.svg has no description"),
    ("![A photo.](https://example.org/photo.png)", "The picture https://example.org/photo.png is on the web"),
    ('<p><img src="https://example.org/raw.png" alt="Raw."></p>', "The picture https://example.org/raw.png is on the web"),
    ("```{image} missing.png\n:alt: Nothing.\n```", "The picture missing.png can't be shown"),
    ("```{math}\nx^2\n```", "The formula 'x^2' would be printed as its raw code"),
    ("```{image} outside.svg\n:alt: A drawing.\n```", "The drawing outside.svg shows the picture '../photo.png'"),
    ("```{image} torn.svg\n:alt: A drawing.\n```", "The drawing torn.svg can't be read"),
    (f"A sign that nobody has: {NO_SIGN}", f"The sign {NO_SIGN} (U+50000) is in no typeface"),
    ("| A | B | C | D |\n| --- | --- | --- | --- |\n" + f"| {WORD} " * 4 + "|", "The table needs "),
    # A number that broke behind its comma would be read as two numbers.
    ("| Item" * 14 + " |\n" + "| --- " * 14 + "|\n" + "| 1,234,567.89 " * 14 + "|", "The table needs "),
    ("```{list-table}\n* - One\n  - ```text\n    " + "z" * 150 + "\n    ```\n```", "The table needs "),
    # It reaches over the column and not over the area on paper.
    (f"<pre>{'w' * 75}</pre>", "The listing needs "),
    ('<div style="width: 300mm">Wide words</div>', "The block that begins with 'Wide words' needs 300 mm"),
    ('<div style="white-space: nowrap">' + "many words " * 30 + "</div>", "The block that begins with 'many words"),
    ('<svg width="300mm" height="5mm"><rect width="9" height="9"/></svg>', "The picture needs 300 mm"),
    ("```{image} prefixed.svg\n:alt: A drawing.\n```", "The drawing prefixed.svg writes its tags with a prefix"),
    ("```{image} page.svg\n:alt: A drawing.\n```", "The drawing page.svg holds <html> and no drawing"),
    ('<img src="beside.png" alt="Raw.">', "The picture beside.png is in raw HTML, and Sphinx doesn't copy files for that"),
    ('<h2 align="center">A <b>small</b> tool</h2>', "The heading 'A small tool' is written in HTML, so neither the contents nor the bookmarks have it. Write it as `## A small tool`"),
    ("Never write <h1> here.", "The text contains <h1>, which the browser takes for a heading. Mark it as code, as in `<h1>`"),
    ("```{image} packed.svgz\n:alt: A drawing.\n```", "The drawing packed.svgz shows the picture '../photo.png'"),
    ("```{image} nested.svg\n:alt: A drawing.\n```", "The drawing nested.svg holds another one, which shows the picture '../photo.png'"),
    ("```{toctree}\n:caption: More \U00050001\n\nsecond\nplain\n```", "The sign \U00050001 (U+50001) is in no typeface"),
]
SECOND = [("# Another page", None), ("```{image} words.svg\n```", "The picture words.svg has no description")]


def page_of(blocks):
    """Return the text of a page, and the line on which each of its blocks begins."""
    text, lines = "", []
    for block, _ in blocks:
        lines.append(text.count("\n") + 1)
        text += f"{block}\n\n"
    return text, lines


def messages_of(name, blocks):
    return [(f"{name}:{line}", message) for (_, message), line in zip(blocks, page_of(blocks)[1], strict=True) if message]


STOPS = [
    *messages_of("index.md", FIRST),
    *messages_of("second.md", SECOND),
    ("plain.md:1", "The page has no heading"),
    ("conf.py", "book_parts names the page 'prefase' as the preface, and there is no such page"),
    ("conf.py:8", "The sign \U00050002 (U+50002) is in no typeface"),
]


@pytest.fixture(scope="module")
def stopped(tmp_path_factory):
    """Return what a build says whose pages hold everything that is known before the print."""
    pages = {
        "conf.py": 'book_parts = {"preface": "prefase"}\nbook_subtitle = "By \U00050002"\n',
        "index.md": page_of(FIRST)[0],
        "second.md": page_of(SECOND)[0],
        "plain.md": "Only text stands here.\n",
        "words.svg": DRAWING.format('<text x="5" y="10">words</text>'),
        "outside.svg": OUTSIDE,
        "torn.svg": DRAWING.format("<text>torn"),
        "prefixed.svg": '<svg:svg xmlns:svg="http://www.w3.org/2000/svg" width="60mm" height="20mm"><svg:text y="9">words</svg:text></svg:svg>',
        "page.svg": "<!-- <svg> --><html><p>This drawing has moved.</p></html>",
        # Both hide the drawing above: one is compressed, and the other calls it a PNG.
        "packed.svgz": gzip.compress(OUTSIDE),
        "nested.svg": DRAWING.format(f'<image href="data:image/png;base64,{base64.b64encode(gzip.compress(OUTSIDE)).decode()}"/>'),
    }
    folder = tmp_path_factory.mktemp("stopped")
    done = build(write_project(folder / "pages", pages, settings={**SETTINGS, "language": "fr"}), folder / "build")
    assert done.returncode == 2, done.stdout + done.stderr
    assert list(folder.rglob("*.pdf")) == []
    return [line.strip() for line in done.stderr.splitlines()]


@pytest.mark.parametrize(("where", "message"), STOPS)
def test_what_a_reader_would_miss_stops_the_build(stopped, where, message):
    assert [line for line in stopped if line.startswith(f"{where}: {message}")]


def test_all_faults_of_all_pages_are_shown_together(stopped):
    (head,) = [number for number, line in enumerate(stopped) if line.endswith(f"The PDF isn't printed, for {len(STOPS)} reasons:")]
    # Nothing else stands behind the head of the message. Sphinx would add a piece of code to an exception, and the
    # request to report it to Sphinx's makers.
    listed = stopped[head + 1 :]
    assert len(listed) == len(STOPS), listed
    assert any("words of its own in English and German, and the setting language says 'fr'" in line for line in stopped[:head])
    # The table says by how much it is too wide, so that its writer knows how much has to go.
    tables = [line for line in listed if "The table needs" in line]
    assert len(tables) == 3
    for table in tables:
        needs, has, missing = map(int, re.search(r"needs (\d+) mm and has (\d+) mm, so (\d+) mm are missing", table).groups())
        assert needs - has == missing > 0


@pytest.mark.parametrize(
    ("page", "messages"),
    [
        (
            "```{image} pale.svg\n:alt: One word.\n```",
            ["index.md:3: The word 'faint' in the drawing pale.svg has a contrast of 1.6:1, #cccccc on #ffffff"],
        ),
        # Each of them hides what stands behind it. The script of the page still runs behind the last two.
        (
            "Words go into a <textarea> on this page.\n\nIt is closed </textarea> too late.",
            ["index.md:3: The text contains <textarea>, which hides everything after it"],
        ),
        (
            "Pick <select> or <VIDEO>.\n\nThese words are hidden.",
            ["index.md:3: The text contains <select>, which hides", "index.md:3: The text contains <VIDEO>, which hides"],
        ),
    ],
    ids=["pale-words", "tag-closed-too-late", "open-tags"],
)
def test_what_nobody_could_read_stops_the_build(tmp_path, page, messages):
    pale = '<text x="5" y="10">The cook’s <tspan fill="#cccccc">faint</tspan></text>'
    pages = {"index.md": f"# A page\n\n{page}\n", "pale.svg": DRAWING.format(pale)}
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build")
    assert done.returncode == 2
    assert [message for message in messages if message not in done.stderr] == []
    assert list(tmp_path.rglob("*.pdf")) == []


@pytest.mark.parametrize(
    ("browser", "settings", "messages"),
    [
        ("no-such-browser --quiet", "", ["The browser 'no-such-browser', which book_chromium names, isn't there"]),
        ("", "", ["No browser was found to print with. Install Chromium, Google Chrome or Microsoft Edge"]),
        (
            "chromium 'x",
            'book_form = "booklet"\nbook_parts = {"quick_reference": "index"}\n',
            [
                "book_chromium is \"chromium 'x\", and a quotation mark in it is never closed",
                "book_form is 'booklet', and it can only be 'book', 'bound-book' or 'report'",
                "book_parts names 'quick_reference', and it can only name",
            ],
        ),
        (
            "/bin/sh",
            'book_parts = ["glossary"]\nbook_subtitle = ["One", "Two"]\nrelease = 2.1\nbook_odt = "yes"\n',
            [
                "book_parts is ['glossary'], and it has to name the page of each part",
                "book_subtitle is ['One', 'Two'], and it has to be a text",
                "release is 2.1, and it has to be a text",
                "book_odt is 'yes', and it has to be True or False",
            ],
        ),
        (
            "/bin/sh",
            'book_form = "book"\nbook_front_picture = "torn.svg"\nbook_back_picture = "missing.svg"\nbook_licence_file = "empty.txt"\n',
            [
                "The drawing torn.svg can't be read",
                "The drawing missing.svg isn't there",
                "The file empty.txt, which book_licence_file names, is empty",
            ],
        ),
        (
            "/bin/sh",
            'book_form = "book"\nbook_front_picture = "photo.png"\nbook_back_picture = "PHOTO.SVG"\nbook_licence_file = "old.txt"\n',
            [
                "The file photo.png isn't an SVG file, and a cover only takes SVG",
                "The drawing PHOTO.SVG can't be read as XML: not well-formed",
                "The file old.txt, which book_licence_file names, isn't written in UTF-8",
            ],
        ),
        (
            "/bin/sh",
            'book_form = "bound-book"\nbook_odt = True\n',
            ["book_odt writes no bound book, since binding is for paper", "LibreOffice wasn't found, and book_odt needs its Writer"],
        ),
    ],
    ids=["named-browser", "no-browser", "open-quotation-mark", "wrong-types", "covers-and-empty-licence", "photo-and-old-encoding", "bound-odt"],
)
def test_wrong_settings_stop_the_build_before_a_page_is_read(tmp_path, monkeypatch, browser, settings, messages):
    # No browser lies on this search path. The shell stands in for one where the other settings are wrong.
    monkeypatch.setenv("PATH", str(tmp_path))
    pages = {
        "conf.py": settings,
        "index.md": "# A page\n\nText.\n",
        "torn.svg": DRAWING.format("<text>torn"),
        "photo.png": b"\x89PNG\r\n",
        "PHOTO.SVG": b"\x89PNG\r\n",
        "empty.txt": " \n\n",
        "old.txt": "Copyright © 2026 Fernhill\n".encode("latin-1"),
    }
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build", f"book_chromium={browser}")
    assert done.returncode == 2
    assert [message for message in messages if f"conf.py: {message}" not in done.stderr] == []
    assert f"The PDF isn't printed, for {len(messages)} reason" in done.stderr
    assert "reading sources" not in done.stdout


# Stands in front of the real browser and spoils its prints alone. {} is what it does to them.
SPOILT = """
for page; do :; done
case "$*" in
*--print-to-pdf*) {} ;;
esac
exec ${{BOOK_CHROMIUM:-chromium}} "$@"
"""


@pytest.mark.parametrize(
    ("browser", "message"),
    [
        ("false", "conf.py: The browser false ended with status 1"),
        ("echo", "conf.py: The program echo, which has to print the pages, didn't give the page back"),
        ("sh -c 'exec sleep 30'", "the pages: The browser sh hasn't finished after 1 second"),
        # The script of the page is what opens a closed box. A print from before that lacks the words of the box.
        (r"""sed -i 's/<script nonce/<script type="text\/plain" nonce/' "${page#file://}" """, "the pages: The browser printed the page twice before"),
        ('set -- --blink-settings=scriptEnabled=false "$@"', "the pages: The browser printed the page twice before"),
    ],
    ids=["failing", "no-browser", "hanging", "before-its-script", "no-file"],
)
def test_a_browser_that_does_not_print_the_whole_page_stops_the_build(tmp_path, browser, message):
    if "$" in browser:
        (tmp_path / "browser.sh").write_text(SPOILT.format(browser), encoding="utf-8")
        browser = f"sh {tmp_path / 'browser.sh'}"
    pages = {
        "conf.py": "from sphinxext.book import printing\n\nprinting.PATIENCE = 1\n" if "sleep" in browser else "",
        "index.md": "# A page\n\n```{note}\n:collapsible: closed\n\nWords.\n```\n",
    }
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build", f"book_chromium={browser}")
    assert done.returncode == 2
    assert message in done.stderr
    assert "Traceback" not in done.stderr
    assert list(tmp_path.rglob("*.pdf")) == []


def test_a_print_that_fails_once_is_made_again(tmp_path):
    once = '[ -e "$0.failed" ] || {{ touch "$0.failed"; set -- --blink-settings=scriptEnabled=false "$@"; }}'
    (tmp_path / "browser.sh").write_text(SPOILT.replace("{}", once).format(), encoding="utf-8")
    source = write_project(tmp_path / "pages", {"index.md": "# A page\n\nText.\n"})
    print_pages(source, tmp_path / "build", f"book_chromium=sh {tmp_path / 'browser.sh'}")
    assert (tmp_path / "browser.sh.failed").exists()


UNTIDY = [
    ("The verdict is ✅ here, ❌ there, and ✅ once more. Mind the ⚠️ sign.", None),
    ("```{image} words.svg\n:alt: Some words.\n```", None),
    ("## A part", None),
    ("## Another part", None),
    ("Write <name> and List<String> into the <output folder>, not into <body></body>, and never write </div>.", None),
    ("The tags <title>pagename</title>, <select>choice</select> and <template>shape</template> are closed.", None),
    ('A file begins with <?xml version="1.0"?> or with <!DOCTYPE html> and has <link> or <img> in it.', None),
    ('<iframe src="https://example.org/film" width="90" height="30"></iframe>', None),
    ('<video src="film.mp4" width="90"></video>', None),
    ('<div class="graphviz"><object data="graph.svg" type="image/svg+xml">two nodes</object></div>', None),
    ('<svg width="90" height="30"><title>A map</title><image href="https://example.org/map.png" width="30" height="30"/></svg>', None),
    ('<div id="chart"></div><script>document.getElementById("chart").textContent = "drawn";</script>', None),
    ("A third is `⅓` in code, and two of them are ⅔ in the text.", None),
    ('See <a href="../notes.txt">the notes</a> first.', None),
    ('<p><img src="_images/grey.png"> <img src="_images/grey.png" alt=""></p>\n\n![Grey.](grey.png)', None),
]
WARNINGS = [
    ("title", "index.md:1", "The start page has no title of its own, so the PDF is called 'Hall review'"),
    ("language", "conf.py:1", "The setting language isn't there, so the text is marked as English"),
    ("sign", "index.md:1", "The sign ✅ (U+2705), here and in 2 more places, is printed as ✓"),
    ("sign", "index.md:1", "The sign ❌ (U+274C), here and in 1 more place, is printed as ✗"),
    ("sign", "index.md:1", "The sign ⚠ (U+26A0) isn't in the typefaces of the book"),
    ("sign", "conf.py:4", "The sign ⚡ (U+26A1) isn't in the typefaces of the book"),
    # The typefaces of the text have this one, and that of the code doesn't.
    ("sign", "index.md:27", "The sign ⅓ (U+2153) isn't in the typefaces of the book"),
    ("drawing", "index.md:3", "The drawing words.svg has words that are hard to read: 'small' has 5.7 pt, 'grey' has 5.7:1"),
    *[
        ("html", f"index.md:{line}", f"The browser takes {tag} for a tag")
        for line, tags_ in {
            11: ["<name>", "<String>", "<output folder>", "<body>", "</div>"],
            13: ["<title>", "<select>", "<template>"],
            15: ['<?xml version="1.0"?>', "<!DOCTYPE html>", "<link>", "<img>"],
        }.items()
        for tag in tags_
    ],
    *[("html", f"index.md:{line}", f"The page contains <{tag}>, and paper can't show it") for line, tag in ((17, "iframe"), (19, "video"), (25, "script"))],
    ("html", "index.md:21", "The page contains <object>, and paper can't show it. Put a picture in its place, with a description. Graphviz draws"),
    ("html", "index.md:23", "The picture https://example.org/map.png in an <svg> isn't shown"),
    ("link", "index.md:29", "The link 'the notes' leads to the file ../notes.txt, which doesn't come with the PDF"),
    ("html", "index.md:31", 'The picture <img src="_images/grey.png"> has no description'),
]
SOFT = ["title", "language", "sign", "drawing", "html", "link"]


@pytest.fixture(scope="module")
def untidy(tmp_path_factory):
    """Print a report whose `conf.py` says next to nothing, and return its source with what was printed."""
    words = '<text x="5" y="5" font-size="2">small</text><text x="5" y="15" fill="#666666">grey</text>'
    # An empty name is no name, so that of the folder stands in.
    settings = 'project = ""\nbook_subtitle = "Read ✅, ❌ and ⚡"\n'
    pages = {"conf.py": settings, "index.md": page_of(UNTIDY)[0], "words.svg": DRAWING.format(words), "grey.png": grey_picture(9, 9)}
    folder = tmp_path_factory.mktemp("untidy")
    source = write_project(folder / "Hall review", pages, settings={})
    return source, print_pages(source, folder / "build", strict=False)


@pytest.mark.parametrize(("kind", "where", "message"), WARNINGS)
def test_what_a_writer_should_know_gives_a_warning(untidy, kind, where, message):
    found = [line for line in untidy[1].log.splitlines() if f"{where}: WARNING: {message}" in line]
    assert len(found) == 1, untidy[1].log
    assert found[0].endswith(f"[book.{kind}]")


def test_what_gives_a_warning_is_printed(untidy):
    document = untidy[1]
    # Every warning is one of those above, or MyST's own on the level of the first heading.
    ours = [line for line in document.log.splitlines() if "WARNING" in line and "[myst.header]" not in line]
    assert len(ours) == len(WARNINGS), ours
    assert document.pdf.name == "Hall review.pdf"
    assert [mark.title for mark in outline(document.pdf)] == ["Hall review", "A part", "Another part"]
    assert PdfReader(str(document.pdf)).trailer["/Root"]["/Lang"] == "en"
    with pdfplumber.open(str(document.pdf)) as pdf:
        text = " ".join(pdf.pages[0].extract_text().split())
        letters = pdf.pages[0].chars
    # A sign from another typeface can stand higher than its line, so these words are read in the order in which the page draws them,
    # without the spaces, since none is drawn where a line ends.
    drawn = "".join(letter["text"] for letter in letters if letter["text"].strip())
    assert "Read✓,✗and" in drawn
    assert "Theverdictis✓here,✗there,and✓oncemore.Mindthe⚠sign." in drawn
    # The large letters have no ✗ of their own, and the typeface of the code gives it to them.
    assert {letter["fontname"].partition("+")[2] for letter in letters if letter["text"] == "✗"} == {"Iosevka"}
    assert "small" in text
    assert "grey" in text
    assert "See the notes first." in text


def test_a_pdf_names_no_folder_of_the_machine(untidy):
    """A link to a file would carry the whole path of the file into the PDF."""
    source, document = untidy
    writer = PdfWriter(clone_from=str(document.pdf))
    held = [item.get_data() if hasattr(item, "get_data") else b"" for item in writer._objects] + [repr(writer._objects).encode()]
    assert any(b"Skia" in piece for piece in held)
    assert [piece[:200] for piece in held if str(source.parent).encode() in piece or b"file:" in piece] == []


def test_a_warning_can_be_switched_off_by_its_name(untidy, tmp_path):
    named = ",".join(["myst.header", *(f"book.{kind}" for kind in SOFT)])
    page = untidy[0] / "index.md"
    # LibreOffice could fetch this picture, so the ODT stops for it.
    page.write_text(page.read_text(encoding="utf-8").replace('<image href="https://example.org/map.png" width="30" height="30"/>', ""), encoding="utf-8")
    document = print_pages(untidy[0], tmp_path / "build", "book_odt=1", f"suppress_warnings={named}")
    assert "WARNING" not in document.log
    # The ODT leaves out the same things as the PDF and no other ones.
    odt = Odt(document)
    held = " ".join(plain(odt.body).split())
    assert "The verdict is ✓ here, ✗ there, and ✓ once more. Mind the ⚠ sign." in held
    assert "into the , not into" in held
    assert "See the notes first." in held
    assert [link.get(q("xlink:href")) for link in odt.links] == []




def test_a_clean_page_says_nothing(tmp_path):
    """Everything here is near to something that stops a build or gives a warning."""
    name = "a_name/that.nobody-can_break/into_two_lines/without_a.sign"
    package = "".join(f"| petgraph | `{name}` | `{name}` |\n" for _ in range(4))
    page = f"""# A page on `List<int>`

It costs $5, or $6 → 7 ✓ ✗ ≤ ½ • ⏱. The tree is `├── docs`, and [the web](https://example.org/photo.png) has a photo.

H<sub>2</sub>O is <b>wet</b>, <span style="color: #004750">coloured</span> and<br>broken and<br/>broken\
again, and <https://example.org> is an address.

<details>
<summary>What HTML is for</summary>

<p align="center">It centres a line.

</details>

<div>

<!-- Nobody has to see this. -->

</div>

Nobody puts `{"a long command " * 12}` on one line.

```{{figure}} words.svg

A caption tells what the drawing shows.
```

| A | B | C | D |
| --- | --- | --- | --- |
{f"| `{name}` " * 4}|

| Package | File | Test |
| --- | --- | --- |
{package}
- A list has a listing, whose rows begin with tabs or have more signs than a line of the page:

  ```text
{"\t" * 9}{"x" * 50} endofthefirst
  {"y" * 200} endofthesecond
  ```

- Its second item has a line that fits the column but not the list, and one whose signs are twice as wide:

  ```text
  {"z" * 66}
  ```

  ```text
  {"⏩" * 40} endofthethird
  ```

  - secondlevel
    - thirdlevel
"""
    words = '<text x="5" y="10" font-size="3.36" fill="#595959">words</text>'
    document = print_pages(write_project(tmp_path / "pages", {"index.md": page, "words.svg": DRAWING.format(words)}), tmp_path / "build")
    assert "WARNING" not in document.log
    assert tags(document.pdf, FORMS["report"])[1] == ["A caption tells what the drawing shows."]
    with pdfplumber.open(str(document.pdf)) as pdf:
        ends = [word["x1"] for word in pdf.pages[0].extract_words() if word["text"] == "command"]
        begins = {word["text"]: word["x0"] * POINT for page in pdf.pages for word in page.extract_words()}
        copied = Counter(re.findall(r"[^\W_]+", " ".join(page.extract_text() for page in pdf.pages)))
        rows = [(line["text"], is_marked(page, line)) for page in pdf.pages for line in page.extract_text_lines()]
    # Where a long line of code goes on, an arrow stands before it, and it is drawn, so that no copy holds it. The first
    # row of the listing with the tabs holds nothing else than their room.
    assert [mark for text, mark in rows if re.match("yy|zz|⏩|xx|z$", text)] == [True, False, True, True, True, False, True, False, True]
    # Code within a sentence stays in the column, and none of its words is printed on another one.
    assert len(ends) == 12
    assert max(ends) < FORMS["report"].column_area()[1] + 1
    # The long names break behind their signs, and no part of the tables is lost.
    assert {copied[part] for part in ("nobody", "into", "lines", "without")} == {12}
    assert copied["petgraph"] == 4
    assert copied["Package"] == copied["endofthefirst"] == copied["endofthesecond"] == copied["endofthethird"] == 1
    # A browser moves each list in by ten millimetres, and a deep one would lose half of its lines' length.
    assert [round(begins[deep] - begins[above], 1) for deep, above in (("secondlevel", "Its"), ("thirdlevel", "secondlevel"))] == [5.0, 5.0]
    assert [mark.title for mark in outline(document.pdf)] == ["A page on List<int>"]
