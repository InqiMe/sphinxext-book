"""Print the made-up documents once for all tests.

The environment variable BOOK_CHROMIUM holds the command that starts the browser, such as "chromium --no-sandbox" in a
container.
"""

import json
import os
import subprocess
import sys
import zlib
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

DOCUMENTS = Path(__file__).parent / "documents"
# On a server that runs checks, Sphinx prints its messages in colour, and the tests compare plain text. Every build inherits this.
os.environ["NO_COLOR"] = "1"
# What the `conf.py` of a small project says, where a test doesn't say something else.
SETTINGS = {"project": "A project", "today": "1 January 2026", "language": "en", "myst_heading_anchors": 3}


@dataclass(frozen=True)
class Printed:
    """One printed document: the folder of the build, the HTML page, the PDF, the ODT if there is one, and the build's log."""

    folder: Path
    page: Path
    pdf: Path
    odt: Path | None
    log: str


def build(source, folder, *settings, strict=True):
    """Print a folder of pages as a reader of the documentation would, and return the finished process.

    A strict build takes a warning for a fault, as a build on a server does.
    """
    command = [sys.executable, "-m", "sphinx", "-M", "book", str(source), str(folder)]
    command += ["-W", "--keep-going"] if strict else []
    for setting in (f"book_chromium={os.environ.get('BOOK_CHROMIUM', 'chromium')}", *settings):
        command += ["-D", setting]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def print_pages(source, folder, *settings, strict=True):
    """Print a folder of pages, which has to succeed, and in a strict build without a warning."""
    done = build(source, folder, *settings, strict=strict)
    log = done.stdout + done.stderr
    assert done.returncode == 0, log
    (pdf,) = (folder / "book").glob("*.pdf")
    return Printed(folder, folder / "book" / "index.html", pdf, next((folder / "book").glob("*.odt"), None), log)


def print_odt(document, folder):
    """Print the ODT of a document with LibreOffice, and return the document with that PDF in place of the other one.

    LibreOffice sees the typefaces of the machine alone, so the print shows what a reader without those of the book sees.
    """
    choices = {name: {"type": "boolean", "value": "true"} for name in ("PDFUACompliance", "ExportBookmarks")}
    command = ["soffice", f"-env:UserInstallation={(folder / 'office').as_uri()}", "--headless", "--norestore"]
    command += ["--convert-to", f"pdf:writer_pdf_Export:{json.dumps(choices)}", "--outdir", str(folder), str(document.odt)]
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=100, env={**os.environ, "HOME": str(folder)})
    pdf = folder / f"{document.odt.stem}.pdf"
    assert pdf.is_file(), done.stdout + done.stderr
    return replace(document, pdf=pdf)


@pytest.fixture(scope="session")
def printed_book(tmp_path_factory):
    return print_pages(DOCUMENTS / "book", tmp_path_factory.mktemp("book"), "book_odt=1")


@pytest.fixture(scope="session")
def printed_bound_book(tmp_path_factory):
    return print_pages(DOCUMENTS / "book", tmp_path_factory.mktemp("bound-book"), "book_form=bound-book")


@pytest.fixture(scope="session")
def printed_review(tmp_path_factory):
    return print_pages(DOCUMENTS / "review", tmp_path_factory.mktemp("review"), "book_odt=1")


@pytest.fixture(scope="session")
def odt_of_book(printed_book, tmp_path_factory):
    return print_odt(printed_book, tmp_path_factory.mktemp("odt-of-book"))


@pytest.fixture(scope="session")
def odt_of_review(printed_review, tmp_path_factory):
    return print_odt(printed_review, tmp_path_factory.mktemp("odt-of-review"))


def write_project(folder, pages, form="report", settings=SETTINGS):
    """Write a small project from its files' names and texts, and return its folder. Its `conf.py` adds to the usual one."""
    usual = {**settings, "extensions": ["myst_parser", "sphinxext.book"], "book_form": form}
    lines = "".join(f"{name} = {value!r}\n" for name, value in usual.items())
    for name, content in {**pages, "conf.py": lines + pages.get("conf.py", "")}.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return folder


def grey_picture(width=1, height=1):
    """Return a grey PNG file of a size in pixels."""
    size = width.to_bytes(4) + height.to_bytes(4) + bytes([8, 0, 0, 0, 0])
    rows = (b"\0" + b"\x80" * width) * height
    chunks = [(b"IHDR", size), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        len(data).to_bytes(4) + kind + data + zlib.crc32(kind + data).to_bytes(4) for kind, data in chunks
    )
