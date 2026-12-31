"""Check the pictures: whether each can be printed and is described, and whether a reader can tell a drawing's words from
what lies behind them.

The colours of the text are fixed and were measured once. The colours of a drawing are its author's, so each build
measures them.
"""

import base64
import codecs
import gzip
import re
import xml.etree.ElementTree as ElementTree
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote_to_bytes

import pdfplumber
from docutils import nodes
from pypdf import PdfReader
from sphinx.util import logging

from sphinxext.book.faults import Fault, place
from sphinxext.book.forms import POINT
from sphinxext.book.structure import title_words

logger = logging.getLogger(__name__)

RESOLUTION = 150
# What an address or a file name calls a drawing.
SVG = "image/svg+xml"
# WCAG 2.2, criterion 1.4.3, for text of ordinary size.
LEAST_CONTRAST = 4.5
# What the text of the book has itself: criterion 1.4.6, and the size of its labels in points. The PDF gives 9.5 as 9.49.
EASY_CONTRAST, EASY_SIZE = 7, 9.48
_UNIT = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": POINT, "pc": 12 * POINT, "px": 25.4 / 96, "": 25.4 / 96}
# What can stand in an XML file before its first element: instructions, comments and the type of the document.
_PROLOGUE = re.compile(r"(?:[\s\ufeff]+|<\?.*?\?>|<!--.*?-->|<!DOCTYPE(?:\[.*?\]|[^\[>])*>)*", re.S)


@dataclass(frozen=True)
class Picture:
    """A picture of the text: its description, its file, and where a page shows it."""

    description: str
    name: str
    where: str


def millimetres(length):
    """Return a length of an SVG file, such as "60mm" or "200", in millimetres, or None where it isn't an absolute one."""
    stated = re.match(r"^\s*([\d.]+)\s*([a-z]*)\s*$", length)
    return float(stated.group(1)) * _UNIT[stated.group(2)] if stated and stated.group(2) in _UNIT else None


def drawing_in(data):
    """Return the bytes of an SVG file, unpacked where they are compressed, or None for a picture of another kind.

    The bytes alone count. LibreOffice doesn't ask what the name or the address of a picture calls it.
    """
    if data.startswith(b"\x1f\x8b"):
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError, zlib.error):
            # Another program may read the beginning of it, so it must not pass for another kind of picture.
            return b""
    is_markup = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) or data.removeprefix(codecs.BOM_UTF8).lstrip().startswith(b"<")
    return data if is_markup else None


def _read_drawing(path):
    """Return the bytes of a file that is a drawing by its name or by its content, or None for another picture."""
    data = path.read_bytes()
    drawn = drawing_in(data)
    return data if drawn is None and path.suffix.lower() == ".svg" else drawn


def root_of(path):
    """Return the outermost element of a drawing."""
    return ElementTree.fromstring(_read_drawing(path))


def markup_of(path):
    """Return the text of an SVG file from its first element on.

    The file says in its first line how its letters are encoded, or by its first bytes.
    """
    data = _read_drawing(path)
    named = re.match(rb"""(?:\xef\xbb\xbf)?\s*<\?xml[^>]*?\sencoding=["']([\w.:-]+)""", data)
    encoding = named.group(1).decode() if named else "utf-8"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    text = data.decode(encoding)
    return text[_PROLOGUE.match(text).end() :]


def drawing_fault(folder, name):
    """Return what keeps an SVG file from being printed, or nothing."""
    path = Path(folder) / name
    if not path.is_file():
        return f"The drawing {name} isn't there. Correct its name, or put the file there."
    try:
        root = root_of(path)
    except (ElementTree.ParseError, LookupError, ValueError) as error:
        return f"The drawing {name} can't be read as XML: {error}. Fix that line, or export the drawing again."
    if _name_of(root) != "svg":
        return f"The drawing {name} holds <{_name_of(root)}> and no drawing. Export it again as an SVG file."
    markup = markup_of(path)
    for prefix in re.findall(r"""\bxmlns:([\w.-]+)\s*=\s*["']http://www\.w3\.org/2000/svg["']""", markup):
        if f"<{prefix}:" in markup:
            return (
                f"The drawing {name} writes its tags with a prefix, as in <{prefix}:svg>, and a browser draws no such tag of a "
                "page. Save it again as a plain SVG file, whose first tag is <svg>."
            )
    return _outside_fault(root, f"The drawing {name}")


