"""Print marks of the index in front of every kind of block, and look for each one on the page that the index names."""

import pickle
import re

import myst_parser.mdit_to_docutils.sphinx_  # noqa: F401
import pdfplumber
import pytest
from conftest import print_pages, write_project
from docutils import nodes
from odt_checks import Odt, q
from sphinx import addnodes

from sphinxext.book import numbers
from sphinxext.book.forms import FORMS, PAGE_HEIGHT

DRAWING = '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="12mm" viewBox="0 0 60 12" font-size="4"><text x="1" y="5">{}</text></svg>'
# How much room is left at the foot of a page where a mark stands, in millimetres. The first is one in which many a block has
# no room for its first lines, and the second one in which a block with a title or a frame has none.
ROOMS = (8, 15)
# So many marked words in a row fill more than two pages.
MARKED_WORDS = 1000
ADMONITIONS = ("attention", "caution", "danger", "error", "hint", "important", "note", "seealso", "tip", "warning")
# What can stand behind a mark, by the type of its node. WORD is the first word that is printed there. Behind a node that prints
# nothing it stands in the next paragraph.
BLOCKS = {
    "acks": ".. acks::\n\n   * WORD",
    "admonition": ".. admonition:: WORD\n\n   Words.",
    "block_quote": ".. epigraph::\n\n   WORD.",
    "bullet_list": "* WORD\n* more",
    "centered": ".. centered:: WORD",
    "citation": ".. [WORD] A source.",
    "comment": ".. a comment\n\nWORD.",
    "compound": ".. compound::\n\n   WORD",
    "container": ".. container:: custom\n\n   WORD",
    "container, a listing with a title": ".. code-block:: python\n   :caption: WORD\n\n   x = 1",
    "definition_list": "WORD\n   A term.",
    "desc": ".. py:function:: WORD()\n   :no-index:\n\n   Words.",
    "doctest_block": ">>> WORD = 1",
    "enumerated_list": "1. WORD\n2. read\n3. close",
    "field_list": ":WORD: A field.",
    "figure": ".. figure:: WORD.svg\n   :alt: A box\n\n   A caption.",
    "footnote": ".. [#WORD] WORD.\n\nIn [#WORD]_ words.",
    "glossary": ".. glossary::\n\n   WORD\n      Words.",
    "highlightlang": ".. highlight:: none\n\nWORD.",
    "hlist": ".. hlist::\n\n   * WORD\n   * more",
    "image": ".. image:: WORD.svg\n   :alt: A box",
    "index": ".. index:: single: other\n\nWORD.",
    "line_block": "| WORD\n| Verse",
    "literal_block": ".. code-block:: none\n\n   WORD\n   more",
    "literal_block, with the numbers of its lines": ".. code-block:: python\n   :linenos:\n\n   WORD\n   y\n   z",
    "only": ".. only:: html\n\n   WORD.",
    "only, for another builder": ".. only:: latex\n\n   Nobody prints this.\n\nWORD.",
    "option_list": "-W WORD  An option.",
    "paragraph": "WORD.",
    "paragraph, a long one": "WORD " + "word " * 700,
    "paragraph, of one word that fills more than a page": "WORD" + "a" * 7000,
    "paragraph, with a raised word first": ":sup:`WORD` " + "word " * 40,
    "paragraph, with a reference first": "`WORD <index>`_ and more.\n\n.. _index: https://example.org",
    "productionlist": ".. productionlist::\n   WORD: `more`",
    "raw": ".. raw:: html\n\n   <div>WORD</div>",
    "raw, with a name of its own": '.. raw:: html\n\n   <p id="own-WORD">WORD</p>',
    "raw, with hidden words": '.. raw:: html\n\n   <div style="visibility: hidden">hidden</div><div style="opacity: 0">hidden</div>\n\nWORD.',
    "raw, for another builder": ".. raw:: latex\n\n   nothing\n\nWORD.",
    "reference": ".. image:: WORD.svg\n   :alt: A box\n   :target: https://example.org",
    "rubric": ".. rubric:: WORD",
    "section": "WORD\n~~~~~~~~~~~~~~~~\n\nWords.",
    "sidebar": ".. sidebar:: WORD\n\n   Words.",
    "table": ".. list-table::\n\n   * - WORD\n     - more",
    "table, with a title": ".. table:: WORD\n\n   == ==\n   a  b\n   == ==",
    "table, longer than a page": ".. list-table::\n   :header-rows: 1\n\n   * - WORD\n" + "     - Head\n" * 5 + ("   * - Name\n" + "     - 123\n" * 5) * 60,
    "tabular_col_spec": ".. tabularcolumns:: ll\n\nWORD.",
    "target": ".. _target-WORD:\n\nWORD.",
    "target, that leads out of the book": ".. _outside-WORD: https://example.org\n\nWORD.",
    "toctree": ".. toctree::\n   :hidden:\n\nWORD.",
    "topic": ".. topic:: WORD\n\n   Words.",
    "transition": "----\n\nWORD.",
    "versionmodified": ".. versionadded:: 1.0 WORD",
    **{name: f".. {name}:: WORD" for name in ADMONITIONS},
}
# The types of nodes that never stand behind a mark in the tree of a page, each with the reason.
ELSEWHERE = {
    "compact_paragraph": "Sphinx's lists of contents hold it",
    "decoration": "a document holds it before its text",
    "desc_content": "a description holds it",
    "docinfo": "a document holds it before its text",
    "download_reference": "it stands in a sentence",
    "hlistcol": "a list of several columns holds it",
    "meta": "docutils puts it at the head of the document",
    "math_block": "it stops a build",
    "number_reference": "it stands in a sentence",
    "pending": "another node takes its place before the tree is written",
    "start_of_file": "the builder puts it around a page",
    "substitution_definition": "Sphinx takes it out of the tree",
    "system_message": "Sphinx takes it out of the tree",
}


