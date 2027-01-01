"""Print the pages of this folder as the package's manual, which is examples/manual.pdf."""

from sphinxext.book import __version__

project = "sphinxext-book"
author = "Inqi"
release = __version__
# The day of the release, as CHANGELOG.md has it.
today = "31 December 2026"
language = "en"
extensions = ["myst_parser", "sphinxext.book"]
# The page on accessibility is a long table for looking things up, so it stays on the web alone.
exclude_patterns = ["_build", "accessibility.md"]
myst_heading_anchors = 3

book_subtitle = "How to print Sphinx docs as a PDF, as a short report or as a whole book."
book_front_picture = "cover.svg"
book_licence_file = "../LICENSE"
