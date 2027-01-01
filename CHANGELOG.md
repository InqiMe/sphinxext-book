# Changelog

## 0.1.1 (2027-01-01)

Most of this release is documentation, because PyPI shows a new README only with a new version. It also fixes a bug: an unusual SVG file
could make the build hang. If you print drawings from other people, please upgrade. Otherwise there's no hurry.

- An SVG file with many square brackets in the `<!DOCTYPE …>` at its top could make the build hang. Such files now build normally.
- The README now starts with how to add sphinxext-book to docs that you already have. The commands use a new environment, because the
  package needs Sphinx 9.2 or later, and pip would otherwise upgrade the Sphinx that you use now. The README also says at the top that
  the pages are always A4.
- The README links to [the manual](https://github.com/InqiMe/sphinxext-book/blob/main/examples/manual.pdf), a PDF that sphinxext-book
  printed from its own docs.
- [Getting started](https://github.com/InqiMe/sphinxext-book/blob/main/docs/getting-started.md) is a new page. It says how to install a
  browser, and what to do if the first build fails.

## 0.1.0 (2026-12-31)

The first release. sphinxext-book prints your Sphinx docs as a PDF, as a report or a book, with Chrome, Chromium or Edge instead of
LaTeX.

**It can't print formulas yet.** The build stops at them and lists each one with its file and line.

**If you've already installed it from GitHub,** your copy has the same number, 0.1.0, so a plain `pip install` leaves it as it is. To
replace it, run `pip install --force-reinstall --no-deps sphinxext-book` in the same environment. It leaves your other packages alone. If
a requirements file of yours has the GitHub address in it, write `sphinxext-book==0.1.0` there instead. There's no hurry: only the wording
of some messages is new, and your pages and settings stay as they are. Later versions have a new number, so
`pip install --upgrade sphinxext-book` is enough for them.

- A report has no covers, and its chapters follow each other on the same page. A book has covers and a list of contents, begins each
  chapter on a new page, and can have a preface, a glossary and an index. It can also be laid out for printing on both sides and binding.
- `sphinxext-book new my-report` writes the first page and the settings of a new report, in English or in German.
- Where a chapter uses a term of the glossary for the first time, its explanation stands beside it in the margin.
- Links to other pages, the contents and the index all give page numbers.
- The build stops when something would be lost on paper, such as the end of a table that is too wide, and also when a picture has no
  description. It names the file and the line.
- With `book_odt = True`, you get the same document as an ODT too, which somebody else can edit in LibreOffice.
- The PDF is tagged for screen readers, and every heading is a bookmark. Nobody has tried it with a screen reader yet.
- The typefaces come with the package, so you don't have to install any.

You need Python 3.13 or later, Sphinx 9.2 or later, below 10, and Chromium, Google Chrome or Microsoft Edge. An ODT also needs
LibreOffice Writer. The pages are always A4, and so far everything has only been tried on Linux.
