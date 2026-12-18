import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from uuid import uuid4

from PyQt5.QtCore import QLockFile, QSettings, Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHeaderView, QHBoxLayout, QLabel,
    QLineEdit, QMenu, QMessageBox, QPushButton, QShortcut, QSizePolicy, QSpinBox, QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget, QScrollArea, QBoxLayout,
)
from PyQt5.QtCore import QRectF, QSize
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtGui import QPixmap
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QIcon, QKeySequence, QLinearGradient, QPainter, QPen


STYLE = """
QWidget { background: #e9edf3; color: #142137; font: 14px 'Segoe UI'; }
QLabel { background: transparent; }
QLabel#heading { background: #15263d; color: white; padding: 9px; font-size: 19px; font-weight: bold; }
QFrame#deskTitleBar { background: #15263d; }
QFrame#deskTitleBar QPushButton { color: white; background: transparent; border: 0; font-size: 19px; }
QFrame#deskTitleBar QPushButton:hover { background: #34516e; }
QFrame#deskTitleBar QPushButton#closeWindow:hover { background: #bd2539; }
QLabel#status { color: #29415e; padding: 4px 12px; }
QFrame#clockChip { background: #152b47; border-radius: 9px; }
QFrame#clockChip QLabel { color: white; }
QLabel#boardChip { background: #e4ecf7; border: 1px solid #c8d6e8; border-radius: 7px; padding: 5px 9px; }
QFrame#red, QFrame#blue { border-radius: 12px; }
QFrame#deskTitleBar QPushButton#deskSettings { font-size: 14px; padding: 7px 12px; }

QPushButton, QComboBox, QSpinBox, QLineEdit, QTreeWidget {
    background: white; border: 1px solid #aebccc; border-radius: 6px; padding: 7px;
}
QTreeWidget::item { padding: 5px; }
QTreeWidget::item:selected { background: #dce8f9; color: #142137; }
QHeaderView::section { background: #e1e8f2; padding: 7px; border: none; font-weight: bold; }
QPushButton#primary { background: #075fc6; color: white; }
QPushButton:disabled, QPushButton#primary:disabled { color: #465a73; background: #cbd5e1; }
QPushButton:focus, QLineEdit:focus { border: 2px solid #075fc6; }
QFrame#red { background: #fff0f1; border: 1px solid #efb4bc; border-radius: 8px; }
QFrame#blue { background: #eef5ff; border: 1px solid #abcaf4; border-radius: 8px; }
QFrame#red QLabel#points { color: #be233a; }
QFrame#blue QLabel#points { color: #075fc6; }
QFrame#timer { background: #171c21; border-radius: 8px; }
QFrame#timer QLabel { color: white; }
QLabel#clock, QLabel#points { font-size: 47px; font-weight: bold; }
QLabel#points { font-size: 240px; }
QLabel#clock { font-size: 52px; }
QLabel#athlete { font-size: 36px; font-weight: bold; }
QPushButton[corner="red"] { background: #bd2539; color: white; }
QPushButton[corner="blue"] { background: #075fc6; color: white; }
QPushButton#outcome {background: #e4ecf7; border-color: #b6c8df; color: #18395d; font-weight: bold;}
QPushButton:hover:enabled {border-color: #215888;}
QPushButton[corner]:checked { border: 3px solid #172e49; }
QPushButton[corner]:disabled { background: #cbd5e1; color: #465a73; }
QLabel#cornerTitle { color: white; font-size: 18px; font-weight: bold; padding: 6px 12px; border-radius: 6px; }
QFrame#red QLabel#cornerTitle { background: #bd2539; }
QFrame#blue QLabel#cornerTitle { background: #075fc6; }
QPushButton[corner] { font-size: 17px; font-weight: bold; }
QLabel#pageTitle { font-size: 25px; font-weight: bold; }
QFrame#deskCard { background: white; border: 1px solid #cbd5e1; border-radius: 8px; }
"""

DISPLAY_STYLE = STYLE + """
QWidget#board { background: #10161b; }
QWidget#board QLabel { color: white; }
QWidget#board QFrame#red { background: #81151c; border: 2px solid #ff263b; border-radius: 15px; }
QWidget#board QFrame#blue { background: #163971; border: 2px solid #287aff; border-radius: 15px; }
QWidget#board QLabel#points { color: white; }
QWidget#board QLabel#athlete { border-bottom: 1px solid #ffffff55; padding: 6px; }
QWidget#board QLabel#boardChip, QWidget#board QFrame#timer { background: #20272e; border-radius: 8px; padding: 5px; }
QWidget#board QLabel#boardState { color: #ffd43b; background: #20272e; border-radius: 8px; padding: 6px; }
QWidget#board QLabel#markers { background: #10161b88; border-radius: 7px; padding: 6px; }
"""



# Keep the spectator stylesheet independent of the operator interface.
STYLE += """
QWidget {background:#FAFFFA; color:#0C1125;}
QLabel {background:transparent;}
QFrame#deskTitleBar, QLabel#heading, QFrame#clockChip {background:#0C1125; color:#FAFFFA;}
QFrame#deskTitleBar QPushButton {color:#FAFFFA; background:transparent;}
QFrame#deskTitleBar QPushButton:checked {background:#334766;}
QPushButton {min-height:23px;}
QLabel#status {color:#435377; padding:2px 12px;}
QLabel#boardChip, QFrame#deskCard {background:#EFF2F0; color:#0C1125; border:none; border-radius:12px;}
QFrame#clockChip QLabel {color:#FAFFFA;}
QPushButton, QLineEdit, QComboBox, QSpinBox {border:1px solid #7C96DF; border-radius:9px; background:#EFF2F0;}
QPushButton, QPushButton#outcome {color:#013CE0; background:#EFF2F0; border:1px solid #7C96DF; font-weight:500;}
QPushButton#primary, QPushButton[corner="blue"], QFrame#blue QLabel#athlete {background:#2857a1; color:white; border:none;}
QPushButton[corner="red"], QFrame#red QLabel#athlete {background:#a93545; color:white; border:none;}
QFrame#red, QFrame#blue {background:#FAFFFA; border:2px solid #013CE0; border-radius:14px;}
QFrame#red {border-color:#FF3347;}
QFrame#red QLabel#points {color:#a93545;background:#f0dfe2;border-radius:8px;}
QFrame#blue QLabel#points {color:#254c8e;background:#dfe8f6;border-radius:8px;}
QLabel#athlete {border-radius:8px; padding:2px;}
QPushButton:hover:enabled {border:1px solid #003CFD;}
QPushButton[corner]:checked {background:#ABFA54;color:#0C1125;border:2px solid #0C1125;}
QPushButton:disabled,QPushButton#primary:disabled,QPushButton[corner]:disabled {color:#56637A;background:#D9DFE9;}
QTreeWidget {background:#FAFFFA; border:7px solid #D9D9D9; border-radius:12px;}
QTreeWidget::item:selected {background:#E8EFFF;color:#013CE0;}
QHeaderView::section {background:#EFF2F0; color:#003CFD;}
QMenu::item:selected {background:#013CE0; color:white;}
QDialog QLabel {color:#013CE0;font-weight:bold;}
"""

def brand_pixmap():
    folder = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1] / "server/tournament_web/static"
    pixmap = QPixmap(356, 80)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawPixmap(0, -4, 88, 88, QPixmap(str(folder / "turno.png")))
    QSvgRenderer(str(folder / "turno.svg")).render(painter, QRectF(99, 14, 248, 52))
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return pixmap


def action_icon(path, color="#21466d"):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode("ascii")).render(painter)
    painter.end()
    return QIcon(pixmap)


def board_label(text="", name=""):
    label = QLabel(text)
    label.setObjectName(name)
    label.setAlignment(Qt.AlignCenter)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    return label


class ScoreLabel(QLabel):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        size = max(24, min(240, int(event.size().height() * 0.84), int(event.size().width() * 0.47)))
        style = f"font-size: {size}px;"
        if self.styleSheet() != style:
            self.setStyleSheet(style)


