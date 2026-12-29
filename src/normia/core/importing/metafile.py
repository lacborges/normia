"""Convert Windows metafiles (WMF and EMF), the usual format of old drawings in Word, to SVG.

Covers the commands that drawing programs normally write: lines, curves, shapes, text and
bitmaps. Other drawing commands are listed in ``ignored``, so that the import can report them.
"""

from __future__ import annotations

import base64
import io
import math
import struct
from copy import copy
from dataclasses import dataclass, field
from html import escape

from PIL import Image

from normia.core.importing.symbols import CODE_PAGES, mt_extra_text, symbol_text

WIDTH = 1000  # of the SVG drawing, in its own units


class MetafileError(Exception):
    pass


@dataclass
class Drawing:
    svg: str
    ignored: set[str] = field(default_factory=set)


@dataclass
class _Pen:
    colour: str | None = "#000000"
    width: float = 0
    dash: str = ""


@dataclass
class _Brush:
    colour: str | None = "#ffffff"


@dataclass
class _Font:
    size: float = 12
    face: str = "Arial"
    bold: bool = False
    italic: bool = False
    angle: float = 0
    symbol: bool = False
    charset: int = 0

    @property
    def extra(self) -> bool:
        return self.face.casefold() == "mt extra"

    def decode(self, data: bytes) -> str:
        """The characters of a WMF text, in the character set of the font."""
        if self.symbol or self.extra:
            return data.decode("latin-1")
        return data.decode(CODE_PAGES.get(self.charset, "cp1252"), "replace")


@dataclass
class _State:
    pen: _Pen = field(default_factory=_Pen)
    brush: _Brush = field(default_factory=_Brush)
    font: _Font = field(default_factory=_Font)
    text_colour: str = "#000000"
    align: int = 0
    even_odd: bool = True
    matrix: tuple = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    window: tuple = (0, 0)
    window_size: tuple | None = None
    view: tuple = (0, 0)
    view_size: tuple | None = None
    at: tuple = (0, 0)


def _colour(value: int) -> str:
    return f"#{value & 255:02x}{value >> 8 & 255:02x}{value >> 16 & 255:02x}"


_DASHES = {1: "6 3", 2: "2 2", 3: "6 2 2 2", 4: "6 2 2 2 2 2"}


def _pen(style: int, width: float, colour: int) -> _Pen:
    kind = style & 0xF
    return _Pen(None if kind == 5 else _colour(colour), width, _DASHES.get(kind, ""))


def _multiply(a: tuple, b: tuple) -> tuple:
    """First a, then b."""
    return (
        a[0] * b[0] + a[1] * b[2],
        a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2],
        a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4],
        a[4] * b[1] + a[5] * b[3] + b[5],
    )


