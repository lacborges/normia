"""Turn picture files into the formats normia stores: PNG, JPEG and SVG."""

from __future__ import annotations

import base64
import io
import re

from PIL import Image

from normia.core.importing.metafile import MetafileError, to_svg
from normia.core.models import Picture
from normia.core.pictures import PictureError

LARGEST = 2400  # pixels, enough to print a full page


def convert_picture(data: bytes, crop: tuple = (), width: int = 0) -> tuple[Picture, str]:
    """``crop`` are the parts cut off at the left, top, right and bottom, from 0 to 1.

    Returns the picture and a message if it may be incomplete. What is cut off is really
    removed, so that nothing hidden stays in the document.
    """
    crop = tuple(min(max(side, 0.0), 1.0) for side in crop) or (0.0, 0.0, 0.0, 0.0)
    if crop[0] + crop[2] >= 1 or crop[1] + crop[3] >= 1:
        raise PictureError("its cropping is wrong")
    if _is_metafile(data):
        try:
            drawing = to_svg(data)
        except MetafileError as error:
            raise PictureError(str(error)) from error
        svg = _crop_svg(drawing.svg, crop).encode()
        message = "a drawing may be incomplete, compare it with the source"
        return _picture("image/svg+xml", svg, width), message if drawing.ignored else ""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise PictureError("unknown format") from error
    kind = image.format
    if not any(crop) and max(image.size) <= LARGEST and kind in ("PNG", "JPEG"):
        return _picture(f"image/{kind.lower()}", data, width or image.width), ""
    w, h = image.size
    box = (crop[0] * w, crop[1] * h, (1 - crop[2]) * w, (1 - crop[3]) * h)
    image = image.crop(tuple(round(side) for side in box))
    image.thumbnail((LARGEST, LARGEST))
    output = io.BytesIO()
    if kind == "JPEG":
        image.convert("L" if image.mode == "L" else "RGB").save(output, "JPEG", quality=90)
    else:
        image.save(output, "PNG", optimize=True)
        kind = "PNG"
    return _picture(f"image/{kind.lower()}", output.getvalue(), width or image.width), ""


def _is_metafile(data: bytes) -> bool:
    return (
        data[:4] == b"\xd7\xcd\xc6\x9a"
        or data[:4] in (b"\x01\0\x09\0", b"\x02\0\x09\0")
        or (data[:4] == b"\x01\0\0\0" and data[40:44] == b" EMF")
    )


def _picture(media_type: str, data: bytes, width: int) -> Picture:
    return Picture(media_type=media_type, data=base64.b64encode(data).decode(), width=width)


def _crop_svg(svg: str, crop: tuple) -> str:
    if not any(crop):
        return svg
    size = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)" width="[\d.]+" height="[\d.]+"', svg)
    w, h = float(size[1]), float(size[2])
    x, y = crop[0] * w, crop[1] * h
    w, h = w * (1 - crop[0] - crop[2]), h * (1 - crop[1] - crop[3])
    view = f'viewBox="{x:.2f} {y:.2f} {w:.2f} {h:.2f}" width="{w:.2f}" height="{h:.2f}"'
    return svg[: size.start()] + view + svg[size.end() :]
