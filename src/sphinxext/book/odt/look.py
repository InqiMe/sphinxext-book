"""The look of the ODT as named styles of LibreOffice, with the sizes and the colours of the stylesheet `book.css`.

A style here has the values of the rule there, so that a change of the style changes the whole document, as a change of
the rule does. What a page needs beyond that, such as a paragraph of the text that stands with the next one, is a style
of its own that is derived from the plain one.
"""

import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from xml.sax.saxutils import escape, quoteattr

from babel.core import get_global

INK, SECOND, RULE, FAINT, ACCENT, PAPER = "#000000", "#3d3d3d", "#767676", "#c9c9c9", "#004750", "#ffffff"
# The colours of a box: its bars, the ground between them, and its title.
BOXES = {"note": ("#2f6cad", "#eef4fb", "#1d4672"), "warning": ("#b46a00", "#fdf4e3", "#6b3f00")}
TEXT, TEXT_SEMIBOLD = "Source Serif 4 SmText", "Source Serif 4 SmText Semibold"
SUBHEAD, DISPLAY = "Source Serif 4 Subhead", "Source Serif 4 Display"
LABEL, LABEL_SEMIBOLD, CODE, CODE_SEMIBOLD = "Source Sans 3", "Source Sans 3 Semibold", "Iosevka", "Iosevka Semibold"
FACES = (TEXT, TEXT_SEMIBOLD, SUBHEAD, DISPLAY, LABEL, LABEL_SEMIBOLD, CODE, CODE_SEMIBOLD)
# The page in millimetres: the text, and to its right the space between text and notes, the notes, and the margin.
# LibreOffice sets the same text 0.4 % wider than the browser. The text has 0.7 mm and the notes 0.5 mm more room, so that
# the lines end with the same words as in the PDF.
LEFT, COLUMN, GAP, NOTE, RIGHT = 20, 118.7, 7.3, 48.5, 15.5
BESIDE = GAP + NOTE
# A table of many columns reaches this far to both edges of the page.
OUTSET = 12
# How far a list or a quotation moves in, and the empty line between two paragraphs, in points.
STEP, BLANK = 5, 15.75
# The levels of the contents that hold the words above a group of chapters: above the first group, above another one, and
# above one that begins a new page.
FIRST_KIND, KIND, KIND_ON_NEW_PAGE = KIND_LEVELS = 7, 8, 9
# The signs and the counters before the items of a list, by their names in CSS.
_BULLETS = {"disc": "\u2022", "circle": "\u25e6", "square": "\u25aa", "none": ""}
_COUNTERS = {"decimal": "1", "lower-alpha": "a", "lower-latin": "a", "upper-alpha": "A", "upper-latin": "A", "lower-roman": "i", "upper-roman": "I"}
# The names of the markers that LibreOffice has too.
MARKERS = _BULLETS.keys() | _COUNTERS.keys()


def encode(name: str) -> str:
    """Return a style's name as ODF writes it in the attributes that refer to it."""
    return re.sub(r"[^A-Za-z0-9.-]", lambda sign: f"_{ord(sign.group()):x}_", name)


def attributes(pairs: Mapping[str, object]) -> str:
    """Return attributes as XML. Every value that comes from a page has to go through here, since nothing else quotes it."""
    return "".join(f" {name}={quoteattr(str(value))}" for name, value in pairs.items())


def _in_all_scripts(text: dict[str, str]) -> dict[str, str]:
    """Return the look of letters for the letters of every script.

    LibreOffice keeps typeface, size, weight, slant and language apart for the scripts of East Asia and for those that join
    their letters or run from right to left. Our typefaces have none of these letters, so another one of the machine stands
    in, and it has to be told the weight that lies in the name of ours.
    """
    said = dict(text)
    for name, value in text.items():
        prefix, _, kind = name.partition(":")
        if kind in ("font-name", "font-size", "font-weight", "font-style", "language", "country"):
            said |= {f"style:{kind}-asian": value, f"style:{kind}-complex": value}
        if kind == "font-name":
            weight = "bold" if value.endswith("Semibold") else "normal"
            said = {"style:font-weight-asian": weight, "style:font-weight-complex": weight, **said}
    return said


