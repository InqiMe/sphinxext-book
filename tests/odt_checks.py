"""Compare an ODT with the page that it was made from, and with the pages that LibreOffice prints from it.

Each check returns what is wrong and how many things it has looked at. A check that finds nothing to look at has checked
nothing.
"""

import hashlib
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections import Counter
from functools import cached_property

import pdfplumber
from pdf_checks import box_faults, heading_faults, pale_or_small_letters, tags
from pypdf import PdfReader

from sphinxext.book.drawings import millimetres
from sphinxext.book.forms import FONTS, POINT
from sphinxext.book.odt.page import read_page
from sphinxext.book.printing import outline

NAMES = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "svg": "urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0",
    "xlink": "http://www.w3.org/1999/xlink",
    "dc": "http://purl.org/dc/elements/1.1/",
}
# What a paragraph or a piece of text may set beside its named style: what LibreOffice notes about its own editing.
HARMLESS = {"rsid", "paragraph-rsid", "page-number", "font-size-asian", "font-size-complex", "font-weight-asian", "font-weight-complex"}
# LibreOffice names the tags of a PDF after the styles. A paragraph style called "Figure" would turn every drawing's tag into
# that of a paragraph, and its description would be lost.
PDF_TAGS = {
    "Art", "BlockQuote", "Code", "Div", "Document", "Figure", "Form", "Formula", "Link", "Note", "Part", "Quote",
    "Reference", "Sect", "Span", "Table",
}  # fmt: skip


def q(name):
    """Return the name of an element or an attribute of ODF as ElementTree writes it."""
    prefix, _, local = name.partition(":")
    return f"{{{NAMES[prefix]}}}{local}"


def plain(node, skipped=()):
    """Return the text of an ODF element with its spaces, tabs and line breaks, without the elements of `skipped`."""
    if node.tag in skipped:
        return ""
    if node.tag == q("text:s"):
        return " " * int(node.get(q("text:c"), 1))
    if node.tag == q("text:tab"):
        return "\t"
    if node.tag == q("text:line-break"):
        return "\n"
    return (node.text or "") + "".join(plain(child, skipped) + (child.tail or "") for child in node)


def squeezed(text):
    return " ".join(text.split())


class Odt:
    """An ODT with the page that it was made from, the PDF that LibreOffice printed from it, and the form of the document."""

    def __init__(self, document, form=None):
        self.path, self.pdf, self.form = document.odt, document.pdf, form
        self.page = read_page(document.page)
        self.archive = zipfile.ZipFile(document.odt)
        self.content, self.styles, self.meta = (
            ElementTree.fromstring(self.archive.read(name)) for name in ("content.xml", "styles.xml", "meta.xml")
        )
        self.body = self.content.find(q("office:body"))

    @cached_property
    def printed(self):
        """The words of each printed page."""
        with pdfplumber.open(str(self.pdf)) as pdf:
            return [page.extract_text() for page in pdf.pages]

    @cached_property
    def contents(self):
        return self._lines("text:table-of-content")

    @cached_property
    def index(self):
        return self._lines("text:alphabetical-index")

    def _lines(self, name):
        found = self.body.find(".//" + q(name))
        return [squeezed(plain(one)) for one in found.iter(q("text:p"))] if found is not None else []

    @cached_property
    def links(self):
        """The links of the text, without those of the contents."""
        inside = {id(link) for one in self.body.iter(q("text:table-of-content")) for link in one.iter(q("text:a"))}
        return [link for link in self.body.iter(q("text:a")) if id(link) not in inside]

    @cached_property
    def language(self):
        default = next(one for one in self.styles.iter(q("style:default-style")) if one.get(q("style:family")) == "paragraph")
        return default.find(q("style:text-properties")).get(q("fo:language"))


def every_page_is_a4(odt):
    layouts = [node for tree in (odt.styles, odt.content) for node in tree.iter(q("style:page-layout-properties"))]
    sizes = [tuple(round(millimetres(one.get(q(f"fo:page-{side}")))) for side in ("width", "height")) for one in layouts]
    return [size for size in sizes if size != (210, 297)], len(sizes)



def page_references_are_fields(odt):
    asked = [one for one in odt.page.find(name="page-of")]
    fields = [one for one in odt.body.iter(q("text:bookmark-ref")) if one.get(q("text:reference-format")) == "page"]
    return [] if len(fields) == len(asked) else [f"{len(fields)} fields for {len(asked)} references"], len(asked)


