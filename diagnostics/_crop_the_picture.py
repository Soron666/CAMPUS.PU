"""A close look at one part of PUPA.

The whole cat can look right while one part of her does not: a paw in
the colour of the face, lying over the eye, is a face.  So this crops
one region out of a photograph and makes it big enough to argue with.

Usage:
    python diagnostics/_crop_the_picture.py <picture> <left> <top> <right> <bottom> [out]
"""

from __future__ import annotations

import pathlib
import sys

from PIL import Image


def main() -> int:
    args = sys.argv[1:]
    if len(args) < 5:
        print(__doc__)
        return 2
    picture = pathlib.Path(args[0])
    left, top, right, bottom = (float(value) for value in args[1:5])
    out = pathlib.Path(args[5]) if len(args) > 5 else picture.with_name(
        picture.stem + "-crop.png"
    )

    image = Image.open(picture)
    width, height = image.size
    box = (
        int(left * width),
        int(top * height),
        int(right * width),
        int(bottom * height),
    )
    crop = image.crop(box)
    # Big enough to see an edge of one pixel.
    crop = crop.resize((crop.width * 4, crop.height * 4), Image.LANCZOS)
    crop.save(out)
    print(f"the picture is {width}x{height}")
    print("wrote", out, f"({crop.width}x{crop.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
