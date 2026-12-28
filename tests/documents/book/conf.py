"""Configure a small book with every part that a book can have."""

project = "Garden station"
release = "2.1"
author = "The Fernhill garden club"
language = "en"
today = "26 December 2026"
extensions = ["myst_parser", "sphinxext.book"]
exclude_patterns = ["_build"]
myst_enable_extensions = ["fieldlist"]
html_baseurl = "https://docs.example.org/garden-station/"

book_subtitle = "How to read the air, the rain and the soil, and how to trust what you read."
book_parts = {"preface": "preface", "glossary": "glossary", "index": "genindex", "quick-reference": "quick-reference"}
book_front_picture = "front.svg"
book_back_picture = "back.svg"
book_licence_file = "LICENCE.txt"