def corner(side, title, action=None):
    panel = QFrame()
    panel.setObjectName(side)
    layout = QVBoxLayout(panel)
    athlete = board_label("—", "athlete")
    athlete.setWordWrap(False)
    athlete.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    points = ScoreLabel("—")
    points.setObjectName("points")
    points.setAlignment(Qt.AlignCenter)
    heading = board_label(title, "cornerTitle")
    heading.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for item in (heading, athlete, points):
        layout.addWidget(item)
    points.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
    layout.setStretchFactor(points, 1)
    if action is not None:
        layout.addWidget(action)
    return panel, athlete, points


BOARD_DEFAULTS = dict(score=True, digits=1, score_size=100, names=True, names_size=100,
                      clock=True, clock_size=100, leading_zero=False, category=True,
                      numbers=True, marks=True, waiting=True)


class Scoreboard(QWidget):
    """The board scales a single 1460 by 820 landscape layout to its window."""
    def __init__(self, mat):
        super().__init__()
        self.mat = mat
        self.options = BOARD_DEFAULTS.copy()
        self.frame = None
        self.setWindowTitle(f"TURNO · Табло · Ковёр {mat}")
        QShortcut(QKeySequence("Escape"), self, self.hide)

    def refresh(self, match, clock, waiting, scores, passivity):
        if not match and self.frame and self.frame[0].get("board_outcome") and monotonic() < self.outcome_until:
            return
        if match and match.get("board_outcome"):
            self.outcome_until = monotonic() + 5
        frame = (dict(match or {}), clock, waiting, tuple(scores), tuple(passivity))
        if frame != self.frame:
            self.frame = frame
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#101418"))
        scale = min(self.width() / 1460, self.height() / 820)
        painter.translate((self.width()-1460*scale)/2, (self.height()-820*scale)/2)
        painter.scale(scale, scale)

        def panel(x, y, w, h, top, bottom, edge, radius, stroke=1):
            gradient = QLinearGradient(0, y, 0, y+h)
            gradient.setColorAt(0, QColor(top))
            gradient.setColorAt(1, QColor(bottom))
            painter.setBrush(gradient)
            painter.setPen(QPen(QColor(edge), stroke))
            painter.drawRoundedRect(QRectF(x,y,w,h), radius, radius)

        def label(x,y,w,h,value,size,color="#ffffff",align=Qt.AlignCenter):
            font = QFont("Segoe UI")
            font.setBold(True)
            value = str(value)
            while size > 8:
                font.setPixelSize(size)
                metrics = QFontMetricsF(font)
                lines = value.splitlines() or [""]
                if max(metrics.horizontalAdvance(line) for line in lines)<=w and metrics.lineSpacing()*len(lines)<=h:
                    break
                size -= 1
            painter.setFont(font)
            painter.setPen(QColor(color))
            painter.drawText(QRectF(x,y,w,h),align,value)

        match,clock,waiting,scores,marks = self.frame or ({}, "—", 120, (0,0), (0,0))
        panel(0,0,1460,820,"#191e22","#080b0d","#101418",0)
        for i,(side,x,top,bottom,edge,bar) in enumerate((
                ("red",20,"#941b22","#500b13","#ff303e","#460d13"),
                ("blue",978,"#204780","#0e234d","#3279ff","#0c1e40"))):
            panel(x,88,461,660,top,bottom,edge,28,5)
            opts = {**self.options, "score": False, "marks": False} if match.get("scoreless") else self.options
            low = 620 if opts["marks"] else 725
            if opts["names"]:
                parts = match.get(side,"—").upper().split()[:2]
                label(x+24,111,413,152 if opts["score"] else low-128,
                      "\n".join(parts), int((60 if opts["score"] else 95)*opts["names_size"]/100))
            if opts["score"]:
                y = 295 if opts["names"] else 110
                if opts["names"]:
                    painter.setPen(QPen(QColor(255,255,255,65),2))
                    painter.drawLine(x+32,291,x+429,291)
                text = str(scores[i]).zfill(opts["digits"]) if match else "—"
                label(x+12,y,437,low-y,text,int(230*opts["score_size"]/100))
            if opts["marks"]:
                panel(x+15,632,431,98,bar,bar,bar,18)
                label(x+32,645,245,68,"Пассивность",26,align=Qt.AlignLeft|Qt.AlignVCenter)
                for n in range(3):
                    fill = "#ffd21a" if n<marks[i] else bar
                    panel(x+286+n*46,660,32,40,fill,fill,"#ffd21a" if n<marks[i] else "#75859b",4,2)
        category = match.get("category","Ожидание схватки")
        parts = category.split(" · ")
        title = category
        if len(parts)==4:
            title = {"М":"Мальчики","Ж":"Девочки"}.get(parts[1],parts[1])+" "+parts[2]+" лет" if parts[2].split("–")[0].isdigit() and int(parts[2].split("–")[0])<18 else parts[1]+" · "+parts[2]
        if opts["category"]:
            panel(512,87,436,75,"#20272d","#20272d","#333c43",19)
            label(520,90,420,69,title,40)
            details = [str(match.get("stage") or match.get("round") or "")]
            if len(parts)==4:
                details.append(parts[3])
            label(512,164,436,58,"   /   ".join(filter(None,details)),31,"#b9c3ce")
        if opts["numbers"]:
            for x,caption,value in ((515,"Ковёр",self.mat),(740,"Схватка",match.get("position","—"))):
                panel(x,233,208,97,"#181d21","#181d21","#424b54",15,2)
                label(x,238,208,36,caption,23,"#c6ced6")
                label(x,267,208,60,value,42)
        if opts["clock"]:
            panel(512,358,436,237,"#232a30","#14181b","#323a42",23)
            label(520,369,420,48,"Время схватки",30,"#b8c2cd")
            label(520,409,420,181,clock[1:] if not opts["leading_zero"] and clock.startswith("0") and len(clock)>4 else clock,int(145*opts["clock_size"]/100))
        if not (opts["waiting"] or match.get("board_outcome") or match.get("judge_pause")):
            return
        panel(512,621,436,112,"#181d21","#181d21","#333c43",20)
        outcome = match.get("board_outcome") or match.get("judge_pause")
        if outcome:
            label(528,634,404,86,outcome,34,"#ffd21a")
        else:
            label(522,634,194,86,"Ожидание",28,"#ffd21a")
            panel(735,640,194,74,"#372e0d","#372e0d","#372e0d",14)
            label(740,640,184,74,f"{waiting // 60}:{waiting % 60:02}" if match else "—",52,"#ffd21a")


class ServerError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def request_json(server, key, path, data=None):
    headers = {"Authorization": f"Bearer {key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(server + path, headers=headers,
                      data=None if data is None else json.dumps(data).encode("utf-8"))
    try:
        with urlopen(request, timeout=2) as response:
            return json.load(response)
    except HTTPError as error:
        with error:
            try:
                message = json.load(error).get("error")
            except (ValueError, AttributeError):
                message = None
        raise ServerError(error.code, message or f"Ошибка сервера {error.code}") from error


