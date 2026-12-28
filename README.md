# sphinxext-book

[Sphinx](https://www.sphinx-doc.org/) turns text files into a website. With sphinxext-book, you print the same files as a PDF: a
short report, or a whole book with covers, a glossary and an index. It prints with a browser, so there's no TeX to install and no
LaTeX error to look up.

Here is [a finished report](https://github.com/InqiMe/sphinxext-book/blob/main/examples/air-report.pdf) of two pages. This page comes
from another one:

![A page with a table of four findings and a listing of Python code below it. In the margin, the grades "critical", "important" and "minor" are explained.](https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/report-findings.png)

The notes in the margin come from your own glossary.

And this is a book, with its cover and the first page of a chapter:

<p>
  <img src="https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/book-cover.png" alt="A front cover. It has the title Garden station and a subtitle, a drawing of a sun, rain and three waves, and at the foot the version, the date and a web address." width="280">
</p>

![The first page of chapter 2, with a large number above its title, the numbered sections 2.1 and 2.2, and four terms explained in the margin.](https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/book-chapter.png)

## Getting started

You need Python 3.13 or later, Sphinx 9.2 or later, below 10, and one of the browsers Chromium, Google Chrome and Microsoft
Edge. On Debian, `sudo apt install chromium python3-venv` gets you a browser and the tool for the next step. On Fedora, use
`sudo dnf install chromium`. On Ubuntu, install `python3-venv` and [Google Chrome](https://www.google.com/chrome/). If the build
can't find a browser, it
[stops and says what to install](https://github.com/InqiMe/sphinxext-book/blob/main/docs/messages.md#what-stops-it).

Make a virtual environment with `python3 -m venv venv` and activate it with `. venv/bin/activate`. Then print a first report,
here with the name `hall-review`:

```bash
pip install "sphinxext-book[markdown]"
sphinxext-book new hall-review
sphinx-build -M book hall-review hall-review/_build
```

The second command makes a folder with a first page, `index.md`, and the settings, `conf.py`. It leaves files alone that are
already there. The PDF is `hall-review/_build/book/hall-review.pdf`.

Now write your report into `hall-review/index.md`, and run the last command again whenever you want to see it. The date under the
title only changes when you change it in `conf.py`.

If you already have docs in Sphinx, add the extension to `extensions` in your `conf.py`:

```python
extensions = ["myst_parser", "sphinxext.book"]
```

`myst_parser` is for pages in Markdown. If you only write reStructuredText, leave it out, and `[markdown]` above too. Then
`sphinx-build -M book docs docs/_build`, where `docs` is the folder with your `conf.py`, prints all your pages as one book, with
covers and a new page for each chapter. For a report, which has neither, add `book_form = "report"`. Your website stays as it is.

The first build of older docs often stops, for example because a picture has no description. It then lists the places to change, with
file and line. [The page on messages](https://github.com/InqiMe/sphinxext-book/blob/main/docs/messages.md) explains each one.

To remove the package, run `pip uninstall sphinxext-book` and take it out of `extensions`.

## What else it can do

- [A book](https://github.com/InqiMe/sphinxext-book/blob/main/docs/books.md) can have drawings on its covers, a preface and an
  index, and a wider margin for binding.
- With `book_odt = True` in `conf.py`, you also get
  [an ODT](https://github.com/InqiMe/sphinxext-book/blob/main/docs/odt.md), the file format of LibreOffice. Somebody else can go on
  writing in it, or save it for Word. The build needs `libreoffice-writer` for that.
- The PDF is tagged for screen readers. We went through
  [every criterion of WCAG 2.2](https://github.com/InqiMe/sphinxext-book/blob/main/docs/accessibility.md), but nobody has
  tried the files with a screen reader yet.

The other pages cover [what you can write](https://github.com/InqiMe/sphinxext-book/blob/main/docs/writing.md),
[all settings](https://github.com/InqiMe/sphinxext-book/blob/main/docs/settings.md), and
[printing on a server](https://github.com/InqiMe/sphinxext-book/blob/main/docs/servers.md).

## What it can't do

- **It prints no formulas.** The build stops if there is one. For mathematics, Sphinx's LaTeX builder is the better choice.
- Pages are always A4, and you can't choose the typefaces, the colours or the margins.
- Its own words, such as "Contents", are in English or German.
- It has only been tried on Linux so far.

## Contributing

If something is wrong or missing, [there's a short form](https://github.com/InqiMe/sphinxext-book/issues/new/choose) for it.
[CONTRIBUTING.md](https://github.com/InqiMe/sphinxext-book/blob/main/CONTRIBUTING.md) explains how to send a change.

## Licence

The code is under the [MIT licence](https://github.com/InqiMe/sphinxext-book/blob/main/LICENSE), and its typefaces are under the
[SIL Open Font License](https://github.com/InqiMe/sphinxext-book/tree/main/src/sphinxext/book/fonts).
