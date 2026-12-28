"""Measure a printed PDF: whether its text stands clear, what a screen reader is told, and how a bound book opens.

Every figure is read from the PDF and never from the stylesheet, because the stylesheet says what was asked for and the
PDF says what a reader gets.
"""

import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

import pdfplumber
from pypdf import PdfReader

from sphinxext.book.drawings import contrast, fill_colour
from sphinxext.book.forms import POINT
from sphinxext.book.printing import EDGE, outline, written

# A heading keeps at least this many lines of its text below it.
KEPT_WITH_HEADING = 3


def _lines(characters):
    """Return the lines of text among some characters: their top, their bottom and their words, from top to bottom."""
    lines = []
    for character in sorted(characters, key=lambda character: (character["bottom"], character["x0"])):
        if lines and character["bottom"] - lines[-1][1] < 3.5:
            top, bottom, words = lines[-1]
            lines[-1] = (min(top, character["top"]), bottom, [*words, character])
        else:
            lines.append((character["top"], character["bottom"], [character]))
    return [(top, bottom, "".join(c["text"] for c in sorted(words, key=lambda c: c["x0"]))) for top, bottom, words in lines]


def heading_faults(pdf, form):
    """Return every heading that keeps too few lines of its text below it, and how many headings were looked at.

    Only the last heading of a page can lose its text, and only where that text goes on on the next page. A short section
    that ends there has all that belongs to it.
    """
    marks = outline(pdf)
    faults, seen = [], 0
    with pdfplumber.open(str(pdf)) as document:

        def text_of(number):
            if number > len(document.pages):
                return []
            left, right = form.column_area(number)
            characters = written(document.pages[number - 1], form.text_area(number))
            return _lines(c for c in characters if left - 2 <= c["x0"] < right + 2)

        for mark, following in zip(marks, [*marks[1:], None], strict=True):
            if form.covers and mark.page == 1:
                # The title of a cover has no text of its own below it.
                continue
            if following is not None and following.page == mark.page:
                continue
            lines = [line for line in text_of(mark.page) if mark.top < line[1]]
            rest = re.sub(r"\s", "", mark.title)
            while lines and rest and lines[0][2] in rest:
                rest = rest.replace(lines.pop(0)[2], "", 1)
            shapes = document.pages[mark.page - 1].rects + document.pages[mark.page - 1].curves
            if any(shape.get("tag") == "Figure" and shape["top"] > mark.top for shape in shapes):
                continue
            seen += 1
            end = following.top if following is not None and following.page == mark.page + 1 else float("inf")
            goes_on = any(line[1] <= end for line in text_of(mark.page + 1))
            if len(lines) < KEPT_WITH_HEADING and goes_on:
                faults.append(f"page {mark.page}: the heading {mark.title!r} keeps {len(lines)} lines below it")
    return faults, seen


def box_faults(pdf, form, lines_of_links=False):
    """Return every rule or box that crosses text and every two words that lie on each other, and how many rules there are."""
    faults, seen = [], 0
    with pdfplumber.open(str(pdf)) as document:
        for number, page in enumerate(document.pages, 1):
            area = form.text_area(number)
            characters = written(page, area, figures=True)
            shapes = [
                shape
                for shape in [*page.rects, *page.lines]
                if shape.get("tag") is None and shape["top"] >= area[1] - 3 and shape["bottom"] <= area[3] + 3
            ]
            seen += len(shapes)
            for shape in shapes:
                width, height = shape["x1"] - shape["x0"], shape["bottom"] - shape["top"]
                across = [(shape["top"] + shape["bottom"]) / 2] if height < 3 else [shape["top"], shape["bottom"]]
                down = [(shape["x0"] + shape["x1"]) / 2] if width < 3 else [shape["x0"], shape["x1"]]
                crossed = [
                    c
                    for c in characters
                    if (
                        width >= 3
                        and c["x1"] > shape["x0"] + 0.5
                        and c["x0"] < shape["x1"] - 0.5
                        and any(c["top"] + 0.28 * c["size"] < y < c["top"] + 0.95 * c["size"] for y in across)
                    )
                    or (
                        height >= 3
                        and c["bottom"] - 3 > shape["top"]
                        and c["top"] + 3 < shape["bottom"]
                        and any(c["x0"] + 0.8 < x < c["x1"] - 0.8 for x in down)
                    )
                ]
                # LibreOffice gives the line below the words of a link no tag. It stands right below the letters.
                if crossed and not (lines_of_links and all(0 <= shape["top"] - (float(page.height) - c["matrix"][5]) < 2.5 for c in crossed)):
                    words = "".join(c["text"] for c in crossed[:20])
                    faults.append(f"page {number}: a rule {shape['top'] * POINT:.0f} mm from the top crosses {words!r}")
            boxes = []
            for word in page.extract_words():
                height = word["bottom"] - word["top"]
                boxes.append((word["top"] + 0.25 * height, word["bottom"] - 0.2 * height, word["x0"], word["x1"], word["text"]))
            boxes.sort()
            for index, (_, bottom, left, right, first) in enumerate(boxes):
                for top, _, other_left, other_right, second in boxes[index + 1 :]:
                    if top >= bottom:
                        break
                    if min(right, other_right) - max(left, other_left) > 1:
                        faults.append(f"page {number}: {first!r} and {second!r} lie on each other")
    return faults, seen


