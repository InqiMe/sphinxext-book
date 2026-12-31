"""The command `sphinxext-book`, which starts a new report."""

import argparse
import datetime
import shlex
import sys
from pathlib import Path

from sphinx.util.i18n import format_date

from sphinxext.book.words import WORDS

CONF = """\
language = "{language}"
today = "{today}"
extensions = ["myst_parser", "sphinxext.book"]
exclude_patterns = ["_build"]
book_form = "report"
"""


def main(arguments: list[str] | None = None) -> int:
    """Run the command with its arguments, and return its status."""
    parser = argparse.ArgumentParser(prog="sphinxext-book", description="Print Sphinx pages as a book or a report.")
    commands = parser.add_subparsers(required=True, metavar="<command>")
    new = commands.add_parser("new", help="start a new report", description="Write the first page and the settings of a new report.")
    new.add_argument("folder", type=Path, help="the folder for the report, which is made if it doesn't exist")
    new.add_argument("--language", choices=list(WORDS), default="en", help="the language of the report")
    options = parser.parse_args(arguments)
    try:
        _write_report(options.folder, options.language)
    except OSError as error:
        print(f"The report can't be started, because of {error.filename}: {error.strerror}.", file=sys.stderr)
        return 2
    return 0


def _write_report(folder: Path, language: str) -> None:
    words = WORDS[language]
    today = format_date(words["date"], date=datetime.datetime.now(), language=language)
    files = {
        "index.md": f"# {words['new_title']}\n\n{words['new_text']}\n",
        "conf.py": CONF.format(language=language, today=today),
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        try:
            # A file that is there already is never opened for writing, so a finished review can't be lost.
            with (folder / name).open("x", encoding="utf-8") as file:
                file.write(text)
        except FileExistsError:
            print(f"{folder / name} already exists and stays as it is.")
        else:
            print(f"{folder / name} is written.")
    settings = folder / "conf.py"
    if b"sphinxext.book" not in settings.read_bytes():
        # Without the extension, Sphinx doesn't know the builder that the command below names.
        print(f'{settings} doesn\'t name this package yet. Put "myst_parser" and "sphinxext.book" into its extensions, and add book_form = "report".')
    print("Print the report with this command:")
    print(shlex.join(["sphinx-build", "-M", "book", str(folder), str(folder / "_build")]))
