"""Print the example, and draw the pictures of the README from the made-up documents of the tests.

Usage: python tools/draw_pictures.py <new folder for the prints>
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pdfplumber
from PIL import Image, ImageDraw

ROOT = Path(__file__).parents[1]
# Each picture: the document, the words that only its page has, and those that begin the line below the picture, or nothing
# for the whole page.
PICTURES = {
    "report-findings": ("review", "Table 1 The findings", "The module was read"),
    "book-cover": ("book", "How to read the air", None),
    "book-chapter": ("book", "Three sensors hang on one board", "2.3"),
}
# The README shows a picture at 700 pixels at most, and a sharp screen has two of its own for each of them.
WIDTH = 1400
EDGE = "#b5b5b5"
# The space between the foot of a picture and the line that is left out, in points.
AIR = 6


def print_document(source, folder):
    """Print the pages of a folder, and return their PDF."""
    browser = os.environ.get("BOOK_CHROMIUM", "")
    command = [sys.executable, "-m", "sphinx", "-q", "-W", "-b", "book", "-D", f"book_chromium={browser}"]
    subprocess.run([*command, str(source), str(folder)], check=True)
    (pdf,) = folder.glob("*.pdf")
    return pdf


def draw(pdf, words, below):
    """Return the page with some words as a picture, down to the space above a line."""
    with pdfplumber.open(str(pdf)) as document:
        page = next(page for page in document.pages if words in " ".join(page.extract_text().split()))
        picture = page.to_image(width=WIDTH, antialias=True).original.convert("RGB")
        if below:
            lines = page.extract_text_lines()
            foot = next(line["top"] for line in lines if line["text"].startswith(below)) - AIR
            picture = picture.crop((0, 0, picture.width, round(foot * picture.width / float(page.width))))
    # On a white page nobody sees where the paper ends.
    ImageDraw.Draw(picture).rectangle((0, 0, picture.width - 1, picture.height - 1), outline=EDGE, width=2)
    return picture.quantize(64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)


def main():
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True)
    prints = {name: print_document(ROOT / "tests" / "documents" / name, folder / name) for name in ("review", "book")}
    shutil.copyfile(print_document(ROOT / "examples" / "air-report", folder / "example"), ROOT / "examples" / "air-report.pdf")
    (ROOT / "images").mkdir(exist_ok=True)
    for name, (document, words, below) in PICTURES.items():
        path = ROOT / "images" / f"{name}.png"
        draw(prints[document], words, below).save(path, optimize=True)
        print(path.name, path.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
