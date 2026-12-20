"""Builds small invented Word files. Real drafts must never enter the repository."""

from io import BytesIO

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate

NS = nsdecls("w", "m")


def _xml(text: str):
    return parse_xml(text.replace("<w:p>", f"<w:p {NS}>", 1))


def _add(document, xml: str) -> None:
    document.element.body.insert(-1, _xml(xml))


def _number_headings(document) -> None:
    """Numbers made by Word: headings 1, 1.1 and paragraphs (1), (2)."""
    root = document.part.numbering_part.element
    levels = "".join(
        f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
        f'<w:pStyle w:val="Heading{i + 1}"/><w:lvlText w:val="{text}"/></w:lvl>'
        for i, text in enumerate(("%1", "%1.%2"))
    )
    plain = (
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
        '<w:lvlText w:val="(%1)"/></w:lvl>'
    )
    for key, content in (("90", levels), ("91", plain)):
        root.insert(
            0, parse_xml(f'<w:abstractNum {NS} w:abstractNumId="{key}">{content}</w:abstractNum>')
        )
        root.append(
            parse_xml(f'<w:num {NS} w:numId="{key}"><w:abstractNumId w:val="{key}"/></w:num>')
        )
    first = document.styles["Heading 1"].element.get_or_add_pPr()
    first.append(parse_xml(f'<w:numPr {NS}><w:numId w:val="90"/></w:numPr>'))
    second = document.styles["Heading 2"].element.get_or_add_pPr()
    second.append(parse_xml(f'<w:numPr {NS}><w:ilvl w:val="1"/><w:numId w:val="90"/></w:numPr>'))


def make_draft(path, picture: bytes | None = None) -> None:
    document = Document()
    _number_headings(document)
    document.add_paragraph("prEN 99999-1:2026")
    document.add_paragraph("Design of garden sheds")
    document.add_heading("Scope", 1)
    document.add_paragraph("(1)\tThis document applies to sheds.")
    if picture:
        document.add_paragraph().add_run().add_picture(BytesIO(picture), width=Inches(1))
        document.add_paragraph("Figure 1.1: A shed")
    document.add_paragraph("NOTE 1\tA dog house is a small shed.")
    document.add_heading("Roofs", 1)
    document.add_heading("Snow", 2)
    numbered = (
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="91"/></w:numPr></w:pPr>{}</w:p>'
    )
    _add(document, numbered.format("<w:r><w:t>Roofs shall carry snow.</w:t></w:r>"))
    changed = (
        '<w:r><w:t xml:space="preserve">The slope </w:t></w:r>'
        '<w:del w:id="1" w:author="a"><w:r><w:delText>may</w:delText></w:r></w:del>'
        '<w:ins w:id="2" w:author="a"><w:r><w:t>shall</w:t></w:r></w:ins>'
        '<w:r><w:t xml:space="preserve"> exceed </w:t></w:r>'
        '<w:r><w:sym w:font="Symbol" w:char="F061"/></w:r>'
        '<w:r><w:rPr><w:vertAlign w:val="subscript"/></w:rPr><w:t>min</w:t></w:r>'
        "<w:r><w:t>.</w:t></w:r>"
    )
    _add(document, numbered.format(changed))
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).paragraphs[0]._p.append(
        parse_xml(
            f"<m:oMath {NS}><m:r><m:t>s=</m:t></m:r><m:f><m:num><m:r><m:t>a</m:t></m:r></m:num>"
            "<m:den><m:r><m:t>b</m:t></m:r></m:den></m:f></m:oMath>"
        )
    )
    table.cell(0, 1).text = "(2.1)"
    document.add_paragraph("Table 2.1: Roof slopes")
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(
        (c for row in table.rows for c in row.cells), ("Roof", "Slope", "Tiles", "20"), strict=True
    ):
        cell.text = text
    document.save(str(path))


ROWS = [
    ("XA-001", "", "", "", "ge", "Good work.", "", "(1)"),
    ("XA\n-002", "", "1", "(1)", "ed", "Say garden sheds.", "Add garden.", "Accepted"),
    ("XB-003", "", "2.1", "(2)", "te", "Too flat.", "Use 10.", "(2)\nUse 8, see 1.1(1)"),
    ("XB-004", "", "2.1", "Table 2.1", "te", "Wrong value.", "Use 25.", "(3)\nTested."),
    ("XB-005", "", "2.1", "(9)", "te", "No such paragraph.", "", "(1)\n(3)"),
    ("XC-006", "", "2.1.4", "", "te", "No such clause.", "", "See XB-003"),
]


TITLES = ("MB", "Line", "Clause", "Paragraph", "Type", "Comments", "Proposed change", "Obs.")


def make_comments(path, rows=ROWS) -> None:
    document = Document()
    table = document.add_table(rows=0, cols=8)
    for row in (TITLES, *rows):
        for cell, text in zip(table.add_row().cells, row, strict=True):
            cell.text = text
    document.save(str(path))


def make_pdf_comments(path, rows=ROWS, stamp="", lines=True, rest=()) -> None:
    """The same table as a PDF, with a note and a stamp on every page.

    ``rest`` are the rows of a second page. No line is drawn between the pages.
    """

    def outside(canvas, document):
        canvas.drawString(40, 570, "Date: 2026-02-03")
        canvas.drawString(40, 10, stamp)

    style = getSampleStyleSheet()["Normal"]
    content = []
    for part in (rows, rest) if rest else (rows,):
        cells = [
            [Paragraph(text.replace("\n", "<br/>"), style) for text in row]
            for row in (TITLES, *part)
        ]
        table = LongTable(cells, colWidths=(55, 40, 50, 60, 40, 180, 180, 120))
        if lines:
            end = -2 if rest and part is rows else -1
            table.setStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEABOVE", (0, 0), (-1, -1), 0.5, "black"),
                    ("LINEBELOW", (0, 0), (-1, end), 0.5, "black"),
                    ("LINEBEFORE", (0, 0), (-1, -1), 0.5, "black"),
                    ("LINEAFTER", (0, 0), (-1, -1), 0.5, "black"),
                ]
            )
        content += [table, PageBreak()]
    pages = SimpleDocTemplate(str(path), pagesize=landscape(A4), topMargin=40, bottomMargin=40)
    pages.build(content, onFirstPage=outside, onLaterPages=outside)
