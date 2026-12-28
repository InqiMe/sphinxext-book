# Settings

You set these in `conf.py`. None of them is needed for a book, and a report needs only `book_form`.

| Setting | Default | Meaning |
|---|---|---|
| `book_form` | `"book"` | What you print: `"book"`, `"bound-book"` for printing on both sides and binding, or `"report"`, which has no covers and doesn't begin a new page for each chapter. |
| `book_odt` | `False` | Whether the build also writes [an ODT](odt.md). It works for `"book"` and `"report"`. |
| `book_subtitle` | `""` | The line under the title. |
| `book_parts` | `{}` | The pages of a book's own parts, by the names `"preface"`, `"glossary"`, `"index"` and `"quick-reference"`. [Printing a book](books.md#the-parts-of-a-book) shows how. |
| `book_front_picture` | `""` | An SVG file for the front cover. |
| `book_back_picture` | `""` | An SVG file for the back cover. |
| `book_licence_file` | `""` | A text file with your licence, for a page behind the front cover that also says how to cite the book. The path starts at the folder of `conf.py`. |
| `book_chromium` | `""` | The command that starts the browser, such as `"google-chrome"`. Without it, the build [looks for one](servers.md#which-browser-prints). |

Any setting can also be given for one build, as in `sphinx-build -M book docs docs/_build -D book_form=report`. There, `book_odt`
is switched on with `-D book_odt=1`, and each of the parts has an argument of its own, as in `-D book_parts.glossary=glossary`.

## Sphinx's own settings

The PDF uses these as well:

- `project` is the name of the file and stands at the foot of every page. Without it, the name of the folder takes its place.
  The title of the document is the heading of your start page.
- `language` marks the language for screen readers, so the build warns when it's missing. "Contents", "page" and the other words
  that the package adds are in English, or in German with `language = "de"`.
- `today` is the date under the title. Without it, that's the day of the build.
- `release` stands beside the date and at the foot of every page.
- `author` is for the line that says how to cite a book.
- `html_baseurl` is the address of the same docs online. A book then prints it on the cover and below the title of each chapter.
