"""What stops a build: each fault with its place, and all of them in one message.

A build stops only where a reader would lose something. So a writer gets every reason at once, and doesn't have to print
again to find the next one.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from docutils import nodes
from sphinx.util import logging

logger = logging.getLogger(__name__)

# The end of a message about something that no page can cause.
OURS = "This is a fault of sphinxext-book and not of your pages, so please report it."
# What a build that stops says first. The ODT is begun when the PDF has its place already.
NO_PDF, NO_ODT = "The PDF isn't printed", "The PDF is printed, but no ODT is written"


@dataclass(frozen=True)
class Fault:
    """One reason not to print: where it stands, such as "index.md:12", and sentences on what is wrong and what helps."""

    where: str
    message: str


@dataclass(frozen=True)
class Passage:
    """Some words that are printed, with their place, such as "index.md:12"."""

    words: str
    where: str


def place(node: nodes.Node, folder: Path) -> str:
    """Return the file and the line of a node, such as "index.md:12". A file inside of the folder is named from there."""
    around = node
    while around is not None and not (around.source and around.line):
        around = around.parent
    if around is None:
        # A page that begins with something else than a block of its own has no line.
        around = next((inner for inner in node.findall() if inner.source and inner.line), None)
    if around is None:
        return "the pages"
    source = Path(around.source)
    if source.is_relative_to(folder):
        source = source.relative_to(folder)
    return f"{source}:{around.line}"


def stop(faults: list[Fault], first: str = NO_PDF) -> None:
    """End the build where there are faults."""
    if faults:
        fail(faults, first)


def fail(faults: list[Fault], first: str = NO_PDF) -> NoReturn:
    """End the build with status 2, with every fault in one message."""
    # Two parts of the build can find the same fault.
    faults = list(dict.fromkeys(faults))
    number = "1 reason" if len(faults) == 1 else f"{len(faults)} reasons"
    listed = "\n".join(f"{fault.where}: {fault.message}" for fault in faults)
    logger.error("%s, for %s:\n%s", first, number, listed)
    # Sphinx takes every other exception for a crash, shows a piece of code and asks for a report to its own makers.
    raise SystemExit(2)