class _Canvas:
    """Collects SVG elements. ``frame`` is the visible part, in device units."""

    def __init__(self, frame: tuple[float, float, float, float], ratio: float | None = None):
        left, top, width, height = frame
        if not width or not height:
            raise MetafileError("the drawing has no size")
        self.left, self.top = left, top
        self.scale_x = WIDTH / width
        self.height = WIDTH * (ratio if ratio else abs(height / width))
        self.scale_y = self.height / height
        self.state = _State()
        self.saved: list[_State] = []
        self.objects: dict[int, object] = {}
        self.elements: list[str] = []
        self.ignored: set[str] = set()

    # --- coordinates ---

    def point(self, x: float, y: float) -> tuple[float, float]:
        s = self.state
        a, b, c, d, e, f = s.matrix
        x, y = a * x + c * y + e, b * x + d * y + f
        x, y = x - s.window[0], y - s.window[1]
        if s.window_size and s.view_size:
            x *= s.view_size[0] / s.window_size[0]
            y *= s.view_size[1] / s.window_size[1]
        x, y = x + s.view[0], y + s.view[1]
        return (x - self.left) * self.scale_x, (y - self.top) * self.scale_y

    def length(self, value: float) -> float:
        x0, y0 = self.point(0, 0)
        x1, y1 = self.point(value, 0)
        x2, y2 = self.point(0, value)
        return (math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x0, y2 - y0)) / 2

    def move(self, points) -> str:
        return "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in (self.point(*p) for p in points))

    # --- drawing ---

    def save(self) -> None:
        self.saved.append(copy(self.state))

    def restore(self, count: int = -1) -> None:
        position = count if count < 0 else count - 1
        if -len(self.saved) <= position < len(self.saved):
            self.state = self.saved[position]
            del self.saved[position:]

    def path(self, data: str, fill: bool, stroke: bool = True) -> None:
        pen, brush = self.state.pen, self.state.brush
        filling = brush.colour if fill and brush.colour else "none"
        attributes = f'fill="{filling}"'
        if filling != "none" and self.state.even_odd:
            attributes += ' fill-rule="evenodd"'
        if stroke and pen.colour:
            width = max(self.length(pen.width), 1.0)
            attributes += f' stroke="{pen.colour}" stroke-width="{width:.2f}"'
            attributes += ' stroke-linejoin="round" stroke-linecap="round"'
            if pen.dash:
                dash = " ".join(f"{float(d) * width:.1f}" for d in pen.dash.split())
                attributes += f' stroke-dasharray="{dash}"'
        elif filling == "none":
            return
        # Lines are drawn one by one. Joining them keeps dashes and corners as intended.
        same = f" {attributes}/>"
        if filling == "none" and self.elements and self.elements[-1].endswith(same):
            before = self.elements[-1][: -len(same) - 1]
            end = before.rpartition(" L")[2].rpartition("M")[2]
            start, separator, rest = data.removeprefix("M").partition(" L")
            joined = f"{before} L{rest}" if separator and start == end else f"{before} {data}"
            self.elements[-1] = f'{joined}"{same}'
            return
        self.elements.append(f'<path d="{data}"{same}')

    def polygon(self, *polygons) -> None:
        data = " ".join(self.move(points) + " Z" for points in polygons if points)
        if data:
            self.path(data, fill=True)

    def ellipse(self, left, top, right, bottom) -> None:
        (x1, y1), (x2, y2) = self.point(left, top), self.point(right, bottom)
        rx, ry = abs(x2 - x1) / 2, abs(y2 - y1) / 2
        x, y = min(x1, x2), (y1 + y2) / 2
        arc = f"A{rx:.2f} {ry:.2f} 0 1 0"
        self.path(f"M{x:.2f} {y:.2f} {arc} {x + 2 * rx:.2f} {y:.2f} {arc} {x:.2f} {y:.2f} Z", True)

    def text(self, text: str, x: float, y: float, advances: tuple = ()) -> None:
        """``advances`` are the distances from each character to the next one.

        Formula editors give them, and place several letters far apart with one command.
        """
        state = self.state
        font = state.font
        if state.align & 1:
            x, y = state.at
        if font.extra:
            shown = [mt_extra_text(char, self.ignored) for char in text]
        else:
            shown = [symbol_text(char, font.symbol) for char in text]
        shown = ["".join(c for c in char if c.isprintable() and c != "\ufffd") for char in shown]
        if len(advances) != len(text) or font.angle:
            advances = ()
        if advances:
            total = sum(advances)
            align = state.align & 6
            start = x - total if align == 2 else x - total / 2 if align == 6 else x
            if state.align & 1:
                state.at = (start + total if align != 2 else start, y)
            lefts = [start + sum(advances[:i]) for i in range(len(text))]
            kept = [(char, left) for char, left in zip(shown, lefts, strict=True) if char.strip()]
            if not kept:
                return
            text = "".join(char for char, _ in kept)
            xs = " ".join(f"{self.point(left, y)[0]:.2f}" for _, left in kept)
        else:
            text = "".join(shown)
            xs = ""
        if not text.strip():
            return
        face = "serif" if font.symbol or font.extra else escape(font.face)
        size = self.length(font.size)
        px, py = self.point(x, y)
        vertical = state.align & 24
        down = 0.0 if vertical == 24 else -0.2 * size if vertical == 8 else 0.9 * size
        angle = math.radians(font.angle)
        px, py = px + down * math.sin(angle), py + down * math.cos(angle)
        anchor = {2: "end", 6: "middle"}.get(state.align & 6, "start")
        x_text = f"{px:.2f}"
        if xs:
            anchor = "start"
            x_text = " ".join(f"{float(v) + down * math.sin(angle):.2f}" for v in xs.split())
        style = (' font-weight="bold"' if font.bold else "") + (
            ' font-style="italic"' if font.italic else ""
        )
        turn = f' transform="rotate({-font.angle:.1f} {px:.2f} {py:.2f})"' if font.angle else ""
        self.elements.append(
            f'<text x="{x_text}" y="{py:.2f}" font-size="{size:.2f}" text-anchor="{anchor}" '
            f'font-family="{face}" fill="{state.text_colour}"{style}{turn}>'
            f"{escape(text)}</text>"
        )

    def bitmap(self, header: bytes, bits: bytes, box: tuple) -> None:
        offset = 14 + len(header)
        start = struct.pack("<2sIHHI", b"BM", offset + len(bits), 0, 0, offset)
        try:
            image = Image.open(io.BytesIO(start + header + bits))
            output = io.BytesIO()
            image.save(output, "PNG", optimize=True)
        except (OSError, ValueError, SyntaxError):
            self.ignored.add("bitmap")
            return
        x, y, width, height = box
        (x1, y1), (x2, y2) = self.point(x, y), self.point(x + width, y + height)
        data = base64.b64encode(output.getvalue()).decode()
        self.elements.append(
            f'<image x="{min(x1, x2):.2f}" y="{min(y1, y2):.2f}" width="{abs(x2 - x1):.2f}" '
            f'height="{abs(y2 - y1):.2f}" preserveAspectRatio="none" '
            f'xlink:href="data:image/png;base64,{data}"/>'
        )

    def select(self, item: object) -> None:
        if isinstance(item, _Pen):
            self.state.pen = item
        elif isinstance(item, _Brush):
            self.state.brush = item
        elif isinstance(item, _Font):
            self.state.font = item

    def result(self) -> Drawing:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {WIDTH} {self.height:.2f}" width="{WIDTH}" '
            f'height="{self.height:.2f}">{"".join(self.elements)}</svg>'
        )
        return Drawing(svg, self.ignored)


