# Accessibility of the PDF and the ODT

This page goes through all 86 criteria of WCAG 2.2. The PDF meets every criterion of the levels A and AA that applies to a
printed page and that the package decides, except one: a page doesn't reflow (1.4.10). Some criteria are in the writer's
hands, and the tables say which.

WCAG is written for websites. For A and AA, "web page" is read as "document" here, as W3C's note
[WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) does. The note gives no guidance on AAA, so for that level the same reading
is our own.

The ODT holds the same text with the same descriptions. Its column in the tables says "same" where nothing differs.

Neither file has been tried with a screen reader. The PDF is tagged, and it claims no standard such as PDF/UA. A PDF that
LibreOffice makes from the ODT is tagged too.

Two programs that read the tags, Poppler and pdfplumber, lose the rest of a sentence after a typographic apostrophe. The
file opens and closes its marks properly there, so the fault is probably theirs. A screen reader could have the same problem.

## What a writer has to do

- Describe every picture with the option `alt`, or give it a caption in a figure, which then counts as its description. The
  build stops where both are missing. For an `<img>` in raw HTML without `alt` it only warns. Write `alt=""` where such a
  picture is decoration alone.
- Give words in a drawing a contrast of at least 4.5:1 with what lies behind them. The build measures that and stops below it, and it
  warns below 7:1 and under 9.5 pt. It can't measure words in a photo or another pixel picture.
- Give lines and shapes that carry a meaning a contrast of at least 3:1, and never let colour alone carry it.
- Mark a passage in another language with a class, such as `language-de` for German:

  ````markdown
  ```{rst-class} language-de
  Der Saal ist frei.
  ```
  ````

- Set `language` in `conf.py`, and give links words that say where they lead. The build warns where the language is missing.

## How to read the tables

| In the last column | Meaning |
|---|---|
| a name such as `test_…` | a test in `tests/` prints a document and fails without it |
| looked at | somebody read the printed pages or the structure of the file |
| calculated | it follows from the fixed sizes and colours of the look |
| writer | the package can't decide it |
| viewer | the program that shows the file does it |
| – | the criterion doesn't apply |

## Level A

| Criterion | The PDF | The ODT | Known by |
|---|---|---|---|
| 1.1.1 Non-text Content | Every picture has its description. The drawings on the covers are decoration and marked so. | Every picture has the same description in LibreOffice's "Alt Text". The drawings on the covers and the arrows of folded code are decoration. | `test_what_a_reader_would_miss_stops_the_build`, `test_a_screen_reader_finds_its_way`, `test_the_odt_holds_what_the_page_holds`; writer, for raw HTML |
| 1.2.1 Audio-only and Video-only | there is none | – | – |
| 1.2.2 Captions (Prerecorded) | there is none | – | – |
| 1.2.3 Audio Description or Media Alternative | there is none | – | – |
| 1.3.1 Info and Relationships | Headings, lists, tables with their heads, code, links and pictures have tags. A term of the glossary and a name of an interface come right before their explanation, but no list tag joins the two. HTML knows six levels of headings, so one below the sixth has the tag of the sixth, though its bookmark lies as deep as it should. Heads and feet of pages are marked as no part of the text. | Headings, lists and tables with their heads are LibreOffice's own, so its Navigator shows them. A footnote is a paragraph with a link to its place, and a note or a warning is a run of paragraphs in one style. | `test_a_screen_reader_finds_its_way`, `test_the_odt_holds_what_the_page_holds` |
| 1.3.2 Meaningful Sequence | The tags follow the order of the source. A note on a term comes before the paragraph that uses the term. | A note on a term hangs on the line that it stands beside. In a PDF that LibreOffice makes, it is read behind the paragraph. | looked at |
| 1.3.3 Sensory Characteristics | The package's own words name pages and titles, never a place or a colour. | same | looked at; writer |
| 1.4.1 Use of Color | A link in the text has a line. In the contents, in the index and on the cover, links have neither a line nor a colour of their own, since every entry, number or address there is one. A note and a warning have their name as a title beside their colour. The first use of a term is in italics, and a new chapter has a number and a size of its own. | The same, but an address that is printed in full has no line. It begins with "https://", which says what it is. | looked at; writer, for drawings |
| 1.4.2 Audio Control | there is no sound | – | – |
| 2.1.1 Keyboard | Only links react to a reader. | LibreOffice can be used by the keyboard. | viewer |
| 2.1.2 No Keyboard Trap | Nothing in the file takes the keyboard. | The same. | viewer |
| 2.1.4 Character Key Shortcuts | there are none | – | – |
| 2.2.1 Timing Adjustable | nothing is timed | – | – |
| 2.2.2 Pause, Stop, Hide | nothing moves | – | – |
| 2.3.1 Three Flashes or Below Threshold | nothing flashes | – | – |
| 2.4.1 Bypass Blocks | Every heading is a bookmark, and what repeats on each page is no part of the text. | The Navigator lists every heading, and the contents lead to them. | `test_a_screen_reader_finds_its_way`, `test_the_odt_holds_what_the_page_holds` |
| 2.4.2 Page Titled | The file has the title of the start page, and the viewer is told to show it. | The file has the same title. | `test_a_screen_reader_finds_its_way`, `test_the_odt_holds_what_the_page_holds` |
| 2.4.3 Focus Order | Links follow in the order of the text. | Links follow in the order of the text. | `test_a_screen_reader_finds_its_way` |
| 2.4.4 Link Purpose (In Context) | A reference names the title and the page. A number in the index is described by its entry and its page. | The same, but a number of the index is no link, because LibreOffice allows none there. | `test_every_page_number_leads_to_its_target`, `test_every_number_of_an_index_says_where_it_leads`, `test_the_odt_holds_what_the_page_holds`; writer |
| 2.5.1 Pointer Gestures | there are none | – | – |
| 2.5.2 Pointer Cancellation | Links are the viewer's to follow. | same | viewer |
| 2.5.3 Label in Name | A link is named by its printed words. The description of a number in the index holds that number. | The same for the links of the text. | looked at |
| 2.5.4 Motion Actuation | there is none | – | – |
| 3.1.1 Language of Page | The file names the language that `language` sets, or English. | The file names the same language. | `test_the_language_of_the_text_and_of_a_passage_is_marked`, `test_a_new_german_report_prints_in_german`; writer |
| 3.2.1 On Focus | nothing changes by itself | – | – |
| 3.2.2 On Input | nothing takes input | – | – |
| 3.2.6 Consistent Help | it is about sets of web pages | – | – |
| 3.3.1 Error Identification | nothing takes input | – | – |
| 3.3.2 Labels or Instructions | nothing takes input | – | – |
| 3.3.7 Redundant Entry | nothing takes input | – | – |
| 4.1.2 Name, Role, Value | Links are the only controls. Each has a tag, and its words or its description as a name. | A link has its words as a name. | `test_a_screen_reader_finds_its_way`, `test_the_odt_holds_what_the_page_holds` |

