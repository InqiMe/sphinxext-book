"""The settings of the package in `conf.py`: their defaults, and what can be wrong with them before a page is read."""

import importlib.util
import shlex
from pathlib import Path

from sphinx.config import Config

from sphinxext.book import drawings, structure
from sphinxext.book.forms import FORMS
from sphinxext.book.odt.office import lacks_writer, office_command
from sphinxext.book.printing import browser_command

type Value = str | bool | dict[str, str]

# Every value has to be of the same type as the default.
SETTINGS: dict[str, Value] = {
    # The form of the pages: "book", "bound-book" for printing on both sides, or "report" without covers.
    "book_form": "book",
    # Whether the same document is written as an ODT too, for LibreOffice.
    "book_odt": False,
    # The line under the title.
    "book_subtitle": "",
    # The pages of a book's own parts, by "preface", "glossary", "index" and "quick-reference".
    "book_parts": {},
    # The SVG files on the covers of a book. Without them both covers have a band at the foot.
    "book_front_picture": "",
    "book_back_picture": "",
    # The licence file, whose words and copyright line stand on the back of the title page.
    "book_licence_file": "",
    # The command that starts the browser, with its arguments where it needs some. Without it, the build looks for
    # Chromium, Google Chrome and Microsoft Edge.
    "book_chromium": "",
}
# Sphinx's own settings that the pages print. Sphinx only warns of a number such as `release = 2.1`.
_PRINTED: dict[str, Value] = {"project": "", "author": "", "release": "", "today": ""}
_BROWSERS = "Install Chromium, Google Chrome or Microsoft Edge, or name the command of such a browser in book_chromium."


def setting_faults(config: Config, srcdir: Path, confdir: Path) -> list[str]:
    """Return what is wrong with the settings, before any page is read."""
    kinds = SETTINGS | _PRINTED
    found = [fault for name, default in kinds.items() if (fault := _type_fault(name, config[name], default))]
    if found:
        # The other checks read these values.
        return found
    found.append(_browser_fault(config.book_chromium))
    if config.book_form not in FORMS:
        found.append(f"book_form is {config.book_form!r}, and it can only be 'book', 'bound-book' or 'report'.")
    if config.book_odt and config.book_form == "bound-book":
        found.append("book_odt writes no bound book, since binding is for paper. Set book_form = \"book\", or leave out book_odt.")
    if config.book_odt and not office_command():
        found.append("LibreOffice wasn't found, and book_odt needs its Writer. Install LibreOffice, or leave out book_odt.")
    elif config.book_odt and lacks_writer():
        found.append("LibreOffice is there without its Writer, which book_odt needs. Install it too, or leave out book_odt. Many systems call the package libreoffice-writer.")
    for part in config.book_parts:
        # A page under another name would be left out of the chapters and printed nowhere.
        if part not in structure.PARTS:
            found.append(f"book_parts names {part!r}, and it can only name {', '.join(structure.PARTS)}.")
    if config.book_form != "report":
        found += [_cover_fault(srcdir, name) for name in (config.book_front_picture, config.book_back_picture) if name]
        if config.book_licence_file:
            found.append(_licence_fault(Path(confdir) / config.book_licence_file, config.book_licence_file))
            if config.html_baseurl and importlib.util.find_spec("segno") is None:
                found.append(
                    "The page of rights shows the address in html_baseurl as a code to scan, and the package that draws it "
                    'isn\'t there. Install it with: pip install "sphinxext-book[scan-code]"'
                )
    return list(filter(None, found))


def _type_fault(name: str, value: object, default: Value) -> str:
    if isinstance(default, str) and not isinstance(value, str):
        return f"{name} is {value!r}, and it has to be a text in quotation marks."
    if isinstance(default, bool) and not isinstance(value, bool):
        return f"{name} is {value!r}, and it has to be True or False."
    if isinstance(default, dict) and not (isinstance(value, dict) and all(isinstance(page, str) for page in value.values())):
        return f'{name} is {value!r}, and it has to name the page of each part, as in {{"glossary": "terms"}}.'
    return ""


def _browser_fault(setting: str) -> str:
    try:
        wanted = shlex.split(setting)
    except ValueError:
        return f"book_chromium is {setting!r}, and a quotation mark in it is never closed."
    if browser_command(setting) is not None:
        return ""
    if wanted:
        return f"The browser {wanted[0]!r}, which book_chromium names, isn't there. {_BROWSERS}"
    return f"No browser was found to print with. {_BROWSERS}"


def _cover_fault(srcdir: Path, name: str) -> str:
    if not name.lower().endswith(".svg"):
        return f"The file {name} isn't an SVG file, and a cover only takes SVG. Name one, or leave the cover without a picture."
    return drawings.drawing_fault(srcdir, name)


def _licence_fault(path: Path, name: str) -> str:
    named = f"The file {name}, which book_licence_file names,"
    if not path.is_file():
        return f"{named} isn't there. Correct its name."
    try:
        words = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"{named} isn't written in UTF-8. Save it in that encoding."
    return "" if words.strip() else f"{named} is empty. Put the words of your licence into it."