def to_svg(data: bytes) -> Drawing:
    try:
        if data[:4] == b"\x01\0\0\0" and data[40:44] == b" EMF":
            return _read_emf(data)
        return _read_wmf(data)
    except (struct.error, IndexError, ZeroDivisionError, OverflowError) as error:
        raise MetafileError("the drawing is damaged") from error


# --- WMF ---------------------------------------------------------------------------------

# Commands without a visible effect here.
_WMF_SILENT = {
    0x0102, 0x0103, 0x0104, 0x0105, 0x0107, 0x0108, 0x0035, 0x0037, 0x0139, 0x0201, 0x0231,
    0x0234, 0x0416, 0x012C, 0x0626, 0x0149, 0x0220, 0x0211,
}  # fmt: skip


def _read_wmf(data: bytes) -> Drawing:
    at, ratio, frame = 0, None, None
    if data[:4] == b"\xd7\xcd\xc6\x9a":
        left, top, right, bottom = struct.unpack_from("<4h", data, 6)
        if right != left:
            ratio = abs((bottom - top) / (right - left))
            frame = (left, top, right - left, bottom - top)
        at = 22
    at += struct.unpack_from("<H", data, at + 2)[0] * 2

    records = []
    while at + 6 <= len(data):
        size, function = struct.unpack_from("<IH", data, at)
        if function == 0 or size < 3:
            break
        records.append((function, data[at + 6 : at + size * 2]))
        at += size * 2

    origin, extent = (0, 0), None
    for function, body in records:
        if function == 0x020B:
            origin = struct.unpack_from("<2h", body)[::-1]
        elif function == 0x020C:
            extent = struct.unpack_from("<2h", body)[::-1]
            break
    if extent:
        frame = (*origin, *extent)
    if frame is None:
        raise MetafileError("the drawing has no size")
    canvas = _Canvas(frame, ratio)
    for function, body in records:
        _play_wmf(canvas, function, body)
    return canvas.result()


