"""Prepare the tree of the whole document for its page.

`prepare` runs every step in its order and says why it stands there. The larger steps are in the modules that know their
subject, and the small ones are below.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from docutils import nodes

from sphinxext.book import drawings, fitting, markup, parts, signs, structure
from sphinxext.book.faults import Fault, Passage, place
from sphinxext.book.printing import Heading, Note, Opening, Printable

if TYPE_CHECKING:
    from pathlib import Path

    from sphinxext.book.builder import BookBuilder
    from sphinxext.book.forms import Form


@dataclass(frozen=True)
class SectionTitle:
    """The title of a section, for the check of the page on which the PDF says that it stands."""

    # The file and the line of the title.
    where: str
    # Its words, in the pieces in which a check finds them on the page.
    pieces: list[str]


@dataclass
class Prepared:
    """The tree of the whole document, ready to be written as a page, with what the builder needs beside it."""

    tree: nodes.document
    chapters: list[structure.Chapter]
    # The parts of a book beside its chapters, such as the glossary, in the order of the pages.
    own_sections: list[nodes.section]
    # The title of the document as words alone, and its marks for the index, which are the names of targets.
    title: str
    title_marks: list[str]
    # Whether the start page has text for the book.
    has_introduction: bool
    # What the tree says already against printing it.
    faults: list[Fault]
    pictures: list[drawings.Picture]
    # The references that name a page.
    references: list[parts.Reference]
    # The title of each section, by the section's name.
    titles: dict[str, SectionTitle]
    printable: Printable


def prepare(builder: BookBuilder) -> Prepared:
    """Return the tree of the whole document, ready to be written as a page, and what is known of it by then.

    Each step changes the tree for those after it. A wrong order gives no error, only a wrong page.
    """
    config, form, words, folder = builder.config, builder.form, builder.words, builder.srcdir
    # First of all, one tree from all documents. Its references are resolved, so other extensions have done their part too.
    assembled = structure.assemble(builder)
    tree, front, chapters = assembled.tree, assembled.front, assembled.chapters
    # The contents are empty until the numbers are known. Their title is there now, because the steps below look at every title.
    contents = structure.contents_section(words["contents"])
    tree.insert(0, contents)
    # The notes repeat words of the glossary, and those are checked and linked below like all others.
    notes = structure.term_notes(builder.env, chapters, front)
    # The title of a book stands on its cover and no longer in the tree.
    shown: list[nodes.Element] = [assembled.heading, tree] if form.covers else [tree]

    # What can't be printed leaves the tree, and each picture that stays has its description after that.
    picture_faults = drawings.settle_pictures(tree, folder, config.book_odt)
    formula_faults = [fault for part in shown for fault in structure.formula_faults(part, folder)]
    pictures = drawings.pictures_of(tree, folder)
    # The signs become plain before any step copies words into the contents, the bookmarks or the index.
    unseen = [*_words_of_settings(builder), *assembled.captions]
    if form.covers:
        unseen.insert(0, Passage(assembled.title, place(assembled.heading, folder)))
    foreign_signs = signs.settle_signs(tree, folder, unseen)
    # The raw HTML is read while nearly all of it is the writer's. The steps below add more of the package's own.
    raw = [Passage(node.astext(), place(node, folder)) for node in tree.findall(nodes.raw)]
    tags, open_tags, heading_faults = markup.read_tags([node for part in shown for node in part.findall(nodes.raw)], folder)

    # The links get their final targets before a reference names the page of one and the index looks for the uses of a term.
    title = signs.plain(assembled.title)
    structure.repair_links(tree, assembled.renamed, _moved_names(assembled, form))
    references = parts.name_pages(tree, notes, folder, words["page"], title)
    places = parts.mark_subjects(builder.env, shown, assembled.heading, assembled.renamed, folder) if "index" in config.book_parts else []

    # The contents show the numbers, and whatever takes a title's words from here on gets its number too.
    structure.number(builder.env, config, words, front, chapters)
    own_sections = [section for section in tree.findall(nodes.section) if section.get("part")]
    captions = [signs.plain(caption.words) for caption in assembled.captions]
    structure.fill_contents(contents, chapters, captions, _sections_without_number(tree, front, own_sections, form))

    # The widths are estimated when every cell has all its content, such as the page of a reference.
    fitting.fit_code(form, tree)
    fitting.fit_tables(form, tree)
    fitting.fit_images(folder, tree)

    # The last steps give names to blocks, by which the printer finds them in the PDF. What is wide is known by now. A block
    # beside a note gets a name only if it has none yet, so the notes come after the others.
    floats = _name_floats(tree)
    sided = _name_sided(tree)
    beside = _name_blocks_beside_notes(tree)
    headings, titles = _headings(tree, front, title, form, folder)
    printable = Printable(
        headings=headings,
        openings=_openings(chapters, own_sections, form),
        own_parts={section["part"]: section["ids"][0] for section in own_sections},
        floats=floats,
        sided=sided,
        notes=beside,
        places=places,
        signs=foreign_signs,
        raw=raw,
        tags=tags,
        open_tags=open_tags,
    )
    return Prepared(
        tree=tree,
        chapters=chapters,
        own_sections=own_sections,
        title=title,
        title_marks=assembled.heading.get("marks", []),
        has_introduction=front is not None,
        faults=[*assembled.faults, *picture_faults, *formula_faults, *heading_faults],
        pictures=pictures,
        references=references,
        titles=titles,
        printable=printable,
    )


def _words_of_settings(builder: BookBuilder) -> list[Passage]:
    """Return the words of the settings and of the licence that are printed, each with the file and the line of them."""
    config, path = builder.config, builder.confdir / "conf.py"
    # A project can do without the file and set everything on the command line.
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    names, found = ["project", "release", "today", "book_subtitle"], []
    if builder.form.covers and config.book_licence_file:
        names.append("author")
        licence = (builder.confdir / config.book_licence_file).read_text(encoding="utf-8")
        found = [Passage(line, f"{config.book_licence_file}:{number}") for number, line in enumerate(licence.splitlines(), 1)]
    for name in names:
        number = next((number for number, line in enumerate(lines, 1) if re.match(rf"{name}\s*=", line)), 1)
        found.append(Passage(config[name], f"conf.py:{number}"))
    return found


def _moved_names(assembled: structure.Assembled, form: Form) -> dict[str, str]:
    """Return the names of the start page that lead to another place now, each with the name of that place.

    A link to the start page means its title, which a report shows in a block of its own. A book whose start page has no text
    of its own shows only the list of its chapters.
    """
    if assembled.front is None:
        return dict.fromkeys(assembled.names, structure.CONTENTS_ANCHOR)
    return {} if form.covers else dict.fromkeys(assembled.names, structure.TITLE_ANCHOR)


def _sections_without_number(
    tree: nodes.document, front: nodes.section | None, own_sections: list[nodes.section], form: Form
) -> list[nodes.section]:
    """Return what the contents list beside the chapters.

    A report's own text has no title in the contents, so they list its sections. A book's stands there as one part.
    """
    if not form.covers and front is not None:
        return [child for child in front.children if isinstance(child, nodes.section)] + own_sections
    return [section for section in tree.findall(nodes.section) if section is front or section in own_sections]


def _name_floats(tree: nodes.document) -> dict[str, str]:
    """Give each numbered figure a name, and return the names by the figures' labels, such as "Figure 1"."""
    floats: dict[str, str] = {}
    for figure in tree.findall(nodes.figure):
        label = next((node for node in figure.findall(nodes.inline) if "caption-number" in node["classes"]), None)
        if label is not None:
            figure["ids"].append(f"float-{len(floats) + 1}")
            floats[label.astext()] = figure["ids"][-1]
    return floats