def types_of_blocks():
    """Return the names of all types of nodes that can stand beside a paragraph, by the classes of docutils, Sphinx and MyST."""
    found, waiting = set(), [nodes.Element]
    while waiting:
        kind = waiting.pop()
        waiting += kind.__subclasses__()
        inside = issubclass(kind, (nodes.Part, nodes.Titular, nodes.Bibliographic, nodes.Decorative, nodes.Root)) and kind not in (addnodes.centered, nodes.rubric)
        in_sentence = issubclass(kind, nodes.Inline) and not issubclass(kind, nodes.Body)
        base = kind in (nodes.Element, nodes.TextElement, nodes.FixedTextElement, nodes.PureTextElement) or kind.__name__.startswith("_")
        if kind.__module__.startswith(("docutils.", "sphinx.addnodes", "myst_parser.")) and not (inside or in_sentence or base):
            found.add(kind.__name__)
    return found


def spacer(room, words=""):
    """Return raw HTML that begins a page and leaves a room at its foot, in millimetres."""
    top, _, bottom, _ = FORMS["report"].margins
    return f'<div style="break-before: page; height: {PAGE_HEIGHT - top - bottom - room}mm">{words}</div>'


def texts_of(pdf):
    """Return the text of each page without its spaces, by the page's number."""
    with pdfplumber.open(str(pdf)) as document:
        return {number: "".join(c["text"] for c in page.chars).replace(" ", "").lower() for number, page in enumerate(document.pages, 1)}


def index_of(pdf):
    """Return the pages that the index names for each entry."""
    named = {}
    for link in numbers.links_of(pdf):
        entry, _, page = link["description"].rpartition(", page ")
        if entry:
            named.setdefault(entry, set()).add(int(page))
    return named


def test_the_list_of_blocks_holds_every_type_of_node():
    assert {name.partition(",")[0] for name in BLOCKS} | set(ELSEWHERE) == types_of_blocks()


@pytest.fixture(scope="module")
def marked(tmp_path_factory):
    """Print a report with a mark before each kind of block, near the foot of a page in every room."""
    folder, pages, toctree = tmp_path_factory.mktemp("marked"), {}, ""
    for number, (name, sample) in enumerate(BLOCKS.items()):
        text = f"Kind {number}\n==========\n\n"
        for room in ROOMS:
            word = f"q{number}x{room}z"
            if f"{word}.svg" in (block := sample.replace("WORD", word)):
                pages[f"{word}.svg"] = DRAWING.format(word)
            text += f".. raw:: html\n\n   {spacer(room, f'r{number}x{room}z')}\n\n.. index:: single: {name.replace(',', ' -')} {room}\n\n{block}\n\nAfterwards.\n\n"
        pages[f"kind-{number}.rst"] = text
        toctree += f"   kind-{number}\n"
    pages["index.rst"] = f"Kinds\n=====\n\nEvery kind of block.\n\n.. toctree::\n   :hidden:\n\n{toctree}"
    pages["conf.py"] = 'book_parts = {"index": "genindex"}\nsuppress_warnings = ["toc", "book.link"]\n'
    return print_pages(write_project(folder / "pages", pages), folder / "build", "book_odt=1", strict=False)


