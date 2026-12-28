"""Check that the typefaces may be passed on: Adobe's files are upstream's own, and every file names its licence."""

import hashlib
import re
from pathlib import Path

from fontTools.ttLib import TTFont

import sphinxext.book.builder
from sphinxext.book.forms import FACES

FONTS = Path(sphinxext.book.builder.__file__).parent / "fonts"
# The files of the releases 4.005R of source-serif and 3.052R of source-sans. "Source" is a reserved name, so a changed
# file must not carry it.
UPSTREAM = {
    "SourceSans3-It.ttf": "192afd78f0f54a3c69eaf02d43f4d9a821e9d6110e41d3d25d61a7385cd580e4",
    "SourceSans3-Regular.ttf": "4644c81b86ec9caaa76b634889968ed3c4f4f52f054855933acc7c2b21e53b0f",
    "SourceSans3-Semibold.ttf": "a3f4f8dcf343a8f24dc61951de93f3ba1558b15cd250ba24af8a40e957081b7d",
    "SourceSerif4Display-Regular.ttf": "a1788d674713c99e61d4541c85e5cfbc3145c4e746b0185c674a0b15f7313295",
    "SourceSerif4SmText-It.ttf": "74963111a9dc458611e6eaa62a6bff8811855f67e015f91b728fb52567020c5e",
    "SourceSerif4SmText-Regular.ttf": "54379656e8fa22bfbb7a783f8fe4269c9ae4eb966c1c3fcb17ee3b50cba95813",
    "SourceSerif4SmText-Semibold.ttf": "6ccdc5f613850c9cf68c23767900235c95543b484694accb4ad40a6ceb24a4d0",
    "SourceSerif4Subhead-Regular.ttf": "d97c728cb9280ae7050b483b238e119a879bd0be088241b5ee110a5cb676d46b",
}
LICENCE = 13


def test_every_typeface_may_be_passed_on():
    files = {path.name: path for path in FONTS.glob("*.ttf")}
    assert sorted(files) == sorted(name for _, _, _, name in FACES)
    changed = [name for name, sum_ in UPSTREAM.items() if hashlib.sha256(files[name].read_bytes()).hexdigest() != sum_]
    assert not changed, "these files are no longer upstream's own"
    unnamed = [
        name
        for name, path in files.items()
        if "SIL Open Font License" not in (TTFont(path)["name"].getDebugName(LICENCE) or "")
    ]
    assert not unnamed, "these files have lost their licence"


def test_every_rule_with_a_typeface_falls_back_on_that_of_the_code():
    """The build counts a sign as the book's own when Iosevka has it. A rule without it would take that sign from the machine."""
    rules = (FONTS.parent / "theme" / "book" / "static" / "book.css").read_text(encoding="utf-8")
    named = re.findall(r"(?:--[\w-]+|font|font-family):([^;]*\"Source[^;]*);", rules)
    assert named
    assert [rule for rule in named if '"Iosevka"' not in rule] == []
