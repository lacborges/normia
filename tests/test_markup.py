import base64
import io
import struct

import pytest
from PIL import Image

from normia.core import storage
from normia.core.formulas import FormulaError, draw_formula
from normia.core.importing.metafile import MetafileError, to_svg
from normia.core.importing.pictures import convert_picture
from normia.core.markup import formula_of, inline_html, node_html, plain_text, to_html
from normia.core.models import Article, Picture, Section, Standard
from normia.core.pictures import PictureError, add_picture, picture_bytes, picture_link


def png(width=40, height=20, kind="PNG"):
    image = Image.new("RGB", (width, height), "white")
    image.paste("black", (0, 0, width // 2, height))
    output = io.BytesIO()
    image.save(output, kind)
    return output.getvalue()


# --- texts -------------------------------------------------------------------------------


def test_simple_formulas_are_text():
    assert inline_html("at $T_{Ed}$ < 5") == "at <i>T</i><sub>Ed</sub> &lt; 5"
    assert inline_html("$10^{-4}$/s") == "10<sup>-4</sup>/s"


def test_other_formulas_are_images_with_their_source():
    html = inline_html(r"$\frac{a}{b}$")
    address = html.split('"')[1]
    assert formula_of(address) == (r"\frac{a}{b}", False, "")
    address = to_html(r"$$\frac{a}{b}$$ (2.1)").split('src="')[1].split('"')[0]
    assert formula_of(address) == (r"\frac{a}{b}", True, "")


def test_changed_formulas_have_a_colour():
    address = inline_html(r"$\frac{a}{b}$", colour="#1b7a34").split('"')[1]
    assert formula_of(address) == (r"\frac{a}{b}", False, "#1b7a34")


def test_html_in_a_text_is_shown_and_not_executed():
    assert "<script>" not in to_html("<script>x</script>\n\n| <b>a | $<i>$ |")


def test_a_single_dollar_stays():
    assert inline_html("costs 5 $ today") == "costs 5 $ today"


def test_blocks():
    html = to_html("First\nline\n\n- one\n- two\n\nLast")
    assert html == "<p>First<br>line</p><ul><li>one</li><li>two</li></ul><p>Last</p>"


def test_merged_cells():
    html = to_html("| a || b |\n| --- | --- | --- |\n| c | d |  |\n| ^^ | e | f \\| g |")
    assert '<td colspan="2">a</td><td>b</td>' in html
    assert '<td rowspan="2">c</td><td>d</td><td></td>' in html
    assert "<tr><td>e</td><td>f | g</td></tr>" in html


def test_a_clause_reads_as_in_print():
    section = Section(number="2.1", title="Snow", articles=[Article(number="1", body="Text.")])
    assert node_html(section, {}) == "<h3>2.1  Snow</h3><p>(1) Text.</p>"


def test_plain_text():
    text = r"at $T_{Ed}$ and $\dot{ε}_{0}$ ![Picture](picture:ab12)"
    assert plain_text(text) == "at TEd and ε0 [picture]"


# --- formulas ----------------------------------------------------------------------------


def test_formulas_are_drawn():
    drawn = draw_formula(r"ΔT_{\dot{ε}}=-\frac{1440-f_{y}(t)}{550}(\ln 2)^{1,5}", 16, "#000000")
    assert drawn.svg.startswith("<svg")
    assert "<use" not in drawn.svg  # Qt does not draw these
    assert drawn.height > drawn.descent > 0


def test_wrong_formulas_are_reported():
    with pytest.raises(FormulaError):
        draw_formula(r"a_{b}_{c}", 16, "#000000")


# --- pictures ----------------------------------------------------------------------------


def test_pictures_are_kept_as_they_are():
    picture, message = convert_picture(png())
    assert (picture.media_type, picture.width, message) == ("image/png", 40, "")
    assert picture_bytes(picture) == png()


def test_cropped_parts_are_really_removed():
    picture, _ = convert_picture(png(kind="JPEG"), (0.5, 0, 0, -0.1), 30)
    image = Image.open(io.BytesIO(picture_bytes(picture)))
    assert image.size == (20, 20)
    assert image.convert("L").getextrema()[0] > 200  # the black half is gone
    assert picture.width == 30


def test_other_formats_become_png():
    assert convert_picture(png(kind="BMP"))[0].media_type == "image/png"


def test_unreadable_pictures():
    with pytest.raises(PictureError):
        convert_picture(b"not a picture")


def test_unused_pictures_are_not_saved():
    standard = Standard()
    used = add_picture(standard.pictures, Picture(media_type="image/png", data="AAAA"))
    add_picture(standard.pictures, Picture(media_type="image/png", data="BBBB"))
    assert add_picture(standard.pictures, Picture(media_type="image/png", data="AAAA")) == used
    standard.sections = [Section(articles=[Article(body=picture_link(used))])]
    assert list(storage.loads(storage.dumps(standard)).standard.pictures) == [used]
    assert len(standard.pictures) == 2


# --- Windows metafiles -------------------------------------------------------------------


def wmf(*records):
    body = b""
    for function, *values in [*records, (0,)]:
        content = b"".join(
            value if isinstance(value, bytes) else struct.pack("<h", value) for value in values
        )
        body += struct.pack("<IH", 3 + len(content) // 2, function) + content
    return struct.pack("<3H", 1, 9, 0x300) + bytes(12) + body


def test_wmf_drawing():
    data = wmf(
        (0x020B, 0, 0),
        (0x020C, 100, 200),
        (0x02FA, struct.pack("<HhhI", 0, 2, 0, 0x0000FF)),
        (0x012D, 0),
        (0x0214, 10, 20),
        (0x0213, 10, 120),
        (0x0213, 60, 120),
        (0x0324, 3, 0, 0, 50, 0, 50, 50),
        (0x0521, 2, b"t1", 80, 40),
    )
    drawing = to_svg(data)
    assert drawing.ignored == set()
    assert 'viewBox="0 0 1000 500.00"' in drawing.svg
    assert "M100.00 50.00 L600.00 50.00 L600.00 300.00" in drawing.svg  # one line
    assert 'stroke="#ff0000" stroke-width="10.00"' in drawing.svg
    assert ">t1</text>" in drawing.svg


def test_unknown_commands_are_reported():
    data = wmf((0x020B, 0, 0), (0x020C, 100, 100), (0x0817, 1, 2, 3, 4, 5, 6, 7, 8))
    assert to_svg(data).ignored == {"command 0x0817"}
    picture, message = convert_picture(data, (0.5, 0, 0, 0.5))
    assert "incomplete" in message
    assert b'viewBox="500.00 0.00 500.00 500.00"' in base64.b64decode(picture.data)


def test_emf_drawing():
    header = struct.pack("<4i4i", 0, 0, 100, 100, 0, 0, 10000, 10000) + b" EMF" + bytes(28)
    header += struct.pack("<2i2i", 100, 100, 100, 100) + bytes(12)

    def record(kind, content):
        return struct.pack("<II", kind, len(content) + 8) + content

    data = record(1, header)
    data += record(37, struct.pack("<I", 0x80000004))  # black brush
    data += record(36, struct.pack("<6fI", 2, 0, 0, 2, 0, 0, 4))
    data += record(86, bytes(16) + struct.pack("<I6h", 3, 0, 0, 10, 0, 10, 10))
    data += record(14, bytes(12))
    svg = to_svg(data).svg
    assert 'd="M0.00 0.00 L200.00 0.00 L200.00 200.00 Z" fill="#000000"' in svg


def test_damaged_drawings():
    with pytest.raises(MetafileError):
        to_svg(b"\xd7\xcd\xc6\x9a" + bytes(10))


def _font(face: bytes, charset: int, height: int = -100) -> bytes:
    font = struct.pack("<5h", height, 0, 0, 0, 400) + bytes([0, 0, 0, charset, 0, 0, 0, 0])
    font += face + b"\0"
    return font + b"\0" * (len(font) % 2)


def test_formula_drawn_by_an_old_formula_editor():
    """Equation Editor writes Greek letters in the Greek character set, the dot of a time
    derivative with the font MT Extra, and places several letters with one command."""
    advances = struct.pack("<3h", 300, 100, 50)
    data = wmf(
        (0x020B, 0, 0),
        (0x020C, 100, 1000),
        (0x02FB, _font(b"Times New Roman", 161)),
        (0x012D, 0),
        (0x0A32, 50, 0, 3, 0, b"\xc4ln\0" + advances),  # Δ, then l and n far to the right
        (0x02FB, _font(b"Symbol", 0)),
        (0x012D, 1),
        (0x0A32, 50, 500, 2, 0, b"\xe6e"),  # a piece of a large bracket, ε
        (0x02FB, _font(b"MT Extra", 2)),
        (0x012D, 2),
        (0x0A32, 20, 600, 2, 0, b"&!"),  # the dot above ε, and a sign that is not known
    )
    drawing = to_svg(data)
    assert '<text x="0.00 300.00 400.00" ' in drawing.svg
    assert ">Δln</text>" in drawing.svg
    assert ">⎛ε</text>" in drawing.svg
    assert ">˙</text>" in drawing.svg
    assert drawing.ignored == {"sign 0x21 of the font MT Extra"}