def words_of(name):
    """Return each entry of the index for a kind of block, with the word that stands behind its mark."""
    number = list(BLOCKS).index(name)
    return {f"{name.replace(',', ' -')} {room}": f"q{number}x{room}z" for room in ROOMS}


def test_the_index_names_the_page_of_every_kind_of_block(marked):
    pages, index, wrong, moved = texts_of(marked.pdf), index_of(marked.pdf), {}, set()
    for name in BLOCKS:
        for entry, word in words_of(name).items():
            begins = next(number for number, page in pages.items() if word.replace("q", "r") in page)
            # The words of a heading stand in the contents too, which come before.
            stands = next(number for number, page in pages.items() if number >= begins and word in page)
            if index.get(entry) != {stands}:
                wrong[entry] = index.get(entry), stands
            if stands > begins:
                moved.add(entry.rpartition(" ")[2])
    assert wrong == {}
    # In each room some block had to leave its mark's place and go to the next page.
    assert moved == set(map(str, ROOMS))


def test_each_sample_has_a_node_of_its_type_behind_the_mark(marked):
    found = {}
    for number, name in enumerate(BLOCKS):
        kind = name.partition(",")[0]
        tree = pickle.loads((marked.folder / "doctrees" / f"kind-{number}.doctree").read_bytes())
        mark = next(node for node in tree.findall(addnodes.index) if any(entry[1].startswith(name.replace(",", " -")) for entry in node["entries"]))
        # Sphinx puts the targets of several marks behind all of them. The first one is that of a mark.
        behind = mark.parent[mark.parent.index(mark) + 1 :]
        behind.remove(next(node for node in behind if isinstance(node, nodes.target)))
        # At the end of a section the next one stands behind the mark.
        behind = behind or [mark.next_node(nodes.section, ascend=True)]
        around = [type(inner).__name__ for node in behind[:3] for inner in list(node.findall(nodes.Element))[:2]]
        found[name] = kind if kind in around else around
    assert found == {name: name.partition(",")[0] for name in BLOCKS}


def written(node):
    """Yield what an ODT holds in its order: the text, and an entry of the index and a picture each as a sign of its own."""
    if node.tag == q("text:alphabetical-index-mark"):
        yield f"\0{node.get(q('text:string-value'))}\0"
    yield "\1" if node.tag == q("draw:image") else node.text or ""
    for child in node:
        yield from written(child)
        yield child.tail or ""


def test_the_odt_has_each_mark_right_before_its_block(marked):
    text, far = "".join(written(Odt(marked).body)), {}
    for name, sample in BLOCKS.items():
        for entry, word in words_of(name).items():
            _, mark, behind = text.partition(f"\0{entry}\0")
            before, found, _ = behind.partition("\1" if ".svg" in sample else word)
            # Words of the block itself can stand before it, such as "Added in version 1.0: ".
            if not (mark and found) or len(before) > 30:
                far[entry] = before[:60]
    assert far == {}


# A node that an extension leaves out of the page.
EXTENSION = '''
from docutils import nodes
from sphinx.util.docutils import SphinxDirective


class unwritten(nodes.container):
    pass


class Unwritten(SphinxDirective):
    has_content = True

    def run(self):
        return [unwritten("", *self.parse_content_to_nodes())]


def leave_out(translator, node):
    raise nodes.SkipNode


def setup(app):
    app.add_node(unwritten, html=(leave_out, None))
    app.add_directive("unwritten", Unwritten)
'''