def language_of(name: str) -> dict[str, str]:
    """Return ODF's attributes for a language, such as "de" or "de_AT", with the country where most people speak it."""
    parts = name.replace("-", "_").split("_")
    likely = get_global("likely_subtags").get(parts[0], "").split("_")
    country = next((part for part in [*parts[1:], *likely[1:]] if re.fullmatch("[A-Z]{2}", part)), "none")
    return {"fo:language": parts[0].lower(), "fo:country": country}


@dataclass(frozen=True)
class Style:
    """A named style of paragraphs: its parent, what it says of the paragraph and of its letters, and its tab stops."""

    parent: str
    paragraph: dict[str, str]
    text: dict[str, str]
    own: dict[str, str]
    tabs: str = ""


def _line(points: float) -> dict[str, str]:
    return {"fo:line-height": f"{points}pt"}


def _face(family: str, size: float | None = None, **more: str) -> dict[str, str]:
    """Return the attributes for a typeface with its size in points."""
    text = {"style:font-name": family} | ({"fo:font-size": f"{size}pt"} if size else {})
    return text | {name.replace("_", "-").replace("fo-", "fo:", 1): value for name, value in more.items()}


def space(
    above: float = 0, below: float = 0, left: float | None = None, right: float | None = None, indent: float | None = None
) -> dict[str, str]:
    """Return the attributes for the space around a paragraph: above and below in points, the others in millimetres."""
    found = {"fo:margin-top": f"{above}pt", "fo:margin-bottom": f"{below}pt"}
    for name, value in (("fo:margin-left", left), ("fo:margin-right", right), ("fo:text-indent", indent)):
        if value is not None:
            found[name] = f"{value}mm"
    return found


SEMIBOLD, BOLD = {"style:font-name": LABEL_SEMIBOLD}, {"fo:font-weight": "bold"}
GREY = {"fo:color": SECOND}
NEXT = {"fo:keep-with-next": "always"}
WHOLE = {"fo:keep-together": "always"}
NEW_PAGE = {"fo:break-before": "page"}
_THIN = f"0.2mm solid {RULE}"


def _tabs(*stops: tuple[float, str]) -> str:
    """Return tab stops, each a place in millimetres and its kind."""
    return "<style:tab-stops>" + "".join(f'<style:tab-stop style:position="{place}mm" style:type="{kind}"/>' for place, kind in stops) + "</style:tab-stops>"


