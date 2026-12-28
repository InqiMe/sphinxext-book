# What you can write in your pages

You write the same pages as for a website, in Markdown or in reStructuredText. This page says what's different on paper. The
examples are in Markdown.

## Terms in the margin

Write a glossary with Sphinx's own directive, and name a term in your text:

````markdown
A {term}`shield` keeps the sun off the sensor.

```{glossary}
shield
  The white plates around the sensor for the air. They let the wind through and keep the sun out.
```
````

Beside the first use in each chapter, the margin shows the term and the first sentence of its entry. So let that sentence say what
the term means, and put everything else behind it.

A short report doesn't have to print its glossary. Put it into a page that begins with `orphan: true`, and only the notes in the
margin are printed.

## Beginning a new page

Give a heading the class `page-break`:

````markdown
```{rst-class} page-break
```

## What came out
````

## Links

A link to another page or section gets its page number, as in "The change (page 4)". A link to a website stays a link, but on paper
nobody can follow it. If readers need the address there, write it out.

A link to a page that isn't printed keeps its words and loses the link, and the build warns you.

## Code

The longest line decides for its whole listing. If it has up to 67 characters, the listing stands in the column of the text. If it
has up to 101, the listing uses the margin too. If it's longer still, the listing goes back into the column, and every line that
doesn't fit there goes on in the next one, with a small arrow in front that isn't copied along. A listing stays on one page if it
fits on one.

## Tables

A table that's too wide for the column first uses the margin, and then its columns move closer together. If that isn't enough, the
build stops and tells you how many millimetres are missing.

## Pictures

Every picture needs a description for people who can't see it. Give it one with `:alt:`, or write it between the brackets of a
Markdown picture:

```markdown
![A funnel on top leads to a bucket on a hinge.](station.svg)
```

The caption of a figure also counts as a description. If neither is there, the build stops.

SVG is the best format for drawings. Its words stay sharp and can be found by a search. The build measures how well they stand out
from what's behind them, and it stops at a word that's hard to read.

## Passages in another language

Mark them with a class, so that a screen reader pronounces them properly:

````markdown
```{rst-class} language-de
Der Saal ist frei.
```
````

## Text for the PDF alone, or for the website alone

While a book or a report is printed, Sphinx has the tag `builder_book`:

````markdown
```{only} builder_book
A number behind a name is the page on which you find it.
```

```{only} not builder_book
Type a word into the search at the top.
```
````

## Formulas

There's nothing in the package that can print them, so the build stops at each one. Put a formula in as a picture with a
description. If you write `$x^2$` in Markdown and haven't switched on `dollarmath`, Sphinx doesn't see a formula there, and
the text is printed as it stands.
