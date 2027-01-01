# sphinxext-book

[Version 0.1.0 on PyPI](https://pypi.org/project/sphinxext-book/) |
[Changelog](https://github.com/InqiMe/sphinxext-book/blob/main/CHANGELOG.md)

Do you have docs in [Sphinx](https://www.sphinx-doc.org/) and need them as a PDF? sphinxext-book prints them with Chrome, Chromium or
Edge, so there's no TeX to install and no LaTeX error to look up.

[![Four printed pages side by side: a cover with a drawing, the list of contents with page numbers, the first page of chapter 1 with numbered sections and a command, and a page with a table of settings.](https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/manual-pages.png)](https://github.com/InqiMe/sphinxext-book/blob/main/examples/manual.pdf)

These pages are from **[the manual](https://github.com/InqiMe/sphinxext-book/blob/main/examples/manual.pdf)**, printed by
sphinxext-book itself. There's also [a short report](https://github.com/InqiMe/sphinxext-book/blob/main/examples/air-report.pdf).

**It can't print formulas yet.** If your docs have any, use Sphinx's own
[LaTeX builder](https://www.sphinx-doc.org/en/master/usage/builders/index.html#sphinx.builders.latex.LaTeXBuilder) or
[typsphinx](https://github.com/YuSabo90002/typsphinx), which doesn't need TeX either. The build also stops at pictures without a
description and tables too wide for the page. You can't skip these, so build early and leave time to fix them.

## Printing your docs

You need Python 3.13 or later, and one of the three browsers. `python3 --version` shows your Python. So far, sphinxext-book has only
been tried on Linux. If your Sphinx is older than 9.2, pip replaces it with a newer one, so begin in a new environment:

```bash
python3 -m venv venv
. venv/bin/activate
pip install sphinxext-book
```

Install your theme and your other extensions there too, for example with `pip install -r docs/requirements.txt sphinxext-book`. Then add
the package to the extensions in your `conf.py`:

```python
extensions = [
    # Keep what already stands here.
    "sphinxext.book",
]
```

Then build the PDF. Here, `docs` is the folder with your `conf.py`:

```bash
sphinx-build -M book docs docs/_build
```

The PDF is in `docs/_build/book`. It's a book with covers, and each page in the `toctree` of your start page is a chapter. For a
plain document without covers, add `book_form = "report"` to `conf.py`.

When the build stops, it lists each place with file and line.
[The page on messages](https://github.com/InqiMe/sphinxext-book/blob/main/docs/messages.md) says how to fix them, or you can
[leave out a whole page](https://github.com/InqiMe/sphinxext-book/blob/main/docs/getting-started.md#when-the-first-build-stops).

Adding the extension doesn't change your website, but a newer Sphinx can. Whatever builds it, such as Read the Docs, now needs this
package too. [Getting started](https://github.com/InqiMe/sphinxext-book/blob/main/docs/getting-started.md) also covers installing a
browser.

## Writing a new report

If you have no docs yet, these commands print a first report:

```bash
python3 -m venv venv
. venv/bin/activate
pip install "sphinxext-book[markdown]"
sphinxext-book new my-report
sphinx-build -M book my-report my-report/_build
```

The PDF is `my-report/_build/book/my-report.pdf`. Now write your report into `my-report/index.md`, and run the last command again
to see it.

## What else it can do

- Links to other pages of your docs show the page number, so they also work on paper.
- Terms from your glossary are explained in the margin where a chapter first uses them.
- [A book](https://github.com/InqiMe/sphinxext-book/blob/main/docs/books.md) can have drawings on its covers, a preface and an index,
  and a wider margin for binding.
- You can also get [an ODT](https://github.com/InqiMe/sphinxext-book/blob/main/docs/odt.md), which others can edit in LibreOffice or save
  as a Word file.
- The PDF is tagged for screen readers. We went through
  [every criterion of WCAG 2.2](https://github.com/InqiMe/sphinxext-book/blob/main/docs/accessibility.md), but nobody has tried a file
  with a screen reader yet.

The other pages cover [what you can write](https://github.com/InqiMe/sphinxext-book/blob/main/docs/writing.md),
[all settings](https://github.com/InqiMe/sphinxext-book/blob/main/docs/settings.md), and
[printing on a server](https://github.com/InqiMe/sphinxext-book/blob/main/docs/servers.md).

## What it can't do

Apart from formulas:

- Pages are always A4, and you can't choose the typefaces, the colours or the margins, except a wider one for binding.
  [Sphinx-SimplePDF](https://github.com/useblocks/sphinx-simplepdf) has settings for colours.
- The words it adds itself, such as "Contents", only come in English and German.

## Is it stable?

This is the first release. Settings may still change, and the changelog says when one does. Pages from `autodoc` are printed too, but
we've only tried that with a small module.

Your pages stay ordinary Sphinx pages. If you stop using sphinxext-book, take it out of `extensions`, and Sphinx builds them as before.

## Contributing

If something is wrong or missing, [there's a short form](https://github.com/InqiMe/sphinxext-book/issues/new/choose) for it.
[CONTRIBUTING.md](https://github.com/InqiMe/sphinxext-book/blob/main/CONTRIBUTING.md) explains how to send a change.

## Licence

The code is under the [MIT licence](https://github.com/InqiMe/sphinxext-book/blob/main/LICENSE), and its typefaces are under the
[SIL Open Font License](https://github.com/InqiMe/sphinxext-book/tree/main/src/sphinxext/book/fonts).
