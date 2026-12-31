"""The package's own words, in each language that it knows: its headings, its references and the pages of a new report."""

WORDS = {
    "en": {
        # How a date is written, for Sphinx's setting today_fmt.
        "date": "%-d %B %Y",
        "contents": "Contents",
        # The heading above the start page's own text in a book.
        "introduction": "Introduction",
        "index": "Index",
        "page": "page",
        "figure": "Figure",
        "table": "Table",
        "version": "Version",
        "edition": "This edition",
        "citation": "To cite this book",
        "website": "This book as a website",
        "online": "Online documentation:",
        "chapter_online": "This chapter online",
        "scan_code": "A code to scan. It leads to",
        "new_title": "The title of your report",
        "new_text": "Say here in one or two sentences what came out. Then go on with your findings.",
    },
    "de": {
        "date": "%-d. %B %Y",
        "contents": "Inhalt",
        "introduction": "Einleitung",
        "index": "Register",
        "page": "Seite",
        "figure": "Abbildung",
        "table": "Tabelle",
        "version": "Version",
        "edition": "Diese Ausgabe",
        "citation": "So zitieren Sie dieses Buch",
        "website": "Dieses Buch als Website",
        "online": "Dokumentation im Netz:",
        "chapter_online": "Dieses Kapitel im Netz",
        "scan_code": "Ein Code zum Scannen. Er führt zu",
        "new_title": "Der Titel Ihres Berichts",
        "new_text": "Sagen Sie hier in ein oder zwei Sätzen, was herauskam. Danach folgen Ihre Befunde.",
    },
}


def known_language(language: str) -> str | None:
    """Return the name under which the words of a language stand here, such as "de" for "de_AT", or None without any."""
    name = language.replace("-", "_").partition("_")[0].lower()
    return name if name in WORDS else None
