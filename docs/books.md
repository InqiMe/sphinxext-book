# Printing a book

A book has covers, a list of its contents, and a new page for each chapter. It's what you get when you don't set `book_form`:

```bash
sphinx-build -M book docs docs/_build
```

## Chapters and their order

The chapters are the pages in the `toctree` of your start page, in the same order. If you have several toctrees there, the
caption of each one stands above its chapters in the contents. A page that a chapter names in a toctree of its own becomes a part
of that chapter.

If your start page holds more than its toctrees, that text is printed before the first chapter, under the heading "Introduction".

To print other chapters than those of the website, write a second start page, such as `book.md`, and name it for this build alone:

```bash
sphinx-build -M book docs docs/_build -D root_doc=book
```

Put `orphan: true` at the top of that page, so that the build of your website doesn't ask where it belongs. While Sphinx prints the
book, it warns that your usual start page isn't in any toctree. You can ignore that.

## The parts of a book

A preface, a glossary, an index and a quick reference have places of their own. Name their pages without the file extension:

```python
book_parts = {
    "preface": "preface",
    "glossary": "glossary",
    "index": "genindex",
    "quick-reference": "quick-reference",
}
```

- **The preface** stands before the first chapter and has no number.
- **The glossary** is printed in two columns after the last chapter. If you've divided it by subjects, all its terms are sorted into
  one alphabet. The first use of each term in a chapter also gets a note in the margin, with the first sentence of its entry.
- **The index** isn't a page that you write. Sphinx makes it and calls it `genindex`, so that's the name you put here. It lists every use of
  a glossary term, the functions and classes that you document, and whatever you mark with Sphinx's `index` directive or role.
  A mark stands for the first word or picture that's printed after it.
- **The quick reference** is the last page before the back cover, where it's easy to find.

## Covers

Without a drawing, both covers have a coloured band at the bottom. With one, the drawing fills most of the page:

```python
book_front_picture = "front.svg"
book_back_picture = "back.svg"
```

The files have to be SVG. A drawing begins 12 mm from the left edge and 72 mm from the top, and it's printed at the size that the
file states. There's room for one that's 186 mm wide and 190 mm high.

The build tells screen readers to pass over the covers' drawings. So leave out words that a reader needs.

## The page about the licence

`book_licence_file` names a text file with your licence. The page behind the front cover then shows it, together with the date, the
version and a line that says how to cite the book. The line uses `author`.

If `html_baseurl` is set too, a QR code beside it leads to your docs online. The build needs one more package for that, which
you install with `pip install "sphinxext-book[scan-code]"`.

## Printing on both sides

With `book_form = "bound-book"`, left and right pages mirror each other. The margin at the spine is wider, the notes on terms
stand on the outer side, and every chapter begins on a right page. Where that needs a blank page before it, the build adds one.

To get both kinds from the same docs, leave `book_form` out of `conf.py` and set it for the second build:

```bash
sphinx-build -M book docs docs/_build-bound -D book_form=bound-book
```
