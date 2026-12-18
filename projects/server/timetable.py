from io import BytesIO
from os import environ
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def register_fonts():
    windows_fonts = Path(environ.get("WINDIR", "C:/Windows")) / "Fonts"
    linux_fonts = Path("/usr/share/fonts/truetype/dejavu")
    for alias, windows, linux in (("Schedule", "arial.ttf", "DejaVuSans.ttf"),
                                  ("ScheduleBold", "arialbd.ttf", "DejaVuSans-Bold.ttf")):
        font = windows_fonts / windows
        if alias not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(alias, str(font if font.exists() else linux_fonts / linux)))


def line(text, size=10, bold=False, color="#15263d"):
    style = ParagraphStyle("cell", fontName="ScheduleBold" if bold else "Schedule",
                           fontSize=size, leading=size + 3, alignment=TA_CENTER, textColor=color)
    return Paragraph(escape(str(text)), style)



def timetable(snapshot):
    register_fonts()
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=22, rightMargin=22,
                            topMargin=25, bottomMargin=25, title="Расписание по коврам")
    story = [line(snapshot["name"], 16, True), line("Расписание схваток по коврам", 12), Spacer(1, 12)]
    mats = snapshot["mats"]
    bouts = {(m["position"], m["mat"]): m for m in snapshot["matches"]}
    rows = [[line("№", bold=True)] + [line(f"Ковёр {mat}", bold=True) for mat in mats]]
    for position in sorted({pos for pos, _ in bouts}):
        row = [line(position, bold=True)]
        for mat in mats:
            bout = bouts.get((position, mat))
            cell = []
            if bout:
                detail = " · ".join(str(x) for x in (bout["category"], bout.get("stage") or bout.get("round")) if x)
                completed = bout.get("status") == "completed"
                winner = bout.get("winner") if completed else None
                cell = [line(detail, 8)]
                for side, label, color in (("red", "Красный", "#99202b"), ("blue", "Синий", "#174982")):
                    cell.append(line(f"{label} · {bout[side]}", bold=winner == side, color=color))
                if completed:
                    outcome = {"red": "Победа красного", "blue": "Победа синего"}.get(winner, "Ничья")
                    result = bout["reason"] if bout.get("scoreless") else f"{bout['red_score']} : {bout['blue_score']}"
                    cell.append(line(f"{result} · {outcome}", 8))
            row.append(cell)
        rows.append(row)
    if len(rows) > 1:
        table = Table(rows, [30] + [(doc.width - 30) / len(mats)] * len(mats), repeatRows=1)
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b4c0cc")),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4ebf2")),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(table)
    else:
        story.append(line("Расписание пока пусто"))
    doc.build(story)
    output.seek(0)
    return output

def group_rounds(state, matches, category):
    from projects.shared.grappling import pool_rounds

    groups = {}
    round_numbers = {}
    for name, athletes in state.get("draws", {}).items():
        pools = (("Круг", athletes),) if len(athletes) < 6 else (
            ("Группа А", athletes[::2]), ("Группа Б", athletes[1::2]))
        if len(athletes) < 8:
            for stage, members in pools:
                for number, (a, b) in pool_rounds(members):
                    round_numbers[name, stage, frozenset((a, b))] = number
    for m in matches:
        name = m["category"]
        if category and name != category:
            continue
        stage = m.get("stage") or m.get("round") or "Схватки"
        number = round_numbers.get((name, stage, frozenset((m["red"], m["blue"]))))
        if name in state.get("fixed_pools", []):
            number = m["round"]
        groups.setdefault(name, {}).setdefault((stage, number), []).append(m)
    if not groups:
        raise ValueError("Для печати нужна хотя бы одна сформированная схватка.")
    return groups


