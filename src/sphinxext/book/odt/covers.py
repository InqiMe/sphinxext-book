"""Write what a document has around its text: the covers, the page of rights, and the title of a report."""

from itertools import zip_longest
from xml.sax.saxutils import escape

from sphinxext.book.odt.look import encode
from sphinxext.book.odt.page import Element
from sphinxext.book.odt.pieces import Letters, holders_of, written
from sphinxext.book.odt.sentences import Sentences


def foot_of(cover: Element) -> list[tuple[Element | None, ...]]:
    """Return the elements at the foot of the front cover by their lines: a version or a date, and beside it a part of the
    address, where there is one."""
    edition, address = (sum((one.elements for one in cover.find(name=name)), []) for name in ("edition", "cover-address"))
    return list(zip_longest(edition, address)) if address else [(one,) for one in edition]


class Covers(Sentences):
    """The parts of a document around its chapters."""

    def _title(self, element: Element, style: str = "Title") -> None:
        title = element.find("h1")[0]
        self.pending += self.anchors(element) + self.anchors(title)
        self.put(style, self.inline(title.children), "text:h", ' text:outline-level="1" text:is-list-header="true"')

    def title_block(self, element: Element) -> None:
        self._title(element)
        for one in element.find("p"):
            subtitle = "subtitle" in one.classes
            lines = [one.children] if subtitle else [line.children for line in one.elements]
            self.put("Subtitle" if subtitle else "Edition", "<text:line-break/>".join(map(self.inline, lines)))

    def front_cover(self, element: Element) -> None:
        drawn = "cover-drawn" in element.classes
        self.pending += "".join(self.picture(image, "Cover drawing", 'text:anchor-type="paragraph" svg:x="12mm" svg:y="72mm"') for image in element.find("img"))
        cells = [["" if one is None else self._link(one, Letters(label=True)) if one.tag == "a" else escape(one.text()) for one in line] for line in foot_of(element)]
        foot = "<text:line-break/>".join(map("<text:tab/>".join, cells))
        if drawn:
            self.pending += self.frame("Cover foot", 166, written("Cover foot", foot), ' svg:x="22mm" svg:y="264mm"')
        else:
            foot = foot.replace(f'"{encode("Quiet link")}"', f'"{encode("Quiet link in a band")}"')
            self.pending += self.frame("Cover band", 166, written("Cover foot in a band", foot), ' svg:x="22mm" svg:y="252.8mm" svg:height="24mm"')
        # The title stands in the upper half of a cover without a drawing.
        self._title(element, "Title" if drawn else self.look.derive("Title", "in the upper half", {"fo:margin-top": f"{72 * 72 / 25.4:.0f}pt"}))
        for one in element.find(name="subtitle"):
            self.put("Subtitle", self.inline(one.children))

    def rights(self, element: Element) -> None:
        for number, one in enumerate(element.find("p")):
            style = "Rights heading" if "rights-name" in one.classes else "Rights"
            beside, code = any("rights-online" in around.classes for around in holders_of(one)), ""
            if beside:
                style += " beside code"
                if number == 0:
                    top = f'text:anchor-type="paragraph" svg:x="16.6mm" svg:y="{self.look.rights_top - 1.5:.1f}mm"'
                    code = self.picture(element.find("img")[0], "Cover drawing", top, (32, 32))
            elif number == 0:
                style = "First line of the rights"
            self.put(style, code + self.inline(one.children, Letters(label=True, heavy="rights-name" in one.classes)))

    def back_cover(self, element: Element) -> None:
        self.pending += self.anchors(element)
        drawn = "cover-drawn" in element.classes
        # LibreOffice leaves what hangs on an empty paragraph out of the order in which a PDF is read, so the drawing hangs on
        # the words of the foot.
        self.pending += "".join(self.picture(image, "Cover drawing", 'text:anchor-type="paragraph" svg:x="12mm" svg:y="72mm"') for image in element.find("img"))
        name, style = element.find(name="back-name")[0], "Back cover" if drawn else "Back cover in a band"
        more = name.measure("height") - 24
        if more > 1:
            # Its foot stays at its place, so a title of several lines begins higher.
            top = float(self.look.paragraphs[style].paragraph["fo:margin-top"].removesuffix("pt")) - more
            style = self.look.derive(style, "with more lines", {"fo:margin-top": f"{top:.1f}pt"})
        self.put(style, self.inline(name.children))