## Level AA

| Criterion | The PDF | The ODT | Known by |
|---|---|---|---|
| 1.2.4 Captions (Live) | there is no sound or film | – | – |
| 1.2.5 Audio Description (Prerecorded) | there is no film | – | – |
| 1.3.4 Orientation | A page looks the same however the screen is held. | same | viewer |
| 1.3.5 Identify Input Purpose | nothing takes input | – | – |
| 1.4.3 Contrast (Minimum) | Text has 7:1 or more, and words in a drawing 4.5:1 or more. | Text has 7:1 or more, and a drawing is the same as in the PDF. | `test_every_letter_can_be_read`, `test_what_nobody_could_read_stops_the_build`, `test_the_odt_holds_what_the_page_holds`; writer, for pixel pictures |
| 1.4.4 Resize Text | The viewer enlarges the page. At twice the size a column is 236 mm wide. | LibreOffice enlarges the page, and a change of the styles enlarges the text alone. | calculated; viewer |
| 1.4.5 Images of Text | Words in an SVG drawing stay text. | Words in an SVG drawing stay text. Of a Mermaid diagram the ODT holds a pixel picture. | `test_a_second_build_equals_a_fresh_one`, `test_each_word_has_the_typeface_of_the_pdf`; writer, for pixel pictures |
| 1.4.10 Reflow | **Not met.** A PDF page has a fixed width. At 400 % a column is 472 mm wide, so a reader has to scroll sideways. The website has no such limit. | LibreOffice's web view breaks the lines at the edge of the window. Nobody has looked at it with 400 % yet. | calculated; the ODT wasn't tried |
| 1.4.11 Non-text Contrast | The rules that part blocks have 4.5:1, and the line of a link 10.4:1. The bars of a note and a warning have at least 3:1. The pale lines of the contents only guide the eye. | The same rules and bars. | calculated, `test_both_boxes_can_be_read_and_look_alike`; writer, for drawings |
| 1.4.12 Text Spacing | It is about markup whose spacing a reader can change, and a PDF has none. | Every space between lines and paragraphs comes from a named style, so a reader can change it once for the whole text. | `test_the_odt_holds_what_the_page_holds` |
| 1.4.13 Content on Hover or Focus | there is none | – | – |
| 2.4.5 Multiple Ways | It is about sets of documents. In the file, contents, bookmarks, an index and a search lead to a place. | – | – |
| 2.4.6 Headings and Labels | The package's own headings are "Contents", "Introduction" and "Index". | same | looked at; writer |
| 2.4.7 Focus Visible | The viewer draws the focus. | same | viewer |
| 2.4.11 Focus Not Obscured (Minimum) | Nothing lies over a link. | Nothing lies over a link in the file as it is written. After a change of the text, two notes can lie on each other. | `test_nothing_overlaps_and_every_heading_keeps_its_text`, `test_the_odt_holds_what_the_page_holds` |
| 2.5.7 Dragging Movements | there are none | – | – |
| 2.5.8 Target Size (Minimum) | A line of the contents is 33 pt high, which is 44 pixels. Links inside lines of text are exempt. An address that stands alone on its line, such as the one below a chapter's title, is 19 pixels high and has the free space around it that the criterion asks for. | The same. | calculated |
| 3.1.2 Language of Parts | A passage with a class such as `language-de` is marked. | The same passages are marked. | `test_the_language_of_the_text_and_of_a_passage_is_marked`, `test_a_passage_keeps_its_language`; writer |
| 3.2.3 Consistent Navigation | it is about sets of documents | – | – |
| 3.2.4 Consistent Identification | it is about sets of documents | – | – |
| 3.3.3 Error Suggestion | nothing takes input | – | – |
| 3.3.4 Error Prevention (Legal, Financial, Data) | nothing takes input | – | – |
| 3.3.8 Accessible Authentication (Minimum) | there is no sign-in | – | – |
| 4.1.3 Status Messages | there are none | – | – |