def contents_lead_to_their_pages(odt):
    """Each line of the page's contents stands in those of the ODT, and its title on the page that the line names."""
    wrong, wanted = [], [squeezed(one.text().replace("\u00a0", " ")) for one in odt.page.find(name="contents-line")]
    wanted = [re.sub(r" \d+$", "", line) for line in wanted]
    for line in wanted:
        found = next((other for other in odt.contents if re.fullmatch(re.escape(line) + r" \d+", other)), None)
        if found is None:
            wrong.append(f"{line!r} is missing")
        elif line not in squeezed(odt.printed[int(found.rpartition(" ")[2]) - 1].replace("\u00a0", " ")):
            wrong.append(f"{found!r} names another page")
    kinds = [one.text() for one in odt.page.find(name="contents-kind")]
    return wrong + [kind for kind in kinds if kind not in odt.contents], len(wanted)


def index_leads_to_its_pages(odt):
    wrong, wanted = [], [squeezed(re.sub(r"(, \d+)+$", "", squeezed(one.text()))) for one in odt.page.find(name="index-entry")]
    for entry in wanted:
        found = next((re.fullmatch(re.escape(entry) + r", ([\d, ]+)", line) for line in odt.index if line.startswith(entry + ", ")), None)
        if found is None:
            wrong.append(f"{entry!r} is missing")
            continue
        for number in re.findall(r"\d+", found[1]):
            # A bent form such as "bodies" stands in the text where the index has "body".
            stem = re.findall(r"\w+", entry.partition("(")[0])[0][:4].lower()
            if stem not in odt.printed[int(number) - 1].lower():
                wrong.append(f"{entry} {number}")
    return wrong, len(wanted)


def inner_links_lead_somewhere(odt):
    marks = {one.get(q("text:name")) for kind in ("bookmark", "bookmark-start") for one in odt.body.iter(q(f"text:{kind}"))}
    inner = [one.get(q("xlink:href"))[1:] for one in odt.links if one.get(q("xlink:href")).startswith("#")]
    listed = {id(link) for name in ("index", "contents-line") for one in odt.page.find(name=name) for link in one.walk()}
    wanted = [one for one in odt.page.find("a") if one.attributes.get("href", "").startswith("#") and id(one) not in listed]
    lost = [name for name in inner if name not in marks]
    return lost + ([] if len(inner) == len(wanted) else [f"{len(inner)} of {len(wanted)} links are left"]), len(wanted)


def addresses_are_links(odt):
    wanted = {one.attributes["href"] for one in odt.page.find("a") if one.attributes.get("href", "").startswith("http")}
    return sorted(wanted - {one.get(q("xlink:href")) for one in odt.links}), len(wanted)


def pictures_have_their_words_and_sizes(odt):
    """A drawing stays a vector file. A picture that nobody has to know of, such as one on a cover, has no description."""
    frames = [one for one in odt.body.iter(q("draw:frame")) if one.find(q("draw:image")) is not None]
    wanted = [one for one in odt.page.walk() if one.tag in ("svg", "img") and one.attributes.get("aria-hidden") != "true"]
    wrong = []
    for one in wanted:
        words = one.attributes.get("aria-label") or one.attributes.get("alt")
        frame = next((frame for frame in frames if frame.find(q("svg:title")) is not None and plain(frame.find(q("svg:title"))) == words), None)
        if frame is None:
            wrong.append(f"no picture is described as {words[:40]!r}")
            continue
        files = [image.get(q("xlink:href")) for image in frame.iter(q("draw:image"))]
        if one.tag == "svg" and not any(name.endswith(".svg") for name in files):
            wrong.append(f"{files} is no vector drawing")
        if one.tag == "svg" and "width" in one.attributes and abs(millimetres(frame.get(q("svg:width"))) - millimetres(one.attributes["width"])) > 0.2:
            wrong.append(f"{frame.get(q('svg:width'))} instead of {one.attributes['width']}")
    return wrong, len(wanted)


def listings_are_whole(odt):
    code = [one.text().rstrip("\n").expandtabs(4) for one in odt.page.find("pre")]
    paragraphs = Counter(plain(one, (q("draw:frame"),)) for one in odt.body.iter(q("text:p")))
    return [one[:60] for one in code if not paragraphs[one]], len(code)


def looks_come_from_named_styles(odt):
    direct, seen = [], 0
    for style in odt.content.find(q("office:automatic-styles")).iter(q("style:style")):
        for kind in ("style:text-properties", "style:paragraph-properties"):
            for one in style.findall(q(kind)):
                seen += 1
                set_ = {name.rpartition("}")[2]: value for name, value in one.attrib.items()}
                direct += [f"{style.get(q('style:name'))}: {name}={value}" for name, value in set_.items() if name not in HARMLESS]
    # LibreOffice writes hardly any automatic style, so what counts here are the paragraphs.
    return sorted(set(direct)), len(list(odt.body.iter(q("text:p"))))


