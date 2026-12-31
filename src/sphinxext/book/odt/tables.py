"""Write the tables, with the widths that the browser gave their columns."""


from dataclasses import dataclass, field, replace

from sphinxext.book.odt import look
from sphinxext.book.odt.look import BLANK, LEFT, OUTSET, STEP, encode
from sphinxext.book.odt.page import Element
from sphinxext.book.odt.pieces import Letters, Paragraph, Place, holders_of
from sphinxext.book.odt.sentences import Sentences

# LibreOffice sets the text of a cell a little wider than the browser does, by so many millimetres at most.
_SLACK = 0.8


# How a cell looks: the spaces above, below and to the right in millimetres, the rules above and below, and where its text stands.
type CellLook = tuple[float, float, float, str, str, str]


@dataclass
class _Table:
    """A table on its way to ODF: its name, its grid, and the looks of its cells by their names."""

    name: str
    columns: int
    rows: int
    gap: float
    # Whether it reaches into both side margins.
    outset: bool = False
    looks: dict[CellLook, str] = field(default_factory=dict)


class Tables(Sentences):
    """The tables of a document."""

    def table(self, element: Element, place: Place) -> None:
        """Add a table with its caption. A table can't stand inside a list, so the list is interrupted for it."""
        lists, self.lists = self.lists, []
        for one in reversed(lists):
            self.out.append(f"</{one.item}></text:list>")
        start = place.indent + (lists[0].start + len(lists) * STEP if lists else 0)
        outside = replace(place, indent=start, box="")
        # A table in one of the cells has its own caption.
        for caption in [one for one in element.elements if one.tag == "caption"]:
            self.pending += self.all_anchors(caption)
            name = self.style("Table caption", outside)
            if place.cell:
                name = self.look.derive(name, "in a cell", {"fo:margin-right": "0mm"})
            self.put(name, self.inline(caption.children, Letters(label=True)), place=place)
        self._rows(element, start, place)
        self.lists = lists
        for depth, one in enumerate(lists):
            named = f' text:continue-list="{lists[0].name}"' if depth == 0 else ""
            one.item = "text:list-header"
            self.out.append(f'<text:list text:style-name="{encode(one.style)}"{named}><text:list-header>')

    def _rows(self, element: Element, start: float, place: Place) -> None:
        rows = [row for row in element.find("tr") if next(one for one in holders_of(row) if one.tag == "table") is element]
        widths = [float(width) for width in element.attributes["data-columns"].split()]
        gap = float(element.attributes.get("data-gap") or 0)
        self.count += 1
        table = _Table(f"Table{self.count}", len(widths), len(rows), max(gap - _SLACK, gap * 0.6))
        widths[-1] += _SLACK
        holder = element.holder if "table-holder" in element.holder.classes else element
        if "outset" in holder.classes:
            start, table.outset = OUTSET - LEFT, True
        breaks = (" fo:break-before=\"page\"" if self.new_page else "") + ("" if "kept" not in element.classes else ' style:may-break-between-rows="false"')
        self.new_page = False
        below = 8 if place.nested else BLANK
        self.automatic.append(
            f'<style:style style:name="{table.name}" style:family="table"><style:table-properties style:width="{sum(widths):.2f}mm" table:align="left" '
            f'fo:margin-left="{start:g}mm" fo:margin-bottom="{0 if place.cell else below}pt" table:border-model="collapsing"{breaks}/></style:style>'
        )
        for number, width in enumerate(widths):
            self.automatic.append(f'<style:style style:name="{table.name}.{number}" style:family="table-column"><style:table-column-properties style:column-width="{width:.2f}mm"/></style:style>')
        self.out.append(f'<table:table table:name="{table.name}" table:style-name="{table.name}">' + "".join(f'<table:table-column table:style-name="{table.name}.{number}"/>' for number in range(table.columns)))
        heads = [any(one.tag == "thead" for one in holders_of(row)) for row in rows]
        for number, row in enumerate(rows):
            if heads[number] and not number:
                self.out.append("<table:table-header-rows>")
            self.out.append('<table:table-row table:style-name="WholeRow">')
            self._cells(table, row, number, heads, _is_key(rows[-1]), place.within(row))
            self.out.append("</table:table-row>")
            if heads[number] and not any(heads[number + 1 :]):
                self.out.append("</table:table-header-rows>")
        self.out.append("</table:table>")

    def _cells(
        self, table: _Table, row: Element, number: int, heads: list[bool], has_key: bool, around: Place
    ) -> None:
        self.pending += self.anchors(row)
        starting = {cell.number("data-column"): cell for cell in row.elements}
        column = 0
        while column < table.columns:
            cell = starting.get(column)
            if cell is None:
                self.out.append("<table:covered-table-cell/>")
                column += 1
                continue
            wide, high = (cell.number(name) for name in ("colspan", "rowspan"))
            # A cell can say that it reaches down to the last row, by a 0.
            wide, high = min(max(wide or 1, 1), table.columns - column), min(table.rows if high == 0 else max(high or 1, 1), table.rows - number)
            spans = (f' table:number-columns-spanned="{wide}"' if wide > 1 else "") + (f' table:number-rows-spanned="{high}"' if high > 1 else "")
            last = number + high == table.rows
            kind = "head" if heads[number] else "key" if last and has_key else "group" if "group" in row.classes else "body"
            above, below, top, bottom = 0.35, 0.35, "none", "none"
            if kind == "head":
                above, below, top, bottom = 1, 1, "0.35mm solid #000000", "0.2mm solid #000000"
            elif kind == "key":
                above, below, top = 1.4, 0, "0.35mm solid #000000"
            else:
                if number == sum(heads):
                    above = 1.05
                if kind == "group":
                    above = 1.6
                if last:
                    below, bottom = 1.05, "0.35mm solid #000000"
                elif has_key and number + high == table.rows - 1:
                    below = 1.05
            right = 0 if column + wide == table.columns else table.gap
            name = self._look_of_cell(table, (above, below, right, top, bottom, "bottom" if kind == "head" else "top"))
            self.out.append(f'<table:table-cell table:style-name="{name}" office:value-type="string"{spans}>')
            base = {"head": "Table Heading", "key": "Table key", "group": "Table group", "body": "Table Contents"}[kind]
            if "number" in cell.classes and kind in ("head", "body"):
                base = "Table number heading" if kind == "head" else "Table number"
            if kind == "key" and table.outset:
                base = self.look.derive(base, "below a wide table", {"fo:margin-left": f"{LEFT - OUTSET}mm"})
            if kind == "body" and column == 0 and _is_in_group(row):
                # LibreOffice keeps a row with the next one when its first cell asks for it.
                base = self.look.derive(base, "with the next one", look.NEXT)
            self.pending += self.anchors(cell)
            before, inner = len(self.out), replace(around, base=base, indent=0, box="", label=True, cell=True).within(cell)
            self.blocks(cell.children, inner)
            if len(self.out) == before or not isinstance(self.out[-1], Paragraph):
                self.put(base, "", place=inner)
            self.out.append("</table:table-cell>" + "<table:covered-table-cell/>" * (wide - 1))
            column += wide

    def _look_of_cell(self, table: _Table, look_: CellLook) -> str:
        """Return the name of a style for a cell: its rules, and its spaces in millimetres. ODF has no named styles for them."""
        if look_ not in table.looks:
            table.looks[look_] = f"{table.name}.look{len(table.looks)}"
            above, below, right, top, bottom, align = look_
            self.automatic.append(
                f'<style:style style:name="{table.looks[look_]}" style:family="table-cell"><style:table-cell-properties fo:padding-top="{above}mm" fo:padding-bottom="{below}mm" fo:padding-left="0mm" '
                f'fo:padding-right="{right:.2f}mm" fo:border-left="none" fo:border-right="none" fo:border-top="{top}" fo:border-bottom="{bottom}" style:vertical-align="{align}"/></style:style>'
            )
        return table.looks[look_]



def _is_key(row: Element) -> bool:
    """Say whether the last row of a table is a note on it, such as a key to its short forms."""
    return len(row.elements) == 1 and "colspan" in row.elements[0].attributes and row.elements[0].tag == "td"


def _is_in_group(row: Element) -> bool:
    """Say whether a row stays with the next one, because both share a value of the first column."""
    return any("group" in one.classes for one in row.holder.elements) and "group-end" not in row.classes