def _paragraph_styles(covers: bool, addresses: bool) -> Iterator[tuple[str, str, dict[str, str], dict[str, str], dict[str, str], str]]:
    """Yield the name of each style of paragraphs, its parent, what it says of the paragraph and of its letters, attributes
    of the style itself, and its tab stops."""
    label, letters = _line(14.25), _face(LABEL, 9.5)
    yield "Text body", "Standard", {**_line(15.75), **space(0, BLANK)}, _face(TEXT, 10.5), {}, ""
    yield "Text body on wide page", "Text body", space(0, BLANK, right=BESIDE), {}, {}, ""
    yield "Text body before a list", "Text body", {**space(0, 5), **NEXT}, {}, {}, ""
    # The space below is smaller where a formula goes on with the sentence.
    yield "Text body before formula", "Text body", {**space(0, 5), **NEXT}, {}, {}, ""
    yield "Line of a formula", "Text body", space(0, BLANK, left=5), _face(CODE, 9.5), {}, ""
    yield "Lead", "Text body", {**_line(18.75), **space(0, 18)}, _face(SUBHEAD, 12.5), {}, ""
    yield "Text in a list", "Text body", space(0, 8), {}, {}, ""
    yield "Text in a quotation", "Text body", space(0, 8), {}, {}, ""
    yield "Term of a definition", "Text body", {**space(0, 0), **NEXT}, {}, {}, ""
    yield "Text of a definition", "Text body", space(0, 8), {}, {}, ""
    yield "Text of a footnote", "Text body", space(0, 8), {}, {}, ""
    yield "Text of a box", "Text body", space(0, 8), {}, {}, ""
    yield "Title of a box", "Standard", {**label, **space(0, 2.8), **NEXT}, {**letters, **SEMIBOLD}, {}, ""
    yield "Rule between texts", "Standard", {**_line(8), **space(0, BLANK), "fo:border-bottom": _THIN}, {}, {}, ""
    # It holds nothing but a note in the margin, where no paragraph of the page can do that.
    yield "Place of a note", "Standard", {**_line(1), **space(), **NEXT}, {}, {}, ""

    yield "Heading", "Standard", {**NEXT, **WHOLE}, {}, {"style:next-style-name": encode("Text body")}, ""

    def outline(level: int) -> dict[str, str]:
        return {"style:default-outline-level": str(level)}

    if covers:
        chapter = {"style:master-page-name": encode("First page of a chapter")}
        yield "Heading 1", "Heading", {**NEW_PAGE, **space(8, 3.5 if addresses else 31), "fo:line-height": "86%"}, _face(SUBHEAD, 27, fo_letter_spacing="-0.05mm"), {**chapter, **outline(1)}, ""
        # The parts beside the chapters have no number. Theirs is a style of its own, and the outline still counts them in.
        yield "Heading 1 without number", "Heading 1", {**space(0, 20), **_line(38)}, {}, {**chapter, **outline(1), "style:list-style-name": ""}, ""
        wide = {"style:master-page-name": encode("First wide page"), **outline(1), "style:list-style-name": ""}
        yield "Heading 1 on wide page", "Heading 1 without number", NEW_PAGE, {}, wide, ""
        first = {"style:master-page-name": encode("First page of the contents"), **outline(1), "style:list-style-name": ""}
        yield "Heading of the contents", "Heading 1 without number", {**NEW_PAGE, **space(0, 14)}, {}, first, ""
    else:
        yield "Heading 1", "Heading", {**_line(22), **space(22, 6)}, _face(LABEL_SEMIBOLD, 16), outline(1), ""
        yield "Heading 1 without number", "Heading 1", {}, {}, {**outline(1), "style:list-style-name": ""}, ""
        yield "Heading of the contents", "Heading 1 without number", space(22, 0), {}, {**outline(1), "style:list-style-name": ""}, ""
    yield "Heading 2", "Heading", {**_line(19), **space(18, 5)}, _face(LABEL_SEMIBOLD, 13.5), outline(2), ""
    for level in range(3, 7):
        yield f"Heading {level}", "Heading", {**_line(15.75), **space(18, 4)}, _face(LABEL_SEMIBOLD, 10.5), outline(level), ""
    for level in range(2, 7):
        yield f"Heading {level} without number", f"Heading {level}", {}, {}, {**outline(level), "style:list-style-name": ""}, ""
    yield "Address of the chapter", "Standard", {**label, **space(0, 24, right=-BESIDE)}, letters, {}, ""

    cover = {"style:master-page-name": "Cover"}
    title = {"style:list-style-name": "", **outline(1)}
    if covers:
        yield "Title", "Standard", {**NEW_PAGE, **space(0, 0), **_line(50)}, _face(DISPLAY, 46, fo_letter_spacing="-0.16mm"), {**cover, **title}, ""
        yield "Subtitle", "Standard", {**space(14.2, 0, right=48), **_line(25.5)}, {**_face(SUBHEAD, 17), **GREY}, {}, ""
    else:
        yield "Title", "Standard", {**space(0, 0), **_line(34), **NEXT}, _face(SUBHEAD, 27, fo_letter_spacing="-0.05mm"), title, ""
        yield "Subtitle", "Standard", {**space(4.3, 0), **_line(18.75), **NEXT}, {**_face(SUBHEAD, 12.5), **GREY}, {}, ""
    yield "Edition", "Standard", {**label, **space(8.5, 28.3)}, letters, {}, ""
    # The foot of a cover stands below a thick rule, or in a band where the cover has no drawing.
    rule = {"fo:border-top": f"2.4mm solid {ACCENT}", "fo:padding-top": "3.4mm", "style:join-border": "false"}
    yield "Cover foot", "Standard", {**label, **space(), **rule}, letters, {}, _tabs((46.7, "left"))
    yield "Cover foot in a band", "Standard", {**label, **space(left=6, right=6)}, {**letters, "fo:color": PAPER}, {}, _tabs((52.7, "left"))
    # Its place is that of the foot on the front cover, 264 mm from the upper edge, and the page begins at 24 mm.
    yield "Back cover", "Standard", {**NEW_PAGE, **space(240 * 72 / 25.4, 0), **rule, **_line(24)}, _face(SUBHEAD, 17), cover, ""
    band = {"fo:background-color": ACCENT, "fo:border": f"0.05pt solid {ACCENT}", "fo:padding": "7.7mm", "fo:padding-left": "6mm"}
    yield "Back cover in a band", "Standard", {**NEW_PAGE, **space(round(228.8 * 72 / 25.4, 1), 0), **band, **_line(24)}, {**_face(SUBHEAD, 17), "fo:color": PAPER}, cover, ""

    yield "Rights", "Standard", {**label, **space(0, 7)}, letters, {}, ""
    yield "Rights heading", "Rights", {**space(14, 2), **NEXT}, SEMIBOLD, {}, ""
    yield "First line of the rights", "Rights heading", {**NEW_PAGE, **space(0, 2)}, {}, {"style:master-page-name": encode("Rights page")}, ""
    yield "Rights heading beside code", "First line of the rights", space(26, 0, left=33.6), {}, {"style:master-page-name": encode("Rights page")}, ""
    yield "Rights beside code", "Rights", space(0, 50, left=33.6), {}, {}, ""

    code = {**_line(13), "fo:padding-top": "1.8mm", "fo:padding-bottom": "1.8mm", "fo:padding-left": "4mm", "fo:padding-right": "0mm",
            "fo:border-left": "none", "fo:border-right": "none", "style:join-border": "false", **WHOLE}  # fmt: skip
    # Code is in no language, so nothing marks its words as misspelt.
    yield "Listing", "Standard", {**code, **space(0, BLANK), "fo:border-top": _THIN, "fo:border-bottom": _THIN}, {**_face(CODE, 9.5), "fo:language": "zxx", "fo:country": "none"}, {}, ""
    yield "Listing with output", "Listing", {**code, **space(0, 0), "fo:border-top": _THIN, "fo:border-bottom": "none", **NEXT}, {}, {}, ""
    yield "Listing in a list", "Listing", space(5, 8), {}, {}, ""
    yield "Caption of a listing", "Standard", {**label, **space(0, 4), **NEXT}, letters, {}, ""

    yield "Place of a picture", "Standard", {**space(0, BLANK), "fo:line-height": "100%"}, {}, {}, ""
    yield "Place of a figure", "Place of a picture", {**space(3, 0), **NEXT}, {}, {}, ""
    yield "Caption", "Standard", {**label, **space(5.7, 12, right=round(COLUMN - 102, 1)), **WHOLE}, letters, {}, ""
    yield "Table caption", "Caption", {**space(0, 4), **NEXT}, {}, {}, ""
    yield "Table Contents", "Standard", {**_line(12.6), **space()}, letters, {}, ""
    yield "Table Heading", "Table Contents", NEXT, SEMIBOLD, {}, ""
    yield "Table number", "Table Contents", {"fo:text-align": "end"}, {}, {}, ""
    yield "Table number heading", "Table Heading", {"fo:text-align": "end"}, {}, {}, ""
    yield "Table group", "Table Contents", NEXT, SEMIBOLD, {}, ""
    yield "Table key", "Table Contents", label, {}, {}, ""

    yield "Marginalia", "Standard", {**label, **space(0, 8.4)}, letters, {}, ""
    yield "Marginalia term", "Marginalia", {**space(), **NEXT}, SEMIBOLD, {}, ""

    signature = {"fo:border-top": f"0.35mm solid {INK}", "fo:padding-top": "1.4mm", "style:join-border": "false", **NEXT, **WHOLE}
    yield "Signature", "Standard", {**_line(13), **space(17, 7.4, left=5, indent=-5), **signature}, _face(CODE, 9.5), {}, ""
    # The name of a part of the reference stands left of its first entry, which a tab brings to the column of the entries.
    yield "Field", "Standard", {**label, **space(0, 3, left=26, indent=-5)}, letters, {}, ""
    yield "Field with name", "Field", space(9, 3, left=26, indent=-26), {}, {}, _tabs((21, "left"))

    yield "Glossary term", "Standard", {**label, **space(8, 0), **NEXT}, {**letters, **SEMIBOLD}, {}, ""
    yield "Glossary text", "Standard", {**label, **space(), **WHOLE}, letters, {}, ""

    row = {**space(), **_line(17), "fo:border-top": f"0.2mm solid {FAINT}", "fo:padding-top": "7.7pt", "fo:padding-bottom": "7.7pt", "fo:border-bottom": "none", "style:join-border": "false"}
    places = _tabs((11, "left"), (COLUMN, "right"))
    yield "Contents 1", "Standard", row, _face(LABEL_SEMIBOLD, 12), {}, places
    for level in range(2, FIRST_KIND):
        yield f"Contents {level}", "Standard", row, _face(TEXT, 11), {}, places
    yield f"Contents {FIRST_KIND}", "Standard", {**_line(13), **space(0, 5), **NEXT}, {**letters, **GREY}, {}, ""
    yield f"Contents {KIND}", f"Contents {FIRST_KIND}", space(26, 5), {}, {}, ""
    # A group that has no room below the others begins a new page.
    yield f"Contents {KIND_ON_NEW_PAGE}", f"Contents {FIRST_KIND}", NEW_PAGE, {}, {}, ""

    yield "Index 1", "Standard", {**label, **space(left=5, indent=-5)}, letters, {}, ""
    yield "Index Separator", "Standard", {**space(10, 2), **_line(20), **NEXT}, {**_face(SUBHEAD, 15), "fo:color": ACCENT}, {}, ""

    small = {**_line(12.35), **space()}
    yield "Header", "Standard", small, {**letters, **GREY}, {}, ""
    yield "Footer", "Standard", {**small, "fo:margin-right": f"-{BESIDE}mm"}, {**letters, **GREY}, {}, _tabs((COLUMN + BESIDE, "right"))
    yield "Footer of wide page", "Footer", space(right=0), {}, {}, ""