@pytest.fixture(scope="module")
def odd_places(tmp_path_factory):
    folder = tmp_path_factory.mktemp("odd-places")
    pages = {
        "conf.py": 'import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).parent))\nextensions.append("unwritten")\n'
        'book_parts = {"glossary": "glossary", "index": "genindex"}\n',
        "unwritten.py": EXTENSION,
        "index.md": "# {index}`Titleword <title>` of a report\n\nWords.\n\n```{toctree}\n:hidden:\n\none\ntwo\nglossary\n```\n",
        "one.md": "```{index} single: above the heading of a page\n```\n\n# One\n\nFirstword.\n\n"
        f"{spacer(25)}\n\n```{{index}} single: above a heading\n```\n\n## Use 1\n\nHeadword.\n\n"
        f"{spacer(15)}\n\n```{{index}} single: first of two\n```\n```{{index}} single: second of two\n```\n```{{index}} boiling (water)\n```\n\n"
        "```{image} drawing.svg\n:alt: A box\n```\n\n"
        "```{unwritten}\n```{index} single: nowhere\n```\n\nNobody reads this.\n```\n\n".replace("```{unwritten}", "````{unwritten}").replace("this.\n```", "this.\n````")
        + f"{spacer(240)}\n\nA {{term}}`bucket`, usedword.\n\n{spacer(12)}\n\nLastword.\n\n```{{index}} single: at the end of a page\n```\n",
        "drawing.svg": DRAWING.format("drawnword"),
        "two.md": "# Two\n\n" + " ".join(f"{{index}}`w{number}w <n{number}>`" for number in range(MARKED_WORDS)) + "\n",
        "glossary.md": "# Glossary\n\n```{glossary}\n<python>\n  A tag.\n\nbucket\n  Holds glossaryword.\n```\n",
    }  # fmt: skip
    return print_pages(write_project(folder / "pages", pages), folder / "build", strict=False)


def test_the_index_names_the_page_of_a_mark_in_every_place(odd_places):
    pages, index = texts_of(odd_places.pdf), index_of(odd_places.pdf)

    def page_of(word):
        return max(number for number, page in pages.items() if word in page)

    places = {
        "title": ["titleword"],
        # It goes below the heading with everything else that stands above it.
        "above the heading of a page": ["firstword"],
        "above a heading": ["headword"],
        "first of two": ["drawnword"],
        "second of two": ["drawnword"],
        # A bracket makes no name of a function out of it.
        "boiling (water)": ["drawnword"],
        "at the end of a page": ["lastword"],
        # The heading "Use 1" has the name use-1.
        "bucket": ["usedword", "glossaryword"],
        "<python>": ["atag."],
        # Each word is marked, so some of them begin a line and some begin a page.
        **{f"n{number}": [f"w{number}w"] for number in range(MARKED_WORDS)},
    }
    assert index == {entry: {page_of(word) for word in words} for entry, words in places.items()}
    assert len({page_of(f"w{number}w") for number in range(MARKED_WORDS)}) > 2
    assert "<code>boiling" not in odd_places.page.read_text(encoding="utf-8")


def test_the_index_leaves_out_what_is_not_printed(odd_places):
    warnings = [line for line in odd_places.log.splitlines() if "[book.index]" in line]
    assert len(warnings) == 1, warnings
    assert "one.md:" in warnings[0]
    assert "The index leaves out 'nowhere' for this place, because nothing of it is printed. [book.index]" in warnings[0]


@pytest.mark.parametrize("text", ["", "Words.\n\n"], ids=["without a text", "with a text"])
@pytest.mark.parametrize("form", ["report", "book"])
def test_the_index_names_the_page_of_the_documents_title(tmp_path, form, text):
    """The title is printed by itself, before a list of contents that can fill several pages."""
    title = "# The {index}`Startword <first in the title>` of {index}`all <second in the title>` for a {term}`bucket`\n\n"
    chapters = {f"chapter-{number}.md": f"# Chapter {number}\n\n" + "".join(f"## Part {part}\n\nWords.\n\n" for part in range(9)) for number in range(9)}
    toctree = "\n".join([*(name.removesuffix(".md") for name in chapters), "glossary"])
    pages = {
        "conf.py": 'book_parts = {"glossary": "glossary", "index": "genindex"}\n',
        "index.md": f"{title}{text}```{{toctree}}\n:hidden:\n\n{toctree}\n```\n",
        "glossary.md": "# Glossary\n\n```{glossary}\nbucket\n  Holds glossaryword.\n```\n",
        **chapters,
    }
    document = print_pages(write_project(tmp_path / "pages", pages, form=form), tmp_path / "build", "book_odt=1")
    explained = next(number for number, page in texts_of(document.pdf).items() if "glossaryword" in page)
    assert explained > 5
    assert index_of(document.pdf) == {"first in the title": {1}, "second in the title": {1}, "bucket": {1, explained}}
    before_the_title = "".join(written(Odt(document).body)).partition("Startword")[0]
    assert sorted(re.findall("\0(.*?)\0", before_the_title)) == ["bucket", "first in the title", "second in the title"]
