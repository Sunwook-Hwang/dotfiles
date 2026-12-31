#!/usr/bin/env python3
"""Verify check_figure.py. Needs matplotlib: uv run --no-project --with matplotlib python run_figure_tests.py"""

import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "skills" / "confluence-report" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_figure  # noqa: E402  (selects the Agg backend, so it comes before pyplot)
import matplotlib.pyplot as plt  # noqa: E402

WHITE = dict(facecolor="white", edgecolor="none", pad=1.5)


def box(ax, **style):
    ax.add_patch(plt.Rectangle((0.2, 0.2), 0.6, 0.6, edgecolor="black", **{"facecolor": "white", **style}))


def arrow(ax, text=""):
    ax.annotate(text, xy=(0.5, 0.2), xytext=(0.5, 0.7), ha="center", arrowprops=dict(arrowstyle="->"))


# name, drawing, words expected in the one problem reported (None = readable)
CASES = [
    ("text inside a box", lambda ax: (box(ax), ax.text(0.5, 0.5, "a", ha="center")), None),
    ("white on dark", lambda ax: (box(ax, facecolor="0.3"), ax.text(0.5, 0.5, "a", color="white")), None),
    ("hatch with a white backing", lambda ax: (box(ax, hatch="//"), ax.text(0.5, 0.5, "a", bbox=WHITE)), None),
    ("text at the tail of its own arrow", lambda ax: arrow(ax, "start"), None),
    ("rotated neighbours", lambda ax: [ax.text(x, 0.5, "a long label", rotation=45) for x in (0.2, 0.4)], None),
    ("arrow hidden behind the box", lambda ax: (ax.annotate("", xy=(0.5, 0), xytext=(0.5, 1), arrowprops=dict(arrowstyle="->"), zorder=0),
                                                box(ax, zorder=2), ax.text(0.5, 0.5, "a", ha="center")), None),
    ("text below and left of a filled arrow", lambda ax: (ax.annotate("", xy=(0.9, 0.9), xytext=(0.6, 0.9), arrowprops=dict(arrowstyle="-|>")),
                                                          ax.text(0.45, 0.45, "a label", ha="center", va="center")), None),
    ("black on dark", lambda ax: (box(ax, facecolor="0.3"), ax.text(0.5, 0.5, "a")), "hard to tell"),
    ("text on a hatch", lambda ax: (box(ax, hatch="//"), ax.text(0.5, 0.5, "a")), "lies on a hatch"),
    ("text on a hatched bar", lambda ax: (ax.broken_barh([(0.1, 0.8)], (0.2, 0.6), facecolor="white", hatch="xx"),
                                          ax.text(0.5, 0.5, "a")), "lies on a hatch"),
    ("text across a box edge", lambda ax: (box(ax), ax.text(0.8, 0.5, "label", ha="center")), "crossed by the edge of a box"),
    ("text on a line", lambda ax: (ax.plot([0, 1], [0.5, 0.5]), ax.text(0.5, 0.5, "a", va="center")), "crossed by a line"),
    ("text on an arrow", lambda ax: (arrow(ax), ax.text(0.5, 0.45, "yes", ha="center", va="center")), "crossed by an arrow"),
    ("text on text", lambda ax: (ax.text(0.5, 0.5, "one"), ax.text(0.51, 0.5, "two")), "touches 'two'"),
    ("small text", lambda ax: ax.text(0.5, 0.5, "a", fontsize=4), "px tall"),
    ("cut off", lambda ax: ax.text(0.9, 0.5, "a label that runs out of the page"), "cut off"),
]

failures = []
for name, draw, expected in CASES:
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.axis("off")
    draw(ax)
    check_figure.problems.clear()
    check_figure.check(fig, "f.png", tight=False)
    found = [what for _, what in check_figure.problems]
    if (found != []) if expected is None else (len(found) != 1 or expected not in found[0]):
        failures.append(f"{name}: expected {expected}, got {found}")
    plt.close(fig)

# The validator finds the script beside an attached PNG, reports its problems and leaves the PNG alone
with tempfile.TemporaryDirectory() as tmp:
    report, png = Path(tmp) / "r.xhtml", Path(tmp) / "f.png"
    png.write_bytes(b"as drawn")
    (Path(tmp) / "f.py").write_text("import matplotlib.pyplot as plt\nplt.figure().text(0.5, 0.5, 'tiny', fontsize=3)\nplt.savefig('f.png')\n")
    report.write_text('<p><ac:image><ri:attachment ri:filename="f.png"/></ac:image></p>', encoding="utf-8")
    said = subprocess.run([sys.executable, str(SCRIPTS / "validate_xhtml.py"), str(report)], capture_output=True, text=True).stderr
    if "'tiny'" not in said or png.read_bytes() != b"as drawn":
        failures.append(f"validator on a figure: {said!r}")

if failures:
    print("FAIL:\n  " + "\n  ".join(failures), file=sys.stderr)
    sys.exit(1)
print(f"OK: check_figure tests ({len(CASES)} cases and the validator)")
