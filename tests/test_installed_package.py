"""Print a report and a book with the built package, in an environment that holds nothing else.

The other tests import the code from ``src/``, or run beside the development tools. So they pass even when the wheel lacks a
typeface, or when ``pyproject.toml`` lacks a dependency that one of the tools brings along. This test runs only when
BOOK_PACKAGE_PYTHON names the Python of an environment with nothing but the wheel and its two extras, because making one needs the
network.
"""

import os
import subprocess
from pathlib import Path

import pytest
from conftest import DOCUMENTS
from pypdf import PdfReader

VARIABLE = "BOOK_PACKAGE_PYTHON"
PYTHON = os.environ.get(VARIABLE, "")
BROWSER = os.environ.get("BOOK_CHROMIUM", "chromium")


def run(*command):
    """Run a program without what this process imports, and return its output. It has to succeed."""
    outside = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True, check=False, env=outside)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@pytest.mark.skipif(not PYTHON, reason=f"set {VARIABLE} to try the built package")
@pytest.mark.parametrize("name", ["review", "book"])
def test_the_installed_package_prints_a_document(tmp_path, name):
    python = Path(PYTHON).absolute()
    # With -I, Python ignores the working directory, so only the wheel can answer.
    where = run(python, "-I", "-c", "import sphinxext.book; print(sphinxext.book.__file__)")
    assert Path(where.strip()).is_relative_to(python.parents[1])
    run(python, "-I", "-m", "sphinx", "-W", "-b", "book", "-D", f"book_chromium={BROWSER}", "-D", "book_odt=1", DOCUMENTS / name, tmp_path)
    (pdf,) = tmp_path.glob("*.pdf")
    # A wheel without the typefaces would print with those of the machine.
    faces = {str(font.get_object()["/BaseFont"]).partition("+")[2] for page in PdfReader(str(pdf)).pages for font in page["/Resources"]["/Font"].values()}
    assert {"SourceSans3-Regular", "SourceSerif4SmText-Regular", "Iosevka"} <= faces
    assert list(tmp_path.glob("*.odt"))


@pytest.mark.skipif(not PYTHON, reason=f"set {VARIABLE} to try the built package")
def test_the_installed_command_writes_a_report_that_prints(tmp_path):
    command = Path(PYTHON).absolute().with_name("sphinxext-book")
    run(command, "new", tmp_path / "hall-review")
    run(command.with_name("sphinx-build"), "-M", "book", tmp_path / "hall-review", tmp_path / "build", "-W", "-D", f"book_chromium={BROWSER}")
    assert (tmp_path / "build" / "book" / "hall-review.pdf").is_file()
