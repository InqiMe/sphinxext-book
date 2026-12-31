"""Decide for every code block, table and drawing whether it stands in the column of the text or uses the whole width.

The decisions are taken on Sphinx's tree, before any page exists, from the widths that the form gives. The rendered
page is checked afterwards, so a wrong estimate here fails the build instead of reaching a reader.
"""

import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from docutils import nodes
from sphinx import addnodes

from sphinxext.book.drawings import is_drawing, millimetres, root_of
from sphinxext.book.forms import BOX_EDGE, CODE_ADVANCE, CODE_PADDING, COLUMN, LABEL_ADVANCE, STEP, Form

# The space between two columns of a table, and the least that a table of many columns closes up to.
CELL_PADDING, TIGHT_PADDING = 1.6, 1.0
# Where the columns of a table would stand closer than this, the table reaches into the side margins.
COMFORTABLE_GAP = 2.4
# From this many columns on, a table closes up and shares its width evenly.
MANY_COLUMNS = 9
# How many characters a tab reaches at most in a listing, as the stylesheet sets it.
TAB = 4
# A notebook cell of at most this many lines is kept in one piece with what it printed, which takes up to 14 cm.
KEPT_LINES = 30
# A table of at most this many rows is kept in one piece.
KEPT_ROWS = 12
_NUMBER = re.compile(r"^[-−+]?\d[\d,]*(\.\d+)?(e[-−+]?\d+)?%?$")


def _carrier(node: nodes.Element) -> nodes.Element | None:
    """Return the block that has to use the whole width for a node to do so, or None where no block may.

    A code block inside a notebook cell and a picture inside a figure or alone in a paragraph take their holder with
    them. Inside a list or a box nothing becomes wide, because the whole list would have to.
    """
    while not isinstance(node.parent, (nodes.section, nodes.document, addnodes.start_of_file)):
        parent = node.parent
        cell = isinstance(parent, nodes.container) and {"cell", "cell_input", "cell_output", "table-holder"} & set(parent["classes"])
        alone = isinstance(parent, nodes.paragraph) and len(parent.children) == 1
        if not (cell or alone or isinstance(parent, nodes.figure)):
            return None
        node = parent
    return node


def _widen(node: nodes.Element) -> bool:
    """Let a node's block use the whole width between the margins, and say whether a block could.

    A wide block begins below the notes beside the text. A heading that stands directly above it does the same, since it
    would otherwise stay behind, away from what it names.
    """
    carrier = _carrier(node)
    if carrier is None:
        return False
    if "wide" not in carrier["classes"]:
        carrier["classes"].append("wide")
    before = carrier.parent.index(carrier) - 1
    heading = carrier.parent.children[before] if before >= 0 else None
    if isinstance(heading, nodes.title):
        heading["classes"].append("wide")
    return True


def _characters(width: float) -> int:
    """Return how many characters of code stand in a line of a width in millimetres."""
    return int((width - CODE_PADDING) / CODE_ADVANCE)


def _holders(node: nodes.Node) -> Iterator[nodes.Element]:
    """Yield everything around a node, from the inside to the outside."""
    while node.parent is not None:
        node = node.parent
        yield node


def _inset(node: nodes.Node) -> float:
    """Return how much narrower than the column a block is, by the lists and the boxes around it."""
    inset = 0.0
    for around in _holders(node):
        if isinstance(around, (nodes.list_item, nodes.definition, nodes.block_quote)):
            inset += STEP
        elif isinstance(around, nodes.Admonition):
            inset += 2 * BOX_EDGE
    return inset


def _advances(line: str) -> int:
    """Return how many characters of ordinary width a line of code takes. Chinese and Japanese signs are twice as wide."""
    return len(line) + sum(unicodedata.east_asian_width(sign) in ("W", "F") for sign in line if not sign.isascii())


