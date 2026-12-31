"""Arrange the documents as the chapters of one PDF: their order, their numbers, their links, the notes on terms, and
the contents.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from html import escape, unescape
from pathlib import Path
from typing import TYPE_CHECKING

from docutils import nodes
from sphinx import addnodes
from sphinx.ext.todo import todo_node
from sphinx.util import logging
from sphinx.util.nodes import process_only_nodes

from sphinxext.book.faults import Fault, Passage, place

if TYPE_CHECKING:
    from sphinx.config import Config
    from sphinx.environment import BuildEnvironment

    from sphinxext.book.builder import BookBuilder

logger = logging.getLogger(__name__)

# The names of the contents and of the block with the title of a report.
CONTENTS_ANCHOR, TITLE_ANCHOR = "book-contents", "book-title-block"
# The parts of a book that have a place of their own, as the setting book_parts names them.
PARTS = ("preface", "glossary", "index", "quick-reference")
# The pages that Sphinx makes for a website alone, by the names of their targets. Its usual start page leads to them.
_WEBSITE_ONLY = frozenset(("document-genindex", "document-py-modindex", "document-modindex", "document-search"))
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
_LINE_BREAK, _TAG = re.compile(r"<br\b[^>]*>", re.I), re.compile(r"<[^>]*>")


@dataclass
class Chapter:
    """One document of the PDF: its number, and the place of its toctree among those of the root document."""

    docname: str
    number: int
    group: int
    section: nodes.section


def _toctrees(config: Config, env: BuildEnvironment, root: nodes.document) -> list[tuple[Passage, list[str]]]:
    """Return the caption and the line of each toctree of the root document with its chapters' documents, in their order.

    The book's own parts have a place of their own, so they are left out here. So are the pages that Sphinx makes for a
    website, such as its index.
    """
    seen = set(config.book_parts.values())
    groups = []
    for toctree in root.findall(addnodes.toctree):
        names = [name for name in map(str, toctree["includefiles"]) if name in env.found_docs]
        chapters = [name for name in dict.fromkeys(names) if name not in seen]
        groups.append((Passage(toctree["caption"] or "", place(toctree, env.srcdir)), chapters))
        seen.update(names)
    return groups or [(Passage("", ""), [])]


def _take_toctrees(document: nodes.document) -> list[addnodes.toctree]:
    """Take every toctree out of a document, and return them."""
    toctrees = list(document.findall(addnodes.toctree))
    for toctree in toctrees:
        wrapper = toctree.parent if isinstance(toctree.parent, nodes.compound) else toctree
        wrapper.parent.remove(wrapper)
    return toctrees


def _gather(document: nodes.document, section: nodes.section) -> None:
    """Put everything that a document holds into one section, which is its first one or a new one.

    What stands above the first heading goes below it, such as a verdict or an entry for the index. Another section of
    the highest level becomes a part of the first. What stands behind the text goes into the last section: MyST collects
    the footnotes there, and outside of the chapter they would get a page of their own.
    """
    above, behind = [], document.children
    if section.parent is document:
        begin = document.index(section)
        above, behind = document.children[:begin], document.children[begin + 1 :]
    document.children = []
    document.append(section)
    section[1:1] = above
    for child in behind:
        last = section
        while not isinstance(child, nodes.section) and _sections(last):
            last = _sections(last)[-1]
        last.append(child)


def _own_title(document: nodes.document) -> nodes.section | None:
    """Return the section whose heading is the title of a document, or None where no heading stands above the others.

    A page can begin with "## Findings" and have more headings of that level. The first of them names one part alone.
    """
    sections = _sections(document)
    if not sections:
        return None
    heading = title_of(sections[0])
    if len(sections) > 1 and heading.source and heading.line and heading.source.endswith(".md"):
        lines = Path(heading.source).read_text(encoding="utf-8").splitlines()
        if "".join(lines[heading.line - 1 : heading.line]).lstrip().startswith("##"):
            return None
    return sections[0]


def title_of(section: nodes.Element) -> nodes.title:
    """Return the title of a section. docutils makes no section without one."""
    title = section.next_node(nodes.title)
    assert title is not None
    return title


def _new_section(title: str, name: str) -> nodes.section:
    return nodes.section("", nodes.title("", title), ids=[name])


def _take_numbers(env: BuildEnvironment, docname: str, document: nodes.document) -> None:
    """Write the numbers that Sphinx has given to a document's sections and captions into it.

    Sphinx gives them where a toctree is `numbered` and where `numfig` is set, and its references print them. Its list
    holds them by the names of the targets, so they have to be taken before a name changes.
    """
    given = env.toc_secnumbers.get(docname, {})
    for count, section in enumerate(document.findall(nodes.section)):
        # In the list a document's first section stands under an empty name.
        number = given.get(f"#{section['ids'][0]}" if count else "")
        if number:
            section["place"] = number
            _prefix(section, ".".join(map(str, number)))
    for kind, numbers in env.toc_fignumbers.get(docname, {}).items():
        for caption in [node for node in document.findall(nodes.Element) if isinstance(node, (nodes.caption, nodes.title))]:
            name = next(iter(caption.parent.get("ids", [])), "")
            if name in numbers:
                _number_caption(caption, env.config.numfig_format[kind] % ".".join(map(str, numbers[name])))


def nearest[Kind: nodes.Node](node: nodes.Node | None, kind: type[Kind] | tuple[type[Kind], ...]) -> Kind | None:
    """Return the nearest node of a kind that holds a node, or the node itself where it is of that kind, or nothing."""
    while node is not None and not isinstance(node, kind):
        node = node.parent
    return node


def document_of(node: nodes.Node | None) -> str:
    """Return the name of the document that a node comes from, or nothing for the root document and what the builder adds."""
    while node is not None and not isinstance(node, nodes.section):
        node = node.parent
    return node.get("docname", "") if node is not None else ""


@dataclass
class Assembled:
    """The whole PDF as one tree, with what the builder has to know of it."""

    tree: nodes.document
    # The document's title, as the title page or the title block shows it.
    title: str
    # The names of the root document's section, to which the links to the start page lead.
    names: list[str]
    chapters: list[Chapter]
    # The captions of the root document's toctrees, each with its file and line.
    captions: list[Passage]
    # The root document's section, or None where it holds no text for the book.
    front: nodes.section | None
    # The title of the document with all that stands in it. A book has it on its cover, so its tree holds it no longer.
    heading: nodes.title
    # The new names of targets, by their document and their old name.
    renamed: dict[tuple[str, str], str]
    faults: list[Fault]


def assemble(builder: BookBuilder) -> Assembled:
    """Return the whole PDF as one tree.

    The root document comes first, without its toctrees. Each chapter follows as a top-level section of its own, so
    that a stylesheet can give every chapter its own pages and its own running head.
    """
    env, config, form = builder.env, builder.config, builder.form
    tree = env.get_doctree(config.root_doc)
    faults = []
    _take_numbers(env, config.root_doc, tree)
    parts = config.book_parts
    toctrees = _toctrees(config, env, tree)
    front = _own_title(tree)
    if front is None:
        logger.warning(
            "The start page has no title of its own, so the PDF is called %r. Begin the page with one heading above all others.",
            builder.project, location=(config.root_doc, 1), type="book", subtype="title",
        )  # fmt: skip
        front = _new_section(builder.project, "book-title")
    _gather(tree, front)
    heading = title_of(front)
    front["classes"].append("front")
    front["ids"].append(f"document-{config.root_doc}")
    names = front["ids"]
    # The first paragraph is the lead of the first page.
    lead = next((child for child in front.children if not isinstance(child, nodes.title)), None)
    if isinstance(lead, nodes.paragraph):
        lead["classes"].append("lead")
    _take_toctrees(tree)
    chapters = []
    taken = _names_in(tree)
    renamed: dict[tuple[str, str], str] = {}
    # A page that two toctrees name is printed once. A chapter and a part of the book keep their own places.
    placed = {config.root_doc, *parts.values(), *(name for _, names in toctrees for name in names)}

    def read(docname: str) -> tuple[nodes.document, nodes.section]:
        """Return a document whose section holds the pages below it as sections, and that section.

        These pages follow the whole text of the page that names them. Text behind them would look like a part of the
        last one. Where Sphinx numbers the sections, they and the pages stand in the order of its numbers.
        """
        document = env.get_doctree(docname)
        process_only_nodes(document, builder.tags)
        _take_numbers(env, docname, document)
        _distinct_names(document, docname, taken, renamed)
        section = next(iter(_sections(document)), None)
        if section is None:
            faults.append(
                Fault(
                    place(document, builder.srcdir),
                    "The page has no heading, so the contents can't name it. Begin the page with a heading.",
                )
            )
            section = _new_section(docname, f"page-{docname}")
        _gather(document, section)
        for inner in document.findall(nodes.section):
            inner["docname"] = docname
        section["ids"].append(f"document-{docname}")
        for toctree in _take_toctrees(document):
            for name in map(str, toctree["includefiles"]):
                if name in env.found_docs and name not in placed:
                    placed.add(name)
                    section += read(name)[0].children
        below = [index for index, child in enumerate(section.children) if isinstance(child, nodes.section)]
        ordered = sorted(_sections(section), key=lambda child: child.get("place", ()))
        for index, child in zip(below, ordered, strict=True):
            section.children[index] = child
        return document, section

    def inline(docname: str) -> tuple[addnodes.start_of_file, nodes.section]:
        """Return a document as a part of the tree, and its section."""
        document, section = read(docname)
        return addnodes.start_of_file("", *document.children, docname=docname), section

    def add_part(kind: str, place: int | None = None) -> None:
        """Put one of the book's own parts into the tree, where the project has written it."""
        if kind not in parts:
            return
        if parts[kind] not in env.found_docs:
            message = f"book_parts names the page {parts[kind]!r} as the {kind}, and there is no such page. Correct its name, or write the page."
            faults.append(Fault("conf.py", message))
            return
        wrapper, section = inline(parts[kind])
        section["part"] = kind
        section["classes"] += ["part", f"part-{kind}"]
        if kind == "glossary":
            _one_alphabet(section)
        tree.insert(len(tree.children) if place is None else place, wrapper)

    add_part("preface", 0)
    order = [(group, docname) for group, (_, names) in enumerate(toctrees) for docname in names]
    for number, (group, docname) in enumerate(order, 1):
        wrapper, section = inline(docname)
        section["classes"].append("chapter")
        tree.append(wrapper)
        chapters.append(Chapter(docname, number, group, section))
    add_part("glossary")
    if "index" in parts:
        index = nodes.section(ids=["book-index", f"document-{parts['index']}"], classes=["part"], part="index")
        index += nodes.title("", builder.words["index"])
        index += nodes.raw("", '<div class="index"><!--index--></div>', format="html")
        tree += index
    add_part("quick-reference")
    tree["docname"] = config.root_doc
    env.resolve_references(tree, config.root_doc, builder)
    if form.covers:
        # The title page shows the document's title, with its references resolved like all others. The root document's text gets a
        # chapter's title of its own.
        introduction = heading.deepcopy()
        introduction.children = []
        introduction.append(nodes.Text(builder.words["introduction"]))
        front.replace(heading, introduction)
    # Text for other builders has left the tree by now. Sphinx leaves hidden notes there, and only their visit skips them.
    if not getattr(config, "todo_include_todos", True):
        for note in list(tree.findall(todo_node)):
            note.parent.remove(note)
    explain_abbreviations(tree, heading)
    if form.covers and all(isinstance(child, (nodes.title, nodes.comment)) for child in front.children):
        # A start page can hold nothing else than its toctrees, or keep its text for the website. Then the book has no
        # introduction. Sphinx leaves a comment in place of such text. A report prints the title of this section in any
        # case, above the text.
        tree.remove(front)
        front = None
    warn_of_marks(heading)
    return Assembled(
        tree=tree,
        title=_without_number(heading),
        names=names,
        chapters=chapters,
        captions=[caption for caption, _ in toctrees],
        front=front,
        heading=heading,
        renamed=renamed,
        faults=faults,
    )


