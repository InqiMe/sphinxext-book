# Contributing

Bug reports and wishes are welcome, and there's [a short form for each](https://github.com/InqiMe/sphinxext-book/issues/new/choose).
If you found a vulnerability, please report it privately, as [SECURITY.md](SECURITY.md) describes.

To change the code, open a pull request against `main`, with a test for any change in behaviour. The commands below run on every
pull request too; on your first one, they run once a maintainer has allowed it.

[ARCHITECTURE.md](ARCHITECTURE.md) shows how the code is laid out, and where to begin for three common changes.

## What the tests need

The tests print real documents, so they need Chromium or Google Chrome, LibreOffice Writer, and typefaces for a few other scripts.
On Debian, this installs them:

```bash
sudo apt install chromium libreoffice-writer fonts-noto-core fonts-noto-cjk
```

If your browser isn't called `chromium`, or if it needs an argument, put its command into the environment variable
`BOOK_CHROMIUM`, as in `BOOK_CHROMIUM="chromium --no-sandbox"` in a container.

## Running the tests

The commands use `uv`, and [its documentation](https://docs.astral.sh/uv/getting-started/installation/) says how to install it. Make a
virtual environment with `uv venv`, activate it, and install the package with the tools for the tests:
`uv pip install --group dev --editable .`. The `dev` group in `pyproject.toml` names their versions. Then run this from the
repository's root:

```bash
PYTHONPATH=src python -m pytest -q tests
```

All tests together take ten to twenty minutes. Name a file, such as `tests/test_titles.py`, to run only its tests. On GitHub they
run in several jobs side by side, so a new test file also needs a place in both workflows. A test reminds you of that.

To lint, run `ruff check .`. To check the types, run `mypy`. Every function of the package says what it takes and returns.

## Changing the documentation

The documentation is the README and the pages in `docs/`. The tests build its examples, follow its links into the repository, and
compare its tables and several of its sentences with the code. If you reword one of those sentences, change the pattern in the
test too.

PyPI shows the README as well, so its links have to be absolute. The pages in `docs/` can use relative ones.

The README leads to two PDFs. `examples/air-report.pdf` is printed from the folder beside it. If your change alters how its pages look,
print it again, with a new folder for the build:

```bash
python tools/print_examples.py build/prints air-report
```

`examples/manual.pdf` is printed from the pages in `docs/`, and only when a release is due. A new page also needs a place in the
`toctree` of `docs/index.md`. For a release, set `today` in `docs/conf.py` and the version at the top of the README, and run the command
above with `manual` in place of `air-report`. It also draws `images/manual-pages.png`, the README's picture, from the same print.

PyPI keeps the README of each release for good, and takes these PDFs and the pictures in `images/` from `main`. So change what they show,
but don't rename them or take them away. The three other pictures belong to the README of 0.1.0 alone and aren't drawn again.

## Changing the ODT

`src/sphinxext/book/odt/` writes the ODT from the page that the browser has laid out for the PDF. If a change makes an element of the
page look different, the ODT needs the same change. The tests compare the sizes and colours of both, and the words of every page.
