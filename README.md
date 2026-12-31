# sphinxext-book

Do you have docs in [Sphinx](https://www.sphinx-doc.org/) and need them as a PDF? sphinxext-book prints them as a short report, or
as a whole book with covers, a glossary and an index. It uses Chrome, Chromium or Edge, so there's no TeX to install and no LaTeX
error to look up.

**It can't print formulas yet.** The build stops at them and lists each one with its file and line. If your docs have formulas, use
Sphinx's own [LaTeX builder](https://www.sphinx-doc.org/en/master/usage/builders/index.html#sphinx.builders.latex.LaTeXBuilder) or
[typsphinx](https://github.com/YuSabo90002/typsphinx), which doesn't need TeX either.

Open [a finished report](https://github.com/InqiMe/sphinxext-book/blob/main/examples/air-report.pdf) of two pages to see what comes out.
The picture below shows a page of a different report:

![A page with a table of four findings and a listing of Python code below it. In the margin, the grades "critical", "important" and "minor" are explained.](https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/report-findings.png)

If your docs have a glossary, its terms are explained in the margin. Each note stands beside the first use of its term in a chapter.

And this is a book, with its cover and the first page of a chapter:

<p>
  <img src="https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/book-cover.png" alt="A front cover. It has the title Garden station and a subtitle, a drawing of a sun, rain and three waves, and at the foot the version, the date and a web address." width="280">
</p>

![The first page of chapter 2, with a large number above its title, the numbered sections 2.1 and 2.2, and four terms explained in the margin.](https://raw.githubusercontent.com/InqiMe/sphinxext-book/main/images/book-chapter.png)

## Getting started

If you already have docs, you only need Python 3.13 or later and a browser from this part. Then go on with "Printing the docs you
already have" below.

You need Python 3.13 or later, and one of the browsers Chromium, Google Chrome and Microsoft Edge. pip installs Sphinx for you, 9.2 or
a later 9.x. So far, sphinxext-book has only been tried on Linux. `python3 --version` shows which Python you have. With an older one,
pip doesn't find the package.

On Debian, `sudo apt install chromium python3-venv` installs a browser and Python's tool for virtual environments. On Fedora, use
`sudo dnf install chromium`. On Ubuntu, install `python3-venv` and [Google Chrome](https://www.google.com/chrome/), since we haven't
tried Ubuntu's own Chromium. If the build can't find a browser, it
[stops and says what to install](https://github.com/InqiMe/sphinxext-book/blob/main/docs/messages.md#what-stops-it).

Then print a first report, here called `my-report`:

```bash
python3 -m venv venv
. venv/bin/activate
pip install "sphinxext-book[markdown]"
sphinxext-book new my-report
sphinx-build -M book my-report my-report/_build
```

The first two commands make a virtual environment and switch it on. In a new terminal, switch it on again with the second one.
`sphinxext-book new` makes a folder with a first page, `index.md`, and the settings, `conf.py`. Files that are already there stay as
they are. The PDF is `my-report/_build/book/my-report.pdf`.

Now write your report into `my-report/index.md`, and run the last command again whenever you want to see it. The date under the title
only changes when you change it in `conf.py`.

### Printing the docs you already have

Install the package in the environment that builds your docs:

```bash
pip install "sphinxext-book[markdown]"
```

If none of your pages are in Markdown, leave `[markdown]` out. If your Sphinx is older than 9.2, pip replaces it with a newer one, and
your theme or your other extensions may not work with that. Try it in a new environment first.

Then add the extension to the list in your `conf.py`:

```python
extensions = [
    # Keep what already stands here.
    "sphinxext.book",
]
```

For pages in Markdown, `"myst_parser"` has to stand there too. Now print. Here, `docs` is the folder with your `conf.py`:

```bash
sphinx-build -M book docs docs/_build
```

If the Makefile of `sphinx-quickstart` stands beside your `conf.py`, `make book` does the same.

You get all your pages as one book with covers. It lies in `docs/_build/book` and is named after your project, for example
`Pump Tools.pdf`. Each page in the `toctree` of your start page is a chapter and begins on a new page. If you'd rather have a plain
document without covers, where chapters follow each other on the same page, add `book_form = "report"` to `conf.py`. A report gets a
list of contents if it's at least eight pages long.

The first build of older docs often stops, for example because a picture has neither a caption nor a description (`:alt:`). It lists the
places with file and line, nearly all of them at once, and only prints when they are mended.
[The page on messages](https://github.com/InqiMe/sphinxext-book/blob/main/docs/messages.md) says what to do about each one.

Your website looks the same as before. But everything that builds it, such as Read the Docs or your CI, now needs this package too,
because Sphinx stops when it can't find an extension.

To remove the package, run `pip uninstall sphinxext-book` and take it out of `extensions`. If pip had replaced your Sphinx, install your
old version again.

## What else it can do

- Pages that `autodoc` makes from your docstrings are printed too. We've tried that with a small module so far.
- [A book](https://github.com/InqiMe/sphinxext-book/blob/main/docs/books.md) can have drawings on its covers, a preface and an
  index, and a wider margin for binding.
- Links to other pages of your docs show the page number, so they also work on paper.
- With `book_odt = True` in `conf.py`, you also get
  [an ODT](https://github.com/InqiMe/sphinxext-book/blob/main/docs/odt.md), the file format of LibreOffice. Somebody else can then
  edit it there, or save it as a Word file. The build needs `libreoffice-writer` for that.
- The PDF is tagged, which tells a screen reader what is a heading, a list or a table. We went through
  [every criterion of WCAG 2.2](https://github.com/InqiMe/sphinxext-book/blob/main/docs/accessibility.md), the common guidelines for
  accessibility, but nobody has tried the files with a screen reader yet.

The other pages cover [what you can write](https://github.com/InqiMe/sphinxext-book/blob/main/docs/writing.md),
[all settings](https://github.com/InqiMe/sphinxext-book/blob/main/docs/settings.md), and
[printing on a server](https://github.com/InqiMe/sphinxext-book/blob/main/docs/servers.md).

## What it can't do

Apart from formulas:

- Pages are always A4, and you can't choose the typefaces, the colours or the margins. If you want colours of your own,
  [Sphinx-SimplePDF](https://github.com/useblocks/sphinx-simplepdf) has settings for them.
- The words it adds itself, such as "Contents", only come in English and German.
- This is the first release. Settings may still change, and the
  [changelog](https://github.com/InqiMe/sphinxext-book/blob/main/CHANGELOG.md) says when one does.

## Contributing

If something is wrong or missing, [there's a short form](https://github.com/InqiMe/sphinxext-book/issues/new/choose) for it.
[CONTRIBUTING.md](https://github.com/InqiMe/sphinxext-book/blob/main/CONTRIBUTING.md) explains how to send a change.

## Licence

The code is under the [MIT licence](https://github.com/InqiMe/sphinxext-book/blob/main/LICENSE), and its typefaces are under the
[SIL Open Font License](https://github.com/InqiMe/sphinxext-book/tree/main/src/sphinxext/book/fonts).