CHARACTERS = {
    "Code keyword": BOLD,
    "Code comment": {"fo:font-style": "italic", "fo:color": SECOND},
    "Line number": {"fo:color": SECOND},
    "Signature name": BOLD,
    "Field name": SEMIBOLD,
    "Caption number": SEMIBOLD,
    "Page number": {**SEMIBOLD, "fo:color": INK},
    "Main index entry": SEMIBOLD,
    "Chapter number": {"style:font-name": DISPLAY, "fo:font-size": "40pt", "fo:color": ACCENT},
    "Section number": {"fo:color": ACCENT},
    "List marker": {"fo:color": ACCENT},
    # A browser draws the sign larger than the typeface does, at the same height.
    "List bullet": {"fo:color": ACCENT, "fo:font-size": "17pt", "style:text-position": "-12% 100%"},
    "Internet Link": {"fo:color": ACCENT, "style:text-underline-style": "solid", "style:text-underline-width": "0.18mm", "style:text-underline-color": "font-color"},
    # An address that is printed in full shows by its beginning what it is, and a line would hide its underscores.
    "Address": {"fo:color": ACCENT, "style:text-underline-style": "none"},
    "Quiet link": {"fo:color": INK, "style:text-underline-style": "none"},
    "Quiet link in a band": {"fo:color": PAPER, "style:text-underline-style": "none"},
    "Term": {"fo:color": INK, "fo:font-style": "italic", "style:text-underline-style": "none"},
}


