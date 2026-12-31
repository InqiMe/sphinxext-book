"""Let LibreOffice finish the document and save it as an ODT."""

import contextlib
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from sphinxext.book.faults import NO_ODT, OURS, Fault, fail, stop
from sphinxext.book.odt import finished
from sphinxext.book.odt.page import read_page
from sphinxext.book.odt.writer import Book

# The names of the program, by the packages that install it.
_PROGRAMS = ("soffice", "libreoffice")
# How many seconds LibreOffice gets for one document.
PATIENCE = 300
_MODULE = """\
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE script:module PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "module.dtd">
<script:module xmlns:script="http://openoffice.org/2000/script" script:name="Module1" script:language="StarBasic">{}</script:module>
"""
_FONTS = """\
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig><dir>{}</dir><cachedir>{}</cachedir><include>/etc/fonts/fonts.conf</include></fontconfig>
"""


def office_command() -> str:
    """Return the command that starts LibreOffice, or nothing where this machine has none."""
    return next(filter(shutil.which, _PROGRAMS), "")


def lacks_writer() -> bool:
    """Say whether LibreOffice is installed without its Writer, which has a package of its own on many systems.

    Each module has a file in the registry of the program. An installation that keeps that somewhere else counts as whole.
    """
    command = shutil.which(office_command())
    assert command is not None
    program = Path(command).resolve()
    registry = program.parent.parent / "share" / "registry"
    return registry.is_dir() and not (registry / "writer.xcd").is_file()


def write_odt(page: Path, fonts: Path, target: Path) -> None:
    """Write an ODT from the page that the browser has laid out for it. `fonts` is the folder of the typefaces."""
    book = Book(read_page(page))
    stop(book.faults(), NO_ODT)
    # A LibreOffice that is installed as a snap or a flatpak has a temporary folder of the system for itself alone.
    with tempfile.TemporaryDirectory(prefix="odt-", dir=target.parent) as name:
        folder = Path(name).resolve()
        source, saved = folder / "book.fodt", folder / "book.odt"
        source.write_text(book.write(), encoding="utf-8")
        # LibreOffice sees the typefaces of the document, to embed them.
        settings = folder / "fonts.conf"
        settings.write_text(_FONTS.format(escape(str(fonts.resolve())), escape(str(folder / "cache"))), encoding="utf-8")
        environment = {
            "BOOK_ODT_SOURCE": source.as_uri(),
            "BOOK_ODT_TARGET": saved.as_uri(),
            # What went wrong in the program, which has no other way to say it.
            "BOOK_ODT_SAID": (folder / "said.txt").as_uri(),
            # Where the text of a page begins, in hundredths of a millimetre.
            "BOOK_ODT_TOP": str(book.look.text_top * 100),
            "FONTCONFIG_FILE": str(settings),
            "HOME": str(folder),
        }
        # It runs a program in Basic only from a user's own library. So its first start makes a user, whose first module,
        # which is empty, gets the program.
        said = _start(folder, environment, "--terminate_after_init")
        module = folder / "office" / "user" / "basic" / "Standard" / "Module1.xba"
        if module.is_file():
            module.write_text(_MODULE.format(escape((Path(__file__).parent / "finish.bas").read_text(encoding="utf-8"))), encoding="utf-8")
            said += _start(folder, environment, "macro:///Standard.Module1.SaveAsOdt()")
        wrong = folder / "said.txt"
        if wrong.is_file():
            said += wrong.read_text(encoding="utf-8", errors="replace")
        if not saved.is_file():
            fail([Fault("conf.py", f"LibreOffice has written no ODT. It said:\n{said[-2000:]}")], NO_ODT)
        stop(finished.faults_of(saved, book), NO_ODT)
        saved.replace(target)


def _start(folder: Path, environment: dict[str, str], order: str) -> str:
    """Start LibreOffice with a user of its own, and return what it said."""
    command = [office_command(), f"-env:UserInstallation={(folder / 'office').as_uri()}", "--headless", "--norestore", order]
    # Python inside of LibreOffice must not load this process's packages in place of its own.
    outside = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"} | environment
    # A group of its own can be ended as a whole. The program that starts LibreOffice leaves the work to another one, which
    # would run on without it.
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=outside, start_new_session=True
    )
    try:
        return process.communicate(timeout=PATIENCE)[0]
    except BaseException as error:
        # Somebody who ends the build by hand doesn't reach this group either.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        if not isinstance(error, subprocess.TimeoutExpired):
            raise
    fail([Fault("the pages", f"LibreOffice hasn't finished after {PATIENCE} seconds, so it was ended. {OURS}")], NO_ODT)
