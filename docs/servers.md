# Printing on a server

A build needs the same things on a server as on your computer: Python, the package, and a browser. It doesn't open a window.

## Which browser prints

The build takes the first of these commands that it finds: `chromium`, `chromium-browser`, `google-chrome`,
`google-chrome-stable`, `microsoft-edge` and `microsoft-edge-stable`. To choose one yourself, name its command in `conf.py`:

```python
book_chromium = "google-chrome"
```

The browser works without a network. It can't load anything from the web, and scripts in your pages don't run.

Two versions of a browser can break a few lines in different places. If everybody needs to get the same pages, print them all with the
same browser.

## In a container

Chromium doesn't start as root unless you switch off its sandbox. Containers often run as root. Put the argument for
that after the command:

```bash
sphinx-build -M book docs docs/_build -D "book_chromium=chromium --no-sandbox"
```

Without the sandbox, a harmful page has less in its way, so only print pages like this if you trust them.

## On GitHub

GitHub's Ubuntu machines already have Google Chrome. These steps print your docs and keep the PDF with the run:

```yaml
- uses: actions/setup-python@v7
  with:
    python-version: "3.13"
- run: pip install "sphinxext-book[markdown]"
- run: sphinx-build -M book docs docs/_build -W --keep-going -D book_chromium=google-chrome
- uses: actions/upload-artifact@v7
  with:
    name: pdf
    path: docs/_build/book/*.pdf
```

`-W` turns every warning into a failure, and `--keep-going` shows all of them first.

For an ODT, install LibreOffice Writer in a step before these. `libreoffice-writer-nogui` is a smaller package of it for machines
without a screen:

```yaml
- run: sudo apt-get update && sudo apt-get install --yes --no-install-recommends libreoffice-writer-nogui
```

## Letters that the typefaces don't have

The package brings its own typefaces for Latin, Greek and Cyrillic letters, though the one for code has no Cyrillic ones. For
everything else, such as Hebrew or Chinese, the browser uses a typeface from the machine. A server often has very few of them, and the
build stops if none has the sign. On Debian and Ubuntu, `fonts-noto-core` and `fonts-noto-cjk` cover most scripts.
