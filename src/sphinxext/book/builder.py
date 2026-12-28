"""The builder: one HTML page from all documents, printed to a PDF, and checked."""

import re
import secrets
import shutil
import tempfile
from html import escape, unescape
from pathlib import Path

from docutils import nodes
from sphinx.builders.singlehtml import SingleFileHTMLBuilder
from sphinx.util import logging
from sphinx.util.i18n import format_date

from sphinxext.book import drawings, faults, fitting, heads, markup, numbers, parts, settings, signs, structure, words
from sphinxext.book.faults import Fault
from sphinxext.book.forms import BOUND_REACH, BOUND_TABLE_INSET, BOX_EDGE, COLUMN, FACES, FONTS, FORMS, OUTSET, STEP
from sphinxext.book.odt.office import write_odt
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


def add_notebook_outputs(app, config):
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

    def init(self):
        config = self.config
        faults.stop([Fault("conf.py", message) for message in settings.setting_faults(config, self.srcdir, self.confdir)])
        self.browser = browser_command(config.book_chromium)
        self.form = FORMS[config.book_form]
        # The name of the project, or that of its folder where nobody has set one or where it is empty.
        named = config.project.strip() and config.project != config.values["project"].default
        self.project = config.project if named else Path(self.srcdir).name
        self.words = words.WORDS[words.known_language(config.language) or "en"]
        self._look_at_language()
        super().init()

    def _look_at_language(self):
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

    def get_theme_config(self):
        return "book", {}

    def init_css_files(self):
        self._css_files = []
        for name in self.stylesheets:
            self.add_css_file(name, priority=200)

    def add_css_file(self, filename, **kwargs):
        # The page carries its own stylesheets and no other. An extension's stylesheet for the website, such as a
        # notebook's, would change the page's widths behind the back of the rules that fit the blocks.
        if filename in self.stylesheets:
            super().add_css_file(filename, **kwargs)

    def init_js_files(self):
        self._js_files = []

    def get_output_path(self, page_name, /):
        # The start page may have any name, and what reads the page afterwards need not know it.
        return self.outdir / "index.html"

    def get_target_uri(self, docname, typ=None):
        # Every page is in this one file. That holds for the index as well, which Sphinx takes for a page of the website.
        return f"#document-{docname}"

    def page_kind(self, section):
        """Return the name of the pages on which a top-level section stands. Each chapter has pages of its own kind."""
        if not self.form.covers:
            # Chromium begins a new page where the kind of the pages changes, and a report goes on without one.
            return "auto"
        for chapter in self.chapters:
            if chapter.section is section:
                return f"chapter-{chapter.number}"
        return section.get("part") or ("contents" if "contents-page" in section["classes"] else "front")

    def assemble_doctree(self):
        config, form = self.config, self.form
        assembled = structure.assemble(self)
        tree, front, self.chapters = assembled.tree, assembled.front, assembled.chapters
        self.front_title = signs.plain(assembled.title)
        self.introduction = self.words["introduction"] if front is not None else ""
        contents = structure.contents_section(self.words["contents"])
        tree.insert(0, contents)
        notes = structure.term_notes(self.env, self.chapters, front)
        # The title of a book stands on its cover and no longer in the tree.
        title = front.next_node(nodes.title) if assembled.cover is None else assembled.cover
        shown = [part for part in (assembled.cover, tree) if part is not None]
        self.faults = [
            *assembled.faults,
            *drawings.settle_pictures(tree, self.srcdir, config.book_odt),
            *(fault for part in shown for fault in structure.formula_faults(part, self.srcdir)),
        ]
        self.pictures = drawings.pictures_of(tree, self.srcdir)
        # The signs that the typefaces lack, with their places, and the raw HTML of the pages with its own.
        covers = [(assembled.title, faults.place(part, self.srcdir)) for part in shown[:-1]]
        self.signs = signs.settle_signs(tree, self.srcdir, [*covers, *self._own_words(), *assembled.captions])
        self.raw = [(node.astext(), faults.place(node, self.srcdir)) for node in tree.findall(nodes.raw)]
        self.tags, self.open_tags, headings = markup.read_tags([node for part in shown for node in part.findall(nodes.raw)], self.srcdir)
        self.faults += headings
        self.own_sections = [section for section in tree.findall(nodes.section) if section.get("part")]
        # A link to the start page means its title, which a report shows in a block of its own. A book whose start page has no
        # text of its own shows only the list of its chapters.
        start = structure.CONTENTS_ANCHOR if front is None else structure.TITLE_ANCHOR
        moved = dict.fromkeys(assembled.names, start) if front is None or not form.covers else {}
        structure.repair_links(tree, assembled.renamed, moved)
        self.references = parts.name_pages(tree, notes, self.srcdir, self.words["page"], self.front_title)
        self.places = []
        if "index" in config.book_parts:
            self.places = parts.mark_subjects(self.env, shown, title, assembled.renamed, self.srcdir)
        self.title_marks = mark_element(title.get("marks"))
        structure.number(self.env, config, self.words, front, self.chapters)
        # A report's own text has no title in the contents, so they list its sections. A book's stands there as one part.
        unnumbered = [
            section for section in tree.findall(nodes.section) if section is front or section in self.own_sections
        ]
        if not form.covers and front is not None:
            unnumbered = [child for child in front.children if isinstance(child, nodes.section)] + self.own_sections
        captions = [signs.plain(caption) for caption, _ in assembled.captions]
        structure.fill_contents(contents, self.chapters, captions, unnumbered)
        fitting.fit_code(form, tree)
        fitting.fit_tables(form, tree)
        fitting.fit_images(self.srcdir, tree)
        self.floats = {}
        for figure in tree.findall(nodes.figure):
            mark = next((node for node in figure.findall(nodes.inline) if "caption-number" in node["classes"]), None)
            if mark is not None:
                figure["ids"].append(f"float-{len(self.floats) + 1}")
                self.floats[mark.astext()] = figure["ids"][-1]
        # What has a side of its own on a left page of a bound book: the notes, and everything wider than the column.
        sided = [node for node in tree.findall(nodes.Element) if {"wide", "term-note"} & set(node.get("classes", []))]
        self.sided = set()
        for count, node in enumerate(sided, 1):
            node["ids"].append(f"sided-{count}")
            self.sided.add(node["ids"][-1])
        # Each note with the block that it stands beside, and with the first of the headings right above them, by their names.
        self.notes = []
        for note in tree.findall(lambda node: isinstance(node, nodes.container) and "term-note" in node["classes"]):
            block = note.next_node(
                lambda node: "term-note" not in getattr(node, "attributes", {}).get("classes", []), descend=False, siblings=True
            )
            if not block["ids"]:
                # A second name would be written as an element of its own, and a page could end behind that.
                block["ids"].append(f"beside-{len(self.notes) + 1}")
            self.notes.append((note["ids"][0], block["ids"][0], structure.first_above(note) or block["ids"][0]))
        # The PDF's bookmarks have to be these headings, and the contents take their pages from them.
        self.headings = [(self.front_title, "")] if form.covers else []
        # The line of each heading, for a message about its page.
        self.lines = {}
        # The words of each heading in the pieces that a check finds on its page.
        self.pieces = {}
        for node in tree.findall(lambda node: isinstance(node, (nodes.section, nodes.rubric))):
            if isinstance(node, nodes.rubric):
                # One with a level is a heading that belongs to no section.
                if "heading-level" in node:
                    # The first level is that of a chapter's title, which has the large letters and a page of its own.
                    node["heading-level"] = max(node["heading-level"], 2)
                    self.headings.append((structure.title_words(node), ""))
                continue
            title = node.next_node(nodes.title)
            # The title of the first page stands above the contents, and its section may begin a page later.
            in_title_block = node is front and not form.covers
            self.headings.append((structure.title_words(title), "" if in_title_block else node["ids"][0]))
            self.lines[node["ids"][0]] = faults.place(title, self.srcdir)
            self.pieces[node["ids"][0]] = structure.title_pieces(title)
        # What has to open on a page of its own kind in a bound book: its name, and the rest of its page's number when
        # it is divided by another one.
        self.openings = [(chapter.section["ids"][0], 2, 1) for chapter in self.chapters]
        self.openings += [
            (section["ids"][0], 2, 0) for section in self.own_sections if section["part"] == "quick-reference"
        ]
        if form.covers:
            self.openings.append(("back-cover", 4, 0))
        return tree

    def _own_words(self):
        """Return the words of the settings and of the licence that are printed, each with the file and the line of them."""
        config, path = self.config, self.confdir / "conf.py"
        # A project can do without the file and set everything on the command line.
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        names, found = ["project", "release", "today", "book_subtitle"], []
        if self.form.covers and config.book_licence_file:
            names.append("author")
            licence = (self.confdir / config.book_licence_file).read_text(encoding="utf-8")
            found = [(line, f"{config.book_licence_file}:{number}") for number, line in enumerate(licence.splitlines(), 1)]
        for name in names:
            number = next((number for number, line in enumerate(lines, 1) if re.match(rf"{name}\s*=", line)), 1)
            found.append((config[name], f"conf.py:{number}"))
        return found

    def get_doc_context(self, docname, body, metatags):
        context = super().get_doc_context(docname, body, metatags)
        config, release = self.config, signs.plain(self.config.release)
        context["book"] = {
            "title": self.front_title,
            "title_marks": self.title_marks,
            "anchor": structure.TITLE_ANCHOR,
            "document_title": " ".join(filter(None, [self.front_title, release])),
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

    def _foot(self):
        """Return what stands at the foot of every page: the project's name with its version."""
        return signs.plain(" ".join(filter(None, [self.project, self.config.release])))

    def _picture(self, name, cover):
        """Return a drawing of a cover as an element of the page. It says nothing that a page doesn't explain."""
        if not name or not self.form.covers:
            return ""
        return drawing_element(self.srcdir, name, cover).replace("<svg", '<svg aria-hidden="true"', 1)

    def _rights(self):
        """Return what the page of rights and facts holds, or nothing where the project names no licence."""
        config = self.config
        if not config.book_licence_file or not self.form.covers:
            return {}
        text = (self.confdir / config.book_licence_file).read_text(encoding="utf-8")
        name, line, paragraphs = parts.licence_paragraphs(signs.plain(text))
        address = parts.online_address(config.html_baseurl)
        code = parts.scan_code(address, 32, self.words["scan_code"]) if address else ""
        return {"licence": name, "line": line, "paragraphs": paragraphs, "code": code}

    def chapter_address(self, section):
        """Return the line that leads from a chapter to its page online, or nothing without an address."""
        for chapter in self.chapters:
            if chapter.section is section:
                address = escape(parts.online_address(self.config.html_baseurl, chapter.docname))
                # The words take the place of an address that is too long for a line.
                short = escape(self.words["chapter_online"])
                return f'<p class="online"><a href="{address}" data-words="{short}">{address}</a></p>\n' if address else ""
        return ""

    def write_page(self):
        """Finish the HTML page, with its pictures, its fonts and its stylesheets beside it, and return its file.

        Its page numbers are still missing, since only a print knows them.
        """
        self.copy_image_files()
        self.copy_static_files()
        shutil.copytree(FONTS, self.outdir / "_static" / "fonts", dirs_exist_ok=True)
        (self.outdir / "_static" / "build.css").write_text(self._build_stylesheet(), encoding="utf-8")
        return self.get_output_path(self.config.root_doc)

    def finish(self):
        page = self.write_page()
        # The PDF gets its place only after its checks, so a wrong one never lies there. The folder is one of the build's
        # own, because a browser that is installed as a snap has a temporary folder of the system for itself alone.
        with tempfile.TemporaryDirectory(prefix="print-", dir=self.outdir) as folder:
            printer = Printer(self, page, Path(folder) / "printed.pdf")
            faults.stop([*self.faults, *printer.layout_faults()])
            printer.print_settled()
            finished = Path(folder) / "finished" / f"{self.project.replace('/', '-')}.pdf"
            finished.parent.mkdir()
            headings = [heading for heading, _ in printer.headings]
            descriptions = self._index_descriptions(printer)
            heads.finish(printer.pdf, finished, self.form, printer.opening_pages(), headings, descriptions)
            lines, wrong = numbers.compare(finished, self._expected_numbers(printer), self.words["page"])
            for line in lines:
                logger.info(line)
            faults.stop([*wrong, *drawings.hard_words(finished, self.pictures)])
            finished.replace(self.outdir / finished.name)
            # The ODT comes last, so that nothing that goes wrong with it costs the PDF.
            odt = finished.with_suffix(".odt")
            place = self.outdir / odt.name
            try:
                if self.config.book_odt:
                    self._write_odt(printer, odt)
                    odt.replace(place)
                    place = None
            finally:
                if place is not None and place.is_file():
                    # Somebody may have gone on writing in it, so nothing takes it away.
                    logger.info("%s is from an earlier build, and this one has written none, so it stays as it is.", odt.name)

    def _write_odt(self, printer, target):
        """Write the ODT. The page for it lies beside the other one meanwhile, since it names the same pictures."""
        with tempfile.NamedTemporaryFile(prefix="odt-", suffix=".html", dir=self.outdir) as file:
            printer.write_odt_page(Path(file.name))
            write_odt(Path(file.name), FONTS, target)

    def _index_descriptions(self, printer):
        """Return the words that say where each number of the index leads, by the number's page and its target."""
        if not self.places:
            return {}
        first = printer.pages["book-index"]
        begins = [printer.pages[section["ids"][0]] for section in self.own_sections]
        after = min((page for page in begins if page > first), default=printer.page_count() + 1)
        return {
            (page, numbers.destination(place.anchor)): f"{place.entry}, {self.words['page']} {printer.pages[place.anchor]}"
            for place in printer.index_places
            for page in range(first, after)
        }

    def _expected_numbers(self, printer):
        """Return every place whose page the book prints: in the contents, in a reference and in the index."""
        titles = {anchor: heading for heading, anchor in printer.headings}
        text = printer.page.read_text(encoding="utf-8")
        listed = [unescape(name) for name in re.findall(r'<span class="page-number" data-page-of="([^"]*)">', text)]
        contents = [
            {"anchor": anchor, "words": titles[anchor], "pieces": self.pieces[anchor], "kind": "contents", "where": self.lines[anchor]}
            for anchor in listed
        ]
        index = [
            {"anchor": place.anchor, "words": place.entry, "pieces": place.pieces, "kind": "index", "where": place.where}
            for place in printer.index_places
        ]
        references = [{**one, "pieces": self.pieces.get(one["heading"], [one["words"]])} for one in self.references]
        return [*contents, *references, *index]

    def _build_stylesheet(self):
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
        names = []
        if form.covers:
            names = [("front", "", self.introduction), ("contents", "", self.words["contents"])]
            opened = [(f"chapter-{chapter.number}", chapter.section) for chapter in self.chapters]
            opened += [(section["part"], section) for section in self.own_sections]
            names += [(kind, section.get("number", ""), structure.plain_title(section)) for kind, section in opened]
        rules.append(heads.page_rules(form, names, self._foot()))
        return "\n".join(rules) + "\n"
