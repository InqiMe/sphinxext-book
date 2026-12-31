"""Find the signs of the text that the typefaces of the book lack, and put the book's own ones in place of two of them.

A browser draws such a sign in any typeface that the machine has. Where there is none, it draws an empty box.
"""

import functools
import unicodedata
from pathlib import Path

from docutils import nodes
from fontTools.ttLib import TTFont
from sphinx.util import logging

from sphinxext.book import drawings
from sphinxext.book.faults import Passage, place
from sphinxext.book.forms import FACES, FONTS

logger = logging.getLogger(__name__)

# The coloured signs for yes and no are the most common ones, and the typefaces have a plain form of each.
PLAIN = {"\u2705": "\u2713", "\u274c": "\u2717"}
# It asks for the coloured form of the sign before it, which only a typeface of the machine has.
COLOURED = "\ufe0f"


@functools.cache
def _held() -> tuple[set[int], set[int]]:
    """Return the numbers of the signs that Iosevka holds, and of those that every text of the book can show.

    Each text falls back on Iosevka, which is the typeface of the code. A sign counts only where every cut has it.
    """
    cuts = [(family, set(TTFont(FONTS / name, lazy=True).getBestCmap())) for family, _, _, name in FACES]
    code = set.intersection(*(signs for family, signs in cuts if family == "Iosevka"))
    others = set.intersection(*(signs for family, signs in cuts if family != "Iosevka"))
    return code, code | others


def _is_drawn(sign: str) -> bool:
    """Say whether a sign is one that anything is drawn for. The others join words, part them or only take room."""
    return unicodedata.category(sign) not in ("Cc", "Cf", "Zs", "Zl", "Zp") and not 0xFE00 <= ord(sign) <= 0xFE0F


def plain(words: str) -> str:
    """Return words with the plain signs of the typefaces in place of the coloured ones."""
    return words.translate(str.maketrans({**PLAIN, COLOURED: None}))


def settle_signs(tree: nodes.document, folder: Path, others: list[Passage]) -> dict[str, list[str]]:
    """Put plain signs in place of coloured ones, warn of what isn't in the typefaces, and return the places of the latter.

    A sign that stands in many places gets one warning, which names the first of them. A drawing keeps all its signs.
    `others` holds words that are printed and don't stand in the tree, such as a subtitle, each with its place. Whoever
    prints them has to make them plain.
    """
    code, all_ = _held()
    replaced: dict[str, list[nodes.Element | str]] = {}
    foreign: dict[str, list[nodes.Element | str]] = {}

    def look(words: str, held: set[int], block: nodes.Element | str) -> None:
        for sign in words:
            if sign in PLAIN:
                replaced.setdefault(sign, []).append(block)
            elif ord(sign) not in held and _is_drawn(sign):
                foreign.setdefault(sign, []).append(block)

    for image in tree.findall(nodes.image):
        for sign in drawings.words_in(folder, image["uri"]):
            if ord(sign) not in all_ and _is_drawn(sign):
                foreign.setdefault(sign, []).append(image)
    for text in list(tree.findall(nodes.Text)):
        words = text.astext()
        if words.isascii():
            continue
        block = text.parent
        look(words, code if _is_code(block) else all_, block)
        if plain(words) != words:
            # Sphinx colours a listing from its source, which it keeps apart from the text.
            if isinstance(block, nodes.literal_block) and block.rawsource == words:
                block.rawsource = plain(words)
            block.replace(text, nodes.Text(plain(words)))
    for passage in others:
        look(passage.words, all_, passage.where)
    for sign, blocks in replaced.items():
        logger.warning(
            "The sign %s (U+%04X)%s is printed as %s, because the typefaces of the book don't have it.",
            sign, ord(sign), _more(blocks), PLAIN[sign], location=blocks[0], type="book", subtype="sign",
        )  # fmt: skip
    for sign, blocks in foreign.items():
        logger.warning(
            "The sign %s (U+%04X)%s isn't in the typefaces of the book, so it is printed in one from this machine. "
            "Another machine may draw it differently. A word in its place looks the same everywhere.",
            sign, ord(sign), _more(blocks), location=blocks[0], type="book", subtype="sign",
        )  # fmt: skip
    return {
        sign: [block if isinstance(block, str) else place(block, folder) for block in blocks] for sign, blocks in foreign.items()
    }


def _is_code(node: nodes.Element) -> bool:
    while node is not None and not isinstance(node, (nodes.literal, nodes.literal_block)):
        node = node.parent
    return node is not None


def _more(blocks: list[nodes.Element | str]) -> str:
    """Return the words that say in how many other places a sign stands."""
    if len(blocks) == 1:
        return ""
    return f", here and in {len(blocks) - 1} more place{'s' if len(blocks) > 2 else ''},"