def _one_alphabet(section: nodes.section) -> None:
    """Bring all entries of a glossary that is divided by subjects into one alphabet.

    On a screen a reader searches for a term. On paper they look it up by its first letter, and they can't know under
    which subject it stands. A glossary whose subjects hold more than their entries stays as it is.
    """
    subjects = [child for child in section.children if isinstance(child, nodes.section)]
    if not subjects or any(not isinstance(child, (nodes.title, addnodes.glossary)) for subject in subjects for child in subject.children):
        return
    listings = [listing for subject in subjects for listing in subject.findall(nodes.definition_list) if isinstance(listing.parent, addnodes.glossary)]
    entries = [entry for listing in listings for entry in listing.children]
    for subject in subjects:
        section.remove(subject)
    together = nodes.definition_list("", *sorted(entries, key=lambda entry: sort_key(term_of(entry).astext())), classes=["glossary"])
    section += addnodes.glossary("", together)


def term_of(entry: nodes.Node) -> nodes.term:
    """Return the first term of an entry of the glossary."""
    term = entry.next_node(nodes.term)
    assert term is not None
    return term


def sort_key(text: str) -> str:
    """Return a text without its capitals and without the marks on its letters, as an alphabet orders it."""
    letters = unicodedata.normalize("NFD", text.casefold())
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def _names_in(tree: nodes.document) -> set[str]:
    """Return the names of all targets in a tree."""
    names: set[str] = set()
    for node in tree.findall(nodes.Element):
        names.update(node.get("ids", []))
    return names