def _outside_fault(root, named):
    """Return a fault for a picture that a drawing shows and doesn't hold, or nothing. `named` begins the message."""
    for element in root.iter():
        if _name_of(element) not in ("image", "feImage", "use", "img"):
            continue
        for attribute, address in element.items():
            if attribute.rpartition("}")[2] not in ("href", "src") or address.strip().startswith("#"):
                continue
            held = embedded(address.strip())
            if held is None:
                return f"{named} shows the picture {address!r}, which is outside of it and can't be printed. Embed that picture in the drawing."
            # A drawing within the drawing can show pictures of its own.
            fault = data_fault(held[1], f"{named} holds another one, which") if held[0] == SVG or drawing_in(held[1]) is not None else ""
            if fault:
                return fault
    return ""


def data_fault(data, named, odt=False):
    """Return what is wrong with the bytes of a drawing, or nothing. `named` begins the message, and `odt` asks for LibreOffice."""
    try:
        root = ElementTree.fromstring(drawing_in(data) or data)
    except (ElementTree.ParseError, LookupError, ValueError) as error:
        # Another program may read it all the same, and then nobody has looked at what it shows.
        return f"{named} can't be read as XML: {error}. Export it again."
    return _outside_fault(root, named) or (_boxed_fault(root, named[0].lower() + named[1:]) if odt else "")


def embedded(address):
    """Return the kind of a picture and its bytes, where its address holds them, and None for every other address."""
    if not address.startswith("data:"):
        return None
    head, _, data = address.removeprefix("data:").partition(",")
    kind, *parameters = [part.strip().lower() for part in head.split(";")]
    data = unquote_to_bytes(data)
    if "base64" in parameters:
        try:
            # It may lack the signs that fill it up, and Python takes more of them than there have to be.
            data = base64.b64decode(data + b"==")
        except ValueError:
            data = b""
    return kind, data


def _name_of(element):
    """Return the name of an element without that of its language."""
    return str(element.tag).rpartition("}")[2]


def is_drawing(folder, name):
    """Say whether a picture is an SVG file, which the page takes in as a part of itself."""
    path = Path(folder) / name
    return path.is_file() and _read_drawing(path) is not None


def words_in(folder, name):
    """Return the words that a drawing shows, or none for another kind of picture."""
    if not is_drawing(folder, name):
        return ""
    elements = root_of(Path(folder) / name).iter()
    return " ".join("".join(element.itertext()) for element in elements if str(element.tag).endswith(("}text", "}foreignObject")))


def _picture_fault(image, folder):
    if is_drawing(folder, image["uri"]):
        fault = drawing_fault(folder, image["uri"])
        if fault:
            return fault
    if not image["alt"]:
        return (
            f"The picture {image['uri']} has no description, so it means nothing to somebody who can't see it. "
            "Say what it shows in the option alt, or in the caption of a figure."
        )
    return ""


def _join_pairs(tree):
    """Make one picture of the two that sphinxext-kroki writes for a diagram: a drawing, and pixels for other programs.

    The PDF shows the drawing. Its node keeps the name of the other file, which the ODT takes, and its description.
    """
    for drawing in list(tree.findall(nodes.image)):
        holder = drawing.parent
        # This relies on the name of the other extension's node, `picture`, and on its two children: the drawing first, then
        # the pixels with the description. Its documentation promises both in one <picture> element of the page. The name
        # stands in for the class, since a project without that extension can't import it.
        if type(holder).__name__ != "picture" or len(holder) != 2 or holder[0] is not drawing:
            continue
        pixels = holder[1]
        joined = nodes.image(**{**pixels.attributes, "uri": drawing["uri"], "candidates": drawing["candidates"], "pixels": pixels["uri"]})
        joined.source, joined.line = holder.source, holder.line
        named = [nodes.target("", "", ids=holder["ids"])] if holder["ids"] else []
        holder.replace_self([*named, joined])


