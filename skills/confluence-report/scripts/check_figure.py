#!/usr/bin/env python3
"""Run a matplotlib figure script without saving and name every text a reader could not read.

validate_xhtml.py calls this for each figure of a report. Usage: python check_figure.py <name>.py
"""
import math
import os
import runpy
import sys
import warnings
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
import matplotlib.colors as mcolors
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch
from matplotlib.path import Path as Path2D
from matplotlib.text import Text
from matplotlib.transforms import Affine2D, Bbox

PAGE_PX = 720  # width of the figure on the Confluence page
MIN_TEXT_PX = 9
MIN_CONTRAST = 4.5
problems = {}  # what is wrong -> the texts it is wrong for


def luminance(color):
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in mcolors.to_rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Label:
    """A drawn text as its own unrotated box plus the rotation about its centre."""

    def __init__(self, text, renderer):
        self.text, self.name = text, " ".join(text.get_text().split())
        angle, around = text.get_rotation(), text.get_window_extent(renderer)
        text.set_rotation(0)
        flat = text.get_window_extent(renderer)
        text.set_rotation(angle)
        cx, cy = (around.x0 + around.x1) / 2, (around.y0 + around.y1) / 2
        w, h = max(flat.width / 2 - 2, 1), max(flat.height / 2 - 2, 1)
        self.around, self.center = around, (cx, cy)
        self.box = Bbox([[cx - w, cy - h], [cx + w, cy + h]])
        self.unrotate = Affine2D().rotate_deg_around(cx, cy, -angle)
        self.corners = self.unrotate.inverted().transform(self.box.corners())

    def overlaps(self, other):
        side_by_side = abs(self.center[1] - other.center[1]) < self.box.height / 2
        gap = 8 if side_by_side else 0  # neighbours on one row need a visible gap
        for a in (self, other):
            for axis in ((1, 0), (0, 1)):
                pa = a.unrotate.transform(self.corners) @ axis
                pb = a.unrotate.transform(other.corners) @ axis
                if pa.max() + gap <= pb.min() or pb.max() + gap <= pa.min():
                    return False
        return True

    def crossed_by(self, path):
        # One outline at a time: intersects_bbox also joins separate parts, such as an arrow's shaft and head
        parts = self.unrotate.transform_path(path).to_polygons(closed_only=False)
        return any(Path2D(part).intersects_bbox(self.box, filled=False) for part in parts)


def kind_of(artist):
    return "an arrow" if isinstance(artist, FancyArrowPatch) else "a line" if isinstance(artist, Line2D) else "the edge of a box"


def shapes(fig):
    """Yield (artist, display path, fill colour or None) for everything drawn except axes, ticks and grids."""
    for ax in fig.axes:
        for p in [*ax.patches, *(t.arrow_patch for t in ax.texts if getattr(t, "arrow_patch", None))]:
            if p.get_visible():
                solid = p.get_fill() and p.get_facecolor()[3] > 0.5 and not isinstance(p, FancyArrowPatch)
                fill = p.get_facecolor() if solid else None
                yield p, p.get_transform().transform_path(p.get_path()), fill
        for line in ax.lines:
            if line.get_visible() and line.get_linestyle() != "None":
                yield line, line.get_transform().transform_path(line.get_path()), None
        for c in ax.collections:
            if c.get_visible() and len(c.get_offsets()) <= 1:
                fills = c.get_facecolor()
                for i, path in enumerate(c.get_paths()):
                    fill = fills[i % len(fills)] if len(fills) and fills[i % len(fills)][3] > 0.5 else None
                    yield c, c.get_transform().transform_path(path), fill


def check(fig, name, tight):
    drawn, draw = [], Text.draw

    def record(self, renderer, *args, **kwargs):
        if self.get_visible() and self.get_text().strip():
            drawn.append(self)
        return draw(self, renderer, *args, **kwargs)

    Text.draw = record
    try:
        fig.canvas.draw()
    finally:
        Text.draw = draw
    labels = [Label(t, fig.canvas.get_renderer()) for t in dict.fromkeys(drawn)]
    drawings = sorted(shapes(fig), key=lambda s: s[0].get_zorder())[::-1]

    def report(label, what):
        problems.setdefault((name, what), []).append(f"'{label.name}'")

    for i, label in enumerate(labels):
        text, own = label.text, label.text.get_bbox_patch()
        px = text.get_fontsize() / 72 * PAGE_PX / fig.get_figwidth()
        if px < MIN_TEXT_PX:
            report(label, f"is {px:.1f} px tall on the page, make it at least {MIN_TEXT_PX}: larger font or narrower figure")
        if not tight and not (fig.bbox.x0 <= label.around.x0 and label.around.x1 <= fig.bbox.x1
                              and fig.bbox.y0 <= label.around.y0 and label.around.y1 <= fig.bbox.y1):
            report(label, "is cut off at the edge of the figure")
        for other in labels[i + 1:]:
            if label.overlaps(other):
                report(label, f"touches '{other.name}', move them apart")
        under = text.axes.get_facecolor() if text.axes else fig.get_facecolor()
        if own is not None and own.get_facecolor()[3] > 0.9:
            under = own.get_facecolor()
        else:
            for artist, path, fill in drawings:  # from the top down, until something hides the rest
                if artist is getattr(text, "arrow_patch", None):
                    continue
                if label.crossed_by(path):
                    report(label, f"is crossed by {kind_of(artist)}, move it clear")
                    break
                if fill is not None and path.contains_point(label.center):
                    under = fill
                    if artist.get_hatch():
                        report(label, "lies on a hatch, give it bbox=dict(facecolor='white', edgecolor='none', pad=1.5)")
                    break
        if contrast(text.get_color(), under) < MIN_CONTRAST:
            report(label, "is hard to tell from its background, use white text on dark and black on light")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    script = Path(sys.argv[1]).resolve()
    os.chdir(script.parent)
    sys.path.insert(0, str(script.parent))
    saved = []

    def savefig(fig, fname, *args, **kwargs):
        saved.append(str(fname))
        check(fig, Path(str(fname)).name, kwargs.get("bbox_inches") == "tight")

    Figure.savefig = savefig
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        runpy.run_path(str(script), run_name="__main__")
    for w in caught:
        if "missing from" in str(w.message):
            problems[script.name, str(w.message)] = ["a character"]
    if not saved:
        problems[script.name, "saved no figure"] = ["the script"]
    for (name, what), texts in problems.items():
        print(f"WARN: {name}: {', '.join(dict.fromkeys(texts))} {what}")


if __name__ == "__main__":
    main()
