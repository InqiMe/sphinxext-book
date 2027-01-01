# Getting started

You need Python 3.13 or later, and one of the browsers Chromium, Google Chrome and Microsoft Edge. pip installs Sphinx for you, 9.2 or
a later 9.x. So far, sphinxext-book has only been tried on Linux.

## Installing Python and a browser

`python3 --version` shows which Python you have. With one older than 3.13, pip finds no version that it can install.

- **On Debian,** `sudo apt install chromium python3-venv` installs a browser and Python's tool for virtual environments.
- **On Fedora,** use `sudo dnf install chromium`.
- **On Ubuntu,** install `python3-venv` and [Google Chrome](https://www.google.com/chrome/), since we haven't tried Ubuntu's own
  Chromium.

If the build can't find a browser, it [stops and says what to install](messages.md#what-stops-it).

## Printing the docs you already have

If your Sphinx is older than 9.2, pip replaces it with a newer one, and your theme or your other extensions may not work with that. So
begin in a new environment:

```bash
python3 -m venv venv
. venv/bin/activate
pip install "sphinxext-book[markdown]"
```

If none of your pages are in Markdown, leave `[markdown]` out. Your theme and your other extensions have to be there too. If your docs
have a requirements file, add `-r docs/requirements.txt` to the last command, so that pip looks for versions that go together.

Then add the extension to the list in your `conf.py`:

```python
extensions = [
    # Keep what already stands here.
    "sphinxext.book",
]
```

For pages in Markdown, `"myst_parser"` has to stand there too. Then build the PDF. Here, `docs` is the folder with your `conf.py`:

```bash
sphinx-build -M book docs docs/_build
```

If the Makefile of `sphinx-quickstart` stands beside your `conf.py`, `make book` does the same.

You get all your pages as [one book](books.md) with covers. It lies in `docs/_build/book` and is named after your project, for example
`Pump Tools.pdf`. Each page in the `toctree` of your start page is a chapter and begins on a new page.

If you'd rather have a plain document without covers, where chapters follow each other on the same page, add `book_form = "report"` to
`conf.py`. A report gets a list of contents if it's at least eight pages long.

## When the first build stops

The first build of older docs often stops, for example because a picture has neither a caption nor a description (`:alt:`). It lists the
places with file and line, nearly all of them at once, and only prints when they are fixed.
[The page on messages](messages.md) says what to do about each one.

You can't skip a single place, but you can leave out the page that it's on, here `sums.rst`:

```bash
sphinx-build -M book docs docs/_build -D exclude_patterns=_build,sums.rst
```

For this one build, the list replaces the `exclude_patterns` in your `conf.py`, so repeat what stands there, such as `_build`. Sphinx
then warns that a `toctree` names an excluded document, and the PDF doesn't have that page.

## Your website, Read the Docs and CI

Adding the extension doesn't change your website, but a newer Sphinx can. Whatever builds the website, such as Read the Docs or your CI,
now needs this package too, because Sphinx stops when it can't find an extension.

## Writing a new report

If you have no docs yet, these commands print a first report, here called `my-report`:

```bash
python3 -m venv venv
. venv/bin/activate
pip install "sphinxext-book[markdown]"
sphinxext-book new my-report
sphinx-build -M book my-report my-report/_build
```

The first two make a virtual environment and switch it on. In a new terminal, switch it on again with the second one.

`sphinxext-book new` makes a folder with a first page, `index.md`, and the settings, `conf.py`. Files that are already there stay as
they are. For a report in German, add `--language de`.

The PDF is `my-report/_build/book/my-report.pdf`. Now write your report into `my-report/index.md`, and run the last command again
whenever you want to see it. The date under the title only changes when you change it in `conf.py`.

## Removing the package

Run `pip uninstall sphinxext-book` and take it out of `extensions`. If pip had replaced your Sphinx, install your old version again.