def _wmf_points(body: bytes, at: int, count: int) -> list[tuple]:
    numbers = struct.unpack_from(f"<{2 * count}h", body, at)
    return list(zip(numbers[::2], numbers[1::2], strict=True))


def _play_wmf(canvas: _Canvas, function: int, body: bytes) -> None:
    state = canvas.state

    def shorts(count: int, at: int = 0) -> tuple:
        return struct.unpack_from(f"<{count}h", body, at)

    def add(item: object) -> None:
        slot = 0
        while slot in canvas.objects:
            slot += 1
        canvas.objects[slot] = item

    match function:
        case 0x020B | 0x020C:  # window: used for the frame already
            pass
        case 0x0106:
            state.even_odd = shorts(1)[0] == 1
        case 0x001E:
            canvas.save()
        case 0x0127:
            canvas.restore(shorts(1)[0])
        case 0x0209:
            state.text_colour = _colour(struct.unpack_from("<I", body)[0])
        case 0x012E:
            state.align = struct.unpack_from("<H", body)[0]
        case 0x0214:
            state.at = shorts(2)[::-1]
        case 0x0213:
            end = shorts(2)[::-1]
            canvas.path(canvas.move([state.at, end]), fill=False)
            state.at = end
        case 0x0325:
            canvas.path(canvas.move(_wmf_points(body, 2, shorts(1)[0])), fill=False)
        case 0x0324:
            canvas.polygon(_wmf_points(body, 2, shorts(1)[0]))
        case 0x0538:
            number = shorts(1)[0]
            counts = struct.unpack_from(f"<{number}H", body, 2)
            at, polygons = 2 + 2 * number, []
            for count in counts:
                polygons.append(_wmf_points(body, at, count))
                at += 4 * count
            canvas.polygon(*polygons)
        case 0x041B:
            bottom, right, top, left = shorts(4)
            canvas.polygon([(left, top), (right, top), (right, bottom), (left, bottom)])
        case 0x0418:
            bottom, right, top, left = shorts(4)
            canvas.ellipse(left, top, right, bottom)
        case 0x02FA:
            style, width, _, colour = struct.unpack_from("<HhhI", body)
            add(_pen(style, width, colour))
        case 0x02FC:
            style, colour = struct.unpack_from("<HI", body)
            add(_Brush(None if style == 1 else _colour(colour)))
        case 0x02FB:
            height, _, escapement, _, weight = shorts(5)
            face = body[18:].split(b"\0")[0].decode("cp1252", "replace")
            symbol = face.casefold() == "symbol"
            angle = escapement / 10
            add(_Font(abs(height), face, weight >= 600, bool(body[10]), angle, symbol, body[13]))
        case 0x00F7 | 0x01F9 | 0x0142 | 0x06FF:  # objects that are not drawn with
            add(None)
        case 0x012D:
            canvas.select(canvas.objects.get(shorts(1)[0]))
        case 0x01F0:
            canvas.objects.pop(shorts(1)[0], None)
        case 0x0521:
            count = shorts(1)[0]
            y, x = shorts(2, 2 + count + count % 2)
            canvas.text(state.font.decode(body[2 : 2 + count]), x, y)
        case 0x0A32:
            y, x, count, options = shorts(4)
            start = 16 if options & 6 else 8
            after = start + count + count % 2
            advances = shorts(count, after) if len(body) >= after + 2 * count else ()
            canvas.text(state.font.decode(body[start : start + count]), x, y, advances)
        case _ if function not in _WMF_SILENT:
            canvas.ignored.add(f"command {function:#06x}")