def fit_code(form: Form, tree: nodes.document) -> None:
    """Give every code block a place: the column of the text, the whole width, or folded lines.

    A notebook cell stays in one piece with what it printed, when both are short. Whether a listing does, the script of
    the page decides, since it knows how high the listing is.
    """
    for block in tree.findall(nodes.literal_block):
        if any(isinstance(around, nodes.entry) for around in _holders(block)):
            # In a cell a folded listing would give all its width to the other columns, down to one letter for each line.
            # As it is, it makes the table wide, and the build says by how much.
            continue
        lines = block.astext().expandtabs(TAB).splitlines()
        longest = max(map(_advances, lines), default=0)
        if block.get("linenos"):
            # Every number takes the width of the last one, and the stylesheet parts it from the code by two characters.
            options: dict[str, Any] = block.get("highlight_args", {})
            longest += len(str(options.get("linenostart", 1) + len(lines) - 1)) + 2
        if longest > _characters(COLUMN - _inset(block)) and not (longest <= _characters(form.block) and _widen(block)):
            block["classes"].append("folded")
    for cell in [node for node in tree.findall(nodes.container) if "cell" in node["classes"]]:
        if sum(len(block.astext().splitlines()) for block in cell.findall(nodes.literal_block)) <= KEPT_LINES:
            cell["classes"].append("kept")


def fit_tables(form: Form, tree: nodes.document) -> None:
    """Give every table a place, and make a table that is too wide narrower by rule.

    A table stands in the column of the text when its cells fit there in one line each, and uses the whole width
    otherwise. A table that is still too wide closes its columns up. Where they would then stand too close, the table
    reaches into the side margins. The script of the page lets the code in its cells break where even that isn't enough.
    Where numbers alone take the room, a first column of repeated values becomes rows of their own.
    """
    for table in list(tree.findall(nodes.table)):
        _mark_cells(table)
        if len(_rows(table, nodes.tbody)) <= KEPT_ROWS:
            table["classes"].append("kept")
        natural, least = _widths(table)
        pair = len(_columns(table)) <= 2 and least <= COLUMN
        if natural <= COLUMN or pair:
            continue
        # A row of its own is harder to find than a cell, so this is only for numbers that leave no room for the names.
        if least > form.block and _widths(table, breaking=True)[1] > form.table_width and _fold_first_column(table):
            natural, least = _widths(table)
        columns = len(_columns(table))
        holder = nodes.container(classes=["table-holder"])
        crowded = False
        if least > form.block or columns >= MANY_COLUMNS:
            table["classes"].append("tight")
            natural, least = _widths(table)
            crowded = form.block - least < (COMFORTABLE_GAP - TIGHT_PADDING) * (columns - 1)
        table.replace_self(holder)
        holder += table
        # A table inside a list or a box can't leave it.
        if _widen(table) and crowded:
            holder["classes"].append("outset")


def _rows(table: nodes.table, part: type[nodes.thead] | type[nodes.tbody]) -> list[nodes.row]:
    return [row for body in table.findall(part) for row in body.children if isinstance(row, nodes.row)]


def _cells(row: nodes.row) -> list[nodes.entry]:
    return [cell for cell in row.children if isinstance(cell, nodes.entry)]


def _group_of(table: nodes.table) -> nodes.tgroup:
    """Return the part of a table that holds its rows and says how many columns there are. docutils gives each table one."""
    group = table.next_node(nodes.tgroup)
    assert group is not None
    return group


def _columns(table: nodes.table) -> list[list[nodes.entry]]:
    """Return the cells of each column. A cell that spans several columns belongs to none of them."""
    columns: list[list[nodes.entry]] = [[] for _ in range(_group_of(table)["cols"])]
    for row in _rows(table, nodes.thead) + _rows(table, nodes.tbody):
        place = 0
        for entry in _cells(row):
            if not entry.get("morecols"):
                columns[place].append(entry)
            place += 1 + entry.get("morecols", 0)
    return columns


def _is_head(entry: nodes.entry) -> bool:
    return isinstance(entry.parent.parent, nodes.thead)


def _is_number(entry: nodes.entry) -> bool:
    return bool(_NUMBER.match(entry.astext().strip()))


def _mark_cells(table: nodes.table) -> None:
    """Mark the cells that hold a number or one unbroken value, and the heads of columns of numbers."""
    for row in _rows(table, nodes.tbody):
        for entry in _cells(row):
            text = entry.astext().strip()
            if text and _is_number(entry):
                entry["classes"].append("number")
            elif text and " " not in text:
                entry["classes"].append("whole")
    for column in _columns(table):
        filled = [entry for entry in column if not _is_head(entry) and entry.astext().strip()]
        if filled and sum(map(_is_number, filled)) >= 0.8 * len(filled):
            for entry in filter(_is_head, column):
                entry["classes"].append("number")


