"""The measures of a printed page: its margins, the column of the text, the notes beside it and the typefaces.

Everything else about the look is in the stylesheets. Lengths are in millimetres on A4 paper.
"""

from dataclasses import dataclass
from pathlib import Path

POINT = 25.4 / 72
PAGE_WIDTH, PAGE_HEIGHT = 210.0, 297.0
# The width in which text runs. The notes on terms stand beside it.
COLUMN = 118.0
# What a table of many columns leaves of the side margins, and its inner margin in a bound book.
OUTSET, BOUND_TABLE_INSET = 12.0, 20.0
# How far the area that the browser lays out reaches past the column on both sides in a bound book. The browser prints
# nothing that hangs out of this area to the left, and a note of a left page stands there.
BOUND_REACH = 60.0
# The size of code, tables and labels in points, and how wide a character of each face is on average, in em.
SMALL = 9.5
CODE_ADVANCE = 0.5 * SMALL * POINT
LABEL_ADVANCE = 0.44 * SMALL * POINT
# The room that a code block's own edge takes from its column.
CODE_PADDING = 4.5
# How far a list or a quotation moves its text in, and what each side of a box takes for its bar and the space beside it.
STEP, BOX_EDGE = 5.0, 5.2

FONTS = Path(__file__).parent / "fonts"

FACES = [
    ("Source Serif 4", 400, "normal", "SourceSerif4SmText-Regular.ttf"),
    ("Source Serif 4", 400, "italic", "SourceSerif4SmText-It.ttf"),
    ("Source Serif 4", 600, "normal", "SourceSerif4SmText-Semibold.ttf"),
    # The cuts for large sizes have finer strokes, as a chapter's title and a document's title want them.
    ("Source Serif 4 Subhead", 400, "normal", "SourceSerif4Subhead-Regular.ttf"),
    ("Source Serif 4 Display", 400, "normal", "SourceSerif4Display-Regular.ttf"),
    ("Source Sans 3", 400, "normal", "SourceSans3-Regular.ttf"),
    ("Source Sans 3", 400, "italic", "SourceSans3-It.ttf"),
    ("Source Sans 3", 600, "normal", "SourceSans3-Semibold.ttf"),
    ("Iosevka", 400, "normal", "Iosevka-Regular.ttf"),
    ("Iosevka", 400, "italic", "Iosevka-Italic.ttf"),
    ("Iosevka", 600, "normal", "Iosevka-SemiBold.ttf"),
    ("Iosevka", 700, "normal", "Iosevka-Bold.ttf"),
]


@dataclass(frozen=True)
class Form:
    """One way to print the documentation."""

    # The page's margins: top, right, bottom, left.
    margins: tuple[float, float, float, float]
    # Whether left and right pages mirror each other, for printing on both sides and binding. The left margin is then the
    # inner one of a right page.
    bound: bool = False
    # Whether the PDF has covers, a page of rights, and a new page for each chapter.
    covers: bool = True

    @property
    def block(self) -> float:
        """The width between the margins, which a wide table or picture may use."""
        return PAGE_WIDTH - self.margins[1] - self.margins[3]

    @property
    def height(self) -> float:
        """The height between the head and the foot of a page."""
        return PAGE_HEIGHT - self.margins[0] - self.margins[2]

    def text_area(self, number: int = 1) -> tuple[float, float, float, float]:
        """Return the text area of a page in points: left, top, right, bottom."""
        top, right, bottom, left = self.margins
        if self.bound and number % 2 == 0:
            left, right = right, left
        return left / POINT, top / POINT, (PAGE_WIDTH - right) / POINT, (PAGE_HEIGHT - bottom) / POINT

    def column_area(self, number: int = 1) -> tuple[float, float]:
        """Return where the column of the text begins and ends on a page, in points, without the notes beside it."""
        left, _, right, _ = self.text_area(number)
        width = COLUMN / POINT
        return (right - width, right) if self.bound and number % 2 == 0 else (left, left + width)

    @property
    def table_width(self) -> float:
        """The width of a table of many columns, which reaches into the side margins."""
        return PAGE_WIDTH - OUTSET - (BOUND_TABLE_INSET if self.bound else OUTSET)


FORMS = {
    # For a screen and for single sheets.
    "book": Form((30, 16, 27, 20)),
    # For printing on both sides and binding: the wider margin at the spine, the notes on the outer side.
    "bound-book": Form((30, 14, 27, 22), bound=True),
    # A review or a short report. Its text begins below the title on the first page. Its pages have no head, so the text
    # begins higher.
    "report": Form((24, 16, 27, 20), covers=False),
}
