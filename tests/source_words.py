"""Compare the words of the source pages with those that copy out of a printed file."""

import pickle
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

import pdfplumber
from docutils import nodes
from sphinx import addnodes


def pages_of(document):
    """Return the source pages of a printed document as Sphinx has read them, without what other builders alone show.

    A page of terms that no toctree names gives its words to the notes beside the text and isn't printed itself.
    """
    trees = {}
    for path in (document.folder / "doctrees").glob("*.doctree"):
        if path.stem == "terms":
            continue
        tree = pickle.loads(path.read_bytes())
        for only in list(tree.findall(addnodes.only)):
            if only["expr"].startswith("not "):
                only.parent.remove(only)
        trees[path.stem] = tree
    return trees


def words_of(text):
    """Return the words of a text with their number. A name in code may break at its signs, so its parts count."""
    return Counter(re.findall(r"[^\W_]+", text))


def text_of(document):
    """Return the text that copies out of a PDF.

    The typographic apostrophe shares its glyph with a letter. Chromium writes the right sign beside the glyph, where a
    viewer takes it from, but pdfplumber reads the glyph alone and gives the letter. A ligature stays one sign here, since
    a search for its letters would miss it.
    """
    with pdfplumber.open(str(document.pdf)) as pdf:
        pages = [page.extract_text(expand_ligatures=False) or "" for page in pdf.pages]
    return "\n".join(pages).replace("\u02bc", "\u2019")


@dataclass
class Losses:
    """What a printed file lacks of its source, and how much of each kind there was to look for."""

    words: Counter
    lines_of_code: list[str]
    # A wide table prints a value of its first column once, above all rows that share it, with the head of that column
    # before it.
    groups: list[str]
    seen: dict[str, int]


def losses_of(document):
    """Return what the source pages of a document hold and its printed file doesn't."""
    source = Counter()
    code, groups = [], []
    for tree in pages_of(document).values():
        # The signs of raw HTML are no words, such as those of a line break.
        for text in tree.findall(lambda node: isinstance(node, nodes.Text) and not isinstance(node.parent, nodes.raw)):
            source += words_of(text.astext())
        for table in tree.findall(nodes.table):
            firsts = [row[0].astext() for row in table.next_node(nodes.tbody).children]
            again = [first for above, first in pairwise(firsts) if first == above]
            if again:
                source -= sum(map(words_of, again), Counter())
                groups += [f"{table.next_node(nodes.entry).astext()}: {first}" for first in dict.fromkeys(again)]
        code += [line for block in tree.findall(nodes.literal_block) for line in block.astext().splitlines() if line.strip()]
    copied = text_of(document)
    squeezed = re.sub(r"\s+", " ", copied)
    return Losses(
        words=source - words_of(copied),
        lines_of_code=[line for line in code if re.sub(r"\s+", " ", line.strip()) not in squeezed],
        groups=[group for group in groups if group not in copied],
        seen={"words": source.total(), "lines of code": len(code), "groups": len(groups)},
    )
