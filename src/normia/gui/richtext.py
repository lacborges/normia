"""Shows texts with formulas and pictures."""

from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QImage,
    QPainter,
    QPalette,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextOption,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QTextBrowser

from normia.core.formulas import FormulaError, draw_formula
from normia.core.markup import DISPLAY, FORMULA, formula_of, node_html
from normia.core.models import Picture, Standard
from normia.core.outline import Entry
from normia.core.pictures import picture_bytes
from normia.gui.theme import colour as theme_colour

PICTURE = "picture:"


def _canvas(width: float, height: float, sharpness: int) -> QImage:
    """``sharpness`` is the number of points of the screen for one unit of width."""
    size = (max(1, math.ceil(width * sharpness)), max(1, math.ceil(height * sharpness)))
    image = QImage(*size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    return image


@lru_cache(maxsize=2000)
def _formula_image(
    latex: str, display: bool, size: float, colour: str, font_descent: float, sharpness: int
) -> tuple[QImage, float, float, bool]:
    """Image, width, height, and whether the line of text is at the middle of the image.

    Qt can put an image on the line of text in two ways only: the image goes below the line
    as far as the letters do, or half of it does. The image gets an empty margin to fit.
    """
    drawn = draw_formula(latex, size, colour, display)
    above, below = drawn.height - drawn.descent, drawn.descent
    middle = not display and below > font_descent
    if middle:
        top = bottom = max(above, below)
    else:
        top, bottom = above, below if display else font_descent
    image = _canvas(drawn.width, top + bottom, sharpness)
    painter = QPainter(image)
    area = QRectF(0, (top - above) * sharpness, drawn.width * sharpness, drawn.height * sharpness)
    QSvgRenderer(QByteArray(drawn.svg.encode())).render(painter, area)
    painter.end()
    return image, image.width() / sharpness, image.height() / sharpness, middle


def picture_image(picture: Picture, width: int, sharpness: int = 1) -> QImage:
    data = picture_bytes(picture)
    if picture.media_type != "image/svg+xml":
        image = QImage.fromData(data)
        wanted = width * sharpness
        if image.width() > wanted > 0:
            smooth = Qt.TransformationMode.SmoothTransformation
            image = image.scaledToWidth(wanted, smooth)
        return image
    renderer = QSvgRenderer(QByteArray(data))
    box = renderer.viewBoxF()
    if not renderer.isValid() or box.isEmpty():
        return QImage()
    image = _canvas(width, width * box.height() / box.width(), sharpness)
    image.fill(Qt.GlobalColor.white)  # the drawings are made for white paper
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    return image


def picture_png(picture: Picture) -> bytes:
    """For Word reports, which cannot contain SVG drawings."""
    image = picture_image(picture, picture.width or 400, sharpness=3)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return data.data()


class RichText(QTextBrowser):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.pictures: dict[str, Picture] = {}
        self.setWordWrapMode(QTextOption.WrapMode.WordWrap)

    def _sharpness(self) -> int:
        return max(1, math.ceil(self.devicePixelRatioF()))

    def widest(self) -> int:
        """The width available for a picture."""
        return max(self.viewport().width() - 30, 150)

    def show_html(self, html: str, pictures: dict[str, Picture]) -> None:
        self.pictures = pictures
        self.setHtml(html)
        self._align_formulas()

    def _formula(self, address: str) -> tuple[QImage, float, float, bool]:
        latex, display, own_colour = formula_of(address)
        metrics = QFontMetricsF(self.font())
        colour = own_colour or self.palette().color(QPalette.ColorRole.Text).name()
        size = metrics.height() * 0.8 * (1.1 if display else 1.0)
        sharpness = self._sharpness()
        try:
            return _formula_image(latex, display, size, colour, metrics.descent(), sharpness)
        except FormulaError:
            # Show the source in red instead of hiding a mistake.
            width = metrics.horizontalAdvance(latex) + 4
            image = _canvas(width, metrics.height(), sharpness)
            image.setDevicePixelRatio(sharpness)
            painter = QPainter(image)
            painter.setFont(self.font())
            painter.setPen(QColor(theme_colour("warning")))
            painter.drawText(QRectF(2, 0, width, metrics.height()), latex)
            painter.end()
            image.setDevicePixelRatio(1)
            return image, width, metrics.height(), False

    def loadResource(self, kind: int, url: QUrl):
        address = url.toString(QUrl.ComponentFormattingOption.FullyEncoded)
        if kind == QTextDocument.ResourceType.ImageResource.value:
            if address.startswith((FORMULA, DISPLAY)):
                return self._formula(address)[0]
            if address.startswith(PICTURE):
                picture = self.pictures.get(address.removeprefix(PICTURE))
                if picture is not None:
                    width = min(picture.width or 400, self.widest())
                    return picture_image(picture, width, self._sharpness())
        return super().loadResource(kind, url)

    def _align_formulas(self) -> None:
        document = self.document()
        cursor = QTextCursor(document)
        block = document.begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                form = fragment.charFormat()
                if form.isImageFormat():
                    form = form.toImageFormat()
                    if form.name().startswith((FORMULA, DISPLAY)):
                        _, width, height, middle = self._formula(form.name())
                        form.setWidth(width)
                        form.setHeight(height)
                        place = QTextCharFormat.VerticalAlignment
                        form.setVerticalAlignment(
                            place.AlignMiddle if middle else place.AlignBaseline
                        )
                        # Equal formulas side by side share one fragment.
                        cursor.setPosition(fragment.position())
                        end = fragment.position() + fragment.length()
                        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                        cursor.setCharFormat(form)
                        iterator = block.begin()
                        while not iterator.atEnd() and iterator.fragment().position() < end:
                            iterator += 1
                        continue
                iterator += 1
            block = block.next()


class Preview(RichText):
    """The selected paragraph or clause as it reads in print."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._entry: Entry | None = None
        self._shown_width = 0
        self._resized = QTimer(self, singleShot=True, interval=200)
        self._resized.timeout.connect(self._fit)

    def show_entry(self, standard: Standard, entry: Entry | None) -> None:
        self._standard, self._entry = standard, entry
        if self.isVisible():
            self.refresh()
            self.verticalScrollBar().setValue(0)

    def refresh(self) -> None:
        position = self.verticalScrollBar().value()
        self._shown_width = self.widest()
        html = ""
        if self._entry is not None:
            html = node_html(self._entry.node, self._standard.pictures, self._shown_width)
        self.show_html(html or "<p></p>", self._standard.pictures)
        self.verticalScrollBar().setValue(position)

    def _fit(self) -> None:
        if self.isVisible() and self.widest() != self._shown_width:
            self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resized.start()