class MatDesk(QWidget):
    def __init__(self, server, mat, key, storage):
        super().__init__()
        self.server, self.mat, self.key, self.storage = server, mat, key, storage
        self.state = {"server": server, "mat": mat, "match": None, "pending": None}
        if storage.exists():
            self.state = json.loads(storage.read_text(encoding="utf-8"))
            if (self.state["server"], self.state["mat"]) != (server, mat):
                raise ValueError("Файл восстановления принадлежит другому серверу или ковру.")
        self.state.setdefault("reserved", [])
        self.state.setdefault("outbox", [])
        self.queue_revision = None
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.next_poll = 0
        self.deadline = None
        self.conflict = False
        self.connection_error = False
        self.queue_signature = None
        self.setWindowTitle(f"TURNO · Судейский пульт · Ковёр {mat}")
        self.setWindowFlag(Qt.FramelessWindowHint)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1080, screen.width() - 48), min(670, screen.height() - 48))
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        heading = QLabel(f"TURNO · Судейский пульт · Ковёр {mat}")
        heading.setObjectName("heading")
        self.desk_heading = heading
        heading.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        titlebar = QFrame()
        titlebar.setObjectName("deskTitleBar")
        title_layout = QHBoxLayout(titlebar)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(0)
        icon = QLabel()
        icon.setPixmap(brand_pixmap())
        self.brand = icon
        icon.setContentsMargins(10, 0, 0, 0)
        title_layout.addWidget(icon)
        title_layout.addWidget(heading, 1)
        self.showing_queue = False
        self.next_queue_poll = 0
        self.queue_tab = QPushButton("Список")
        self.fight_tab = QPushButton("Пульт")
        for button, show_queue in ((self.queue_tab, True), (self.fight_tab, False)):
            button.setCheckable(True)
            button.clicked.connect(lambda checked, visible=show_queue: self.show_queue(visible))
            title_layout.addWidget(button)
        self.settings = QSettings("ISTOK Pro", "MatDesk")
        settings_button = QPushButton("Настройки")
        settings_button.setObjectName("deskSettings")
        self.settings_menu = QMenu(settings_button)
        self.settings_menu.aboutToShow.connect(self.fill_settings_menu)
        settings_button.setMenu(self.settings_menu)
        title_layout.addWidget(settings_button)
        for symbol, title, action in (("−", "Свернуть", self.showMinimized),
                                      ("□", "Развернуть или восстановить", self.toggle_window_size),
                                      ("×", "Закрыть", self.close)):
            button = QPushButton(symbol)
            button.setAccessibleName(title)
            button.setToolTip(title)
            button.setFixedWidth(44)
            if symbol == "×":
                button.setObjectName("closeWindow")
            button.clicked.connect(action)
            title_layout.addWidget(button)
        layout.addWidget(titlebar)
        self.status = QLabel("Подключение…")
        self.status.setWordWrap(True)
        self.status.setObjectName("status")
        layout.addWidget(self.status)
        self.pages = QStackedWidget()
        self.viewport_panel = QScrollArea()
        self.viewport_panel.setFrameShape(QFrame.NoFrame)
        self.viewport_panel.setWidgetResizable(True)
        self.viewport_panel.setWidget(self.pages)
        self.viewport_panel.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.viewport_panel, 1)
        queue_page = QWidget()
        queue_layout = QVBoxLayout(queue_page)
        queue_layout.setContentsMargins(0, 0, 0, 0)
        queue_title = QLabel("Очередь схваток")
        queue_title.setObjectName("pageTitle")
        queue_layout.addWidget(queue_title)
        self.queue = QTreeWidget()
        self.queue.setHeaderLabels(["№", "Категория", "Красный", "Синий"])
        self.queue.setRootIsDecorated(False)
        self.queue.setUniformRowHeights(True)
        self.queue.header().setSectionResizeMode(QHeaderView.Stretch)
        self.queue.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.queue.setMinimumHeight(100)
        queue_layout.addWidget(self.queue)
        self.open_match = QPushButton("Принять выбранную схватку")
        self.open_match.setObjectName("primary")
        self.open_match.clicked.connect(self.start_match)
        self.queue.currentItemChanged.connect(self.update_controls)
        queue_actions = QHBoxLayout()
        self.queue_actions = queue_actions
        queue_actions.addWidget(self.open_match)
        self.reserve_button = QPushButton("Закрепить до 3 пар")
        self.reserve_button.clicked.connect(self.reserve_pairs)
        queue_actions.addWidget(self.reserve_button)
        self.delivery = QLabel()
        self.delivery.setWordWrap(True)
        self.delivery.setContentsMargins(12, 0, 12, 4)
        layout.addWidget(self.delivery)
        queue_display = QPushButton("Открыть табло")
        queue_display.clicked.connect(self.show_display)
        queue_actions.addWidget(queue_display)
        queue_actions.addStretch()
        queue_layout.addLayout(queue_actions)
        queue_layout.setStretchFactor(self.queue, 1)
        self.pages.addWidget(queue_page)

        self.fight_page = QWidget()
        layout = QVBoxLayout(self.fight_page)
        layout.setContentsMargins(0, 0, 0, 0)
        fight_title = QLabel("Управление схваткой")
        fight_title.setObjectName("pageTitle")
        fight_header = QHBoxLayout()
        self.fight_title = fight_title
        fight_header.addWidget(fight_title)
        layout.addLayout(fight_header)
        self.pages.addWidget(self.fight_page)
        self.category = board_label("Ожидание схватки")
        self.category.setObjectName("boardChip")
        self.clock = board_label("", "clock")
        self.clock_period = board_label("")
        self.clock_state = board_label("")
        self.red_score, self.blue_score = QSpinBox(), QSpinBox()
        self.period = QSpinBox()
        self.period.setRange(1, 3)
        self.period.setReadOnly(True)
        self.period.setButtonSymbols(QSpinBox.NoButtons)
        self.period.valueChanged.connect(self.save_controls)
        self.remaining = QSpinBox()
        self.remaining.setRange(0, 3600)
        self.remaining.setSuffix(" с")
        self.remaining.valueChanged.connect(self.save_controls)
        self.toggle = QPushButton("Старт / пауза · F4")
        self.toggle.setObjectName("primary")
        self.toggle.clicked.connect(self.toggle_clock)
        display = QPushButton("Открыть табло")
        display.clicked.connect(self.show_display)
        self.extra = QPushButton("Доп. раунд")
        self.extra.clicked.connect(self.overtime)

        timer_panel = QFrame()
        timer_panel.setObjectName("deskCard")
        timer_layout = QVBoxLayout(timer_panel)
        timing = QHBoxLayout()
        timer_layout.addLayout(timing)
        clock_chip = QFrame()
        clock_chip.setObjectName("clockChip")
        clock_row = QHBoxLayout(clock_chip)
        clock_row.addWidget(self.clock)
        clock_details = QHBoxLayout()
        clock_details.setSpacing(6)
        clock_details.addWidget(self.clock_period)
        clock_details.addWidget(self.clock_state)
        clock_row.addLayout(clock_details)
        timing.addWidget(clock_chip)
        timing.addWidget(self.toggle)
        timing.addWidget(self.extra)
        fight_header.addWidget(self.category, 1)
        fight_header.addWidget(display)
        layout.addWidget(timer_panel)

        board = QHBoxLayout()
        self.board_layout = board
        self.point_buttons = []
        self.score_widgets = []
        self.scoring_buttons = []
        self.victory_buttons = {}
        self.outcome_menus = {}
        self.event_buttons = {}
        self.passivity_timer = QTimer(self)
        self.passivity_timer.setSingleShot(True)
        self.passivity_timer.timeout.connect(self.confirm_passivity)
        self.passive_side = None
        self.quick_results = []
        self.corner_labels = []
        self.passivity_fields = (QSpinBox(), QSpinBox())
        for side, label, score, marks in zip(("red", "blue"), ("Красный", "Синий"),
                                            (self.red_score, self.blue_score), self.passivity_fields):
            panel, name, points = corner(side, label)
            panel.findChild(QLabel, "cornerTitle").hide()
            name.setAccessibleName(label)
            self.corner_labels.append((name, points))
            column = panel.layout()

            actions = QHBoxLayout()
            for increment in (-1, 1, 2, 3, 4):
                button = QPushButton(f"{increment:+d}")
                button.setProperty("corner", side)
                button.clicked.connect(lambda checked, field=score, value=increment:
                                       field.setValue(field.value() + value) if field.isEnabled() else None)
                self.point_buttons.append(button)
                self.score_widgets.append(button)
                self.scoring_buttons.append(button)
                actions.addWidget(button)
            column.addLayout(actions)
            score.setRange(0, 999)
            score.valueChanged.connect(self.save_controls)
            marks.setRange(0, 3)
            marks.setReadOnly(True)
            marks.setButtonSymbols(QSpinBox.NoButtons)
            marks.valueChanged.connect(self.save_controls)
            corrections = QHBoxLayout()
            score_label = QLabel("Баллы")
            marks_label = QLabel("Пассивность")
            corrections.addWidget(score_label)
            corrections.addWidget(score, 1)
            corrections.addWidget(marks_label)
            corrections.addWidget(marks, 1)
            passive = QPushButton("15 с")
            passive.setToolTip("Запустить или отменить отсчёт пассивности")
            passive.clicked.connect(lambda checked, value=side: self.toggle_passivity(value))
            self.point_buttons.append(passive)
            self.score_widgets.extend((points, score_label, score, marks_label, marks, passive))
            corrections.addWidget(passive)
            column.addLayout(corrections)
            victory = QPushButton("Победа")
            victory.setCheckable(True)
            victory.setProperty("corner", side)
            victory.clicked.connect(lambda checked, value=side: self.choose_winner(value))
            self.victory_buttons[side] = victory
            outcomes = QPushButton("Досрочно")
            menu = QMenu(outcomes)
            outcomes.setMenu(menu)
            self.outcome_menus[side] = menu
            self.point_buttons.append(outcomes)
            decisions = QHBoxLayout()
            decisions.addWidget(victory, 1)
            decisions.addWidget(outcomes)
            disqualify = QPushButton("Дисквалификация")
            disqualify.clicked.connect(lambda checked, value=side: self.disqualify(value))
            self.point_buttons.append(disqualify)
            decisions.addWidget(disqualify)
            column.addLayout(decisions)
            quick = QHBoxLayout()
            for title, reason in (("Болевой", "Сдача"), ("Удушение", "Сдача"),
                                  ("Явное пр.", "Техническое преимущество"),
                                  ("Реш. судей", "По критериям")):
                button = QPushButton(title)
                button.setToolTip(reason)
                button.clicked.connect(lambda checked, value=side, outcome=reason:
                                       self.choose_special_result(value, outcome))
                quick.addWidget(button, 1)
                self.quick_results.append((button, reason))
            for i in range(quick.count()):
                quick.itemAt(i).widget().setObjectName("outcome")
            column.addLayout(quick)
            events = QHBoxLayout()
            for title, short in (("Запрещённое действие", "Предупреждения"),):
                button = QPushButton()
                button.setProperty("shortLabel", short)
                button.setToolTip(f"Зафиксировать предупреждение: {title.lower()}")
                button.setAccessibleName(title)
                button.clicked.connect(lambda checked, value=side, event=title:
                                       self.issue_warning(value, "illegal"))
                events.addWidget(button, 1)
                self.event_buttons[side, title] = button
            column.addSpacing(3)
            column.addLayout(events)
            checks = QHBoxLayout()
            for title in ("Экипировка", "Медпомощь"):
                button = QPushButton(title)
                button.clicked.connect(lambda checked, value=side, kind=title:
                                       self.pause_for_corner(value, kind))
                checks.addWidget(button)
                self.point_buttons.append(button)
            column.addLayout(checks)
            board.addWidget(panel, 1)


        adjustments = QHBoxLayout()
        timer_layout.addLayout(adjustments)
        timing.addStretch()
        adjustments.addWidget(QLabel("Осталось"))
        adjustments.addWidget(self.remaining)
        period_label = QLabel("Период")
        adjustments.addWidget(period_label)
        adjustments.addWidget(self.period)
        self.score_widgets.extend((self.extra, self.period, period_label, self.clock_period))
        self.wait_button = QPushButton("Запустить ожидание")
        self.wait_button.clicked.connect(self.toggle_wait)
        adjustments.addWidget(self.wait_button)
        adjustments.addStretch()
        self.winner = QComboBox()
        for value, label in (("", "Исход"), ("red", "Красный"), ("blue", "Синий"), ("draw", "Ничья")):
            self.winner.addItem(label, value)
        self.winner.currentIndexChanged.connect(self.save_controls)
        self.reason = QComboBox()
        self.reason.setPlaceholderText("Причина победы")
        self.reason.currentTextChanged.connect(self.save_controls)
        self.finish = QPushButton("Сдать результат")
        self.finish.setObjectName("primary")
        self.finish.clicked.connect(self.submit_result)
        self.winner.hide()
        self.reason.hide()
        timing.addWidget(self.finish)
        layout.addLayout(board, 1)

        screen_icon = action_icon("M3 4h18v13H3z M12 17v4 M7 21h10")
        for button in (display, queue_display):
            button.setIcon(screen_icon)
        settings_button.setIcon(action_icon("M3 7h5m5 0h8M3 17h10m5 0h3M8 5h5v4H8zM13 15h5v4h-5z", "white"))
        self.open_match.setIcon(action_icon("M4 12l5 5L20 6", "white"))
        self.reserve_button.setIcon(action_icon("M6 4h12v17l-6-5-6 5z"))
        self.finish.setIcon(action_icon("M4 4v17M4 5h16l-4 5 4 5H4", "white"))
        self.play_icon = action_icon("M6 4l13 8-13 8z", "white")
        self.pause_icon = action_icon("M8 5v14M16 5v14", "white")
        self.toggle.setIconSize(QSize(16, 16))
        self.display = Scoreboard(mat)
        self.board_key = f"board/{mat}/"
        for key, default in BOARD_DEFAULTS.items():
            value = self.settings.value(self.board_key + key, default, type=type(default))
            self.display.options[key] = value
        for key_name, spin in (("F2", self.red_score), ("F3", self.blue_score)):
            QShortcut(QKeySequence(key_name), self, lambda field=spin: self.add_point(field))
        QShortcut(QKeySequence("F4"), self, self.toggle_clock)

        self.load_controls()
        if self.state["reserved"]:
            self.apply_queue({"matches": self.state["reserved"]})
        self.update_controls()
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.tick)
        self.ticker.start(100)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "board_layout"):
            return
        width = event.size().width()
        compact = width < 1150 or event.size().height() < 830
        stacked = width < 790
        short = event.size().height() < 695
        narrow = width < 760
        mode = (compact, stacked, short, narrow)
        if getattr(self, "layout_mode", None) == mode:
            return
        self.layout_mode = mode
        self.board_layout.setDirection(QBoxLayout.TopToBottom if stacked else QBoxLayout.LeftToRight)
        self.queue_actions.setDirection(QBoxLayout.TopToBottom if stacked else QBoxLayout.LeftToRight)
        self.brand.setVisible(width >= 760)
        self.desk_heading.setText(f"Ковёр {self.mat}" if narrow else f"Судейский пульт · Ковёр {self.mat}")
        self.fight_title.setVisible(not stacked and not short)
        for group in self.pages.findChildren(QHBoxLayout) + self.pages.findChildren(QVBoxLayout):
            group.setSpacing(3 if short or stacked else 6)
        self.toggle.setText("F4" if narrow else "Старт / пауза · F4")
        self.extra.setText("+ Раунд" if narrow else "Доп. раунд")
        self.finish.setText("Сдать" if narrow else "Сдать результат")
        self.finish.setToolTip("Сдать результат")
        self.render_score()
        margin = 4 if compact else 15
        self.viewport_panel.setViewportMargins(margin, 0, margin, 0)
        self.layout().setSpacing(2 if short else 4 if compact else 9)
        self.delivery.setContentsMargins(10, 0, 10, 0 if short else 4)
        compact_style = """
            QPushButton, QComboBox, QSpinBox {font-size: 13px; padding: 4px 3px;}
            QLabel#athlete {font-size: 23px;}
            QLabel#clock {font-size: 34px;}
            QLabel#pageTitle {font-size: 18px;}
            QLabel#cornerTitle {font-size: 14px; padding: 3px 7px;}
            QPushButton[corner] {font-size: 15px;}
        """ if compact else ""
        if short or narrow:
            compact_style += """
                QPushButton, QComboBox, QSpinBox {font-size: 12px; padding: 2px;}
                QLabel#athlete {font-size: 18px;}
                QLabel#cornerTitle {padding: 1px 5px;}
                QFrame#deskCard {border: none;}
                QLabel#clock {font-size: 26px;}
                QLabel#boardChip {padding: 2px;}
                QPushButton[corner] {font-size: 13px;}
            """
        for frame in self.pages.findChildren(QFrame):
            if frame.objectName() in ("red", "blue", "clockChip", "deskCard") and frame.layout():
                inset = 3 if short else 9
                frame.layout().setContentsMargins(inset, inset, inset, inset)
        self.pages.setStyleSheet(compact_style)
        for points in self.corner_labels:
            points[1].setMinimumHeight(36 if short else 46 if compact else 68)

    def toggle_window_size(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def persist(self):
        self.storage.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.storage.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(self.state, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(self.storage)

    def record(self):
        match = self.state["match"]
        if match:
            red, blue = self.red_score.value(), self.blue_score.value()
            if (red, blue) != (match.get("red_score", 0), match.get("blue_score", 0)):
                match.setdefault("score_events", []).append(dict(red=red, blue=blue,
                    period=self.period.value(), remaining=self.seconds_left()))
            match.update(waiting=self.wait_seconds(), remaining=self.seconds_left(), red_score=self.red_score.value(),
                         blue_score=self.blue_score.value(), period=self.period.value(),
                         red_passivity=self.passivity_fields[0].value(), blue_passivity=self.passivity_fields[1].value(),
                         winner=self.winner.currentData(), reason=self.reason.currentText())
        self.persist()

    def load_controls(self):
        self.passivity_timer.stop()
        self.passive_side = None
        self.wait_deadline = None
        self.wait_remaining = (self.state['match'] or {}).get('waiting', 120)
        match = self.state["match"] or {}
        for widget in (self.remaining, self.red_score, self.blue_score, self.period, self.winner, self.reason, *self.passivity_fields):
            widget.blockSignals(True)
        self.remaining.setMaximum(match["seconds"] if match.get("scoreless") else 3600)
        self.remaining.setValue(match.get("remaining", match.get("seconds", 180)))
        self.red_score.setValue(match.get("red_score", 0))
        self.blue_score.setValue(match.get("blue_score", 0))
        self.period.setValue(match.get("period", 1))
        for side, field in zip(("red", "blue"), self.passivity_fields):
            field.setValue(match.get(side + "_passivity", 0))
        self.winner.setCurrentIndex(max(0, self.winner.findData(match.get("winner", ""))))
        reasons = match.get("reasons", [])
        self.reason.clear()
        self.reason.setEditable(not reasons)
        self.reason.addItems(reasons)
        special = ("Сдача", "Невозможность продолжать", "Неявка",
                   "Несоответствие экипировки", "По предупреждениям", "Дополнительное время")
        if match.get("scoreless"):
            special = ("Нокаут", "Досрочная победа")
        for side, menu in self.outcome_menus.items():
            menu.clear()
            for reason in special:
                if not reasons or reason in reasons:
                    menu.addAction(reason, lambda value=side, outcome=reason: self.choose_winner(value, outcome))
        self.reason.setCurrentIndex(-1)
        self.reason.setCurrentText(match.get("reason", ""))
        draw = self.winner.findData("draw")
        if reasons and draw >= 0:
            self.winner.removeItem(draw)
        elif not reasons and draw < 0:
            self.winner.addItem("Ничья", "draw")
        for widget in (self.remaining, self.red_score, self.blue_score, self.period, self.winner, self.reason, *self.passivity_fields):
            widget.blockSignals(False)

    def save_controls(self):
        match = self.state["match"] or {}
        if self.passivity_timer.isActive() and (
                self.red_score.value(), self.blue_score.value()) != (match.get("red_score", 0), match.get("blue_score", 0)):
            self.passivity_timer.stop()
            self.passive_side = None
        if self.state["match"] and not self.state["pending"]:
            try:
                self.record()
            except OSError as error:
                self.status.setText(f"Локальное состояние не сохранено. {error}")
        self.render_score()

    def seconds_left(self):
        if self.deadline is not None:
            return max(0, int(self.deadline - monotonic() + 0.999))
        return self.remaining.value()

    def toggle_clock(self):
        if not self.toggle.isEnabled():
            return
        if self.deadline is None and self.remaining.value():
            self.state["match"].pop("judge_pause", None)
            self.state["match"]["bout_clock_started"] = True
            self.wait_remaining = self.wait_seconds()
            self.wait_deadline = None
            self.deadline = monotonic() + self.remaining.value()
        elif self.deadline is not None:
            left = self.seconds_left()
            self.deadline = None
            self.remaining.setValue(left)
            self.passivity_timer.stop()
            self.passive_side = None
        self.save_controls()
        self.update_controls()

    def add_point(self, field):
        if field.isEnabled():
            field.stepUp()

    def wait_seconds(self):
        if self.wait_deadline is None:
            return self.wait_remaining
        return max(0, int(self.wait_deadline - monotonic() + 0.999))

    def toggle_wait(self):
        if self.wait_seconds() == 0 or (self.state["match"] or {}).get("bout_clock_started"):
            return
        if self.wait_deadline is None:
            self.wait_deadline = monotonic() + self.wait_seconds()
        else:
            self.wait_remaining = self.wait_seconds()
            self.wait_deadline = None
        self.save_controls()

    def render_score(self):
        match = self.state["match"]
        category = match["category"] if match else "Ожидание схватки"
        minutes, seconds = divmod(self.seconds_left(), 60)
        clock = f"{minutes:02}:{seconds:02}" if match else "—"
        position = match.get("position", "—") if match else "—"
        self.category.setText(f"Ковёр {self.mat}   ·   Схватка {position}   ·   {category}")
        self.clock.setText(clock)
        self.clock_period.setText(f"Период {self.period.value()}")
        self.clock_state.setText("Идёт время" if self.deadline is not None else "Время истекло" if clock == "00:00" else "На паузе")
        scores = (self.red_score.value(), self.blue_score.value())
        passivity = tuple(field.value() for field in self.passivity_fields)
        for side, score, (name_label, points_label) in zip(("red", "blue"), scores, self.corner_labels):
            full_name = match[side] if match else "—"
            name_label.setToolTip(full_name)
            name_label.setText(name_label.fontMetrics().elidedText(
                full_name, Qt.ElideRight, max(120, name_label.width() - 12)))
            points_label.setText(str(score) if match else "—")
        if match and match.get("judge_pause"):
            self.clock_state.setText(match["judge_pause"])
        for (side, title), button in self.event_buttons.items():
            count = self.warning_count(side)
            button.setText(f"{button.property('shortLabel')} · {count}/4")
        if self.passivity_timer.isActive():
            remaining = (self.passivity_timer.remainingTime() + 999) // 1000
            self.clock_state.setText(f"Пассивность · {remaining} с")
        for side, button in self.victory_buttons.items():
            button.setChecked(self.winner.currentData() == side)
        waiting = self.wait_seconds()
        pause_wait = self.wait_deadline is not None and waiting
        wait_caption = "Третий вызов" if not waiting else "Второй вызов" if waiting <= 60 else "Первый вызов"
        self.wait_button.setText("Пауза · " + wait_caption if pause_wait else wait_caption if not waiting else "Вызов")
        self.toggle.setIcon(self.play_icon if self.deadline is None else self.pause_icon)
        pending = self.state["pending"]
        self.wait_button.setEnabled(bool(waiting and match and not pending and not match.get("bout_clock_started")))
        if match and pending and pending["action"] == "result":
            match = {**match, "board_outcome": pending["data"]["reason"]}
        self.display.refresh(match, clock, waiting, scores, passivity)

    def edit_board(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Оформление табло · Ковёр " + str(self.mat))
        layout = QVBoxLayout(dialog)
        preview = Scoreboard(self.mat)
        preview.setParent(dialog)
        preview.setMinimumSize(320,180)
        preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        preview.refresh(dict(red="Антон Орлов", blue="Илья Волков", position=3,
                             category="Грэпплинг · М · 16–17 · 63 кг", stage="Финал"),
                        "03:25", 90, [7,12], [1,2])
        layout.addWidget(preview, 1)
        fields = {}
        def redraw(*args):
            for key, widget in fields.items():
                if isinstance(widget, QCheckBox):
                    preview.options[key] = widget.isChecked()
                elif isinstance(widget, QComboBox):
                    preview.options[key] = widget.currentIndex()+1
                else:
                    preview.options[key] = widget.value()
            preview.update()

        controls = QWidget()
        form = QFormLayout(controls)
        for key,title in (("score","Счёт"),("names","Имена"),("clock","Таймер")):
            row = QHBoxLayout()
            check = fields[key] = QCheckBox(title)
            row.addWidget(check)
            size = fields[key+"_size"] = QSpinBox()
            size.setRange(40,150)
            size.setSuffix(" %")
            size.setSingleStep(5)
            row.addWidget(size)
            if key == "score":
                combo = fields["digits"] = QComboBox()
                combo.addItems(["7 : 12","07 : 12","007 : 012"])
                row.addWidget(combo)
            if key == "clock":
                zero = fields["leading_zero"] = QCheckBox("03:25 вместо 3:25")
                row.addWidget(zero)
            form.addRow(row)
        for key,title in (("category","Категория, вес и этап"),("numbers","Номер ковра и схватки"),
                          ("marks","Пассивность"),("waiting","Время ожидания")):
            fields[key] = QCheckBox(title)
            form.addRow(fields[key])
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(controls)
        scroll.setMinimumHeight(120)
        layout.addWidget(scroll,1)
        for widget in fields.values():
            if isinstance(widget,QCheckBox):
                widget.toggled.connect(redraw)
            elif isinstance(widget,QComboBox):
                widget.currentIndexChanged.connect(redraw)
            else:
                widget.valueChanged.connect(redraw)

        def populate(options):
            for key, widget in fields.items():
                if isinstance(widget,QCheckBox):
                    widget.setChecked(options[key])
                elif isinstance(widget,QComboBox):
                    widget.setCurrentIndex(options[key]-1)
                else:
                    widget.setValue(options[key])
            redraw()
        populate(self.display.options)
        buttons = QDialogButtonBox()
        buttons.addButton("Сбросить",QDialogButtonBox.ResetRole).clicked.connect(lambda: populate(BOARD_DEFAULTS))
        buttons.addButton("Отмена",QDialogButtonBox.RejectRole)
        buttons.addButton("Применить",QDialogButtonBox.AcceptRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.resize(620,min(730,self.screen().availableGeometry().height()-60))
        if dialog.exec_() == QDialog.Accepted:
            self.display.options = preview.options.copy()
            for key,value in self.display.options.items():
                self.settings.setValue(self.board_key + key,value)
            self.display.update()

    def fill_settings_menu(self):
        self.settings_menu.clear()
        self.settings_menu.addAction("Оформление табло…", self.edit_board)
        self.settings_menu.addSeparator()
        match = self.state.get("match") or {}
        events = match.get("score_events", [])
        if events:
            lines = [f"{e['period']} · {e['remaining']//60}:{e['remaining']%60:02d} · {e['red']} : {e['blue']}" for e in events]
            self.settings_menu.addAction("Журнал счёта", lambda: QMessageBox.information(self, "Журнал счёта", "\n".join(lines)))
            if not self.state["pending"]:
                prior = events[-2] if len(events) > 1 else {"red": 0, "blue": 0}
                def undo_score():
                    self.red_score.blockSignals(True)
                    self.red_score.setValue(prior["red"])
                    self.red_score.blockSignals(False)
                    self.blue_score.setValue(prior["blue"])
                    self.save_controls()
                self.settings_menu.addAction("Вернуть предыдущий счёт", undo_score)
            self.settings_menu.addSeparator()
        selected = self.settings.value("displayScreen", "", type=str)
        for screen_name, label in [("", "Табло · автоматически"), *(
                (screen.name(), f"Табло · экран {i} ({screen.geometry().width()}×{screen.geometry().height()})")
                for i, screen in enumerate(QApplication.screens(), 1))]:
            action = self.settings_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(screen_name == selected)
            action.triggered.connect(lambda checked, name=screen_name:
                                     self.settings.setValue("displayScreen", name))

    def show_display(self):
        screens = QApplication.screens()
        selected = self.settings.value("displayScreen", "", type=str)
        screen = next((item for item in screens if item.name() == selected), None) if selected else None
        if screen is None:
            screen = next((item for item in screens if item is not self.screen()), None)
        if screen:
            self.display.setGeometry(screen.geometry())
            self.display.showFullScreen()
        else:
            self.display.resize(880, 460)
            self.display.showNormal()

    def update_controls(self):
        active = bool(self.state["match"] and not self.state["pending"])
        queue_visible = self.showing_queue or not self.state["match"]
        self.pages.setCurrentIndex(0 if queue_visible else 1)
        self.queue_tab.setChecked(queue_visible)
        self.fight_tab.setChecked(not queue_visible)
        self.fight_tab.setEnabled(bool(self.state["match"]))
        idle = not self.state["match"] and not self.state["pending"]
        local = bool(self.state["reserved"])
        self.open_match.setEnabled(bool(idle and self.queue.currentItem() and
                                        (local or not self.state["outbox"] and not self.connection_error)))
        self.reserve_button.setEnabled(bool(idle and not local and self.queue.currentItem() and
                                            not self.state["outbox"] and not self.connection_error))
        unsent = sum(item["action"] == "result" for item in self.state["outbox"])
        pending = self.state["pending"]
        if pending and pending["action"] == "result":
            unsent += 1
        self.delivery.setText(f"В резерве: {len(self.state['reserved'])}    Неподтверждённых результатов: {unsent}")
        for widget in (self.wait_button, self.red_score, self.blue_score, self.period, self.toggle, self.reason, self.winner, self.finish, *self.victory_buttons.values(), *self.point_buttons, *self.passivity_fields):
            widget.setEnabled(active)
        match = self.state["match"] or {}
        reasons = match.get("reasons", [])
        scoreless = match.get("scoreless", False)
        for widget in self.score_widgets:
            widget.setVisible(not scoreless)
        for widget in (self.red_score, self.blue_score, self.period, *self.passivity_fields):
            widget.setEnabled(active and not scoreless)
        for widget in (self.red_score, self.blue_score, *self.scoring_buttons):
            widget.setEnabled(active and not scoreless and self.period.value() != 3)
        for button, reason in self.quick_results:
            button.setVisible(not scoreless)
            button.setEnabled(active and (not reasons or reason in reasons))
        for (side, _), button in self.event_buttons.items():
            button.setEnabled(active and self.warning_count(side) < 4)
            button.setVisible(not scoreless)
        can_extend = self.period.value() == 1 or (self.period.value() == 2 and match.get("positional_overtime"))
        self.extra.setEnabled(active and not scoreless and can_extend and self.remaining.value() == 0
                              and self.red_score.value() == self.blue_score.value())
        self.remaining.setEnabled(active and self.deadline is None)

    def enqueue(self, match, action, **fields):
        command = {"id": match["id"], "action": action,
                                 "data": {"operation": uuid4().hex, "version": match["version"], **fields}}
        if action == "result" and match.get("reserved"):
            if self.commit_local(match=None, outbox=self.state["outbox"] + [command]):
                self.status.setText("Результат записан на пульте. Ожидается подтверждение.")
            return
        self.state["pending"] = command
        try:
            self.persist()
        except OSError as error:
            self.state["pending"] = None
            self.status.setText(f"Локальная запись недоступна. Команда не отправлена. {error}")
            return
        self.next_poll = 0
        self.status.setText("Сохранено на пульте. Ожидается подтверждение сервера.")
        self.update_controls()

    def reserve_pairs(self):
        if self.queue_revision is None:
            return
        if QMessageBox.question(self, "Резерв ковра",
                "Закрепить до трёх свободных пар за этим пультом? До сдачи результатов перенести их нельзя.") != QMessageBox.Yes:
            return
        self.enqueue({"id": "reserve", "version": 1}, "reserve",
                     token=uuid4().hex, revision=self.queue_revision)

    def commit_local(self, **changes):
        previous = self.state
        self.state = {**previous, **changes}
        try:
            self.persist()
        except OSError as error:
            self.state = previous
            self.status.setText(f"Запись не выполнена: {error}")
            return False
        self.next_poll = 0
        self.load_controls()
        self.queue_signature = None
        self.apply_queue({"matches": self.state["reserved"]})
        self.update_controls()
        return True

    def start_reserved(self, match):
        command = {"id": match["id"], "action": "start",
                   "data": {"operation": uuid4().hex, "version": match["version"], "token": match["reserved"]}}
        remaining = [m for m in self.state["reserved"] if m["id"] != match["id"]]
        active = dict(match, version=match["version"] + 1, status="active")
        self.commit_local(match=active, reserved=remaining, outbox=self.state["outbox"] + [command])

    def start_match(self):
        item = self.queue.currentItem()
        if item:
            match = item.data(0, Qt.UserRole)
            if match.get("reserved"):
                self.start_reserved(match)
            else:
                self.enqueue(match, "start")

    def overtime(self):
        if not self.extra.isEnabled():
            return
        period = self.period.value() + 1
        self.period.setValue(period)
        self.remaining.setValue(self.state["match"].get("extra_seconds", 60) if period == 2 else 60)
        self.update_controls()

    def show_queue(self, visible):
        self.showing_queue = visible
        self.next_queue_poll = 0
        self.update_controls()

    def pause_for_corner(self, side, kind):
        if self.deadline is not None:
            self.toggle_clock()
        self.state["match"]["judge_pause"] = f"{kind} · {self.state['match'][side]}"
        self.save_controls()

    def warning_count(self, side):
        match = self.state["match"] or {}
        return match.get("warnings", {}).get(side, match.get(side + "_passivity", 0))

    def toggle_passivity(self, side):
        if self.passive_side == side:
            self.passivity_timer.stop()
            self.passive_side = None
        elif self.deadline is not None and self.warning_count(side) < 4:
            self.passive_side = side
            self.passivity_timer.start(15000)
        else:
            self.status.setText("Отсчёт пассивности доступен во время схватки.")
        self.render_score()

    def confirm_passivity(self):
        side, self.passive_side = self.passive_side, None
        if self.deadline is not None and side:
            self.toggle_clock()
            if QMessageBox.question(self, "Пассивность", "Судья подтвердил предупреждение за пассивность?") == QMessageBox.Yes:
                self.issue_warning(side, "passivity")

    def issue_warning(self, side, kind):
        match = self.state["match"]
        if not match or match.get("scoreless") or self.state["pending"] or self.warning_count(side) >= 4:
            return
        if kind == "illegal" and QMessageBox.question(self, "Предупреждение", "Судья подтвердил запрещённое действие?") != QMessageBox.Yes:
            return
        count = self.warning_count(side) + 1
        match.setdefault("warnings", {})[side] = count
        opponent = "blue" if side == "red" else "red"
        if kind == "passivity" and count < 4:
            marks = self.passivity_fields[0 if side == "red" else 1]
            marks.setValue(marks.value() + 1)
        if count == 4:
            if self.deadline is not None:
                self.toggle_clock()
            reason = "По предупреждениям" if self.reason.findText("По предупреждениям") >= 0 else "Дисквалификация"
            self.choose_winner(opponent, reason)
        elif self.period.value() == 1:
            self.add_point(self.blue_score if side == "red" else self.red_score)
        self.save_controls()
        self.update_controls()

    def choose_special_result(self, side, reason):
        margin = self.red_score.value() - self.blue_score.value()
        if side == "blue":
            margin = -margin
        if reason == "Техническое преимущество" and margin < 15:
            self.status.setText("Для технического преимущества нужна разница минимум 15 баллов.")
            return
        if reason == "По критериям" and margin:
            self.status.setText("Решение по критериям доступно при равном счёте.")
            return
        self.choose_winner(side, reason)

    def choose_winner(self, side, reason=None):
        if (self.state["match"] or {}).get("scoreless"):
            self.winner.setCurrentIndex(self.winner.findData(side))
            if reason:
                self.reason.setCurrentText(reason)
            self.render_score()
            return
        score = self.red_score.value(), self.blue_score.value()
        margin = score[0] - score[1] if side == "red" else score[1] - score[0]
        if reason is None:
            if self.period.value() == 3 and not margin:
                reason = "Дополнительное время"
                self.winner.setCurrentIndex(self.winner.findData(side))
                self.reason.setCurrentText(reason)
                self.render_score()
                return
            if margin < 0:
                self.status.setText("У выбранного угла меньше баллов. Проверьте счёт или выберите досрочный исход.")
                self.render_score()
                return
            reason = "По критериям" if margin == 0 else "По очкам"
            if margin >= 15 and self.reason.findText("Техническое преимущество") >= 0:
                reason = "Техническое преимущество"
        self.winner.setCurrentIndex(self.winner.findData(side))
        self.reason.setCurrentText(reason)
        self.render_score()

    def disqualify(self, side):
        match = self.state["match"]
        if QMessageBox.question(self, "Дисквалификация",
                                f"Дисквалифицировать спортсмена {match[side]}?") == QMessageBox.Yes:
            self.choose_winner("blue" if side == "red" else "red", "Дисквалификация")

    def submit_result(self):
        if not self.winner.currentData() or not self.reason.currentText().strip():
            self.status.setText("Выберите исход и укажите основание завершения.")
            return
        match = self.state["match"]
        winner = match.get(self.winner.currentData(), self.winner.currentText())
        score = "" if match.get("scoreless") else f"\nСчёт {self.red_score.value()} : {self.blue_score.value()}."
        if QMessageBox.question(self, "Сдать результат",
                                f"{winner} · {self.reason.currentText()}{score}\nСдать результат?") != QMessageBox.Yes:
            return
        if self.deadline is not None:
            self.toggle_clock()
        self.enqueue(self.state["match"], "result", score_events=self.state["match"].get("score_events", []), red_score=self.red_score.value(), blue_score=self.blue_score.value(),
                     winner=self.winner.currentData(), reason=self.reason.currentText().strip())

    def apply_queue(self, data):
        if "revision" in data:
            self.queue_revision = data["revision"]
        waiting = sorted((match for match in data["matches"] if match["status"] == "waiting" and not match.get("locked")),
                         key=lambda match: (match.get("position", 0), match.get("time", "")))
        if waiting == self.queue_signature:
            return
        self.queue_signature = waiting
        self.queue.clear()
        for match in waiting:
            position = str(match.get("position") or match.get("time") or "—")
            item = QTreeWidgetItem([position, match["category"], match["red"], match["blue"]])
            item.setData(0, Qt.UserRole, match)
            self.queue.addTopLevelItem(item)
        self.queue.setCurrentItem(self.queue.topLevelItem(0))

    def finish_request(self):
        pending = self.request_pending
        future, self.future = self.future, None
        try:
            result = future.result()
            if pending and self.state["outbox"] and pending == self.state["outbox"][0]:
                previous = self.state["outbox"]
                self.state["outbox"] = previous[1:]
                try:
                    self.persist()
                except OSError:
                    self.state["outbox"] = previous
                    raise
                self.next_poll = 0
                self.status.setText("Сервер подтвердил " + ("результат." if pending["action"] == "result" else "начало схватки."))
            elif pending and pending["action"] == "reserve":
                self.commit_local(reserved=result, pending=None)
            elif pending:
                old_state = self.state.copy()
                self.state["match"] = result if pending["action"] == "start" else None
                self.state["pending"] = None
                try:
                    self.persist()
                except OSError:
                    self.state = old_state
                    raise
                self.load_controls()
                self.showing_queue = False
                self.queue.clear()
                self.queue_signature = None
                self.status.setText("Схватка принята." if self.state["match"] else "Результат подтверждён сервером.")
            else:
                if "matches" in result and not self.state["reserved"] and not self.state["outbox"] and not self.state["pending"]:
                    self.apply_queue(result)
                if self.connection_error:
                    self.status.setText("Связь с сервером восстановлена.")
                elif self.status.text() == "Подключение…":
                    self.status.setText("Связь с сервером установлена.")
            self.connection_error = False
        except ServerError as error:
            self.connection_error = error.status >= 500
            if self.connection_error and pending:
                self.status.setText(f"Итог или команда сохранены. Ожидается повторная отправка. {error}")
            else:
                self.status.setText(str(error))
            if pending and error.status in (400, 409):
                if self.state["outbox"]:
                    self.conflict = True
                    self.status.setText(f"{error} Очередь сохранена. Обратитесь к секретарю.")
                elif pending["action"] in ("reserve", "start") or error.status == 400:
                    self.state["pending"] = None
                    try:
                        self.persist()
                    except OSError as storage_error:
                        self.state["pending"] = pending
                        self.status.setText(f"Локальная запись недоступна. {storage_error}")
                else:
                    self.conflict = True
                    self.status.setText(f"{error} Итог сохранён на пульте. Обратитесь к секретарю.")
        except (OSError, ValueError) as error:
            self.connection_error = True
            self.status.setText(f"Нет подтверждения. Повтор через несколько секунд. {error}")
        self.update_controls()

    def tick(self):
        if self.deadline is not None:
            left = self.seconds_left()
            self.remaining.setValue(left)
            if left == 0:
                self.deadline = None
                self.passivity_timer.stop()
                self.passive_side = None
                self.update_controls()
        self.render_score()
        if self.future:
            if self.future.done():
                self.finish_request()
            return
        if self.conflict or monotonic() < self.next_poll:
            return
        path = f"/api/mats/{self.mat}"
        pending = self.state["pending"]
        match = self.state["match"]
        self.next_poll = monotonic() + (1 if match and not pending and not self.connection_error else 2.5)
        if self.state["outbox"]:
            pending = self.state["outbox"][0]
        self.request_pending = pending
        if pending and pending["action"] == "reserve":
            self.future = self.executor.submit(request_json, self.server, self.key, path + "/reserve", pending["data"])
        elif pending:
            self.future = self.executor.submit(request_json, self.server, self.key,
                                               f'{path}/matches/{pending["id"]}/{pending["action"]}', pending["data"])
        elif match and self.showing_queue and monotonic() >= self.next_queue_poll:
            self.next_queue_poll = monotonic() + 3
            self.future = self.executor.submit(request_json, self.server, self.key, path + "/queue")
        elif match:
            data = {"id": match["id"], "remaining": self.seconds_left(), "period": self.period.value(),
                    "red_score": self.red_score.value(), "blue_score": self.blue_score.value(),
                    "red_passivity": self.passivity_fields[0].value(), "blue_passivity": self.passivity_fields[1].value(),
                    "board": self.display.options.copy(), "running": self.deadline is not None}
            self.future = self.executor.submit(request_json, self.server, self.key, path + "/live", data)
        else:
            self.future = self.executor.submit(request_json, self.server, self.key, path + "/queue")

    def closeEvent(self, event):
        try:
            if self.state["match"] and not self.state["pending"]:
                self.record()
        except OSError as error:
            self.status.setText(f"Не удалось сохранить текущую схватку. {error}")
            event.ignore()
            return
        self.ticker.stop()
        self.display.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)


def valid_address(server):
    try:
        address = urlsplit(server)
        return (address.scheme in ("http", "https") and bool(address.hostname) and not address.path
                and not address.query and not address.fragment and not address.username
                and not address.password and (address.port is None or address.port > 0))
    except ValueError:
        return False


def connect_dialog():
    dialog = QDialog()
    dialog.setWindowTitle("TURNO · Подключение судейского пульта")
    dialog.setMinimumWidth(390)
    dialog.setStyleSheet(STYLE)
    form = QFormLayout(dialog)
    form.setContentsMargins(20, 16, 20, 18)
    form.setSpacing(10)
    logo = QLabel()
    logo.setPixmap(brand_pixmap())
    logo.setAlignment(Qt.AlignCenter)
    logo.setStyleSheet("background:#0C1125;border-radius:10px;padding:5px;")
    form.addRow(logo)
    title = QLabel("ПОДКЛЮЧЕНИЕ СУДЕЙСКОГО ПУЛЬТА")
    title.setAlignment(Qt.AlignCenter)
    title.setStyleSheet("font-size:18px;font-weight:bold;color:#013CE0;")
    form.addRow(title)
    address = QLineEdit("http://127.0.0.1:18763")
    number = QSpinBox()
    number.setRange(1, 100)
    secret = QLineEdit()
    secret.setEchoMode(QLineEdit.Password)
    error = QLabel()
    error.setWordWrap(True)
    form.addRow("Адрес сервера", address)
    form.addRow("Ковёр", number)
    form.addRow("Ключ ковра", secret)
    form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
    buttons.button(QDialogButtonBox.Ok).setText("Подключить")
    buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
    form.addRow(buttons)

    def accept():
        if not valid_address(address.text().strip().rstrip("/")):
            error.setText("Укажите адрес в формате http://192.168.10.10:18763.")
        elif not secret.text().strip() or not secret.text().strip().isascii():
            error.setText("Введите код своего ковра из раздела «Ковры и коды подключения».")
        else:
            dialog.accept()

    buttons.accepted.connect(accept)
    buttons.rejected.connect(dialog.reject)
    if dialog.exec_() != QDialog.Accepted:
        return None
    return address.text().strip().rstrip("/"), number.value(), secret.text().strip()


def launch_desk(app, server, mat, key, storage, on_error):
    try:
        storage.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(storage) + ".lock")
        if not lock.tryLock():
            on_error("Это локальное хранилище уже открыто другим пультом.")
            return 1
        try:
            window = MatDesk(server, mat, key, storage)
            window.show()
            return app.exec_()
        finally:
            lock.unlock()
    except (ValueError, OSError, KeyError, TypeError) as error:
        on_error(f"Не удалось открыть файл состояния: {error}")
        return 1


class DeskArgumentParser(argparse.ArgumentParser):
    def print_help(self, file=None):
        if file is not None or sys.stdout is not None:
            return super().print_help(file)
        app = desk_application()
        QMessageBox.information(None, "Справка MatDesk", self.format_help())

    def error(self, message):
        if sys.stderr is not None:
            super().error(message)
        app = desk_application()
        QMessageBox.warning(None, "Параметры MatDesk", message)
        self.exit(2)


def desk_application():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    if getattr(sys, "frozen", False):
        icon_path = Path(sys._MEIPASS) / "scoreboard.ico"
    else:
        icon_path = Path(__file__).resolve().parents[1] / "server/tournament_web/static/scoreboard.ico"
    app.setWindowIcon(QIcon(str(icon_path)))
    return app


def main(argv=None):
    if sys.platform == "win32":
        from ctypes import windll
        windll.shell32.SetCurrentProcessExplicitAppUserModelID("IstokPro.MatDesk")
    if getattr(sys, "frozen", False) and not (sys.argv[1:] if argv is None else argv):
        app = desk_application()
        settings = connect_dialog()
        if settings is None:
            return 0
        server, mat, key = settings
        identity = sha256(server.encode()).hexdigest()[:12]
        directory = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MVPSportV2"
        return launch_desk(app, server, mat, key, directory / f"pilot-{identity}-mat-{mat}.json",
                           lambda message: QMessageBox.critical(None, "Судейский пульт", message))

    parser = DeskArgumentParser(description="Судейский пульт локального турнира")
    parser.add_argument("--server", required=True)
    parser.add_argument("--mat", type=int, required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--state", type=Path)
    args = parser.parse_args(argv)
    server = args.server.rstrip("/")
    if not valid_address(server):
        parser.error("Укажите адрес сервера в формате http://192.168.10.10:18763.")
    if args.mat < 1:
        parser.error("Номер ковра должен быть положительным.")
    try:
        key = args.key_file.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError) as error:
        parser.error(f"Не удалось прочитать файл ключа: {error}")
    if not key or not key.isascii():
        parser.error("Файл должен содержать непустой ASCII-ключ ковра.")
    app = desk_application()
    storage = args.state or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MVPSportV2" / f"pilot-mat-{args.mat}.json"
    return launch_desk(app, server, args.mat, key, storage, parser.error)


if __name__ == "__main__":
    sys.exit(main())
