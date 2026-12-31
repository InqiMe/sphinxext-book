"""The builder: one HTML page from all documents, printed to a PDF, and checked."""

import re
import secrets
import shutil
import tempfile
from html import escape, unescape
from pathlib import Path
from typing import Any

from docutils import nodes
from sphinx.application import Sphinx
from sphinx.builders.singlehtml import SingleFileHTMLBuilder
from sphinx.config import Config
from sphinx.util import logging
from sphinx.util.i18n import format_date

from sphinxext.book import drawings, faults, heads, numbers, parts, settings, signs, structure, words
from sphinxext.book.faults import Fault
from sphinxext.book.forms import BOUND_REACH, BOUND_TABLE_INSET, BOX_EDGE, COLUMN, FACES, FONTS, FORMS, OUTSET, STEP
from sphinxext.book.heads import PageKind
from sphinxext.book.numbers import Expected
from sphinxext.book.odt.office import write_odt
from sphinxext.book.preparing import prepare
from sphinxext.book.printing import Printer, browser_command
from sphinxext.book.translator import BookTranslator, drawing_element, mark_element

logger = logging.getLogger(__name__)

# What a notebook's output may be on paper, best first.
NOTEBOOK_OUTPUTS = [
    "image/svg+xml",
    "image/png",
    "image/jpeg",
    "text/html",
    "text/markdown",
    "text/latex",
    "text/plain",
]


def add_notebook_outputs(app: Sphinx, config: Config) -> None:
    """Tell MyST-NB, where a project uses it, which outputs this builder shows.

    MyST-NB chooses a cell's output by the builder's name and drops every output for a name it does not know. The
    project's own entries come later in the list, so they still decide.
    """
    if hasattr(config, "nb_mime_priority_overrides"):
        ours = [(BookBuilder.name, kind, 10 * (place + 1)) for place, kind in enumerate(NOTEBOOK_OUTPUTS)]
        config.nb_mime_priority_overrides = [*ours, *config.nb_mime_priority_overrides]


