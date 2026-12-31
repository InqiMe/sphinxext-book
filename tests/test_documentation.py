"""The documentation's examples build and run, its links lead somewhere, and its claims hold.

The documentation is the README and the pages in ``docs/``. The tests read them together, so a table or a checked sentence may stand
on any page, but only on one.
"""

import ast
import os
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

import pdfplumber
import pytest
from conftest import DOCUMENTS, build, print_pages, write_project
from PIL import Image

import sphinxext.book
from sphinxext.book import command, printing
from sphinxext.book.forms import CODE_ADVANCE, CODE_PADDING, COLUMN, FORMS
from sphinxext.book.printing import outline
from sphinxext.book.settings import SETTINGS
from sphinxext.book.structure import PARTS

ROOT = Path(__file__).parents[1]
DOCS = sorted(f"docs/{path.name}" for path in (ROOT / "docs").glob("*.md"))
PAGES = {name: (ROOT / name).read_text(encoding="utf-8") for name in ["README.md", *DOCS]}
README = PAGES["README.md"]
DOCUMENTATION = "\n".join(PAGES.values())
# With each run of whitespace made one space, a sentence matches even where a page breaks it across lines.
PROSE = " ".join(DOCUMENTATION.split())
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
# PyPI shows the README too, so it links to the repository's files by these absolute addresses.
REPOSITORY = "https://github.com/InqiMe/sphinxext-book/"
RAW = "https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/"
BROWSER = os.environ.get("BOOK_CHROMIUM", "chromium")


def code_blocks(text, info):
    """Return the body of each code block of a page whose info string is `info`."""
    return re.findall(rf"^```{re.escape(info)}\n(.*?)^```$", text, re.M | re.S)


def table(first, second):
    """Return the rows of the only table that has these heads, without the marks of code in the first two columns."""
    [body] = re.findall(rf"^\| {first} \| {second} \|.*\n\|[-|]+\|\n((?:\|.*\n)+)", DOCUMENTATION, re.M)
    rows = [[cell.strip() for cell in line.strip("|").split(" | ")] for line in body.splitlines()]
    return {row[0].strip("`"): row[1].strip("`") for row in rows}


def without_code(text):
    """Return a page's text without its code blocks, whose lines can look like links or headings."""
    return re.sub(r"^(`{3,}).*?^\1$", "", text, flags=re.M | re.S)


def links(text):
    """Return the target of each link and each picture of a page."""
    text = without_code(text)
    return re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'\bsrc="([^"]+)"', text)


def anchors(text):
    """Return the anchor that GitHub gives each heading of a page."""
    headings = re.findall(r"^#+ (.+)$", without_code(text), re.M)
    return [re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings]