def round_sheets(state, matches, category=None, places=None):
    register_fonts()
    groups = group_rounds(state, matches, category)
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), title="Сетки по кругам",
                            leftMargin=22, rightMargin=22, topMargin=17, bottomMargin=18)
    width = doc.width - 12
    story = []
    roster = {(p["category"], p["name"]): p for p in state.get("roster", {}).values()}
    places = places or {}

    def text(value, size=9, bold=False, centered=False):
        style = ParagraphStyle("report", fontName="ScheduleBold" if bold else "Schedule",
                               fontSize=size, leading=size + 1.5, alignment=TA_CENTER if centered else 0)
        return Paragraph(escape(str(value)), style)

    def label(category, athlete):
        weight = roster.get((category, athlete), {}).get("weight")
        return f"{athlete} ({weight:g} кг)" if isinstance(weight, (int, float)) and weight > 0 else athlete

    def outcome(m, side):
        if m["status"] != "completed":
            return ""
        other = "blue" if side == "red" else "red"
        score = f"{m[side + '_score']}:{m[other + '_score']}"
        if m.get(side + "_class") is not None and m.get(other + "_class") is not None:
            score = f"{m[side + '_class']}:{m[other + '_class']} ({score})"
        return score + (" · " + m["reason"] if m.get("reason") else "")

    for name, rounds in sorted(groups.items()):
        if story:
            story.append(PageBreak())
        story.extend([text(name, 15, True), text(state["name"], 9), Spacer(1, 7)])
        draw = state.get("draws", {}).get(name, [])
        positions = {athlete: rank for rank, athlete in places.get(name, [])}
        for stage in dict.fromkeys(stage for stage, _ in rounds):
            stage_rounds = sorted(((n, bouts) for (s, n), bouts in rounds.items() if s == stage),
                                  key=lambda item: item[0] or 0)
            bouts = [m for _, group in stage_rounds for m in group]
            participants = list(dict.fromkeys(m[side] for m in bouts for side in ("red", "blue")))
            order = {a: i for i, a in enumerate(draw, 1)}
            members = sorted(participants, key=lambda a: order.get(a, len(draw) + 1))
            numbers = {a: i for i, a in enumerate(members, 1)}
            if stage != "Круг":
                story.append(text(stage, 11, True))
            if stage_rounds[0][0] is not None:
                rows = [[text(v, 8, True, True) for v in
                         ["№ п/п", "№ жребия", "Фамилия И.О.", *numbers.values(), "Победы", "Классиф. очки", "Место"]]]
                for a in members:
                    own = [m for m in bouts if a in (m["red"], m["blue"]) and m["status"] == "completed"]
                    wins = sum(m.get(m.get("winner")) == a for m in own)
                    points = [m.get("red_class" if m["red"] == a else "blue_class") for m in own]
                    row = [text(numbers[a], centered=True), text(order.get(a, "—"), centered=True), text(label(name, a))]
                    for b in members:
                        m = next((m for m in own if b != a and b in (m["red"], m["blue"])), None)
                        cell = ""
                        if m:
                            side = "red" if m["red"] == a else "blue"
                            cell = [text(outcome(m, side), 8, centered=True),
                                    text(int(m["winner"] == side), 8, True, True)]
                        row.append(cell)
                    row.extend(text(x, centered=True) for x in
                               (wins, sum(points) if all(p is not None for p in points) else "—", positions.get(a, "")))
                    rows.append(row)
                fixed = [40, 51, 149, 53, 69, 38]
                widths = fixed[:3] + [(width - sum(fixed)) / len(members)] * len(members) + fixed[3:]
                grid = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
                grid.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .45, colors.black),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    *(("BACKGROUND", (i + 3, i + 1), (i + 3, i + 1), colors.silver) for i in range(len(members)))]))
                story.extend([grid, Spacer(1, 5)])
            for number, group in stage_rounds:
                for index, m in enumerate(group):
                    winner = m.get("winner")
                    side = winner if winner in ("red", "blue") else "red"
                    result = m.get(winner, "Ничья") if m["status"] == "completed" else ""
                    rows = [[text(order.get(m["red"], numbers[m["red"]]), 9), text(m["red"]), text(result, 9, True)],
                            [text(order.get(m["blue"], numbers[m["blue"]]), 9), text(m["blue"]), text(outcome(m, side), 8)]]
                    for row in rows:
                        row.append(text("", 8))
                    rows[0][-1] = text(f"Ковёр {m['mat']} · № {m['position']}", 8)
                    pair = Table(rows, colWidths=[26, 160, 180, 95], hAlign="LEFT")
                    pair.setStyle(TableStyle([("GRID", (1, 0), (1, 1), .4, colors.black),
                        ("LINEBEFORE", (2, 0), (2, 0), 2, colors.darkred),
                        ("LINEBEFORE", (2, 1), (2, 1), 2, colors.darkblue),
                        ("LINEBELOW", (2, 1), (2, 1), .3, colors.grey),
                        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
                    block = [text(f"Круг {number}", 10, True)] if number and index == 0 else []
                    story.append(KeepTogether(block + [pair]))
                story.append(Spacer(1, 4))
        podium = [(rank, athlete) for rank, athlete in places.get(name, []) if rank <= 3]
        if podium:
            story.append(KeepTogether([text("Призёры", 12, True), Spacer(1, 3)] +
                                      [text(f"{rank}   {label(name, athlete)}") for rank, athlete in podium]))
    doc.build(story)
    output.seek(0)
    return output