class Look:
    """The named styles of one document. What the writer derives from them is added while it writes."""

    def __init__(
        self,
        covers: bool,
        language: str,
        foot: str = "",
        rights_top: float = 30,
        addresses: bool = False,
        numbered: Collection[int] = (),
    ) -> None:
        """Take the styles of a book with covers or of a report. `foot` is what each page has at its foot, and `rights_top` is
        the upper margin of the page of rights in millimetres. `addresses` says that one stands below the title of each chapter,
        and `numbered` names the levels of headings that have numbers."""
        self.covers, self.language, self.foot, self.rights_top, self.numbered = covers, language, foot, rights_top, numbered
        self.paragraphs = {name: Style(parent, paragraph, text, own, tabs) for name, parent, paragraph, text, own, tabs in _paragraph_styles(covers, addresses)}
        self.characters = dict(CHARACTERS)
        self.lists: dict[str, str] = {}
        # Where the text of a page begins, in millimetres.
        self.text_top = 30 if covers else 24

    def derive(
        self, name: str, words: str, paragraph: dict[str, str] | None = None, text: dict[str, str] | None = None
    ) -> str:
        """Return the name of a style that is like another one but for some attributes. `words` say in what it differs."""
        fresh = f"{name}, {words}"
        # A style takes the page on which it begins from no other one. The level of a heading comes from the other style, since
        # LibreOffice counts only the headings of one style for each level, and of those that are derived from it.
        kept = {key: value for key, value in self.paragraphs[name].own.items() if key == "style:master-page-name"}
        self.paragraphs.setdefault(fresh, Style(name, paragraph or {}, text or {}, kept))
        return fresh

    def left_of(self, name: str) -> float:
        """Return how far a style moves its paragraphs in, in millimetres."""
        style = self.paragraphs.get(name)
        while style is not None and "fo:margin-left" not in style.paragraph:
            style = self.paragraphs.get(style.parent)
        return float(style.paragraph["fo:margin-left"].removesuffix("mm")) if style is not None else 0.0

    def letters(
        self,
        code: bool = False,
        strong: bool = False,
        emphasis: bool = False,
        label: bool = False,
        size: float = 10,
        more: dict[str, dict[str, str]] | None = None,
        language: str = "",
    ) -> str:
        """Return the name of the style for letters that differ from those around them, or nothing where they don't.

        `label` says that the letters around are of the face of the labels. `size` is that of code, in points. `more` names
        attributes of a kind of its own, such as those of a raised letter, by the words for it.
        """
        words: list[str] = []
        look: dict[str, str] = {}
        if strong:
            words.append("Strong Emphasis" + (" in labels" if label and not code else ""))
            look |= {"style:font-name": LABEL_SEMIBOLD if label else TEXT_SEMIBOLD}
        if emphasis:
            words.append("in italics" if strong else "Emphasis")
            look |= {"fo:font-style": "italic"}
        if code:
            words.append("Source Text")
            look |= {"style:font-name": CODE_SEMIBOLD if strong else CODE, "fo:font-size": f"{size:g}pt", "fo:language": "zxx", "fo:country": "none"}
            if size != 10:
                words.append(f"{size:g}")
        if language:
            words.append(f"in {language}")
            look |= language_of(language)
        for name, attributes_ in (more or {}).items():
            words.append(name)
            look |= attributes_
        name = " ".join(words)
        if name:
            self.characters.setdefault(name, look)
        return name

    def list_style(self, marker: str, indent: float, box: bool = False, sign: str | None = None) -> str:
        """Return the name of a style for lists whose items have a marker, as CSS names it. `indent` is where they begin.

        `sign` is what a page has chosen itself in place of a marker. A paragraph has its bars where its marker may begin. So
        in a box the markers begin where the other paragraphs do, or the bars would break.
        """
        name = (f"List of {marker}" if sign is None else f"List with {sign}") + (f", {indent:g} mm in" if indent else "") + (", in a box" if box else "")
        if name in self.lists:
            return name
        kind, said = "number", {"style:num-format": ""}
        if sign is not None:
            # A bullet can only be one letter, and this is a number without digits.
            said["style:num-prefix"] = sign
        elif _BULLETS.get(marker):
            kind, said = "bullet", {"text:bullet-char": _BULLETS[marker]}
        elif marker != "none":
            said = {"style:num-format": _COUNTERS.get(marker, "1"), "style:num-suffix": "."}
        # A browser draws a sign further from the text than a number.
        gap = STEP if box else 2.6 if kind == "bullet" else 1
        levels = []
        for level in range(1, 11):
            left = indent + level * STEP
            levels.append(
                f'<text:list-level-style-{kind} text:level="{level}" text:style-name="{encode("List bullet" if marker in ("disc", "circle") else "List marker")}"{attributes(said)}>'
                f'<style:list-level-properties text:list-level-position-and-space-mode="label-alignment" fo:text-align="{"start" if box else "end"}">'
                f'<style:list-level-label-alignment text:label-followed-by="listtab" text:list-tab-stop-position="{left:g}mm" fo:text-indent="-{gap}mm" fo:margin-left="{left:g}mm"/>'
                f"</style:list-level-properties></text:list-level-style-{kind}>"
            )
        self.lists[name] = "".join(levels)
        return name

    def styles(self, automatic: str) -> str:
        """Return all styles as ODF, with the automatic ones that the writer needs for its tables."""
        families = "".join(f'<style:font-face style:name="{name}" svg:font-family="\'{name}\'"/>' for name in FACES)
        found = [f"<office:font-face-decls>{families}</office:font-face-decls><office:styles>"]
        found.append(
            '<style:default-style style:family="paragraph"><style:paragraph-properties fo:hyphenation-ladder-count="no-limit" style:tab-stop-distance="5mm"/>'
            f'<style:text-properties{attributes(_in_all_scripts({**_face(TEXT, 10.5), "fo:color": INK, **language_of(self.language)}))} fo:hyphenate="false" style:letter-kerning="true"/></style:default-style>'
            '<style:default-style style:family="graphic"/><style:default-style style:family="table"/>'
            '<style:style style:name="Standard" style:family="paragraph" style:class="text"><style:paragraph-properties fo:orphans="2" fo:widows="2"/></style:style>'
        )
        for name, style in self.paragraphs.items():
            found.append(
                f'<style:style style:name="{encode(name)}"{attributes({"style:display-name": name})} style:family="paragraph" style:parent-style-name="{encode(style.parent)}"{attributes(style.own)}>'
                f"<style:paragraph-properties{attributes(style.paragraph)}>{style.tabs}</style:paragraph-properties><style:text-properties{attributes(_in_all_scripts(style.text))}/></style:style>"
            )
        for name, text in self.characters.items():
            found.append(f'<style:style style:name="{encode(name)}"{attributes({"style:display-name": name})} style:family="text"><style:text-properties{attributes(_in_all_scripts(text))}/></style:style>')
        for name, look in _frames().items():
            found.append(f'<style:style style:name="{encode(name)}" style:display-name="{name}" style:family="graphic"><style:graphic-properties{attributes(look)}/></style:style>')
        for name, levels in self.lists.items():
            found.append(f'<text:list-style style:name="{encode(name)}"{attributes({"style:display-name": name})}>{levels}</text:list-style>')
        found.append(f'<text:outline-style style:name="Outline">{"".join(map(self._outline_level, range(1, 7)))}</text:outline-style></office:styles>')
        layouts, pages = self._pages()
        found.append(f"<office:automatic-styles>{layouts}{automatic}</office:automatic-styles><office:master-styles>{pages}</office:master-styles>")
        return "".join(found)

    def _outline_level(self, level: int) -> str:
        """Return how a level of the headings is numbered. The number of a book's chapter has a line of its own."""
        alone = self.covers and level == 1
        gap = "\u00a0\u00a0" if alone else "\u00a0"
        # A heading that somebody adds on a level without numbers must get none either.
        said, behind = {"style:num-format": ""}, "nothing"
        if level in self.numbered:
            said, behind = {"style:num-format": "1", "style:num-suffix": gap}, "newline" if alone else "space"
            if level > 1:
                said["text:display-levels"] = str(level)
        return (
            f'<text:outline-level-style text:level="{level}" text:style-name="{encode("Chapter number" if alone else "Section number")}"{attributes(said)}>'
            '<style:list-level-properties text:list-level-position-and-space-mode="label-alignment">'
            f'<style:list-level-label-alignment text:label-followed-by="{behind}" fo:margin-left="0mm" fo:text-indent="0mm"/></style:list-level-properties></text:outline-level-style>'
        )

    def _pages(self) -> tuple[str, str]:
        """Return the page styles. A chapter's first page is a style of its own, because it has no head."""
        layouts: list[str] = []
        pages: list[str] = []

        def add(
            name: str,
            margins: tuple[float, float, float, float],
            foot: str | None = None,
            head: tuple[str, str] | None = None,
            following: str | None = None,
            header: bool = True,
        ) -> None:
            top, right, bottom, left = margins
            ends = '<style:header-style><style:header-footer-properties fo:min-height="4.5mm" fo:margin-bottom="9mm" style:dynamic-spacing="false"/></style:header-style>' if header else ""
            ends += '<style:footer-style><style:header-footer-properties fo:min-height="4.5mm" fo:margin-top="9mm" style:dynamic-spacing="false"/></style:footer-style>'
            number = len(layouts) + 1
            layouts.append(
                f'<style:page-layout style:name="pm{number}"><style:page-layout-properties fo:page-width="210mm" fo:page-height="297mm" style:print-orientation="portrait" fo:margin-top="{top}mm" '
                f'fo:margin-right="{right}mm" fo:margin-bottom="{bottom}mm" fo:margin-left="{left}mm" style:footnote-max-height="0mm"/>{ends if foot else ""}</style:page-layout>'
            )
            inside = ""
            if foot:
                style, words = head or ("Header", "")
                if header:
                    inside = f'<style:header><text:p text:style-name="{encode(style)}">{words}</text:p></style:header>'
                number_ = f'<text:span text:style-name="{encode("Page number")}"><text:page-number text:select-page="current">1</text:page-number></text:span>'
                inside += f'<style:footer><text:p text:style-name="{encode(foot)}">{escape(self.foot)}<text:tab/>{number_}</text:p></style:footer>'
            after = f' style:next-style-name="{encode(following)}"' if following else ""
            pages.append(f'<style:master-page style:name="{encode(name)}" style:display-name="{name}" style:page-layout-name="pm{len(layouts)}"{after}>{inside}</style:master-page>')

        chapter = '<text:chapter text:display="number-and-name" text:outline-level="1">chapter</text:chapter>'
        beside = RIGHT + BESIDE
        # The foot takes 13.5 mm of the lower margin, and the head the same of the upper one.
        if not self.covers:
            add("Standard", (self.text_top, beside, 13.5, LEFT), "Footer", header=False)
            return "".join(layouts), "".join(pages)
        column = (16.5, beside, 13.5, LEFT)
        add("Standard", (30, beside, 27, LEFT))
        add("Cover", (24, 22, 12, 22))
        add("Rights page", (self.rights_top, beside, 27, LEFT))
        add("First page of the contents", column, "Footer", following="Contents page")
        add("Contents page", column, "Footer", ("Header", chapter))
        add("First page of a chapter", column, "Footer", following="Book page")
        add("Book page", column, "Footer", ("Header", chapter))
        add("First wide page", (16.5, RIGHT, 13.5, LEFT), "Footer of wide page", following="Wide page")
        add("Wide page", (16.5, RIGHT, 13.5, LEFT), "Footer of wide page", ("Header", chapter))
        return "".join(layouts), "".join(pages)