def _boxed_fault(root, named):
    """Return a fault for a drawing with words that are written in HTML, as those of a Mermaid diagram are, or nothing."""
    if not any("".join(element.itertext()).strip() for element in root.iter() if _name_of(element) == "foreignObject"):
        return ""
    return (
        f"LibreOffice can't draw the words in {named}, as they are written in HTML, so the ODT would show empty boxes. "
        'For a Mermaid diagram of sphinxext-kroki, set kroki_html_fallback_formats = {"mermaid": "png"} in conf.py, and the ODT takes '
        "that picture. Otherwise export the drawing with plain words, or leave out book_odt."
    )


def settle_pictures(tree, folder, odt):
    """Describe each figure without a description by its caption, take out what can't be printed, and return the faults.

    `odt` says that an ODT is asked for, whose drawings LibreOffice has to read.
    """
    faults = []
    _join_pairs(tree)
    for image in list(tree.findall(nodes.image)):
        figure = image.parent
        while figure is not None and not isinstance(figure, nodes.figure):
            figure = figure.parent
        caption = figure.next_node(nodes.caption) if figure is not None else None
        if not image.get("alt"):
            image["alt"] = title_words(caption) if caption is not None else ""
        fault = _picture_fault(image, folder)
        if not fault and odt and "pixels" not in image and is_drawing(folder, image["uri"]):
            fault = _boxed_fault(root_of(Path(folder) / image["uri"]), f"the drawing {image['uri']}")
        if fault:
            faults.append(Fault(place(image, folder), fault))
            image.parent.remove(image)
    return faults


def pictures_of(tree, folder):
    """Return the pictures of the text in their order."""
    return [Picture(image["alt"], image["uri"], place(image, folder)) for image in tree.findall(nodes.image)]


def _luminance(colour):
    parts = [channel / 255 for channel in colour]
    red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    """Return the contrast ratio of two colours as WCAG counts it. A colour is three channels of 0 to 255."""
    dark, light = sorted((_luminance(first), _luminance(second)))
    return (light + 0.05) / (dark + 0.05)


def fill_colour(value):
    """Return a PDF's fill colour as three channels of 0 to 255, whatever colour space wrote it."""
    if value is None:
        return (0, 0, 0)
    if isinstance(value, (int, float)):
        value = (value,)
    if len(value) == 1:
        return tuple(round(value[0] * 255) for _ in range(3))
    if len(value) == 3:
        return tuple(round(channel * 255) for channel in value)
    cyan, magenta, yellow, black = value
    return tuple(round(255 * (1 - ink) * (1 - black)) for ink in (cyan, magenta, yellow))


def _ground(image, character, scale, foreground):
    """Return the colour behind a character: the commonest pixel of its box that is far from the text's own colour.

    A pixel on a glyph's edge is a mix of text and ground, so only the commonest colours count.
    """
    box = (
        int(character["x0"] * scale) - 1,
        int(character["top"] * scale) - 1,
        int(character["x1"] * scale) + 2,
        int(character["bottom"] * scale) + 2,
    )
    pixels = Counter({colour: count for count, colour in image.crop(box).getcolors(maxcolors=1 << 20)})
    for colour, _ in pixels.most_common(6):
        if sum(abs(first - second) for first, second in zip(colour, foreground, strict=True)) > 150:
            return colour
    return pixels.most_common(1)[0][0]


