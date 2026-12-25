"""Draw the Arabic words of the bubble sheet, once, for src/mateen/words.png. The program itself cannot join Arabic letters.

    python packaging/words.py DejaVuSans-Bold.ttf      (free to embed: https://dejavu-fonts.github.io/License.html)

The letters are joined here by their Unicode presentation forms."""

import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from mateen.bubbles import WORDS  # noqa: E402

FORMS = {}  # letter: {isolated, final, initial, medial}
for code in [*range(0xFE70, 0xFEFD)]:
    kind, *parts = unicodedata.decomposition(chr(code)).split() or [""]
    if kind.startswith("<") and len(parts) <= 2:
        FORMS.setdefault("".join(chr(int(p, 16)) for p in parts), {})[kind.strip("<>")] = chr(code)


def joined(text: str) -> str:
    """Right to left, for a drawing that goes left to right."""
    units, at = [], 0
    while at < len(text):
        pair = text[at : at + 2]
        units.append(pair if pair in FORMS and len(pair) == 2 and pair[0] == "ل" else text[at])
        at += len(units[-1])
    out = []
    for n, unit in enumerate(units):
        before = n > 0 and "initial" in FORMS.get(units[n - 1], {})
        after = n + 1 < len(units) and "final" in FORMS.get(units[n + 1], {}) and "initial" in FORMS.get(unit, {})
        forms = FORMS.get(unit, {})
        before = before and "final" in forms
        kind = "medial" if before and after else "final" if before else "initial" if after else "isolated"
        out.append(forms.get(kind, unit))
    return "".join(reversed(out))


font = ImageFont.truetype(sys.argv[1], 56)
page = Image.new("L", (1700, 90 * len(WORDS)), 255)
draw = ImageDraw.Draw(page)
for n, word in enumerate(WORDS):
    draw.text((10, 90 * n + 66), joined(word), 0, font, anchor="ls")
page.point(lambda v: 255 if v > 128 else 0).convert("1").save(Path(__file__).parent.parent / "src/mateen/words.png", optimize=True)