def _distinct_names(
    document: nodes.document, docname: str, taken: set[str], renamed: dict[tuple[str, str], str]
) -> None:
    """Rename every target of a document whose name an earlier part of the PDF already uses.

    Each document numbers its unnamed targets from "id1", and two documents may name a section alike. On one page
    such names collide, and a link would lead to the first of them. `renamed` keeps the new name by document and
    old name, for the links that come from other documents.
    """
    own = _names_in(document)
    local = {}
    for name in sorted(own & taken):
        fresh = (f"{name}-{number}" for number in itertools.count(2))
        local[name] = next(free for free in fresh if free not in taken | own)
        own.add(local[name])
    for node in document.findall(nodes.Element):
        if node.get("ids"):
            node["ids"] = [local.get(name, name) for name in node["ids"]]
    for node in document.findall(nodes.Element):
        if node.get("refid") in local:
            node["refid"] = local[node["refid"]]
        if node.get("backrefs"):
            node["backrefs"] = [local.get(name, name) for name in node["backrefs"]]
    taken |= _names_in(document)
    renamed.update({(docname, name): fresh for name, fresh in local.items()})


@dataclass(frozen=True)
class TermNote:
    """The first note on a term of the glossary: its name on the page, and the term as the note says it."""

    anchor: str
    term: str