def headings_leave_out_no_level(odt):
    levels = [int(one.get(q("text:outline-level"))) for one in odt.body.iter(q("text:h"))]
    return [pair for pair in zip([0, *levels], levels, strict=False) if pair[1] > pair[0] + 1], len(levels)


def tables_have_heads(odt):
    tables = list(odt.body.iter(q("table:table")))
    wrong = [] if len(tables) == len(odt.page.find("table")) else [f"{len(tables)} tables"]
    return wrong + [one.get(q("table:name")) for one in tables if one.find(q("table:table-header-rows")) is None], len(tables)


def letters_can_be_read(odt):
    return pale_or_small_letters(odt.pdf)


def no_style_is_called_like_a_tag(odt):
    names = {one.get(q("style:name")) for one in odt.styles.iter(q("style:style")) if one.get(q("style:family")) == "paragraph"}
    return sorted(PDF_TAGS & names), len(names)


def links_have_words(odt):
    # A picture can be a link, and its description says what it shows.
    words = [plain(one) for one in odt.links]
    return [one for one in words if not re.search(r"\w", one)], len(words)


def the_file_names_no_folder(odt):
    parts = [name for name in odt.archive.namelist() if name.endswith(".xml")]
    folder = str(odt.path.parent.parent.parent).encode()
    return [name for name in parts if re.search(rb"file://|/root/|/home/|/tmp/", odt.archive.read(name)) or folder in odt.archive.read(name)], len(parts)


def used_typefaces_are_embedded_unchanged(odt):
    originals = {hashlib.sha256(one.read_bytes()).hexdigest(): one.stem for one in FONTS.glob("*.ttf")}
    held = {originals.get(hashlib.sha256(odt.archive.read(name)).hexdigest(), name) for name in odt.archive.namelist() if name.startswith("Fonts/")}
    used = set()
    for page in PdfReader(str(odt.pdf)).pages:
        fonts = page["/Resources"].get("/Font", {})
        used |= {str(font.get_object()["/BaseFont"]).partition("+")[2] for font in fonts.values()}
    named = set(map(face, held))
    missing = [name for name in used if face(name) not in named]
    return missing + sorted(held - set(originals.values())), len(used)


def face(name):
    """Return the name of a typeface without what a file and a print write each in their own way."""
    return name.casefold().replace("-", "").removesuffix("regular")


def a_screen_reader_finds_the_pictures(odt):
    """LibreOffice prints a tag with the description of each picture, and every tag belongs to the document."""
    names, descriptions, missing = tags(odt.pdf, odt.form)
    # The tags have the names of the styles, and the file says which standard one each of them stands for.
    roles = PdfReader(str(odt.pdf)).trailer["/Root"]["/StructTreeRoot"].get("/RoleMap", {})
    standard = {str(roles.get(f"/{name}", name)).lstrip("/") for name in names}
    wanted = [one.attributes.get("aria-label") or one.attributes.get("alt") for one in odt.page.walk() if one.tag in ("svg", "img") and one.attributes.get("aria-hidden") != "true"]
    wrong = [] if sorted(map(squeezed, wanted)) == sorted(map(squeezed, descriptions)) else [f"{len(descriptions)} descriptions: {descriptions}"]
    wrong += [name for name in ("H1", "H2", "P", "Table", "TH", "Link", "L") if name not in standard]
    # LibreOffice marks heads and feet by another word than Chromium does.
    return wrong + [one for one in missing if "heads and feet" not in one], len(wanted)


def nothing_lies_on_another(odt):
    faults, _ = box_faults(odt.pdf, odt.form, lines_of_links=True)
    words = 0
    with pdfplumber.open(str(odt.pdf)) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            beside = odt.form.column_area(number)[1] + 5 / POINT
            words += len(page.extract_words())
            foot = [word for word in page.extract_words() if word["x0"] > beside and word["bottom"] > odt.form.text_area(number)[3] + 14]
            faults += [f"page {number}: {word['text']!r} hangs over the foot" for word in foot if not word["text"].isdigit()]
    return faults, words


def headings_keep_their_text(odt):
    return heading_faults(odt.pdf, odt.form)


def bookmarks_are_the_headings(odt):
    wanted = [squeezed(plain(one, (q("draw:frame"),))) for one in odt.body.iter(q("text:h"))]
    marks = [mark.title for mark in outline(odt.pdf)]
    # A bookmark has the number that LibreOffice counts, and the text of the ODT hasn't.
    wrong = [title for title, mark in zip(wanted, marks, strict=False) if not squeezed(mark).endswith(title)]
    return wrong + ([] if len(marks) == len(wanted) else [f"{len(marks)} bookmarks for {len(wanted)} headings"]), len(wanted)


