"""Configure a review as a report without covers."""

project = "Review of the check for double bookings"
language = "en"
today = "26 December 2026"
extensions = ["myst_parser", "sphinxext.book"]
exclude_patterns = ["_build"]
myst_heading_anchors = 3

book_form = "report"
book_subtitle = "Can Fernhill’s town hall give one room to two groups at once?"