def term_notes(
    env: BuildEnvironment, chapters: list[Chapter], front: nodes.section | None = None
) -> dict[str, TermNote]:
    """Give each chapter a short note on every glossary term that it uses, and mark the term's first use.

    The note is the first sentence of the glossary's entry. It stands before the block that uses the term first, and the
    stylesheet sets it beside that block. The first note on a term in the PDF is the target of every link to the term,
    unless the glossary itself is a chapter. `front` is the root document's section, where it gets notes like a chapter.
    Return each term's first note, by the term's own name.
    """
    labels = {label: docname for (kind, _), (docname, label) in env.domains.standard_domain.objects.items() if kind == "term"}
    entries: dict[str, dict[str, tuple[nodes.term, nodes.definition]]] = {}
    printed = {section["docname"] for chapter in chapters for section in chapter.section.findall(nodes.section)}
    printed.update(env.config.book_parts.values())
    notes_at: dict[str, TermNote] = {}

    def entry(label: str) -> tuple[nodes.term, nodes.definition] | None:
        if not entries.get(labels[label]):
            found = {}
            for term in env.get_doctree(labels[label]).findall(nodes.term):
                definition = term.parent.next_node(nodes.definition)
                assert definition is not None
                for identifier in term["ids"]:
                    found[identifier] = (term, definition)
            entries[labels[label]] = found
        return entries[labels[label]].get(label)

    explained = set()
    introduction = [Chapter("", 0, 0, front)] if front is not None else []
    for chapter in [*introduction, *chapters]:
        seen = set()
        for part in list(chapter.section.findall(nodes.section, include_self=True)):
            own = [child for child in part.children if not isinstance(child, (nodes.section, nodes.title))]
            for block in own:
                for reference in list(block.findall(nodes.reference)):
                    label = reference.get("refuri", "").rpartition("#")[2]
                    if label not in labels or label in seen:
                        continue
                    seen.add(label)
                    reference["classes"].append("first-use")
                    found = entry(label)
                    if not found:
                        continue
                    term, definition = found
                    name = "".join(child.astext() for child in term.children if not isinstance(child, addnodes.index))
                    target = [] if label in explained or labels[label] in printed else [label]
                    explained.add(label)
                    words = nodes.paragraph("", "", nodes.strong("", name, ids=target), nodes.Text(" "), *_first_sentence(definition))
                    anchor = f"note-{label}"
                    if label in notes_at:
                        anchor = f"{anchor}-{chapter.number}"
                    else:
                        notes_at[label] = TermNote(anchor, name)
                    part.insert(part.index(block), nodes.container("", words, classes=["term-note"], ids=[anchor]))
    return notes_at