@pytest.mark.parametrize("name", [*PAGES, "ARCHITECTURE.md", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md"])
def test_each_link_into_the_repository_leads_to_a_file_and_a_heading(name):
    broken = []
    for link in links((ROOT / name).read_text(encoding="utf-8")):
        target, _, anchor = link.partition("#")
        for prefix in (f"{REPOSITORY}blob/main/", f"{REPOSITORY}tree/main/", RAW):
            if target.startswith(prefix):
                path = ROOT / target.removeprefix(prefix)
                break
        else:
            if urlsplit(link).scheme:
                continue
            path = (ROOT / name).parent / target if target else ROOT / name
        if not path.exists() or (anchor and anchor not in anchors(path.read_text(encoding="utf-8"))):
            broken.append(link)
    assert broken == []


def test_the_page_on_the_code_names_every_module():
    package = Path(sphinxext.book.__file__).parent
    modules = {str(path.relative_to(package)) for path in package.rglob("*.py") if path.name != "__init__.py"}
    assert set(re.findall(r"`((?:odt/)?\w+\.py)`", (ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8"))) == modules


def test_the_readme_leads_to_every_page_by_an_absolute_address():
    targets = [link.partition("#")[0] for link in links(README)]
    # A relative link would break on PyPI.
    assert [target for target in targets if not urlsplit(target).scheme] == []
    assert {f"{REPOSITORY}blob/main/{name}" for name in DOCS} <= set(targets)


def test_the_pictures_are_light_and_large_enough_to_read():
    pictures = sorted(link.removeprefix(RAW) for link in links(README) if link.startswith(RAW))
    assert pictures == sorted(f"images/{path.name}" for path in (ROOT / "images").iterdir())
    for name in pictures:
        with Image.open(ROOT / name) as picture:
            # The page's text has 10.5 pt, so it is 12 pixels high where a picture of 700 pixels is shown.
            assert picture.width >= 1400
            assert picture.convert("L").getpixel((20, 20)) == 255


def test_the_first_commands_print_a_report(tmp_path, monkeypatch):
    """The README's commands run as they stand, apart from the first three, which install the package in an environment of its own."""
    [_, block, *_] = re.findall(r"^```(?:bash|python)\n(.*?)^```$", "```bash\n```\n" + README, re.M | re.S)
    make, activate, install, new, printing_ = map(shlex.split, block.splitlines())
    assert make == ["python3", "-m", "venv", "venv"]
    assert activate == [".", "venv/bin/activate"]
    assert install == ["pip", "install", f"{PROJECT['name']}[markdown]"]
    monkeypatch.chdir(tmp_path)
    assert new.pop(0) == PROJECT["name"]
    assert command.main(new) == 0
    assert printing_.pop(0) == "sphinx-build"
    done = subprocess.run([sys.executable, "-m", "sphinx", *printing_, "-W", "-D", f"book_chromium={BROWSER}"], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    [pdf] = re.findall(r"The PDF is `([^`]+)`", PROSE)
    [page] = re.findall(r"write your report into `([^`]+)`", PROSE)
    assert (tmp_path / pdf).is_file()
    assert (tmp_path / page).is_file()


def test_the_documented_requirements_are_those_of_the_package():
    [python] = re.findall(r"You need Python (\S+) or later, and", PROSE)
    assert PROJECT["requires-python"] == f">={python}"
    [(lowest, major)] = re.findall(r"pip installs Sphinx for you, (\S+) or a later (\d+)\.x\.", PROSE)
    assert f"sphinx>={lowest},<{int(major) + 1}" in PROJECT["dependencies"]
    assert re.findall(r"If your Sphinx is older than (\S+), pip replaces it", PROSE) == [lowest]
    extras = set(re.findall(r"pip install \"sphinxext-book\[([^\]]+)\]\"", DOCUMENTATION))
    assert extras == set(PROJECT["optional-dependencies"])


def test_the_documented_settings_are_those_of_the_package():
    rows = table("Setting", "Default")
    assert {name: ast.literal_eval(default) for name, default in rows.items()} == SETTINGS
    [parts] = re.findall(r"own parts, by the names ([^.]+)\.", PROSE)
    assert tuple(re.findall(r'"([^"]+)"', parts)) == PARTS
    [found] = re.findall(r"takes the first of these commands that it finds: ([^.]+)\.", PROSE)
    assert tuple(re.findall(r"`([^`]+)`", found)) == printing.BROWSERS


def test_the_documented_warnings_are_those_of_the_package():
    source = Path(sphinxext.book.__file__).parent
    kinds = {kind for path in source.rglob("*.py") for kind in re.findall(r'subtype="(\w+)"', path.read_text(encoding="utf-8"))}
    assert set(table("Warning", "What it means")) == {f"book.{kind}" for kind in kinds}


def test_the_documented_widths_of_code_are_those_of_the_page():
    [(column, page)] = re.findall(r"If it has up to (\d+) characters, the listing stands in the column of the text\. If it has up to (\d+), the listing uses the margin too", PROSE)
    for number, width in ((column, COLUMN), (page, FORMS["report"].block)):
        assert int(number) == int((width - CODE_PADDING) / CODE_ADVANCE)


def test_the_documented_message_is_that_of_a_build(tmp_path):
    [shown] = code_blocks(PAGES["docs/messages.md"], "text")
    first, picture, formula = shown.splitlines()
    pages = {"index.md": "# A page\n\n" + "Words.\n\n" * 4 + "\n```{image} station.svg\n```\n" + "\n" * 17 + "```{math}\nx^2\n```\n", "station.svg": (DOCUMENTS / "book" / "station.svg").read_bytes()}
    done = build(write_project(tmp_path / "pages", pages), tmp_path / "build")
    [status] = re.findall(r"The build then ends with status (\d+)\.", PROSE)
    assert done.returncode == int(status)
    said = done.stderr.splitlines()
    assert first in said
    for line in (picture, formula):
        assert [other for other in said if other.startswith(line.removesuffix(" …"))], said


def test_the_documented_markup_prints(tmp_path):
    """One page holds every example of the page on writing, and the settings of a book are those of the page on books."""
    examples = code_blocks_of_markdown(PAGES["docs/writing.md"])
    assert len(examples) >= 5
    settings = "".join(code_blocks(PAGES["docs/books.md"], "python"))
    pages = {
        "conf.py": settings,
        "index.md": "# A book\n\n```{toctree}\n:hidden:\n\npreface\nchapter\nglossary\nquick-reference\n```\n",
        "preface.md": "# Preface\n\nWords.\n",
        "chapter.md": "# A chapter\n\n" + "\n\n".join(examples) + "\n\nWords.\n",
        "glossary.md": "# Glossary\n\nWords.\n",
        "quick-reference.md": "# Quick reference\n\nWords.\n",
        **{name: (DOCUMENTS / "book" / name).read_bytes() for name in ("front.svg", "back.svg", "station.svg")},
    }
    document = print_pages(write_project(tmp_path / "pages", pages, form="book"), tmp_path / "build")
    marks = {mark.title.replace("\xa0", " "): mark.page for mark in outline(document.pdf)}
    with pdfplumber.open(str(document.pdf)) as pdf:
        texts = [" ".join(page.extract_text().split()) for page in pdf.pages]
    chapter = marks["1 A chapter"]
    # The note in the margin has the first sentence alone.
    assert "The white plates around the sensor for the air." in texts[chapter - 1]
    assert "Type a word into the search" not in " ".join(texts)
    assert "A number behind a name is the page" in " ".join(texts)
    assert marks["1.1 What came out"] == chapter + 1
    assert list(marks)[-1] == "Quick reference"


def code_blocks_of_markdown(text):
    """Return the examples in Markdown of a page, which stand in fences of three or four signs."""
    return [body for _, body in re.findall(r"^(`{3,4})markdown\n(.*?)^\1$", text, re.M | re.S)]


def test_the_release_has_its_section_in_the_changelog():
    """The date is written when the release is due. At a tag, `release.yml` refuses a section that is still unreleased."""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    [version, *_] = re.findall(r"^## (\S+) \((?:\d{4}-\d{2}-\d{2}|unreleased)\)$", changelog, re.M)
    assert version == sphinxext.book.__version__


def test_the_example_is_what_the_package_prints_today(tmp_path):
    """The README leads to the finished PDF of a report, and `tools/draw_pictures.py` prints it again after a change."""

    def words_of(path):
        with pdfplumber.open(str(path)) as pdf:
            # A line can break elsewhere in another version of the browser.
            return len(pdf.pages), sorted(word for page in pdf.pages for word in page.extract_text().split())

    [example] = [link.removeprefix(f"{REPOSITORY}blob/main/") for link in links(README) if link.endswith(".pdf")]
    assert words_of(ROOT / example) == words_of(print_pages((ROOT / example).with_suffix(""), tmp_path).pdf)