class BookBuilder(SingleFileHTMLBuilder):
    """Print all documents as one PDF."""

    name = "book"
    epilog = "The PDF is in %(outdir)s."
    default_translator_class = BookTranslator
    add_permalinks = False
    search = False
    # On a website a picture with a width leads to its file.
    html_scaled_image_link = False
    stylesheets = ("book.css", "build.css")

    def init(self) -> None:
        config = self.config
        faults.stop([Fault("conf.py", message) for message in settings.setting_faults(config, self.srcdir, self.confdir)])
        browser = browser_command(config.book_chromium)
        # Without one, the settings have a fault.
        assert browser is not None
        self.browser = browser
        self.form = FORMS[config.book_form]
        # The name of the project, or that of its folder where nobody has set one or where it is empty.
        named = config.project.strip() and config.project != config.values["project"].default
        self.project = config.project if named else Path(self.srcdir).name
        self.words = words.WORDS[words.known_language(config.language) or "en"]
        self._look_at_language()
        super().init()

    def _look_at_language(self) -> None:
        """Warn where the text gets marked as English by default, or where the package has no words in its language."""
        config = self.config
        location = f"{Path(self.confdir) / 'conf.py'}:1"
        # Sphinx has "en" as the default, and only these two say whether somebody has set it.
        if "language" not in config.overrides and "language" not in config._raw_config:
            logger.warning(
                "The setting language isn't there, so the text is marked as English. A screen reader needs the right one. "
                'Write language = "en" or another one into this file.',
                location=location, type="book", subtype="language",
            )  # fmt: skip
        elif words.known_language(config.language) is None:
            logger.warning(
                "The package has words of its own in English and German, and the setting language says %r. "
                "So 'Contents', 'page' and such words are printed in English.",
                config.language, location=location, type="book", subtype="language",
            )  # fmt: skip

    def get_theme_config(self) -> tuple[str, dict[str, str | int | bool]]:
        return "book", {}

    def init_css_files(self) -> None:
        self._css_files = []
        for name in self.stylesheets:
            self.add_css_file(name, priority=200)

    def add_css_file(self, filename: str, **kwargs: Any) -> None:
        # The page carries its own stylesheets and no other. An extension's stylesheet for the website, such as a
        # notebook's, would change the page's widths behind the back of the rules that fit the blocks.
        if filename in self.stylesheets:
            super().add_css_file(filename, **kwargs)

    def init_js_files(self) -> None:
        self._js_files = []

    def get_output_path(self, page_name: str, /) -> Path:
        # The start page may have any name, and what reads the page afterwards need not know it.
        return self.outdir / "index.html"

    def get_target_uri(self, docname: str, typ: str | None = None) -> str:
        # Every page is in this one file. That holds for the index as well, which Sphinx takes for a page of the website.
        return f"#document-{docname}"

    def page_kind(self, section: nodes.section) -> str:
        """Return the name of the pages on which a top-level section stands. Each chapter has pages of its own kind."""
        if not self.form.covers:
            # Chromium begins a new page where the kind of the pages changes, and a report goes on without one.
            return "auto"
        for chapter in self.prepared.chapters:
            if chapter.section is section:
                return f"chapter-{chapter.number}"
        return section.get("part") or ("contents" if "contents-page" in section["classes"] else "front")

    def assemble_doctree(self) -> nodes.document:
        self.prepared = prepare(self)
        return self.prepared.tree

    def get_doc_context(self, docname: str, body: str, metatags: str) -> dict[str, Any]:
        context = super().get_doc_context(docname, body, metatags)
        config, release = self.config, signs.plain(self.config.release)
        context["book"] = {
            "title": self.prepared.title,
            "title_marks": mark_element(self.prepared.title_marks),
            "anchor": structure.TITLE_ANCHOR,
            "document_title": " ".join(filter(None, [self.prepared.title, release])),
            "subtitle": signs.plain(config.book_subtitle),
            "author": signs.plain(config.author),
            "release": release,
            "date": signs.plain(config.today) or format_date(config.today_fmt or self.words["date"], language=config.language),
            "words": self.words,
            "form": config.book_form,
            "covers": self.form.covers,
            "front_picture": self._picture(config.book_front_picture, "front"),
            "back_picture": self._picture(config.book_back_picture, "back"),
            "online": parts.online_address(config.html_baseurl),
            "rights": self._rights(),
            # Nobody who wrote a drawing can know the word that lets a script of the page run.
            "nonce": secrets.token_urlsafe(16),
            "odt": config.book_odt,
            "foot": self._foot(),
        }
        return context

    def _foot(self) -> str:
        """Return what stands at the foot of every page: the project's name with its version."""
        return signs.plain(" ".join(filter(None, [self.project, self.config.release])))

    def _picture(self, name: str, cover: str) -> str:
        """Return a drawing of a cover as an element of the page. It says nothing that a page doesn't explain."""
        if not name or not self.form.covers:
            return ""
        return drawing_element(self.srcdir, name, cover).replace("<svg", '<svg aria-hidden="true"', 1)

    def _rights(self) -> dict[str, str | list[str]]:
        """Return what the page of rights and facts holds, or nothing where the project names no licence."""
        config = self.config
        if not config.book_licence_file or not self.form.covers:
            return {}
        text = (self.confdir / config.book_licence_file).read_text(encoding="utf-8")
        name, line, paragraphs = parts.licence_paragraphs(signs.plain(text))
        address = parts.online_address(config.html_baseurl)
        code = parts.scan_code(address, 32, self.words["scan_code"]) if address else ""
        return {"licence": name, "line": line, "paragraphs": paragraphs, "code": code}

    def chapter_address(self, section: nodes.section) -> str:
        """Return the line that leads from a chapter to its page online, or nothing without an address."""
        for chapter in self.prepared.chapters:
            if chapter.section is section:
                address = escape(parts.online_address(self.config.html_baseurl, chapter.docname))
                # The words take the place of an address that is too long for a line.
                short = escape(self.words["chapter_online"])
                return f'<p class="online"><a href="{address}" data-words="{short}">{address}</a></p>\n' if address else ""
        return ""

    def write_page(self) -> Path:
        """Finish the HTML page, with its pictures, its fonts and its stylesheets beside it, and return its file.

        Its page numbers are still missing, since only a print knows them.
        """
        self.copy_image_files()
        self.copy_static_files()
        shutil.copytree(FONTS, self.outdir / "_static" / "fonts", dirs_exist_ok=True)
        (self.outdir / "_static" / "build.css").write_text(self._build_stylesheet(), encoding="utf-8")
        return self.get_output_path(self.config.root_doc)

    def finish(self) -> None:
        page = self.write_page()
        # The PDF gets its place only after its checks, so a wrong one never lies there. The folder is one of the build's
        # own, because a browser that is installed as a snap has a temporary folder of the system for itself alone.
        with tempfile.TemporaryDirectory(prefix="print-", dir=self.outdir) as folder:
            printer = Printer(self.browser, self.form, self.prepared.printable, page, Path(folder) / "printed.pdf")
            faults.stop([*self.prepared.faults, *printer.layout_faults()])
            printer.print_settled()
            finished = Path(folder) / "finished" / f"{self.project.replace('/', '-')}.pdf"
            finished.parent.mkdir()
            headings = [heading.words for heading in printer.headings]
            descriptions = self._index_descriptions(printer)
            heads.finish(printer.pdf, finished, self.form, printer.opening_pages(), headings, descriptions)
            lines, wrong = numbers.compare(finished, self._expected_numbers(printer), self.words["page"])
            for line in lines:
                logger.info(line)
            faults.stop([*wrong, *drawings.hard_words(finished, self.prepared.pictures)])
            finished.replace(self.outdir / finished.name)
            # The ODT comes last, so that nothing that goes wrong with it costs the PDF.
            odt = finished.with_suffix(".odt")
            target, written = self.outdir / odt.name, False
            try:
                if self.config.book_odt:
                    self._write_odt(printer, odt)
                    odt.replace(target)
                    written = True
            finally:
                if not written and target.is_file():
                    # Somebody may have gone on writing in it, so nothing takes it away.
                    logger.info("%s is from an earlier build, and this one has written none, so it stays as it is.", odt.name)

    def _write_odt(self, printer: Printer, target: Path) -> None:
        """Write the ODT. The page for it lies beside the other one meanwhile, since it names the same pictures."""
        with tempfile.NamedTemporaryFile(prefix="odt-", suffix=".html", dir=self.outdir) as file:
            printer.write_odt_page(Path(file.name))
            write_odt(Path(file.name), FONTS, target)

    def _index_descriptions(self, printer: Printer) -> dict[tuple[int, str], str]:
        """Return the words that say where each number of the index leads, by the number's page and its target."""
        if not printer.places:
            return {}
        first = printer.pages["book-index"]
        begins = [printer.pages[section["ids"][0]] for section in self.prepared.own_sections]
        after = min((page for page in begins if page > first), default=printer.page_count() + 1)
        return {
            (page, numbers.destination(place.anchor)): f"{place.entry}, {self.words['page']} {printer.pages[place.anchor]}"
            for place in printer.index_places
            for page in range(first, after)
        }

    def _expected_numbers(self, printer: Printer) -> list[Expected]:
        """Return every place whose page the book prints: in the contents, in a reference and in the index."""
        titles = self.prepared.titles
        headings = {heading.anchor: heading.words for heading in printer.headings}
        text = printer.page.read_text(encoding="utf-8")
        listed = [unescape(name) for name in re.findall(r'<span class="page-number" data-page-of="([^"]*)">', text)]
        contents = [Expected("contents", name, headings[name], titles[name].pieces, titles[name].where) for name in listed]
        references = [
            Expected("reference", one.anchor, one.words, titles[one.section].pieces if one.section in titles else [one.words], one.where)
            for one in self.prepared.references
        ]
        index = [Expected("index", place.anchor, place.entry, place.pieces, place.where) for place in printer.index_places]
        return [*contents, *references, *index]

    def _build_stylesheet(self) -> str:
        """Return the stylesheet of this build: the fonts, the widths and the pages with their heads."""
        form = self.form
        rules = [
            f'@font-face {{ font-family: "{family}"; font-weight: {weight}; font-style: {style}; src: url("fonts/{name}"); }}'
            for family, weight, style, name in FACES
        ]
        # The text begins this far inside the area that the browser lays out, and a table of many columns this far outside
        # the text.
        table = form.margins[3] - (BOUND_TABLE_INSET if form.bound else OUTSET)
        start = BOUND_REACH if form.bound else table
        rules.append(
            f":root {{ --column: {COLUMN:g}mm; --block: {form.block:g}mm; --outset: {form.table_width:g}mm; "
            f"--inset-start: {start:g}mm; --table-start: {table:g}mm; --page: {form.height:g}mm; "
            f"--step-in: {STEP:g}mm; --box-edge: {BOX_EDGE:g}mm; }}"
        )
        kinds = []
        if form.covers:
            introduction = self.words["introduction"] if self.prepared.has_introduction else ""
            kinds = [PageKind("front", "", introduction), PageKind("contents", "", self.words["contents"])]
            opened = [(f"chapter-{chapter.number}", chapter.section) for chapter in self.prepared.chapters]
            opened += [(section["part"], section) for section in self.prepared.own_sections]
            kinds += [PageKind(name, section.get("number", ""), structure.plain_title(section)) for name, section in opened]
        rules.append(heads.page_rules(form, kinds, self._foot()))
        return "\n".join(rules) + "\n"