def first_above(note: nodes.Element) -> str | None:
    """Return the name of the first of the headings that stand right above a note, or nothing where text parts them from it."""
    found: str | None = None
    node = note
    while isinstance(node.parent, nodes.section):
        above = node.parent.children[: node.parent.index(node)]
        # The title of a chapter begins a page of its own kind.
        if not isinstance(node.parent.parent, nodes.section) or any(
            not isinstance(other, nodes.title) and "term-note" not in getattr(other, "attributes", {}).get("classes", []) for other in above
        ):
            break
        node = node.parent
        found = node["ids"][0]
    return found


def _first_sentence(definition: nodes.definition) -> list[nodes.Node]:
    """Return the first sentence of a glossary entry as plain text with its code kept as code."""
    paragraph = definition.next_node(nodes.paragraph)
    kept: list[nodes.Node] = []
    for child in paragraph.children if paragraph is not None else []:
        if isinstance(child, nodes.literal):
            kept.append(nodes.literal("", child.astext()))
            continue
        text = child.astext().replace("\n", " ")
        end = _SENTENCE_END.search(text)
        if end:
            kept.append(nodes.Text(text[: end.end()]))
            break
        kept.append(nodes.Text(text))
    return kept


def repair_links(tree: nodes.document, renamed: dict[tuple[str, str], str], moved: dict[str, str]) -> None:
    """Make every link inside the PDF lead to its target.

    Sphinx 9.2 writes a link to another document as "#document-<name>#<target>", which no reader can follow. A link
    whose target is not part of this PDF keeps its words and loses the link.

    `moved` holds the targets that stand under another name, by their own.
    """
    targets = {TITLE_ANCHOR}
    for node in tree.findall(nodes.Element):
        targets.update(node.get("ids", []))
    for reference in list(tree.findall(nodes.reference)):
        uri = reference.get("refuri")
        if uri is None and "refid" in reference:
            uri = "#" + reference["refid"]
        if uri is None or not uri.startswith("#"):
            continue
        docname, fragment = document_of(reference), uri[1:].removesuffix("#")
        if fragment.startswith("document-") and "#" in fragment:
            docname, fragment = fragment[len("document-") :].split("#", 1)
        fragment = renamed.get((docname, fragment), fragment)
        fragment = moved.get(fragment, fragment)
        if fragment in targets:
            reference.attributes.pop("refid", None)
            reference["refuri"] = "#" + fragment
        else:
            inner = reference.next_node(nodes.inline)
            classes = inner["classes"] if inner is not None else []
            # The words of a glossary's term look the same with a link and without one, and those that lead to the source
            # of a function aren't printed. Nobody misses the index or the search of the website on paper either.
            if not {"std-term", "viewcode-link"} & set(classes) and fragment not in _WEBSITE_ONLY:
                logger.warning(
                    "The link %r leads to a page that isn't printed, so only its words are. Say there where a reader finds it, "
                    "or put the page into a toctree.",
                    reference.astext(), location=reference, type="book", subtype="link",
                )  # fmt: skip
            reference.replace_self(reference.children)


