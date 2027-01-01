"""Print the PDFs that the README leads to: a short report, and the package's manual. The README's picture shows pages of the manual.

Usage: python tools/print_examples.py <new folder for the builds> <air-report or manual>...
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pdfplumber
from PIL import Image, ImageDraw

ROOT = Path(__file__).parents[1]
SOURCES = {"air-report": ROOT / "examples" / "air-report", "manual": ROOT / "docs"}
# The picture shows the first page with each of these: the cover, the contents, a chapter and a table.
SHOWN = ["How to print Sphinx docs", "1.1 Installing Python", "You need Python", "What you print:"]
# GitHub shows the picture at 838 pixels, and a sharp screen has two of its own for each of them. The gaps are transparent.
WIDTH, GAP = 1676, 24
# It stands out from white with 3.4:1, and from the background of GitHub's dark theme with more.
EDGE = "#8c8c8c"


def print_document(source, folder):
    """Print the pages of a folder, and return their PDF."""
    browser = os.environ.get("BOOK_CHROMIUM", "")
    command = [sys.executable, "-m", "sphinx", "-q", "-W", "-b", "book", "-D", f"book_chromium={browser}"]
    subprocess.run([*command, str(source), str(folder)], check=True)
    (pdf,) = folder.glob("*.pdf")
    return pdf


def draw_pages(pdf):
    """Return a picture of a few pages side by side."""
    width = (WIDTH - GAP * (len(SHOWN) - 1)) // len(SHOWN)
    with pdfplumber.open(str(pdf)) as document:
        texts = [" ".join(page.extract_text().split()) for page in document.pages]
        numbers = [next(number for number, text in enumerate(texts) if words in text) for words in SHOWN]
        pages = [document.pages[number].to_image(width=width, antialias=True).original.convert("RGB") for number in numbers]
    picture = Image.new("RGBA", (WIDTH, pages[0].height))
    for place, page in enumerate(pages):
        ImageDraw.Draw(page).rectangle((0, 0, page.width - 1, page.height - 1), outline=EDGE, width=2)
        picture.paste(page, (place * (width + GAP), 0))
    return picture.quantize(64, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)


def main():
    builds, *names = sys.argv[1:]
    for name in names:
        path = ROOT / "examples" / f"{name}.pdf"
        shutil.copyfile(print_document(SOURCES[name], Path(builds) / name), path)
        print(path.name, path.stat().st_size // 1024, "KB")
        if name == "manual":
            draw_pages(path).save(ROOT / "images" / "manual-pages.png", optimize=True)


if __name__ == "__main__":
    main()