def _widths(table: nodes.table, breaking: bool = False) -> tuple[float, float]:
    """Return the table's width in millimetres with every cell in one line, and its least width.

    The least width lets text break between words and a column's head also after a hyphen. A number, a piece of code
    and a value without a space never break. With `breaking`, code and such values break behind their signs, as the
    script of the page lets them, but for those of the first column.
    """
    gap = TIGHT_PADDING if "tight" in table["classes"] or breaking else CELL_PADDING
    natural = least = 0.0
    for place, column in enumerate(_columns(table)):
        widest = narrowest = 0.0
        for entry in column:
            text = " ".join(entry.astext().split())
            literal = entry.next_node(nodes.literal)
            code = "number" in entry["classes"] or (literal is not None and literal.astext() == text)
            advance = CODE_ADVANCE if code else LABEL_ADVANCE
            pieces = re.split(r"\s+|(?<=-)", text) if _is_head(entry) else text.split()
            if not _is_head(entry) and ("whole" in entry["classes"] or code):
                pieces = [text]
                if breaking and place and "number" not in entry["classes"]:
                    pieces = re.split(r"\s+|(?<=[^\w\s])(?=\w)|(?<=_)", text)
            widest = max(widest, len(text) * advance)
            narrowest = max(narrowest, max((len(piece) for piece in pieces), default=0) * advance)
        natural += widest + gap
        least += narrowest + gap
    return natural - gap, least - gap


def _fold_first_column(table: nodes.table) -> bool:
    """Turn a first column of repeated values into rows of their own above each run, and say whether it was done.

    Such a row holds the head of the column and the value, as in "Place: garden".

    A row that begins with a cell of several columns, such as a note on the table, only becomes one column narrower.
    """
    rows = _rows(table, nodes.thead) + _rows(table, nodes.tbody)
    spanning = [_cells(row)[0] for row in rows if _cells(row)[0].get("morecols")]
    body = [row for row in _rows(table, nodes.tbody) if _cells(row)[0] not in spanning]
    values = [row.children[0].astext().strip() for row in body]
    runs = sum(1 for index, value in enumerate(values) if index == 0 or value != values[index - 1])
    group = _group_of(table)
    if group["cols"] < 3 or len(body) < 4 or runs > len(body) / 2:
        return False
    group["cols"] -= 1
    group.remove(next(group.findall(nodes.colspec)))
    for entry in spanning:
        entry["morecols"] -= 1
    heads = [_cells(row)[0] for row in _rows(table, nodes.thead) if _cells(row)[0] not in spanning]
    for head in heads:
        head.parent.remove(head)
    named = " ".join(filter(None, (head.astext().strip() for head in heads)))
    previous: str | None = None
    last: nodes.row | None = None
    for row in body:
        first = _cells(row)[0]
        row.remove(first)
        if first.astext().strip() != previous:
            previous = first.astext().strip()
            first["morecols"] = group["cols"] - 1
            first["classes"] = ["group"]
            if named:
                # The column has no head any more, so its name stands before each value.
                holder = first.next_node(nodes.paragraph) or first
                holder.insert(0, nodes.Text(f"{named}: "))
            heading = nodes.row("", first, classes=["group"])
            row.parent.insert(row.parent.index(row), heading)
            if last is not None:
                last["classes"].append("group-end")
        last = row
    table["classes"].append("grouped")
    return True


def fit_images(srcdir: Path, tree: nodes.document) -> None:
    """Let a drawing that is wider than the column use the whole width, at the size its file gives."""
    for image in tree.findall(nodes.image):
        if not is_drawing(srcdir, image["uri"]):
            continue
        width = _drawing_width(Path(srcdir) / image["uri"])
        if width is not None and width > COLUMN + 0.5:
            _widen(image)


def _drawing_width(path: Path) -> float | None:
    """Return the width in millimetres that an SVG file states, or None where it states none."""
    root = root_of(path)
    box = root.get("viewBox", "").replace(",", " ").split()
    return millimetres(root.get("width", "")) or (millimetres(box[2]) if len(box) == 4 else None)