def formula_faults(tree: nodes.Element, folder: Path) -> list[Fault]:
    """Return a fault for each formula, since the package has nothing that draws one."""
    return [
        Fault(
            place(formula, folder),
            f"The formula {' '.join(formula.astext().split())!r} would be printed as its raw code. "
            "Put it in as a picture with a description, or mark it as code.",
        )
        for formula in tree.findall(lambda node: isinstance(node, (nodes.math, nodes.math_block)))
    ]


def number(
    env: BuildEnvironment, config: Config, words: dict[str, str], front: nodes.section | None, chapters: list[Chapter]
) -> None:
    """Number the chapters, their sections, and the figures and tables that have a caption.

    Where the project already lets Sphinx number its sections or figures, those numbers stand in the tree by now.
    """
    if not any(env.toc_secnumbers.values()):
        for chapter in chapters:
            _prefix(chapter.section, str(chapter.number))
            for index, section in enumerate(_sections(chapter.section), 1):
                _prefix(section, f"{chapter.number}.{index}")
    if config.numfig:
        return
    leads = [("", front)] if front is not None else []
    leads += [(f"{chapter.section.get('number') or chapter.number}-", chapter.section) for chapter in chapters]
    for lead, section in leads:
        counts = {"figure": 0, "table": 0}
        for node in section.findall(nodes.Element):
            if not isinstance(node, (nodes.figure, nodes.table)):
                continue
            kind = "figure" if isinstance(node, nodes.figure) else "table"
            caption = node.next_node(nodes.caption if kind == "figure" else nodes.title)
            if caption is None or caption.parent is not node:
                continue
            counts[kind] += 1
            _number_caption(caption, f"{words[kind]} {lead}{counts[kind]}")


def _number_caption(caption: nodes.Element, label: str) -> None:
    caption.insert(0, nodes.inline("", label, classes=["caption-number"]))
    caption.insert(1, nodes.Text(" "))


def _sections(section: nodes.Element) -> list[nodes.section]:
    return [child for child in section.children if isinstance(child, nodes.section)]


def _pages_below(section: nodes.section) -> list[nodes.section]:
    """Return the sections that are pages of their own on a website, where the page of this section names them."""
    return [child for child in _sections(section) if child.get("docname") != section.get("docname")]


def _prefix(section: nodes.section, label: str) -> None:
    """Give a section a number, which the contents and the heads of the pages show as well."""
    section["number"] = label
    title = title_of(section)
    # The space stands inside the number and does not break, so that a bookmark keeps it where the number has a line of
    # its own on the page.
    title.insert(0, nodes.inline("", f"{label}\u00a0", classes=["section-number"]))


def contents_section(title: str) -> nodes.section:
    """Return the section that holds the contents, with its title alone."""
    section = _new_section(title, CONTENTS_ANCHOR)
    section["classes"].append("contents-page")
    return section


def fill_contents(
    section: nodes.section, chapters: list[Chapter], captions: list[str], sections: list[nodes.section]
) -> None:
    """List every chapter with its sections and the pages below it, each with a place for its page's number.

    Number, title and page are one link, so that its words alone say where it leads. The chapters of each toctree stand
    together, below its caption where it has one. `sections` holds what is no chapter: the introduction, the book's own
    parts, or the sections of a report. Those before the chapters stand in the first group, the others in the last.
    """

    def line(anchor: str, label: str, title: str) -> str:
        number = f'<span class="section-number">{escape(label)}</span> ' if label else ""
        return (
            f'<a class="contents-line" href="#{escape(anchor)}">{number}<span class="contents-title">{escape(title)}</span> '
            f'<span class="page-number" data-page-of="{escape(anchor)}"></span></a>'
        )

    def item(section: nodes.section, below: list[nodes.section], kind: str = "") -> str:
        """Return the line of a section, with the lines of some sections below it and of the pages below those."""
        inner = "".join(item(child, _pages_below(child)) for child in below)
        own = line(section["ids"][0], section.get("number", ""), plain_title(section))
        return f"<li{kind}>{own}{inner and f'<ul>{inner}</ul>'}</li>"

    def entry(section: nodes.section, below: list[nodes.section]) -> str:
        return item(section, below, ' class="contents-chapter"')

    def plain(section: nodes.section) -> str:
        return entry(section, _pages_below(section))

    groups = [
        [entry(chapter.section, _sections(chapter.section)) for chapter in chapters if chapter.group == group]
        for group in range(len(captions))
    ]
    groups[0] = [plain(part) for part in sections if part.get("part") in (None, "preface")] + groups[0]
    groups[-1] += [plain(part) for part in sections if part.get("part") not in (None, "preface")]
    lines = []
    for caption, group in zip(captions, groups, strict=True):
        if group and caption:
            lines.append(f'<p class="contents-kind">{escape(caption)}</p>')
        if group:
            lines.append(f"<ul>{''.join(group)}</ul>")
    section.insert(1, nodes.raw("", f'<nav class="contents">{"".join(lines)}</nav>', format="html"))