def _name_sided(tree: nodes.document) -> set[str]:
    """Give a name to all that has a side of its own on a left page of a bound book, and return the names.

    That is the notes, and everything wider than the column.
    """
    sided = [node for node in tree.findall(nodes.Element) if {"wide", "term-note"} & set(node.get("classes", []))]
    for count, node in enumerate(sided, 1):
        node["ids"].append(f"sided-{count}")
    return {node["ids"][-1] for node in sided}


def _name_blocks_beside_notes(tree: nodes.document) -> list[Note]:
    """Give a name to each block beside which a note stands, if it has none, and return the notes."""
    notes: list[Note] = []
    for note in [node for node in tree.findall(nodes.container) if "term-note" in node["classes"]]:
        block = note.next_node(
            lambda node: "term-note" not in getattr(node, "attributes", {}).get("classes", []), descend=False, siblings=True
        )
        assert isinstance(block, nodes.Element)
        if not block["ids"]:
            # A second name would be written as an element of its own, and a page could end behind that.
            block["ids"].append(f"beside-{len(notes) + 1}")
        notes.append(Note(note["ids"][0], block["ids"][0], structure.first_above(note) or block["ids"][0]))
    return notes


def _headings(
    tree: nodes.document, front: nodes.section | None, document_title: str, form: Form, folder: Path
) -> tuple[list[Heading], dict[str, SectionTitle]]:
    """Return the headings that the PDF has to have as its bookmarks, and the title of each section by the section's name."""
    headings = [Heading(document_title)] if form.covers else []
    titles = {}
    for node in tree.findall(nodes.Element):
        if isinstance(node, nodes.rubric):
            # One with a level is a heading that belongs to no section.
            if "heading-level" in node:
                # The first level is that of a chapter's title, which has the large letters and a page of its own.
                node["heading-level"] = max(node["heading-level"], 2)
                headings.append(Heading(structure.title_words(node)))
            continue
        if not isinstance(node, nodes.section):
            continue
        title, name = structure.title_of(node), node["ids"][0]
        # The title of the first page stands above the contents, and its section may begin a page later.
        in_title_block = node is front and not form.covers
        headings.append(Heading(structure.title_words(title), "" if in_title_block else name))
        titles[name] = SectionTitle(place(title, folder), structure.title_pieces(title))
    return headings, titles


def _openings(chapters: list[structure.Chapter], own_sections: list[nodes.section], form: Form) -> list[Opening]:
    """Return what has to open on a page of its own kind in a bound book.

    A chapter opens on a right page. The quick reference opens on a left one, so that its two pages lie side by side. The
    back cover is the outside of the last sheet, so its page is a multiple of four.
    """
    openings = [Opening(chapter.section["ids"][0], divisor=2, remainder=1) for chapter in chapters]
    openings += [
        Opening(section["ids"][0], divisor=2, remainder=0) for section in own_sections if section["part"] == "quick-reference"
    ]
    if form.covers:
        openings.append(Opening("back-cover", divisor=4, remainder=0))
    return openings