def _frames() -> dict[str, dict[str, str]]:
    """Return the styles of the frames by their names."""
    plain = {"fo:border": "none", "fo:padding": "0mm", "style:wrap": "run-through", "style:number-wrapped-paragraphs": "no-limit", "draw:fill": "none"}
    page = {"style:horizontal-pos": "from-left", "style:horizontal-rel": "page", "style:vertical-pos": "from-top", "style:vertical-rel": "page"}
    # Word keeps two notes apart where they forbid it. LibreOffice does so only for frames that hang on a whole paragraph.
    beside = {"svg:width": f"{NOTE}mm", "style:horizontal-pos": "left", "style:horizontal-rel": "page-end-margin", "fo:margin-left": f"{GAP}mm", "style:vertical-pos": "from-top",
              "style:vertical-rel": "line", "style:wrap": "parallel", "loext:allow-overlap": "false"}  # fmt: skip
    return {
        "Marginalia": {**plain, **beside},
        "Cover drawing": {**plain, **page, "style:run-through": "background"},
        "Cover foot": {**plain, **page},
        "Cover band": {**plain, **page, "draw:fill": "solid", "draw:fill-color": ACCENT, "fo:background-color": ACCENT, "draw:textarea-vertical-align": "middle"},
        "Drawing": {"style:vertical-pos": "top", "style:vertical-rel": "baseline", "fo:border": "none", "fo:padding": "0mm"},
        # The arrow before a row on which a line of code goes on. It hangs on a sign of that row, so it moves with it.
        "Arrow": {**plain, "style:horizontal-pos": "from-left", "style:horizontal-rel": "paragraph", "style:vertical-pos": "from-top", "style:vertical-rel": "line"},
    }
