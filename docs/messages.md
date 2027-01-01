# When the build stops or warns

The build stops where a reader of the PDF would lose something or get something wrong. It doesn't stop at the first place, but
collects them and lists each one with its file and line:

```text
ERROR: The PDF isn't printed, for 2 reasons:
index.md:12: The picture station.svg has no description, so it means nothing to somebody who can't see it. …
index.md:31: The formula 'x^2' would be printed as its raw code. …
```

Two kinds of problems aren't in that list. A wrong setting is reported before anything else is checked, and pale words in a
drawing are only found once everything else is fixed. So the next build can still find something.

The build then ends with status 2. An older PDF in the same folder stays there, so look at the message before you send a file.

## What stops it

| What it finds | What you can do |
|---|---|
| a picture without a description or a caption | Say with `:alt:` what it shows. |
| a picture that isn't there, or that lies on the web | Correct its name, or put the file beside your page. |
| a formula | Put it in as a picture with a description. |
| a table that's too wide, even with its columns close together | Shorten the longest words, or split the table. The message says how many millimetres are missing. |
| a word in a drawing that hardly stands out from what's behind it | Give it a colour with a contrast of at least 4.5:1. |
| a page without a heading | Begin it with one, so that the contents can name it. |
| a heading in raw HTML, such as `<h1>Tool</h1>` | Write it as a heading of Markdown, so that the contents can list it. |
| a tag in raw HTML that hides whatever comes behind it | Mark it as code, or close it. |
| a sign that no typeface on your computer has | Write a word in its place. |
| a wrong setting, or a browser that isn't there | The message says what's allowed and what to install. |

If a message ends in "This is a fault of sphinxext-book and not of your pages", please
[report it](https://github.com/InqiMe/sphinxext-book/issues/new/choose).

An ODT has [a few more reasons](odt.md#what-stops-the-odt) of its own.

## What it only warns of

The document is printed, but look at these places first:

| Warning | What it means |
|---|---|
| `book.title` | Your start page has no heading above all others, so the project's name is the title. Or the title holds a picture or a footnote, which can't be shown there. |
| `book.language` | `language` isn't set, or it's one for which the package has no words of its own. |
| `book.sign` | A sign isn't in the typefaces of the book. The emoji of a green tick and of a red cross are printed as ✓ and ✗. For any other sign, the build takes a typeface of your computer. |
| `book.drawing` | Words in a drawing are small or pale, or the drawing asks the web for a typeface. |
| `book.html` | Raw HTML holds something that paper can't show, such as a video. Or a name in angle brackets, such as `<name>`, looks like a tag, and the browser shows nothing there. Mark it as code. |
| `book.link` | A link leads to a page or a file that isn't printed. Its words are there, without the link. |
| `book.download` | A file to download doesn't come with the PDF, so only the words of its link are printed. |
| `book.index` | The index leaves out an entry that isn't a single one, such as a pair, or one whose place isn't printed. |

To stop at warnings too, build with `-W --keep-going`. To switch a kind off, name it in `conf.py`:

```python
suppress_warnings = ["book.sign"]
```