def _elements(root):
    """Yield every element of a PDF's structure, which a screen reader follows instead of the page."""
    stack = [root["/StructTreeRoot"]] if "/StructTreeRoot" in root else []
    while stack:
        element = stack.pop().get_object()
        if "/S" in element:
            yield element
        kids = element.get("/K")
        for kid in kids if isinstance(kids, list) else [kids]:
            kid = kid.get_object() if hasattr(kid, "get_object") else kid
            if hasattr(kid, "get") and ("/S" in kid or "/K" in kid) and kid.get("/Type") != "/MCR":
                stack.append(kid)


def _heads_and_feet(pdf, form):
    """Return the tags of the letters that stand above or below the text of every page. A cover has no text area.

    Chromium opens a tag of its own for a wide space, and pdfplumber then forgets the one around it. So a letter without
    a tag has that of the letters before it.
    """
    top, bottom, found = form.text_area()[1] - EDGE, form.text_area()[3] + EDGE, []
    with pdfplumber.open(str(pdf)) as document:
        for page in document.pages[1:-1] if form.covers else document.pages:
            tag = None
            for letter in page.chars:
                tag = tag if letter.get("tag") in (None, "Span") else letter["tag"]
                if letter["bottom"] < top or letter["top"] > bottom:
                    found.append(tag)
    return found


def tags(pdf, form):
    """Return the PDF's tags by name, the descriptions of its figures, and what it lacks for a screen reader."""
    repeated = _heads_and_feet(pdf, form)
    reader = PdfReader(str(pdf))
    root = reader.trailer["/Root"]
    elements = list(_elements(root))
    names = Counter(str(element["/S"]).lstrip("/") for element in elements)
    figures = [str(element.get("/Alt", "")) for element in elements if element["/S"] == "/Figure"]
    marks = {
        "tags": "/StructTreeRoot" in root and bool(root.get("/MarkInfo", {}).get("/Marked")),
        "a language": "/Lang" in root,
        "a title": bool(reader.metadata and reader.metadata.title),
        "its title in the window": bool(root.get("/ViewerPreferences", {}).get("/DisplayDocTitle")),
        "links in the order of the text": all(page.get("/Tabs") == "/S" for page in reader.pages),
        # "Artifact" is the PDF's word for what is no part of the text.
        "heads and feet apart from the text": set(repeated) == {"Artifact"},
    }
    # A tag outside the standard of the file's version needs a standard one beside it, or a program may skip its words.
    roles = root["/StructTreeRoot"].get("/RoleMap", {}) if "/StructTreeRoot" in root else {}
    marks |= {f"a standard tag for {name}": f"/{name}" in roles for name in names if name in ("Strong", "Em", "Aside")}
    return names, figures, [name for name, there in marks.items() if not there]


def languages(pdf):
    """Return the languages that a PDF names for parts of its text."""
    return {str(element["/Lang"]) for element in _elements(PdfReader(str(pdf)).trailer["/Root"]) if "/Lang" in element}


def _ground(page, letter):
    """Return the colour of the last filled box behind a letter, or white where only the paper is behind it."""
    across, down = (letter["x0"] + letter["x1"]) / 2, (letter["top"] + letter["bottom"]) / 2
    grounds = [
        fill_colour(shape["non_stroking_color"])
        for shape in page.rects
        if shape["fill"] and shape["x0"] < across < shape["x1"] and shape["top"] < down < shape["bottom"]
    ]
    return grounds[-1] if grounds else (255, 255, 255)


@dataclass
class Box:
    """A note or a warning: its words, the widths of its two bars in points, their colour, and two ratios of contrast."""

    words: str
    left: float
    right: float
    bar: tuple[int, int, int]
    # The lowest contrast of a letter with what lies behind it, and that of the bars with the paper.
    least_contrast: float
    bar_contrast: float