## Level AAA

| Criterion | The PDF | The ODT | Known by |
|---|---|---|---|
| 1.2.6 Sign Language | there is no sound or film | – | – |
| 1.2.7 Extended Audio Description | there is no film | – | – |
| 1.2.8 Media Alternative | there is no film | – | – |
| 1.2.9 Audio-only (Live) | there is no sound | – | – |
| 1.3.6 Identify Purpose | it is about markup languages | – | – |
| 1.4.6 Contrast (Enhanced) | Text has 7:1 or more. Words in a drawing may have less, and then the build warns. | The same. | `test_every_letter_can_be_read`, `test_what_a_writer_should_know_gives_a_warning`, `test_the_odt_holds_what_the_page_holds`; writer, for drawings |
| 1.4.7 Low or No Background Audio | there is no sound | – | – |
| 1.4.8 Visual Presentation | Lines end where the words end, stand one and a half times their size apart and hold at most 80 characters. Paragraphs stand further apart. Colours are the viewer's to change, and not every viewer can. | The same, and a reader can change the colours in LibreOffice's settings. | looked at; viewer |
| 1.4.9 Images of Text (No Exception) | The package draws none. | same | writer |
| 2.1.3 Keyboard (No Exception) | Only links react to a reader. | same | viewer |
| 2.2.3 No Timing | nothing is timed | – | – |
| 2.2.4 Interruptions | there are none | – | – |
| 2.2.5 Re-authenticating | there is no sign-in | – | – |
| 2.2.6 Timeouts | there are none | – | – |
| 2.3.2 Three Flashes | nothing flashes | – | – |
| 2.3.3 Animation from Interactions | nothing moves | – | – |
| 2.4.8 Location | It is about sets of documents. In a book, the head of a page names the chapter. | The same. | – |
| 2.4.9 Link Purpose (Link Only) | The package's own links name their target. A link such as "here" is the writer's choice. | same | looked at; writer |
| 2.4.10 Section Headings | Every section has a heading, and each is a bookmark. | Every section has a heading. | `test_a_screen_reader_finds_its_way`, `test_the_odt_holds_what_the_page_holds` |
| 2.4.12 Focus Not Obscured (Enhanced) | Nothing lies over a link. | The same as for 2.4.11. | `test_nothing_overlaps_and_every_heading_keeps_its_text`, `test_the_odt_holds_what_the_page_holds` |
| 2.4.13 Focus Appearance | The viewer draws the focus. | same | viewer |
| 2.5.5 Target Size (Enhanced) | **Not met everywhere.** A line of the contents is at least 44 pixels high, and links inside lines of text are exempt. An address that stands alone on its line is only 19 pixels high. | same | calculated |
| 2.5.6 Concurrent Input Mechanisms | Nothing limits how a reader gives input. | same | viewer |
| 3.1.3 Unusual Words | **Not met by itself.** A term with an entry in the glossary is explained beside its first use. The package can't know which other words are unusual. | same | writer |
| 3.1.4 Abbreviations | **Not met by itself.** An abbreviation that is written with the role `abbr` is explained in brackets at its first use. The package can't know the others. | same | `test_an_abbreviation_is_explained_at_its_first_use_alone`; writer |
| 3.1.5 Reading Level | **Not met by itself.** The package writes no simpler version of a hard text. | same | writer |
| 3.1.6 Pronunciation | The package can't know where a word's meaning hangs on how it is spoken. | same | writer |
| 3.2.5 Change on Request | nothing changes by itself | – | – |
| 3.3.5 Help | nothing takes input | – | – |
| 3.3.6 Error Prevention (All) | nothing takes input | – | – |
| 3.3.9 Accessible Authentication (Enhanced) | there is no sign-in | – | – |