def _figures(pdf):
    """Return the figures of a PDF in the order of the text: their descriptions, and the marks of their parts.

    A mark is a page's number and the number that its text carries there.
    """
    reader = PdfReader(str(pdf))
    numbers = {page.indirect_reference.idnum: number for number, page in enumerate(reader.pages, 1)}
    figures = []

    def walk(element, page, figure):
        element = element.get_object() if hasattr(element, "get_object") else element
        if isinstance(element, list):
            for kid in element:
                walk(kid, page, figure)
        elif isinstance(element, int):
            if figure is not None:
                figure[1].add((page, int(element)))
        elif element is not None:
            if "/Pg" in element:
                page = numbers[element.raw_get("/Pg").idnum]
            if element.get("/S") == "/Figure":
                figure = (str(element.get("/Alt", "")), set())
                figures.append(figure)
            walk(element.get("/MCID", element.get("/K")), page, figure)

    walk(reader.trailer["/Root"].get("/StructTreeRoot"), None, None)
    return figures


def _labels(page):
    """Return the characters of a page's drawings, each with the mark of its drawing.

    Chromium opens a mark of its own for an apostrophe, and pdfplumber then forgets the mark around it. So a character
    without a mark belongs to the drawing that was open before it.
    """
    mark = None
    for character in page.chars:
        if character.get("tag") not in (None, "Span"):
            mark = (page.page_number, character["mcid"]) if character["tag"] == "Figure" else None
        if mark is not None:
            yield {**character, "mark": mark}


def hard_words(pdf, pictures):
    """Return a fault for each word in a drawing that has too little contrast with what lies behind it.

    Give one warning for each drawing with words that can be read, but not easily.
    """
    figures = _figures(pdf)
    shown = {}
    for picture in pictures:
        shown.setdefault(" ".join(picture.description.split()), []).append(picture)
    of_mark = {}
    for description, marks in figures:
        # Two pictures with one description stand in the PDF in the order of the text.
        same = shown.get(" ".join(description.split()))
        if same:
            of_mark.update(dict.fromkeys(marks, same.pop(0)))
    faults, hard = [], {}
    with pdfplumber.open(str(pdf)) as document:
        for page in document.pages:
            labels = list(_labels(page))
            if not labels:
                continue
            image = page.to_image(resolution=RESOLUTION).original.convert("RGB")
            scale = image.width / float(page.width)
            for word in pdfplumber.utils.extract_words(labels, return_chars=True):
                pairs = []
                for character in word["chars"]:
                    colour = fill_colour(character["non_stroking_color"])
                    pairs.append((colour, _ground(image, character, scale, colour)))
                ratio, colour, ground = min((contrast(*pair), *pair) for pair in pairs)
                size = min(_size(character) for character in word["chars"])
                picture = of_mark.get(word["chars"][0]["mark"])
                where = picture.where if picture else f"{pdf.name}:page {page.page_number}"
                name = f"the drawing {picture.name}" if picture else "a drawing"
                if ratio < LEAST_CONTRAST:
                    faults.append(
                        Fault(
                            where,
                            f"The word {word['text']!r} in {name} has a contrast of {ratio:.1f}:1, "
                            f"#{bytes(colour).hex()} on #{bytes(ground).hex()}, which people with weak eyes can't read. "
                            f"Give it a colour with at least {LEAST_CONTRAST:g}:1.",
                        )
                    )
                elif ratio < EASY_CONTRAST or size < EASY_SIZE:
                    measured = f"{size:.1f} pt" if size < EASY_SIZE else f"{ratio:.1f}:1"
                    hard.setdefault((where, name), []).append(f"{word['text']!r} has {measured}")
    for (where, name), words in hard.items():
        more = f", and {len(words) - 3} more" if len(words) > 3 else ""
        logger.warning(
            "%s has words that are hard to read: %s%s. Words of at least 9.5 pt with a contrast of 7:1 are easy to read.",
            name[0].upper() + name[1:], ", ".join(words[:3]), more,
            location=where, type="book", subtype="drawing",
        )  # fmt: skip
    return faults


def _size(character):
    """Return the size of a character in points. That of a turned one is the longer side of its box."""
    return character["size"] if character["upright"] else max(character["width"], character["height"])