def title_words(title: nodes.Element, explained: bool = True) -> str:
    """Return the words of a heading, a caption or a term as the page shows them, with its number.

    `explained` says whether the explanations of abbreviations count, which this package has added.
    """
    return _shown(title.children, explained)


def plain_title(section: nodes.section) -> str:
    """Return the words of a section's title without its number."""
    return _without_number(title_of(section))


def _without_number(title: nodes.Element) -> str:
    return _shown(child for child in title.children if not (isinstance(child, nodes.inline) and "section-number" in child["classes"]))


def title_pieces(title: nodes.Element) -> list[str]:
    """Return the words of a heading in pieces, parted where the page shows a picture or the mark of a footnote."""
    return [piece for piece in _shown(title.children, gap="\0").split("\0") if piece.strip()]


def _shown(children: Iterable[nodes.Node], explained: bool = True, gap: str = "") -> str:
    """Return the words of some parts of a heading. A browser shows nothing for a tag, and a space where a line breaks.

    The mark of a footnote belongs to its place in the text alone, and a list has the description of a picture in its place.
    `gap` stands for both where it is given.
    """

    def words(node: nodes.Node) -> str:
        if isinstance(node, nodes.raw):
            # What the builder has added itself, such as the page of a reference, has no source.
            return unescape(_TAG.sub("", _LINE_BREAK.sub(" ", node.astext()))) if node.source and "html" in node["format"] else ""
        if isinstance(node, nodes.footnote_reference) or (gap and isinstance(node, nodes.image)):
            return gap
        if not explained and isinstance(node, nodes.inline) and "explanation" in node["classes"]:
            return ""
        # The text of a picture is its description.
        return "".join(map(words, node.children)) if node.children else node.astext()

    return re.sub(r"[ \n]+", " ", "".join(map(words, children))).strip()


def explain_abbreviations(tree: nodes.document, title: nodes.title) -> None:
    """Write the explanation of each abbreviation in brackets behind its first use, as Sphinx's own LaTeX writer does.

    An abbreviation with two meanings is explained once for each. The words go into the tree, because the contents, the
    bookmarks and the checks read each heading there. `title` is the heading that names the document. It explains only what
    the text never does. In a signature Sphinx itself explains a star or a stroke, and there every word would be taken for
    code. A definition of a substitution isn't printed where it stands.
    """
    explained, last = set(), list(title.findall(nodes.abbreviation))
    for node in [*(node for node in tree.findall(nodes.abbreviation) if node not in last), *last]:
        meaning = node.astext(), node.get("explanation")
        if meaning[1] and meaning not in explained and nearest(node, (addnodes.desc_signature, nodes.substitution_definition)) is None:
            explained.add(meaning)
            node.parent.insert(node.parent.index(node) + 1, nodes.inline("", f" ({meaning[1]})", classes=["explanation"]))


def warn_of_marks(title: nodes.title) -> None:
    """Warn of what the title of the document can't show, because it is printed as plain words."""
    for kind, named in ((nodes.footnote_reference, "the mark of a footnote"), (nodes.image, "a picture")):
        if title.next_node(kind) is not None:
            logger.warning(
                "The title of the document contains %s, so that isn't printed there. Put it into the text.",
                named, location=title, type="book", subtype="title",
            )  # fmt: skip
