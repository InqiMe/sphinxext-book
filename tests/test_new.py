"""Start a new report with the command, and print it as its writer would."""

import datetime
import re
import tomllib
from importlib.metadata import EntryPoint
from pathlib import Path

import pdfplumber
import pytest
from conftest import print_pages
from odt_checks import Odt, plain, q

from sphinxext.book import numbers
from sphinxext.book.words import WORDS

MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
}
CONF = """\
language = "{language}"
today = "{today}"
extensions = ["myst_parser", "sphinxext.book"]
exclude_patterns = ["_build"]
book_form = "report"
"""


@pytest.fixture
def command():
    """Return the program that the package installs under its own name."""
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return EntryPoint("sphinxext-book", project["scripts"]["sphinxext-book"], "console_scripts").load()


@pytest.mark.parametrize(("arguments", "language", "stroke"), [([], "en", ""), (["--language", "de"], "de", ".")])
def test_a_new_report_has_the_settings_of_a_report(tmp_path, command, arguments, language, stroke):
    folder = tmp_path / "reviews" / "hall-review"
    assert command(["new", str(folder), *arguments]) == 0
    day = datetime.date.today()
    today = f"{day.day}{stroke} {MONTHS[language][day.month - 1]} {day.year}"
    assert (folder / "conf.py").read_text(encoding="utf-8") == CONF.format(language=language, today=today)
    assert sorted(path.name for path in folder.iterdir()) == ["conf.py", "index.md"]


def test_a_new_german_report_prints_in_german(tmp_path, command, capsys):
    folder = tmp_path / "Prüfung der Halle"
    command(["new", str(folder), "--language", "de"])
    # The command says how to print, and the path is one word for a shell.
    assert f"sphinx-build -M book '{folder}' '{folder}/_build'" in capsys.readouterr().out
    with (folder / "index.md").open("a", encoding="utf-8") as page:
        page.write("\nSiehe [das Ende](#das-ende).\n" + "\nDiese Wörter brauchen nur Platz.\n" * 260 + "\n(das-ende)=\n## Das Ende\n\nSchluss.\n")
    document = print_pages(folder, tmp_path / "build", "book_odt=1")
    assert document.pdf.name == "Prüfung der Halle.pdf"
    with pdfplumber.open(str(document.pdf)) as pdf:
        first = pdf.pages[0].extract_text()
        last = len(pdf.pages)
    assert "Inhalt" in first
    assert "Contents" not in first
    assert f"das Ende (Seite {last})" in first
    assert [link["leads"] for link in numbers.links_of(document.pdf)] == [last, last]
    # The same words stand in the ODT, and it says that it is in German.
    odt = Odt(document)
    assert odt.meta.find(".//" + q("dc:language")).text == odt.language == "de"
    held = " ".join(plain(part) for part in (odt.body, odt.styles))
    assert "(Seite\u00a0" in held
    foreign = [english for name, english in WORDS["en"].items() if english != WORDS["de"][name] and re.search(rf"\b{re.escape(english)}\b", held)]
    assert foreign == []


def test_a_new_report_leaves_the_files_of_a_folder_alone(tmp_path, command, capsys):
    page, other = tmp_path / "index.md", tmp_path / "notes.md"
    for path in (page, other):
        path.write_bytes(b"# My own review\r\n\r\nIt is finished.\r\n")
    assert command(["new", str(tmp_path)]) == 0
    assert (tmp_path / "conf.py").is_file()
    assert page.read_bytes() == other.read_bytes() == b"# My own review\r\n\r\nIt is finished.\r\n"
    said = capsys.readouterr().out
    assert f"{page} was there already and stays as it is." in said
    assert "Put" not in said


@pytest.mark.parametrize(("settings", "missing"), [('project = "Mine"\n', True), ('extensions = ["sphinxext.book"]\n', False)])
def test_a_new_report_beside_other_settings_says_what_they_lack(tmp_path, command, capsys, settings, missing):
    """The command for the print fails as long as the settings don't name the extension."""
    (tmp_path / "conf.py").write_text(settings, encoding="utf-8")
    assert command(["new", str(tmp_path)]) == 0
    assert (tmp_path / "conf.py").read_text(encoding="utf-8") == settings
    said = capsys.readouterr().out
    assert ('Put "myst_parser" and "sphinxext.book" into its extensions, and add book_form = "report".' in said) == missing