# --- EMF ---------------------------------------------------------------------------------

_EMF_SILENT = {
    1, 13, 14, 16, 17, 18, 20, 21, 23, 25, 26, 28, 29, 30, 48, 49, 50, 51, 52, 57, 58, 65, 66,
    67, 68, 70, 75, 98, 115,
}  # fmt: skip
_STOCK = {
    0: _Brush("#ffffff"), 1: _Brush("#c0c0c0"), 2: _Brush("#808080"), 3: _Brush("#404040"),
    4: _Brush("#000000"), 5: _Brush(None), 6: _Pen("#ffffff"), 7: _Pen("#000000"), 8: _Pen(None),
}  # fmt: skip


def _read_emf(data: bytes) -> Drawing:
    frame = struct.unpack_from("<4i", data, 24)  # in 0.01 mm
    device = struct.unpack_from("<2i", data, 72)
    millimetres = struct.unpack_from("<2i", data, 80)
    x, y = (device[i] / millimetres[i] / 100 for i in (0, 1))
    canvas = _Canvas(
        (frame[0] * x, frame[1] * y, (frame[2] - frame[0]) * x, (frame[3] - frame[1]) * y),
        abs((frame[3] - frame[1]) / (frame[2] - frame[0])),
    )
    player = _EmfPlayer(canvas)
    at = 0
    while at + 8 <= len(data):
        kind, size = struct.unpack_from("<II", data, at)
        if size < 8 or kind == 14:
            break
        player.play(kind, data[at : at + size])
        at += size
    return canvas.result()


