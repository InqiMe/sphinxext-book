# How the code is laid out

sphinxext-book adds a builder named `book` to Sphinx. The builder writes all documents as one HTML page, and a browser prints that
page as a PDF. So most of the code either prepares the page or checks what the browser has made of it.

## From the documents to the files

All modules are in `src/sphinxext/book/`. `builder.py` calls the steps in this order:

| Step | Modules |
|---|---|
| **Check the settings,** before a page is read. | `settings.py`; `forms.py` has the measures of each form of pages, and `words.py` the package's own words in English and German |
| **Prepare the tree.** `prepare()` turns Sphinx's trees into one and changes it step by step. It is the place to read which step comes after which, and why. | `preparing.py`, with `structure.py` (chapters, numbers, links, contents), `drawings.py` (pictures), `signs.py` (characters that the typefaces lack), `markup.py` (raw HTML), `parts.py` (page references and the index) and `fitting.py` (what is wider than the column) |
| **Write the page** as HTML, with its stylesheets, its script and its typefaces. | `translator.py`, `theme/book/`, and `heads.py` for the heads and feet of the pages |
| **Print it until it has settled.** The browser first lays the page out, and `page.js` reports what doesn't fit or doesn't show. Then each print says where everything stands, and the page is written again with these numbers. | `printing.py` |
| **Finish and check the PDF.** The bookmarks get their words, and a chapter's first page loses its head. Then every printed page number is compared with the page that it leads to, and the words in drawings are checked for their contrast. The PDF gets its place only after that. | `heads.py`, `numbers.py`, `drawings.py` |
| **Write the ODT,** if `book_odt` asks for it. The browser lays the page out once more, `odt.js` notes the measures on it, and LibreOffice finishes the document. | `odt/page.py` reads the page. `odt/writer.py` writes its blocks, with `odt/headings.py`, `odt/tables.py`, `odt/covers.py`, `odt/sentences.py`, `odt/pieces.py` and the styles in `odt/look.py`. `odt/office.py` runs LibreOffice, and `odt/finished.py` checks that no word or picture is lost |

What one step hands to the next is a data class with a comment on its fields: `structure.Assembled`, `preparing.Prepared` and
`printing.Printable`, which has what the printer needs beside the page itself.

Whatever is wrong with a page becomes a `Fault` with the file and the line. The build stops after the settings, after the browser's
first layout, after the check of the PDF, and in the ODT, and each time `faults.py` lists every fault that is known by then in one
message. So a formula is reported before a pale word in a drawing. `command.py` is the command `sphinxext-book new` and has no part
in a build.

## Where to begin

- **To change how something looks,** begin with its rule in `theme/book/static/book.css`. Then change its style in `odt/look.py`, where
  the look stands a second time for the ODT. [tests/test_odt.py](tests/test_odt.py) compares the colours, the font sizes and the line
  heights. Nothing compares the margins and spaces, so look at both files there.
- **To add a setting,** begin with `SETTINGS` in `settings.py`. If a value can be wrong, `setting_faults()` in the same file says so.
  The table in [docs/settings.md](docs/settings.md) needs a row too, and a test compares both. To print a value, hand it to the page in
  `get_doc_context()` in `builder.py`, and show it in a template in `theme/book/`. Then add its name to `_words_of_settings()` in
  `preparing.py`, or nobody is warned of a character in it that the typefaces lack.
- **To stop the build for something that a reader would miss,** find the step above that can see it first, and return a `Fault` from
  there. What the tree shows goes through `prepare()`. What only the browser knows is reported by `theme/book/page.js` and becomes a
