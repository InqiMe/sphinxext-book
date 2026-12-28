"""A Sphinx builder that prints pages as one PDF on A4 paper: a book, or a report without covers.

Switch it on with ``extensions = ["sphinxext.book"]`` and print with ``sphinx-build -M book <source> <build>``.
"""

from pathlib import Path

from sphinxext.book.builder import BookBuilder, add_notebook_outputs
from sphinxext.book.settings import SETTINGS

__version__ = "0.1.0"


def setup(app):
    """Register the builder, its theme and its settings."""
    app.add_builder(BookBuilder)
    app.connect("config-inited", add_notebook_outputs)
    app.add_html_theme("book", str(Path(__file__).parent / "theme" / "book"))
    for name, default in SETTINGS.items():
        # No page is read in another way for a setting, and the builder writes the whole document in every build.
        app.add_config_value(name, default, "", types=[type(default)])
    return {"version": __version__, "parallel_read_safe": True, "parallel_write_safe": False}