class _EmfPlayer:
    def __init__(self, canvas: _Canvas):
        self.canvas = canvas
        self.open_path: list[str] | None = None
        self.path = ""

    def _draw(self, data: str, fill: bool) -> None:
        if self.open_path is not None:
            self.open_path.append(data)
        else:
            self.canvas.path(data, fill)

    def _continue(self, data: str, end: tuple) -> None:
        """Go on from the current position."""
        if self.open_path:
            self.open_path.append(data)
        else:
            self._draw(f"{self.canvas.move([self.canvas.state.at])} {data}", fill=False)
        self.canvas.state.at = end

    def _curve(self, points: list[tuple]) -> str:
        return "C" + " ".join(
            f"{x:.2f} {y:.2f}" for x, y in (self.canvas.point(*p) for p in points)
        )

    def play(self, kind: int, record: bytes) -> None:
        canvas, state = self.canvas, self.canvas.state

        def ints(count: int, at: int = 8) -> tuple:
            return struct.unpack_from(f"<{count}i", record, at)

        def points(at: int, count: int, short: bool) -> list[tuple]:
            numbers = struct.unpack_from(f"<{2 * count}{'h' if short else 'i'}", record, at)
            return list(zip(numbers[::2], numbers[1::2], strict=True))

        short = 85 <= kind <= 91
        match kind:
            case 9:
                state.window_size = ints(2)
            case 10:
                state.window = ints(2)
            case 11:
                state.view_size = ints(2)
            case 12:
                state.view = ints(2)
            case 19:
                state.even_odd = ints(1)[0] == 1
            case 22:
                state.align = ints(1)[0]
            case 24:
                state.text_colour = _colour(ints(1)[0])
            case 33:
                canvas.save()
            case 34:
                canvas.restore(ints(1)[0])
            case 35:
                state.matrix = struct.unpack_from("<6f", record, 8)
            case 36:
                matrix = struct.unpack_from("<6f", record, 8)
                mode = ints(1, 32)[0]
                state.matrix = {
                    1: (1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
                    2: _multiply(matrix, state.matrix),
                    3: _multiply(state.matrix, matrix),
                }.get(mode, matrix)
            case 37:
                handle = ints(1)[0] & 0xFFFFFFFF
                stock = _STOCK.get(handle & 0x7FFFFFFF) if handle & 0x80000000 else None
                canvas.select(stock or canvas.objects.get(handle))
            case 40:
                canvas.objects.pop(ints(1)[0], None)
            case 38:
                handle, style, width, _, colour = ints(5)
                canvas.objects[handle] = _pen(style, width, colour)
            case 95:
                handle = ints(1)[0]
                style, width, brush, colour = struct.unpack_from("<4I", record, 28)
                geometric = style & 0x10000
                pen = _pen(style, width if geometric else 0, colour)
                canvas.objects[handle] = _Pen(None) if brush == 1 else pen
            case 39:
                handle, style, colour = ints(3)
                canvas.objects[handle] = _Brush(None if style == 1 else _colour(colour))
            case 93 | 94:  # brush made of a small picture: drawn in grey
                canvas.objects[ints(1)[0]] = _Brush("#c0c0c0")
            case 82:
                handle, height, _, escapement, _, weight = ints(6)
                face = record[40:104].decode("utf-16-le", "replace").split("\0")[0]
                symbol = face.casefold() == "symbol"
                italic = bool(record[32])
                font = _Font(abs(height), face, weight >= 600, italic, escapement / 10, symbol)
                canvas.objects[handle] = font
            case 27:
                state.at = ints(2)
                if self.open_path is not None:
                    self.open_path.append(canvas.move([state.at]))
            case 54:
                end = ints(2)
                self._continue("L" + canvas.move([end])[1:], end)
            case 59:
                self.open_path = []
            case 60:
                self.path, self.open_path = " ".join(self.open_path or []), None
            case 61:
                if self.open_path is not None:
                    self.open_path.append("Z")
            case 62 | 63 | 64:
                if self.path:
                    canvas.path(self.path, fill=kind != 64, stroke=kind != 62)
                self.path = ""
            case 3 | 4 | 86 | 87:
                found = points(28, ints(1, 24)[0], short)
                if found:
                    closed = kind in (3, 86)
                    self._draw(canvas.move(found) + (" Z" if closed else ""), fill=closed)
            case 2 | 85:
                found = points(28, ints(1, 24)[0], short)
                self._draw(f"{canvas.move(found[:1])} {self._curve(found[1:])}", fill=False)
            case 5 | 88:
                found = points(28, ints(1, 24)[0], short)
                self._continue(self._curve(found), found[-1])
            case 6 | 89:
                found = points(28, ints(1, 24)[0], short)
                self._continue("L" + canvas.move(found)[1:], found[-1])
            case 7 | 8 | 90 | 91:
                number, total = ints(2, 24)
                counts = ints(number, 32)
                everything = points(32 + 4 * number, total, short)
                closed, parts, start = kind in (8, 91), [], 0
                for count in counts:
                    part = canvas.move(everything[start : start + count])
                    parts.append(part + (" Z" if closed else ""))
                    start += count
                self._draw(" ".join(parts), fill=closed)
            case 42:
                canvas.ellipse(*ints(4))
            case 43:
                left, top, right, bottom = ints(4)
                canvas.polygon([(left, top), (right, top), (right, bottom), (left, bottom)])
            case 84:
                x, y, count, offset, options = ints(5, 36)
                if options & 0x10:
                    canvas.ignored.add("text stored as glyphs")
                    return
                text = record[offset : offset + 2 * count].decode("utf-16-le", "replace")
                spacing = ints(1, 72)[0]
                advances = ints(count, spacing) if spacing and not options & 0x2000 else ()
                canvas.text(text, x, y, advances)
            case 81:
                x, y = ints(2, 24)
                header_at, header_size, bits_at, bits_size = ints(4, 48)
                width, height = ints(2, 72)
                header = record[header_at : header_at + header_size]
                bits = record[bits_at : bits_at + bits_size]
                canvas.bitmap(header, bits, (x, y, width, height))
            case 76 | 77:
                # Without a picture this only fills an area, usually with white.
                if ints(1, 92 if kind == 76 else 92)[0]:
                    canvas.ignored.add("bitmap")
            case _ if kind not in _EMF_SILENT:
                canvas.ignored.add(f"command {kind}")
