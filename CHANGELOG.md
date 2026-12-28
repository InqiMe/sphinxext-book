# Changelog

## 0.1.0 (2026-12-28)

The first release. sphinxext-book prints your Sphinx pages as a PDF, with a browser instead of LaTeX.

- You can print a short report, or a book with covers, a list of contents, a preface, a glossary and an index. A book can also
  be laid out for printing on both sides and binding.
- `sphinxext-book new my-report` writes the first page and the settings of a new report, in English or in German.
- With `book_odt = True`, you get the same document as an ODT too, and somebody else can go on writing in it with LibreOffice.
- Where a glossary term is used for the first time, its explanation stands beside it in the margin.
- Links to other pages, the contents and the index all give page numbers.
- If a table is too wide, a picture has no description, or something else would be lost on paper, the build stops and names the
  file and the line.
- The PDF is tagged for screen readers, and every heading is a bookmark.
- The typefaces come with the package, so you don't have to install any.

You need Python 3.13 or later, Sphinx 9.2 or later, and Chromium, Google Chrome or Microsoft Edge. An ODT also needs LibreOffice
Writer. Formulas can't be printed yet, the pages are always A4, and so far everything has only been tried on Linux.
