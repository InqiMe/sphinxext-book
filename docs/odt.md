# The ODT, and a Word file from it

With `book_odt = True` in `conf.py`, the build writes the same document twice: as a PDF, and as an ODT for LibreOffice
Writer, beside it and with the same name. The ODT looks like the PDF, and somebody can go on writing in it. It works for
`book` and `report`. A `bound-book` is for paper, so it has no ODT.

The build needs LibreOffice Writer for this. The package was tried with the versions 25.2.3 and 26.8.3 on Linux.

## Writing in the ODT

- **Every look is a named style.** Change "Text body" once, and the whole text changes. A name such as "Text body, with the
  next one" belongs to a style that takes everything from "Text body" and adds what its last words say.
- **The contents, the index and the page numbers don't follow by themselves.** Choose Tools › Update › Update All when you
  have finished.
- **The numbers of chapters, sections, figures and tables follow by themselves,** as long as LibreOffice counts them as the
  page did. A number that Sphinx has given in another way stands there as plain text, and so does the one of a heading in
  the contents that differs from the others of its level.
- **A heading that you add takes one of the styles "Heading 1" to "Heading 6".** It looks like the headings of the page, and
  it has a number where they have one. After an update the contents list it, if they list the other headings of its level.
- **The next build writes over the file.** Give the ODT another name before you go on writing in it. When a build writes no
  ODT, because `book_odt` is off or because something stops it, an old one stays where it is, and the build says so.
- **The typefaces are in the file,** each with its licence, so the text looks the same on a machine without them.

## Where it differs from the PDF

| What | In the ODT |
|---|---|
| ends of lines and pages | LibreOffice breaks some lines and pages in another place. The page numbers are its own. |
| an address that is printed in full | It has no line below it, since that would hide its underscores. |
| code in a box | It stands without its two rules. |
| tabs in code | They are spaces, four at most. |
| control characters in code, such as those before a colour | They are left out, since no ODT may hold them. The PDF shows a small box in their place. |
| a paragraph before a listing | It goes to the next page as a whole when the listing does. The PDF leaves its first lines behind. |
| a Mermaid diagram | It is the pixel picture that `kroki_html_fallback_formats = {"mermaid": "png"}` asks for. |
| numbers in the index | They are no links, because LibreOffice allows none there. Names of code have the typeface of the text. |
| a table in a box | It stands between two parts of the box, without the bars and the ground. |
| two boxes in a row, or a box in a box | They look like one box, because LibreOffice joins them. The title of each still says where it begins. |
| a field that begins with code, a table or a picture | Its name stands above that and not beside it. |
| colours in raw HTML | They are left out. The words stay, and those that a page turns into capitals are written as in the source. |

## Weak points

- **After a change of the text, two notes in the margin can lie on each other.** Drag one of them away, or give it another
  distance in its properties. The build puts all notes clear of each other, but LibreOffice doesn't keep them so. It has a
  way to keep frames apart, but only for frames that may break between two pages. At the foot of a page that way hides
  words or lets them cross, and one file never finished loading.
- **Some places where a page of the PDF ends are fixed.** The style of such a paragraph ends in "on a new page" or in "the
  last one of its page". When the text above it gets longer or shorter, a page can stay nearly empty there. Give the
  paragraph the style without these words, and the text goes on.
- **Letters that our typefaces don't have look different on each machine.** They have the size and the weight of their
  neighbours, but the machine of the reader chooses their typeface. That is so for Hebrew, Arabic, Chinese and Japanese. A
  typeface without a bold cut can show a heading as thin as the text. A paragraph of raw HTML with `dir="rtl"` begins at the
  right edge. The signs of a list and the columns of a table stay as in a text from left to right.
- **A drawing can bring a typeface of its own, and LibreOffice doesn't use it.** Excalidraw draws its words by hand, in
  Excalifont or Virgil. LibreOffice shows another typeface in their place, unless yours is installed on the machine of the
  reader. The words stay readable, but they can be wider than their boxes.
- **LibreOffice reads the plain parts of SVG alone.** The build writes the values of a stylesheet into each shape, and it
  stops for words that are written in HTML. Filters and masks can still look different. Words that run from top to bottom lie
  flat and can be cut off, and words in an enlarged `<symbol>` get very small.
- **What a style draws with `border-image` or `mask-image` is missing without a message.** Only raw HTML can bring such a
  style, since neither Sphinx nor this package uses one.
- **Words in a pixel picture can't be found by a search.** Their description has to say what matters.

## What stops the ODT

A drawing whose words are written in HTML, such as a Mermaid diagram, stops both files, because the build sees that before
it prints. Everything below shows itself later. The PDF has its place by then, and only the ODT is missing. The message names
the file and the line, and each of these things would cost a reader something without a sign:

- an element of raw HTML that the ODT has no way to hold, such as `<ruby>`
- a drawing in raw HTML that shows a picture from outside of it or a part of another drawing, or that has words in HTML
- a list that counts below 0, or with signs that LibreOffice doesn't have, such as `lower-greek`
- a picture that LibreOffice can't read, such as an AVIF or ICO file
- a picture, a counter or a sign of a single item that only a stylesheet draws
- a field of a form that shows more than plain words, such as a date
- a word of the page that the finished file doesn't hold, or holds in another place

Plain words of a stylesheet and the value of a field become words of the text.

At the end the build looks for programs in the file, and for pictures and texts that lie outside of it. An ODT from this
package has none.

## A Word file

Open the ODT in LibreOffice and save it as Word 2010–365 (`.docx`), or let the program do it:

```bash
soffice --headless --convert-to docx hall-review.odt
```

A report comes out nearly like the PDF. The styles, the notes in the margin, the tables, the drawings, the descriptions and
the typefaces come along, and the file asks Word to keep the notes from lying on each other. Nobody has opened such a file in
Word yet. This is what we saw in LibreOffice:

- The lines of the contents stand closer together, with one rule above all of them.
- Code begins at the left edge of its column.
- There is no space below a table.
- The bars and the ground of a box reach a little over the column on both sides.
- In a book, the number of a chapter stands beside its title, a figure is called "Figure 1" in place of "Figure 2-1", and
  the glossary has one column. An empty page can follow the index.

In Word, Ctrl+A and F9 update the contents, the index and the page numbers.
