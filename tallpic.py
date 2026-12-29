"""Long pictures in reports (1.6.0): cut into pieces that fit a page.

A scrolling snip can be fifteen screens high. Word cuts off what does not fit
on the page and a PDF runs a line of text across the break, so both, and
SysReptor, get it as several pictures one after the other. Each cut is made
where nothing is drawn, between two lines of text, when there is such a place.
"""

from __future__ import annotations

LOOK_BACK = 0.2         # of a piece: how far up from its end a calm place is looked for


def cuts(image, most: int) -> list[tuple[int, int]]:
    """(top, bottom) of each piece of a Pillow picture, none higher than `most`."""
    height = image.height
    if height <= most or most < 50:
        return [(0, height)]
    import numpy as np

    grey = np.asarray(image.convert("L"))
    calm = (grey.max(axis=1).astype(int) - grey.min(axis=1)) < 12
    out, top = [], 0
    while height - top > most:
        end = top + most
        first = end - int(most * LOOK_BACK)
        places = np.flatnonzero(calm[first:end])
        if len(places):
            end = first + int(places[-1]) + 1
        out.append((top, end))
        top = end
    out.append((top, height))
    return out


def pieces(image, most: int) -> list:
    """The picture itself, or its pieces from the top down."""
    found = cuts(image, most)
    if len(found) == 1:
        return [image]
    return [image.crop((0, top, image.width, bottom)) for top, bottom in found]
