"""Printable score-free draw sheets for the secretariat."""
from io import BytesIO

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from projects.server.timetable import group_rounds


def table_for(doc, widths, headers):
    table = doc.add_table(rows=0, cols=len(widths))
    table.style = "Table Grid"
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = Mm(width)
    header = add_row(table, headers, 8, heading=True)
    header._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    return table


def shade(cell, color):
    fill = OxmlElement("w:shd")
    fill.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(fill)


def add_row(table, values, height, heading=False, left=()):
    row = table.add_row()
    row.height = Mm(height)
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    for i, (cell, value) in enumerate(zip(row.cells, values)):
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        paragraph = cell.paragraphs[0]
        paragraph.alignment = 0 if i in left else 1
        run = paragraph.add_run(str(value))
        run.bold = heading
        run.font.size = Pt(8 if heading else 9)
        if heading:
            shade(cell, "EDF0F3")
    return row


def blank_rounds(state, matches, category=None):
    groups = group_rounds(state, matches, category)
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(12)
    section.top_margin = section.bottom_margin = Mm(12)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1
    def heading(title, size, new_page=False):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.page_break_before = new_page
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.space_after = Pt(4)
        run = paragraph.add_run(str(title))
        run.bold = True
        run.font.size = Pt(size)

    for index, (name, rounds) in enumerate(sorted(groups.items())):
        heading(name, 14, index > 0)
        heading(state["name"], 10)
        draw = state.get("draws", {}).get(name, [])
        for stage in dict.fromkeys(stage for stage, _ in rounds):
            blocks = sorted(((n, ms) for (s, n), ms in rounds.items() if s == stage),
                            key=lambda item: item[0] or 0)
            if stage != "Круг":
                heading(stage, 11)
            if blocks[0][0] is not None:
                names = {m[side] for _, ms in blocks for m in ms for side in ("red", "blue")}
                members = [a for a in draw if a in names]
                count = len(members)
                headers = [a.replace(" ", "\n", 1) for a in members]
                grid = table_for(doc, [14, 33] + [92 / count] * count + [16, 19, 12],
                                 ["Место", "Участник", *headers, "Победы", "Поражения", "Очки"])
                for cell in grid.rows[0].cells:
                    cell.paragraphs[0].runs[0].font.size = Pt(7.5)
                for i, athlete in enumerate(members):
                    values = ["", athlete] + [""] * (count + 3)
                    values[i + 2] = "—"
                    row = add_row(grid, values, 12, left=(1,))
                    if i % 2 == 0:
                        for cell in row.cells:
                            shade(cell, "F1F1F1")
            for number, bouts in blocks:
                if number:
                    heading(f"Круг {number}", 10)
                cards = doc.add_table(rows=0, cols=2)
                cards.style = "Table Grid"
                cards.autofit = False
                cards.columns[0].width = Mm(145)
                cards.columns[1].width = Mm(41)
                for m in bouts:
                    names = f"•  {m['red']}\n•  {m['blue']}"
                    row = add_row(cards, [names, ""], 13, left=(0,))
                    row.cells[0].width = Mm(145)
                    row.cells[1].width = Mm(41)
                    row.cells[0].paragraphs[0].paragraph_format.line_spacing = Pt(15)
    output = BytesIO()
    doc.save(output)
    output.seek(0)
    return output