def _bars(page):
    """Return the upright bars of a page: their left edge, top, right edge and bottom, and their colour.

    Chromium draws each as a filled box. LibreOffice draws it as a thick line, in one piece for each paragraph beside it.
    """
    bars = [((rect["x0"], rect["top"], rect["x1"], rect["bottom"]), rect["non_stroking_color"]) for rect in page.rects if rect["width"] < 10 < rect["height"]]
    for line in sorted(page.lines, key=lambda line: (line["x0"], line["top"])):
        half = line["linewidth"] / 2
        if line["width"] > 1 or line["height"] < 10 or half < 1:
            continue
        left, top, right, bottom = line["x0"] - half, line["top"], line["x1"] + half, line["bottom"]
        if bars and bars[-1][0][0] == left and top - bars[-1][0][3] < 1:
            top = bars.pop()[0][1]
        bars.append(((left, top, right, bottom), line["stroking_color"]))
    return [(place, fill_colour(colour)) for place, colour in sorted(bars, key=lambda bar: (round(bar[0][1]), bar[0][0]))]


def boxes_of(pdf):
    """Return the notes and the warnings of a PDF, which are the only things between two upright bars."""
    boxes = []
    with pdfplumber.open(str(pdf)) as document:
        for page in document.pages:
            for (left, colour), (right, other) in pairwise(_bars(page)):
                if abs(left[1] - right[1]) > 0.5 or abs(left[3] - right[3]) > 0.5:
                    continue
                assert colour == other
                inside = page.crop((left[2], left[1], right[0], left[3]))
                letters = [letter for letter in inside.chars if letter["text"].strip()]
                least = min(contrast(fill_colour(c["non_stroking_color"]), _ground(page, c)) for c in letters)
                boxes.append(Box(inside.extract_text(), left[2] - left[0], right[2] - right[0], colour, least, contrast(colour, (255, 255, 255))))
    return boxes


def pale_or_small_letters(pdf):
    """Return the letters outside of drawings that are under 9.5 pt or below 7:1, and how many there are."""
    found, seen = set(), 0
    with pdfplumber.open(str(pdf)) as document:
        for page in document.pages:
            for letter in page.chars:
                if not letter["text"].strip() or letter.get("tag") == "Figure":
                    continue
                seen += 1
                ratio = contrast(fill_colour(letter["non_stroking_color"]), _ground(page, letter))
                # The PDF gives 9.5 pt as 9.49.
                if letter["size"] < 9.48 or ratio < 7:
                    found.add(f"page {page.page_number}: {letter['text']!r}, {letter['size']:.2f} pt, {ratio:.1f}:1")
    return sorted(found), seen


def binding_faults(pdf, form, chapters):
    """Return what is wrong with a bound book, and its blank pages. `chapters` holds the titles of its chapters."""
    faults, blank = [], []
    opened = [mark for mark in outline(pdf) if mark.title in chapters]
    if [mark.title for mark in opened] != list(chapters):
        faults.append(f"these chapters were found: {[mark.title for mark in opened]}")
    faults += [f"the chapter {mark.title!r} opens on page {mark.page}, a left one" for mark in opened if mark.page % 2 == 0]
    with pdfplumber.open(str(pdf)) as document:
        total = len(document.pages)
        # The covers and the back of the title page have no foot, and the covers may reach the edge.
        for page in document.pages[2 : total - 1]:
            number = page.page_number
            marks = [c for c in page.chars if c["text"].strip()]
            if not marks:
                blank.append(number)
                continue
            left = min(c["x0"] for c in marks) * POINT
            right = (float(page.width) - max(c["x1"] for c in marks)) * POINT
            spine = left if number % 2 else right
            if spine < 19.5:
                faults.append(f"page {number}: something stands {spine:.1f} mm from the spine")
            foot = [w for w in page.extract_words() if w["text"] == str(number) and w["top"] > form.text_area()[3]]
            if not foot or (foot[-1]["x0"] * POINT > 105) != bool(number % 2):
                faults.append(f"page {number}: its number doesn't stand at the outer foot")
    if total % 4:
        faults.append(f"the book has {total} pages, which is no multiple of four")
    return faults, blank


def is_marked(page, line):
    """Say whether something is drawn within the four millimetres before a line of code."""
    before = page.crop((line["x0"] - 4 / POINT, line["top"], line["x0"] - 0.5 / POINT, line["bottom"]))
    darkest, _ = before.to_image(resolution=100).original.convert("L").getextrema()
    return darkest < 160
