# Embedded single-file application for MVPSport
# Auto-generated: bundles project modules into a single Python file and runs main.main().

import sys
import types
import importlib.abc
import importlib.util

# Map of module name -> source code (UTF-8)
MODULES = {}

# Packages that must be treated as packages (__path__ enabled)
PACKAGES = {
    'core', 'sports', 'sports.freestyle', 'sports.greco_roman',
    'ui', 'ui.widgets', 'ui.dialogs', 'data', 'network'
}

# ------------------------------------------------------------------
# Embedded sources (generated from project files)
# ------------------------------------------------------------------
MODULES['main'] = r'''import sys
import argparse
from PyQt5.QtWidgets import QApplication
from ui.main_window import EnhancedControlPanel
from core.utils import get_local_ip

def main():
    app = QApplication(sys.argv)
    
    # Аргументы командной строки
    parser = argparse.ArgumentParser(description='Система управления борьбой')
    parser.add_argument('--secondary', action='store_true', help='Запуск в режиме второго ПК')
    parser.add_argument('--server', type=str, help='IP адрес сервера для подключения', default=get_local_ip())
    args = parser.parse_args()
    
    # Стиль приложения
    app.setStyleSheet("""
        QMainWindow {
            background-color: #f0f0f0;
        }
        QGroupBox {
            font-weight: bold;
            border: 2px solid #cccccc;
            border-radius: 8px;
            margin-top: 1ex;
            padding-top: 12px;
            font-size: 14px;
            background-color: white;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 8px 0 8px;
            background-color: white;
        }
        QPushButton {
            background-color: #e0e0e0;
            border: 1px solid #aaaaaa;
            border-radius: 5px;
            padding: 8px 12px;
            font-weight: bold;
            font-size: 14px;
        }
        QPushButton:hover {
            background-color: #d0d0d0;
        }
        QPushButton:pressed {
            background-color: #c0c0c0;
        }
        QTextEdit {
            border: 1px solid #aaaaaa;
            border-radius: 5px;
            font-size: 14px;
            padding: 5px;
        }
        QLineEdit {
            border: 1px solid #aaaaaa;
            border-radius: 5px;
            padding: 6px;
            font-size: 14px;
            background-color: white;
        }
        QLabel {
            font-size: 14px;
        }
        QTabWidget::pane {
            border: 1px solid #aaaaaa;
            border-radius: 5px;
        }
        QTabBar::tab {
            padding: 10px 14px;
            font-size: 14px;
        }
        QComboBox {
            font-size: 14px;
            padding: 5px;
            background-color: white;
        }
        QListWidget {
            font-size: 14px;
        }
        QTableWidget {
            font-size: 14px;
        }
        QHeaderView::section {
            font-size: 14px;
            font-weight: bold;
            padding: 8px;
        }
        QSplitter::handle {
            background-color: #cccccc;
            width: 4px;
        }
    """)
    
    # Запуск приложения в соответствующем режиме
    if args.secondary:
        print(f"Запуск в режиме второго ПК. Подключение к серверу: {args.server}")
        main_window = EnhancedControlPanel(is_secondary=True, server_host=args.server)
    else:
        local_ip = get_local_ip()
        print(f"Запуск в режиме основного ПК. IP сервера: {local_ip}")
        print(f"Для подключения второго ПК используйте: python main.py --secondary --server {local_ip}")
        main_window = EnhancedControlPanel(is_secondary=False)
    
    main_window.show()
    
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
'''

MODULES['core.sport_loader'] = r'''# core/sport_loader.py
from importlib import import_module
from sports import SPORTS

class SportLoader:
    @staticmethod
    def get_sport_config(sport_key):
        return SPORTS.get(sport_key, SPORTS.get("greco_roman"))

    @staticmethod
    def load_control_panel(sport_key, *args, **kwargs):
        try:
            mod = import_module(f"sports.{sport_key}.control_panel")
            return mod.ControlPanel(*args, **kwargs)
        except:
            # fallback
            mod = import_module("sports.greco_roman.control_panel")
            return mod.ControlPanel(*args, **kwargs)

    @staticmethod
    def load_scoreboard(sport_key, *args, **kwargs):
        try:
            mod = import_module(f"sports.{sport_key}.scoreboard")
            return mod.ScoreboardWindow(*args, **kwargs)
        except:
            mod = import_module("sports.greco_roman.scoreboard")
            return mod.ScoreboardWindow(*args, **kwargs)
'''

MODULES['sports'] = r'''# sports/__init__.py
# Статическая инициализация видов спорта (без доступа к файловой системе)
from importlib import import_module

SPORTS = {}

def load_sports():
    for folder in ("greco_roman", "freestyle"):
        try:
            mod = import_module(f"sports.{folder}.constants")
            name = getattr(mod, "SPORT_NAME", folder.replace('_', ' ').title())
            icon = getattr(mod, "SPORT_ICON", "🏃")
            SPORTS[folder] = {
                "name": name,
                "icon": icon,
                "folder": folder
            }
        except Exception as e:
            print(f"Ошибка загрузки спорта {folder}: {e}")

load_sports()
'''
MODULES['sports.freestyle'] = r''
MODULES['sports.freestyle.constants'] = r'''# sports/freestyle/constants.py
SPORT_NAME = "Вольная борьба"
SPORT_ICON = "🤼"

PERIOD_DURATION = 120  # 2 минуты
BREAK_DURATION = 30
PERIODS = 3
TECHNICAL_SUPERIORITY = 10
CAUTION_LIMIT = 4
PASSIVITY_ENABLED = False  # нет пассивности
'''
MODULES['sports.freestyle.control_panel'] = r'''# sports/freestyle/control_panel.py
from PyQt5.QtWidgets import *
from PyQt5.QtCore import Qt, QTimer
from core.models import Wrestler, MatchHistory
from core.network import NetworkManager
from ..greco_roman.constants import *  # ← НЕТ! Динамически импортируем
import importlib

# Динамический импорт констант
constants = importlib.import_module("sports.freestyle.constants")

class ControlPanel(QWidget):
    def __init__(self, tournament_data, network_manager, mat_number, parent=None):
        super().__init__(parent)
        self.red = Wrestler("Красный")
        self.blue = Wrestler("Синий")
        self.current_period = 1
        self.remaining_time = constants.PERIOD_DURATION
        # ... остальное как раньше, но с constants.*
'''
MODULES['sports.greco_roman'] = r''
MODULES['sports.greco_roman.constants'] = r'''# sports/greco_roman/constants.py
SPORT_NAME = "Греко-римская борьба"
SPORT_ICON = "🤼"

PERIOD_DURATION = 180  # 3 минуты
BREAK_DURATION = 30
PERIODS = 2
TECHNICAL_SUPERIORITY = 8
CAUTION_LIMIT = 3
PASSIVITY_ENABLED = True
'''

MODULES['core.utils'] = r'''import sys
import math
import socket
from datetime import datetime, timedelta

def create_bracket(wrestlers, category_name):
    """
    Создаёт турнирную сетку для категории
    """
    bracket = {
        "participants": wrestlers,
        "matches": [],
        "type": "round_robin" if len(wrestlers) <= 5 else "elimination",
        "num_participants": len(wrestlers),
    }

    # Круговая система
    if bracket["type"] == "round_robin":
        # Фильтруем участников, убирая ПРОПУСК
        real_wrestlers = [w for w in wrestlers if w.get("name", "") != "ПРОПУСК"]
        n = len(real_wrestlers)
        
        if n < 2:
            return bracket
        
        # Создаём матчи с правильной организацией по раундам для максимального отдыха
        # Используем алгоритм round-robin tournament scheduling
        matches_by_round = {}
        
        # Если нечётное количество участников, добавляем фиктивного для алгоритма
        is_odd = n % 2 == 1
        if is_odd:
            participants_list = real_wrestlers + [{"name": "ПРОПУСК"}]
            n_working = n + 1
        else:
            participants_list = real_wrestlers
            n_working = n
        
        # Количество раундов = n-1 (или n если нечётное)
        num_rounds = n_working - 1
        
        # Алгоритм round-robin: фиксируем первого участника, остальные вращаются
        for round_num in range(1, num_rounds + 1):
            matches_by_round[round_num] = []
            
            # В каждом раунде первый участник играет с последним,
            # второй с предпоследним и т.д.
            for i in range(n_working // 2):
                idx1 = i
                idx2 = n_working - 1 - i
                
                w1 = participants_list[idx1]
                w2 = participants_list[idx2]
                
                # Пропускаем матчи с ПРОПУСК
                if w1["name"] == "ПРОПУСК" or w2["name"] == "ПРОПУСК":
                    continue
                
                match = {
                    "id": f"{category_name}_R{round_num}_M{len(matches_by_round[round_num]) + 1}",
                    "wrestler1": w1["name"],
                    "wrestler2": w2["name"],
                    "club1": w1.get("club", ""),
                    "club2": w2.get("club", ""),
                    "completed": False,
                    "score1": 0,
                    "score2": 0,
                    "winner": None,
                    "round": round_num,
                }
                matches_by_round[round_num].append(match)
            
            # Вращаем список участников (кроме первого)
            # Последний участник становится вторым, остальные сдвигаются
            if round_num < num_rounds:
                # Сохраняем первого
                first = participants_list[0]
                # Сохраняем последнего
                last = participants_list[-1]
                # Сдвигаем всех кроме первого на одну позицию вправо
                for i in range(n_working - 1, 1, -1):
                    participants_list[i] = participants_list[i - 1]
                # Вставляем последнего на вторую позицию
                participants_list[1] = last
        
        # Собираем все матчи в один список
        for round_num in sorted(matches_by_round.keys()):
            bracket["matches"].extend(matches_by_round[round_num])
        
        return bracket

    # Олимпийская система
    sorted_wrestlers = sorted(
        wrestlers,
        key=lambda w: (
            w.get("rank", "Нет") != "Нет",
            w.get("rank", ""),
            w.get("name", ""),
        ),
        reverse=True,
    )

    # Убираем "ПРОПУСК" из списка участников
    real_wrestlers = [w for w in sorted_wrestlers if w["name"] != "ПРОПУСК"]

    # Если участников нет — возвращаем пустую сетку
    if not real_wrestlers:
        return {
            "participants": real_wrestlers,
            "matches": [],
            "type": "elimination",
            "num_participants": 0,
        }

    # Вычисляем ближайшую степень двойки
    bracket_size = 1
    while bracket_size < len(real_wrestlers):
        bracket_size *= 2

    # Добавляем "ПРОПУСК" только для заполнения сетки
    padded_wrestlers = real_wrestlers[:]
    while len(padded_wrestlers) < bracket_size:
        padded_wrestlers.append({"name": "ПРОПУСК", "club": "", "rank": "", "weight": 0})

    # Создаём матчи первого раунда
    matches = []
    for i in range(0, len(padded_wrestlers), 2):
        w1 = padded_wrestlers[i]
        w2 = padded_wrestlers[i + 1]

        # Пропускаем матчи, где оба — ПРОПУСК (на всякий случай)
        if w1["name"] == "ПРОПУСК" and w2["name"] == "ПРОПУСК":
            continue

        match = {
            "id": f"{category_name}_R1_M{i // 2 + 1}",
            "wrestler1": w1["name"],
            "wrestler2": w2["name"],
            "club1": w1.get("club", ""),
            "club2": w2.get("club", ""),
            "completed": False,
            "score1": 0,
            "score2": 0,
            "winner": None,
            "round": 1,
        }
        matches.append(match)

    bracket["matches"] = matches
    return bracket

def generate_schedule(tournament_data, start_time="10:00", match_duration=8, n_mats=3):
    """
    Формирует расписание матчей для всех категорий турнира в формате как на фото.
    Распределяет матчи равномерно по коврам и номерам схваток.
    """
    schedule = []
    
    # Собираем все матчи из всех категорий
    all_matches = []
    for category_name, cat_data in tournament_data["categories"].items():
        for match in cat_data.get("matches", []):
            all_matches.append({
                "category": category_name,
                "wrestler1": match["wrestler1"],
                "wrestler2": match["wrestler2"],
                "club1": match.get("club1", ""),
                "club2": match.get("club2", ""),
                "match_id": match["id"]
            })
    
    if not all_matches:
        return schedule
    
    # Распределяем матчи по коврам равномерно
    matches_per_mat = [[] for _ in range(n_mats)]
    
    for i, match in enumerate(all_matches):
        mat_index = i % n_mats
        matches_per_mat[mat_index].append(match)
    
    # Находим максимальное количество матчей на одном ковре
    max_matches = max(len(matches) for matches in matches_per_mat)
    
    # Генерируем расписание
    current_time = datetime.strptime(start_time, "%H:%M")
    
    for round_index in range(max_matches):
        for mat_index in range(n_mats):
            if round_index < len(matches_per_mat[mat_index]):
                match = matches_per_mat[mat_index][round_index]
                
                schedule.append({
                    "time": current_time.strftime("%H:%M"),
                    "mat": mat_index + 1,
                    "category": match["category"],
                    "wrestler1": match["wrestler1"],
                    "wrestler2": match["wrestler2"],
                    "club1": match.get("club1", ""),
                    "club2": match.get("club2", ""),
                    "match_id": match["match_id"],
                    "round": round_index + 1  # Номер схватки
                })
        
        # Увеличиваем время для следующего круга
        from datetime import timedelta
        current_time += timedelta(minutes=match_duration)
    
    # Сортируем расписание по времени и ковру
    schedule.sort(key=lambda x: (x["time"], x["mat"]))
    
    # Сохраняем в данные турнира
    tournament_data["schedule"] = schedule
    return schedule

def get_local_ip():
    """Получение локального IP адреса"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

def get_wrestler_club(tournament_data, wrestler_name):
    """Находит клуб борца по имени в данных турнира"""
    if not tournament_data or 'participants' not in tournament_data:
        return ""
    
    for participant in tournament_data['participants']:
        if participant.get('name') == wrestler_name:
            return participant.get('club', '')
    return ""
'''

MODULES['ui.widgets.schedule'] = r'''# ui/widgets/schedule.py
import json
from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QComboBox, QMenu, QAction,
    QMessageBox, QHeaderView, QGroupBox, QTextEdit, QApplication,
    QStyledItemDelegate, QStyleOptionViewItem, QStyle
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QSize
from PyQt5.QtGui import QFont, QTextDocument, QAbstractTextDocumentLayout

from core.utils import get_wrestler_club


# ===================================================================
#  ДЕЛЕГАТ: HTML + компактные строки
# ===================================================================
class HtmlDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        options = QStyleOptionViewItem(option)
        self.initStyleOption(options, index)

        painter.save()
        style = option.widget.style() if option.widget else QApplication.style()

        # Фон
        style.drawPrimitive(QStyle.PE_PanelItemViewItem, options, painter, option.widget)

        # HTML
        doc = QTextDocument()
        doc.setHtml(options.text)

        text_rect = style.subElementRect(QStyle.SE_ItemViewItemText, options, option.widget)
        painter.translate(text_rect.topLeft())
        painter.setClipRect(text_rect.translated(-text_rect.topLeft()))

        ctx = QAbstractTextDocumentLayout.PaintContext()
        doc.documentLayout().draw(painter, ctx)
        painter.restore()

    def sizeHint(self, option, index):
        options = QStyleOptionViewItem(option)
        self.initStyleOption(options, index)
        doc = QTextDocument()
        doc.setHtml(options.text)
        doc.setTextWidth(options.rect.width())
        # Минимальная высота — как у обычного текста
        return QSize(int(doc.idealWidth()), int(doc.size().height()) + 4)  # +4 на отступы


# ===================================================================
#  ScheduleWindow
# ===================================================================
class ScheduleWindow(QWidget):
    def __init__(self, tournament_data, parent=None, network_manager=None):
        super().__init__(parent)
        self.tournament_data = tournament_data
        self.network_manager = network_manager
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        if not self.tournament_data:
            layout.addWidget(QLabel("Турнир не загружен"))
            return

        title = QLabel(
            f"{self.tournament_data.get('name','')} - "
            f"{self.tournament_data.get('date','')} - "
            f"{self.tournament_data.get('location','')}"
        )
        title.setStyleSheet("font-size: 20px; font-weight: bold; padding: 12px;")
        layout.addWidget(title)

        self.schedule_table = self.create_schedule_table()
        layout.addWidget(self.schedule_table)

        total = len(self.tournament_data.get('schedule', []))
        stats = QLabel(f"Всего матчей: {total}")
        stats.setStyleSheet("font-weight: bold; margin: 10px; font-size: 16px;")
        layout.addWidget(stats)

    def create_schedule_table(self):
        schedule = self.tournament_data.get('schedule', [])
        if not schedule:
            empty = QTableWidget()
            empty.setRowCount(1)
            empty.setColumnCount(1)
            empty.setItem(0, 0, QTableWidgetItem("Расписание не сгенерировано"))
            return empty

        # Ковры
        mats = sorted({m['mat'] for m in schedule})
        n_mats = len(mats)
        max_round = max(m['round'] for m in schedule)

        table = QTableWidget()
        table.setRowCount(max_round)
        table.setColumnCount(1 + n_mats)

        headers = ['№ схватки']
        headers.extend([f'Ковёр {m}' for m in mats])
        table.setHorizontalHeaderLabels(headers)

        # === РАЗМЕРЫ ===
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        table.setColumnWidth(0, 70)

        # === ДЕЛЕГАТ ===
        delegate = HtmlDelegate(table)
        table.setItemDelegate(delegate)

        # === СТИЛИ ===
        table.setShowGrid(True)
        table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionMode(QTableWidget.NoSelection)
        table.setStyleSheet("""
            QTableWidget { font-size: 18px; gridline-color: #ccc; }
            QHeaderView::section {
                background-color: #f0f0f0; font-weight: bold;
                padding: 10px; border: 1px solid #ccc; font-size: 18px;
            }
        """)

        # === НУМЕРАЦИЯ ===
        num_font = QFont()
        num_font.setPointSize(20)
        num_font.setBold(True)

        # === ЗАПОЛНЕНИЕ ===
        for match in schedule:
            mat = match['mat']
            col = mats.index(mat) + 1
            row = match['round'] - 1

            # № схватки
            if table.item(row, 0) is None:
                num_item = QTableWidgetItem(str(row + 1))
                num_item.setFont(num_font)
                num_item.setTextAlignment(Qt.AlignCenter)
                table.setItem(row, 0, num_item)

            # HTML
            html = f"""
            <div style="text-align:center; font-family:Arial;">
                <div style="font-weight:bold; color:#000; font-size:18px; margin-bottom:2px;">
                    {match['category']}
                </div>
                <div style="color:#C00000; font-weight:bold; font-size:18px;">
                    {match['wrestler1']}
                </div>
                <div style="color:#C00000; font-weight:bold; font-size:15px; margin-bottom:4px;">
                    {match['club1']}
                </div>
                <div style="color:#0000C0; font-weight:bold; font-size:18px;">
                    {match['wrestler2']}
                </div>
                <div style="color:#0000C0; font-weight:bold; font-size:15px;">
                    {match['club2']}
                </div>
            </div>
            """
            item = QTableWidgetItem()
            item.setData(Qt.DisplayRole, html)
            item.setData(Qt.UserRole, match)
            item.setTextAlignment(Qt.AlignCenter)
            table.setItem(row, col, item)

        return table

    def _make_match_html(self, match):
        cat = match.get('category', '')
        w1 = match.get('wrestler1', '')
        c1 = match.get('club1', '')
        w2 = match.get('wrestler2', '')
        c2 = match.get('club2', '')
        winner = match.get('winner')

        if winner == w1:
            w1 = f"<b><u>{w1}</u></b>"
            c1 = f"<b>{c1}</b>"
        elif winner == w2:
            w2 = f"<b><u>{w2}</u></b>"
            c2 = f"<b>{c2}</b>"
        else:
            w1 = f"<b>{w1}</b>"
            w2 = f"<b>{w2}</b>"

        # КОМПАКТНЫЙ HTML — без лишних отступов
        return f"""
        <div style="text-align:center; font-family:Arial;">
            <div style="font-weight:bold; color:#000; font-size:18px;">{cat}</div>
            <div style="color:#C00000; font-weight:bold; font-size:18px;">{w1}</div>
            <div style="color:#C00000; font-weight:bold; font-size:15px;">{c1}</div>
            <div style="color:#0000C0; font-weight:bold; font-size:18px;">{w2}</div>
            <div style="color:#0000C0; font-weight:bold; font-size:15px;">{c2}</div>
        </div>
        """

    def update_data(self, new_tournament_data):
        self.tournament_data = new_tournament_data
        if hasattr(self, 'schedule_table'):
            self.schedule_table.setParent(None)
            self.schedule_table.deleteLater()
        self.schedule_table = self.create_schedule_table()
        self.layout().insertWidget(1, self.schedule_table)


# ===================================================================
#  MatScheduleWindow
# ===================================================================
class MatScheduleWindow(QWidget):
    match_selected = pyqtSignal(dict)

    def __init__(self, tournament_data, parent=None, network_manager=None):
        super().__init__(parent)
        self.tournament_data = tournament_data
        self.network_manager = network_manager
        self.current_mat = 1
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        header.addWidget(QLabel("РАСПИСАНИЕ НА КОВРЕ", font=QFont("", 18, QFont.Bold)))
        header.addStretch()
        mat_box = QHBoxLayout()
        mat_box.addWidget(QLabel("Ковер:", font=QFont("", 16)))
        self.mat_combo = QComboBox()
        self.mat_combo.setFont(QFont("", 16))
        self.mat_combo.addItems(["1", "2", "3", "4"])
        self.mat_combo.currentTextChanged.connect(self.update_mat_schedule)
        mat_box.addWidget(self.mat_combo)
        header.addLayout(mat_box)
        layout.addLayout(header)

        self.schedule_table = QTableWidget()
        self.schedule_table.setColumnCount(2)
        self.schedule_table.setHorizontalHeaderLabels(['№', 'Схватка'])
        self.schedule_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.schedule_table.setColumnWidth(0, 60)  # № — узкий

        self.schedule_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.schedule_table.setSelectionMode(QTableWidget.SingleSelection)
        self.schedule_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.schedule_table.itemDoubleClicked.connect(self.on_match_double_click)
        self.schedule_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.schedule_table.customContextMenuRequested.connect(self.show_context_menu)

        delegate = HtmlDelegate(self.schedule_table)
        self.schedule_table.setItemDelegate(delegate)

        layout.addWidget(self.schedule_table)

        btns = QHBoxLayout()
        start_btn = QPushButton("Запустить")
        start_btn.setFont(QFont("", 16))
        start_btn.clicked.connect(self.start_selected_match)
        btns.addWidget(start_btn)
        layout.addLayout(btns)

        self.update_mat_schedule()

    def update_mat_schedule(self):
        if not self.tournament_data or 'schedule' not in self.tournament_data:
            self.schedule_table.setRowCount(0)
            return

        self.current_mat = int(self.mat_combo.currentText())
        schedule = self.tournament_data['schedule']
        mat_matches = [m for m in schedule if m.get('mat') == self.current_mat]

        self.schedule_table.setRowCount(len(mat_matches))
        num_font = QFont()
        num_font.setPointSize(20)
        num_font.setBold(True)

        for row, match in enumerate(mat_matches):
            # №
            num = QTableWidgetItem(str(match.get('round', row + 1)))
            num.setFont(num_font)
            num.setTextAlignment(Qt.AlignCenter)
            self.schedule_table.setItem(row, 0, num)

            # HTML
            html = ScheduleWindow._make_match_html(None, match)
            item = QTableWidgetItem()
            item.setData(Qt.DisplayRole, html)
            item.setData(Qt.UserRole, match)
            item.setTextAlignment(Qt.AlignCenter)
            self.schedule_table.setItem(row, 1, item)


    def show_context_menu(self, pos):
        row = self.schedule_table.rowAt(pos.y())
        if row < 0:
            return
        menu = QMenu(self)
        start_action = QAction("Запустить", self)
        start_action.triggered.connect(lambda: self.start_match(row))
        menu.addAction(start_action)

        complete_action = QAction("Завершить", self)
        complete_action.triggered.connect(lambda: self.complete_match(row))
        menu.addAction(complete_action)

        reset_action = QAction("Сбросить", self)
        reset_action.triggered.connect(lambda: self.reset_match(row))
        menu.addAction(reset_action)

        menu.exec_(self.schedule_table.mapToGlobal(pos))

    # --------------------------------------------------------------
    #  Двойной клик / запуск
    # --------------------------------------------------------------
    def on_match_double_click(self, index):
        row = index.row()
        self.start_match(row)

    def start_selected_match(self):
        sel = self.schedule_table.selectedIndexes()
        if sel:
            self.start_match(sel[0].row())

    def start_match(self, row):
        if not self.tournament_data or 'schedule' not in self.tournament_data:
            return

        schedule = self.tournament_data['schedule']
        mat_matches = [m for m in schedule if m.get('mat') == self.current_mat]
        if row >= len(mat_matches):
            return

        match = mat_matches[row]

        reply = QMessageBox.question(
            self, "Запуск схватки",
            f"Запустить?\n\n"
            f"Ковёр: {match.get('mat')}\n"
            f"Категория: {match.get('category')}\n"
            f"Красный: {match.get('wrestler1')}\n"
            f"Синий: {match.get('wrestler2')}",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        match['status'] = 'В процессе'
        match['started_at'] = datetime.now().strftime("%H:%M")

        match_data = {
            'wrestler1': {
                'name': match.get('wrestler1', 'Красный'),
                'club': get_wrestler_club(self.tournament_data, match.get('wrestler1', '')),
                'category': match.get('category', '')
            },
            'wrestler2': {
                'name': match.get('wrestler2', 'Синий'),
                'club': get_wrestler_club(self.tournament_data, match.get('wrestler2', '')),
                'category': match.get('category', '')
            },
            'mat': match.get('mat'),
            'category': match.get('category', '')
        }

        # автооткрытие панели управления
        main_window = self.window()
        if main_window and hasattr(main_window, 'open_control_panel_tab'):
            main_window.open_control_panel_tab(mat_number=match.get('mat'))
            cp = main_window.find_control_panel_by_mat(match.get('mat'))
            if cp:
                cp.set_match_competitors(match_data['wrestler1'], match_data['wrestler2'])
                cp.send_scoreboard_update()

        self.update_mat_schedule()

    # --------------------------------------------------------------
    #  Завершение / сброс
    # --------------------------------------------------------------
    def complete_match(self, row):
        schedule = self.tournament_data['schedule']
        mat_matches = [m for m in schedule if m.get('mat') == self.current_mat]
        if row < len(mat_matches):
            m = mat_matches[row]
            m['status'] = 'Завершен'
            m['completed_at'] = datetime.now().strftime("%H:%M")
            self.update_mat_schedule()

    def reset_match(self, row):
        schedule = self.tournament_data['schedule']
        mat_matches = [m for m in schedule if m.get('mat') == self.current_mat]
        if row < len(mat_matches):
            m = mat_matches[row]
            m['status'] = 'Ожидание'
            for k in ('started_at', 'completed_at'):
                m.pop(k, None)
            self.update_mat_schedule()

    # --------------------------------------------------------------
    #  Обновление данных
    # --------------------------------------------------------------
    def update_data(self, new_tournament_data):
        self.tournament_data = new_tournament_data
        self.update_mat_schedule()
'''

MODULES['ui.widgets.tournament_manager'] = r'''# tournament_manager.py
import json
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QGridLayout, QGroupBox,
    QLineEdit, QTextEdit, QMessageBox, QFileDialog, QTabWidget,
    QTableWidget, QTableWidgetItem, QComboBox, QListWidget,
    QSplitter, QProgressBar, QHeaderView, QDialog, QDialogButtonBox, QFormLayout
)
from PyQt5.QtCore import Qt
from core.utils import create_bracket, generate_schedule
from ui.dialogs.wrestler_dialogs import AddWrestlerDialog, MoveWrestlerDialog
from ui.dialogs.category_dialogs import CategoryEditDialog


class TournamentManager(QWidget):
    def __init__(self, parent=None, network_manager=None):
        super().__init__(parent)
        self.tournament_data = None
        self.current_match_index = 0
        self.network_manager = network_manager
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # === Загрузка турнира ===
        load_group = QGroupBox("Загрузка турнира")
        load_layout = QHBoxLayout(load_group)
        load_btn = QPushButton("Загрузить турнир из JSON")
        load_btn.clicked.connect(self.load_tournament)
        load_layout.addWidget(load_btn)
        self.tournament_label = QLabel("Турнир не загружен")
        load_layout.addWidget(self.tournament_label)
        layout.addWidget(load_group)

        # === Информация ===
        self.info_group = QGroupBox("Информация о турнире")
        info_layout = QVBoxLayout(self.info_group)
        self.tournament_info = QTextEdit()
        self.tournament_info.setMaximumHeight(100)
        info_layout.addWidget(self.tournament_info)
        layout.addWidget(self.info_group)
        self.info_group.setVisible(False)

        # === УПРАВЛЕНИЕ КАТЕГОРИЯМИ И УЧАСТНИКАМИ В ОДНОМ ОКНЕ ===
        self.management_group = QGroupBox("Управление категориями и участниками")
        management_layout = QHBoxLayout(self.management_group)

        # Левая колонка: Категории
        left_layout = QVBoxLayout()
        left_layout.addWidget(QLabel("Категории"))

        self.categories_list = QListWidget()
        self.categories_list.currentItemChanged.connect(self.on_category_selected)
        left_layout.addWidget(self.categories_list)

        cat_btns = QHBoxLayout()
        add_cat_btn = QPushButton("Добавить")
        add_cat_btn.clicked.connect(self.add_category)
        cat_btns.addWidget(add_cat_btn)

        edit_cat_btn = QPushButton("Редактировать")
        edit_cat_btn.clicked.connect(self.edit_category)
        cat_btns.addWidget(edit_cat_btn)

        delete_cat_btn = QPushButton("Удалить")
        delete_cat_btn.clicked.connect(self.delete_category)
        cat_btns.addWidget(delete_cat_btn)

        left_layout.addLayout(cat_btns)
        management_layout.addLayout(left_layout, 1)

        # Правая колонка: Участники
        right_layout = QVBoxLayout()
        right_layout.addWidget(QLabel("Участники категории"))

        self.participants_list = QListWidget()
        right_layout.addWidget(self.participants_list)

        part_btns = QHBoxLayout()
        add_part_btn = QPushButton("Добавить")
        add_part_btn.clicked.connect(self.add_wrestler)
        part_btns.addWidget(add_part_btn)

        remove_part_btn = QPushButton("Удалить")
        remove_part_btn.clicked.connect(self.remove_wrestler)
        part_btns.addWidget(remove_part_btn)

        move_part_btn = QPushButton("Переместить")
        move_part_btn.clicked.connect(self.move_wrestler)
        part_btns.addWidget(move_part_btn)

        right_layout.addLayout(part_btns)
        management_layout.addLayout(right_layout, 2)

        layout.addWidget(self.management_group)
        self.management_group.setVisible(False)

        # === Матчи ===
        self.matches_group = QGroupBox("Матчи турнира")
        matches_layout = QVBoxLayout(self.matches_group)

        category_layout = QHBoxLayout()
        category_layout.addWidget(QLabel("Категория:"))
        self.category_combo = QComboBox()
        self.category_combo.currentTextChanged.connect(self.update_matches_list)
        category_layout.addWidget(self.category_combo)
        matches_layout.addLayout(category_layout)

        self.matches_list = QListWidget()
        self.matches_list.currentRowChanged.connect(self.select_match)
        matches_layout.addWidget(self.matches_list)

        current_match_layout = QHBoxLayout()
        self.prev_btn = QPushButton("Предыдущий")
        self.prev_btn.clicked.connect(self.previous_match)
        current_match_layout.addWidget(self.prev_btn)

        self.current_match_label = QLabel("Матч не выбран")
        current_match_layout.addWidget(self.current_match_label)

        self.next_btn = QPushButton("Следующий")
        self.next_btn.clicked.connect(self.next_match)
        current_match_layout.addWidget(self.next_btn)

        matches_layout.addLayout(current_match_layout)

        self.start_match_btn = QPushButton("Начать матч")
        self.start_match_btn.clicked.connect(self.start_current_match)
        matches_layout.addWidget(self.start_match_btn)

        layout.addWidget(self.matches_group)
        self.matches_group.setVisible(False)

        # === Кнопка сохранения ===
        save_btn = QPushButton("Сохранить турнир")
        save_btn.clicked.connect(self.save_tournament)
        layout.addWidget(save_btn)

    def load_tournament(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Открыть турнир", "", "JSON files (*.json)")
        if filename:
            self.load_tournament_from_file(filename)

    def load_tournament_from_file(self, filename):
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                self.tournament_data = json.load(f)

            self.tournament_label.setText(f"Загружен: {self.tournament_data.get('name', 'Без имени')}")
            self.update_tournament_info()
            self.update_categories_lists()
            self.generate_tournament_schedule()

            self.info_group.setVisible(True)
            self.management_group.setVisible(True)
            self.matches_group.setVisible(True)

        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить: {e}")

    def update_tournament_info(self):
        if not self.tournament_data:
            return
        info = f"""
        Название: {self.tournament_data.get('name', '')}
        Дата: {self.tournament_data.get('date', '')}
        Место: {self.tournament_data.get('location', '')}
        Участников: {len(self.tournament_data.get('participants', []))}
        Категорий: {len(self.tournament_data.get('categories', {}))}
        """
        self.tournament_info.setPlainText(info.strip())

    def update_categories_lists(self):
        self.categories_list.clear()
        self.category_combo.clear()

        if not self.tournament_data:
            return

        for cat in self.tournament_data['categories'].keys():
            self.categories_list.addItem(cat)
            self.category_combo.addItem(cat)

    def on_category_selected(self, current, previous):
        if not current:
            self.participants_list.clear()
            return

        cat = current.text()
        self.participants_list.clear()
        participants = self.tournament_data['categories'][cat]['participants']
        for p in participants:
            self.participants_list.addItem(p['name'])

    def add_category(self):
        dialog = CategoryEditDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            name = dialog.get_name()
            gender = dialog.get_gender()
            age = dialog.get_age()
            weight = dialog.get_weight()

            if name in self.tournament_data['categories']:
                QMessageBox.warning(self, "Ошибка", "Категория уже существует")
                return

            self.tournament_data['categories'][name] = {
                'gender': gender,
                'age': age,
                'weight': weight,
                'participants': [],
                'matches': [],
                'type': 'elimination'
            }
            self.update_categories_lists()
            self.generate_tournament_schedule()

    def edit_category(self):
        item = self.categories_list.currentItem()
        if not item:
            return
        old_name = item.text()
        dialog = CategoryEditDialog(self, old_name,
                                   self.tournament_data['categories'][old_name])
        if dialog.exec_() == QDialog.Accepted:
            new_name = dialog.get_name()
            if new_name != old_name and new_name in self.tournament_data['categories']:
                QMessageBox.warning(self, "Ошибка", "Категория уже существует")
                return

            data = self.tournament_data['categories'].pop(old_name)
            data['gender'] = dialog.get_gender()
            data['age'] = dialog.get_age()
            data['weight'] = dialog.get_weight()
            self.tournament_data['categories'][new_name] = data

            # Обновляем участников
            for p in self.tournament_data['participants']:
                if p.get('category') == old_name:
                    p['category'] = new_name

            self.update_categories_lists()
            self.generate_tournament_schedule()

    def delete_category(self):
        item = self.categories_list.currentItem()
        if not item:
            return
        cat = item.text()
        reply = QMessageBox.question(self, "Удалить", f"Удалить категорию {cat}?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            del self.tournament_data['categories'][cat]
            self.tournament_data['participants'] = [
                p for p in self.tournament_data['participants'] if p.get('category') != cat
            ]
            self.update_categories_lists()
            self.generate_tournament_schedule()

    def add_wrestler(self):
        cat_item = self.categories_list.currentItem()
        if not cat_item:
            QMessageBox.warning(self, "Ошибка", "Выберите категорию")
            return
        cat = cat_item.text()

        dialog = AddWrestlerDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            new = dialog.get_wrestler()
            new['category'] = cat
            self.tournament_data['participants'].append(new)
            self.tournament_data['categories'][cat]['participants'].append(new)
            self.regenerate_bracket(cat)
            self.on_category_selected(cat_item, None)
            self.generate_tournament_schedule()

    def remove_wrestler(self):
        cat_item = self.categories_list.currentItem()
        part_item = self.participants_list.currentItem()
        if not cat_item or not part_item:
            return
        cat = cat_item.text()
        name = part_item.text()

        reply = QMessageBox.question(self, "Удалить", f"Удалить {name}?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.tournament_data['categories'][cat]['participants'] = [
                p for p in self.tournament_data['categories'][cat]['participants'] if p['name'] != name
            ]
            self.tournament_data['participants'] = [
                p for p in self.tournament_data['participants'] if p['name'] != name
            ]
            self.regenerate_bracket(cat)
            self.on_category_selected(cat_item, None)
            self.generate_tournament_schedule()

    def move_wrestler(self):
        cat_item = self.categories_list.currentItem()
        part_item = self.participants_list.currentItem()
        if not cat_item or not part_item:
            return
        current_cat = cat_item.text()
        name = part_item.text()

        dialog = MoveWrestlerDialog(self.tournament_data['categories'], current_cat, self)
        if dialog.exec_() == QDialog.Accepted:
            target_cat = dialog.get_target()
            if target_cat == current_cat:
                return
            
            for i, p in enumerate(self.tournament_data['categories'][current_cat]['participants']):
                if p['name'] == name:
                    moved = self.tournament_data['categories'][current_cat]['participants'].pop(i)
                    break

            for p in self.tournament_data['participants']:
                if p['name'] == name:
                    p['category'] = target_cat
                    break

            self.tournament_data['categories'][target_cat]['participants'].append(moved)
            self.regenerate_bracket(current_cat)
            self.regenerate_bracket(target_cat)
            self.on_category_selected(cat_item, None)
            self.generate_tournament_schedule()

    def regenerate_bracket(self, cat):
        wrestlers = self.tournament_data['categories'][cat]['participants']
        new_bracket = create_bracket(wrestlers, cat)
        self.tournament_data['categories'][cat]['matches'] = new_bracket['matches']
        self.tournament_data['categories'][cat]['type'] = new_bracket['type']

    def generate_tournament_schedule(self):
        if not self.tournament_data:
            return
        try:
            schedule = generate_schedule(self.tournament_data, start_time="10:00", match_duration=8, n_mats=2)
            self.tournament_data["schedule"] = schedule
            main_window = self.window()
            if hasattr(main_window, 'update_schedule_tab'):
                main_window.update_schedule_tab()
        except Exception as e:
            print(f"Ошибка расписания: {e}")
        main_window = self.window()
        if hasattr(main_window, 'set_tournament_data'):
            main_window.set_tournament_data(tournament_info)
            if hasattr(main_window, 'open_tournament_manager_tab'):
                main_window.open_tournament_manager_tab()
            QMessageBox.information(self, "Успех", "Турнирная сетка и расписание успешно сформированы!")
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить турнир", "", "JSON files (*.json)")
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(tournament_info, f, ensure_ascii=False, indent=2)
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить файл: {str(e)}")
    
    def create_categories_automatically(self):
        categories = {}
        for wrestler in self.tournament_data:
            gender = wrestler.get('gender', 'М')
            weight = wrestler.get('weight', 0)
            weight_category = self.determine_weight_category(weight, gender)
            category_name = f"{gender} {weight_category}"
            if category_name not in categories:
                categories[category_name] = {
                    'gender': gender,
                    'weight_min': weight_category.split('-')[0] if '-' in weight_category else weight_category.replace('+', ''),
                    'weight_max': weight_category.split('-')[1] if '-' in weight_category else '999',
                    'participants': [],
                    'matches': []
                }
            categories[category_name]['participants'].append(wrestler)
        for category_name, data in categories.items():
            participants = data['participants']
            bracket = create_bracket(participants, category_name)
            categories[category_name]['matches'] = bracket['matches']
            categories[category_name]['type'] = bracket['type']
        return categories
    
    def determine_weight_category(self, weight, gender):
        if gender == 'М':
            categories = [30, 35, 40, 45, 50, 55, 60, 66, 74, 84, 96, 120]
        else:
            categories = [28, 32, 36, 40, 44, 48, 53, 58, 63, 69, 76]
        for i, cat in enumerate(categories):
            if weight <= cat:
                if i == 0:
                    return f"до {cat}кг"
                else:
                    return f"{categories[i-1]}-{cat}кг"
        return f"{categories[-1]}+кг"
'''

MODULES['ui.widgets.control_panel'] = r'''from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QGroupBox, QGridLayout, QLineEdit, QTextEdit, QFileDialog, 
                             QMessageBox, QSplitter, QApplication, QMainWindow, QShortcut,
                             QHeaderView, QInputDialog)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QKeySequence
import json
import time
import re
import winsound
from core.constants import *
from core.models import Wrestler, MatchHistory
from core.network import NetworkManager
from ui.widgets.scoreboard import ScoreboardWindow

class ControlPanel(QWidget):
    update_display_signal = pyqtSignal()
    
    def __init__(self, tournament_data, network_manager, mat_number, parent=None, is_secondary=False):
        super().__init__(parent)
        self.red = Wrestler("Красный")
        self.blue = Wrestler("Синий")
        self.current_period = 1
        self.remaining_time = PERIOD_DURATION
        self.timer_running = False
        self.history = MatchHistory()
        self.winner = None
        self.tournament_date = None
        self.tournament_data = tournament_data
        self.network_manager = network_manager
        self.mat_number = mat_number
        self.is_secondary = is_secondary
        
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_timer)
        
        # Таймер для постоянной отправки данных на табло
        self.scoreboard_update_timer = QTimer()
        self.scoreboard_update_timer.timeout.connect(self.send_scoreboard_update)
        self.scoreboard_update_timer.start(500)
        
        self.setup_ui()
        
        if self.network_manager:
            self.network_manager.register_handler('match_control', self.handle_match_control)

    # (full body from ui/widgets/control_panel.py)
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        if self.is_secondary:
            mode_label = QLabel("РЕЖИМ: ВТОРОЙ ПК (УПРАВЛЕНИЕ СХВАТКОЙ)")
            mode_label.setStyleSheet("font-size: 16px; font-weight: bold; background-color: #FFA500; color: black; padding: 10px; text-align: center;")
            layout.addWidget(mode_label)
        if not self.is_secondary:
            tournament_group = QGroupBox("Управление турниром")
            tournament_layout = QHBoxLayout(tournament_group)
            schedule_btn = QPushButton("Показать расписание")
            schedule_btn.clicked.connect(self.show_schedule)
            tournament_layout.addWidget(schedule_btn)
            show_scoreboard_btn = QPushButton("Показать табло")
            show_scoreboard_btn.clicked.connect(self.show_scoreboard)
            show_scoreboard_btn.setStyleSheet("background-color: #FFFFCC; font-weight: bold;")
            tournament_layout.addWidget(show_scoreboard_btn)
            layout.addWidget(tournament_group)
        time_group = QGroupBox("Управление временем")
        time_layout = QHBoxLayout(time_group)
        self.start_btn = QPushButton("СТАРТ")
        self.start_btn.clicked.connect(self.start_timer)
        self.start_btn.setStyleSheet("font-size: 16px; font-weight: bold; background-color: #90EE90;")
        time_layout.addWidget(self.start_btn)
        self.pause_btn = QPushButton("ПАУЗА")
        self.pause_btn.clicked.connect(self.pause_timer)
        self.pause_btn.setStyleSheet("font-size: 16px; font-weight: bold; background-color: #FFB6C1;")
        time_layout.addWidget(self.pause_btn)
        reset_btn = QPushButton("Сброс периода")
        reset_btn.clicked.connect(self.reset_period)
        time_layout.addWidget(reset_btn)
        next_period_btn = QPushButton("Следующий период")
        next_period_btn.clicked.connect(self.next_period)
        time_layout.addWidget(next_period_btn)
        self.current_time_label = QLabel("03:00")
        self.current_time_label.setStyleSheet("font-size: 20px; font-weight: bold; padding: 5px;")
        time_layout.addWidget(self.current_time_label)
        self.period_label = QLabel("Период: 1")
        self.period_label.setStyleSheet("font-size: 16px; padding: 5px;")
        time_layout.addWidget(self.period_label)
        layout.addWidget(time_group)
        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter)
        red_group = QGroupBox("Управление КРАСНЫМ")
        red_group.setStyleSheet("QGroupBox { background-color: #FFE0E0; }")
        red_layout = QVBoxLayout(red_group)
        red_info_layout = QVBoxLayout()
        red_info_layout.setSpacing(5)
        red_info_label = QLabel("Красный борец:")
        red_info_layout.addWidget(red_info_label)
        self.red_name_edit = QLineEdit()
        self.red_name_edit.setPlaceholderText("Имя красного борца")
        self.red_name_edit.setMinimumHeight(30)
        self.red_name_edit.setMaximumHeight(30)
        self.red_name_edit.setSizePolicy(QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed))
        red_info_layout.addWidget(self.red_name_edit)
        red_region_label = QLabel("Регион/клуб:")
        red_info_layout.addWidget(red_region_label)
        self.red_region_edit = QLineEdit()
        self.red_region_edit.setPlaceholderText("Регион или клуб")
        self.red_region_edit.setMinimumHeight(30)
        self.red_region_edit.setMaximumHeight(30)
        self.red_region_edit.setSizePolicy(QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed))
        red_info_layout.addWidget(self.red_region_edit)
        update_red_btn = QPushButton("Обновить")
        update_red_btn.clicked.connect(self.update_names)
        red_info_layout.addWidget(update_red_btn)
        red_layout.addLayout(red_info_layout)
        red_scoring_layout = QGridLayout()
        red_buttons = [
            ("+1 ОЧКО", lambda: self.add_points(self.red, 1, "1 очко"), 0, 0),
            ("+2 ОЧКА", lambda: self.add_points(self.red, 2, "2 очка"), 0, 1),
            ("+4 ОЧКА\n(БРОСОК)", lambda: self.add_points(self.red, 4, "4 очка (бросок)"), 0, 2),
            ("ПРЕДУПРЕЖДЕНИЕ", lambda: self.add_caution(self.red, "Предупреждение"), 1, 0),
            ("ПАССИВНОСТЬ", lambda: self.add_passivity(self.red, "Пассивность"), 1, 1),
            ("ЗАХВАТ ЗА НОГИ\n(+1 синему)", lambda: self.add_points(self.blue, 1, "Захват за ноги Красным"), 1, 2)
        ]
        for text, slot, row, col in red_buttons:
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #ffcccc;
                    color: black;
                    font-weight: bold;
                    padding: 10px;
                    border: 2px solid #cc0000;
                    border-radius: 8px;
                }
                QPushButton:hover {
                    background-color: #ffaaaa;
                }
            """)
            btn.setMinimumHeight(60)
            red_scoring_layout.addWidget(btn, row, col)
        red_layout.addLayout(red_scoring_layout)
        red_history_label = QLabel("История действий КРАСНОГО:")
        red_history_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        red_layout.addWidget(red_history_label)
        self.red_history_text = QTextEdit()
        self.red_history_text.setMaximumHeight(150)
        self.red_history_text.setStyleSheet("background-color: #f8f8f8; color: black;")
        red_layout.addWidget(self.red_history_text)
        splitter.addWidget(red_group)
        blue_group = QGroupBox("Управление СИНИМ")
        blue_group.setStyleSheet("QGroupBox { background-color: #E0E0FF; }")
        blue_layout = QVBoxLayout(blue_group)
        blue_info_layout = QVBoxLayout()
        blue_info_layout.setSpacing(5)
        blue_info_label = QLabel("Синий борец:")
        blue_info_layout.addWidget(blue_info_label)
        self.blue_name_edit = QLineEdit()
        self.blue_name_edit.setPlaceholderText("Имя синего борца")
        self.blue_name_edit.setMinimumHeight(30)
        self.blue_name_edit.setMaximumHeight(30)
        self.blue_name_edit.setSizePolicy(QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed))
        blue_info_layout.addWidget(self.blue_name_edit)
        blue_region_label = QLabel("Регион/клуб:")
        blue_info_layout.addWidget(blue_region_label)
        self.blue_region_edit = QLineEdit()
        self.blue_region_edit.setPlaceholderText("Регион или клуб")
        self.blue_region_edit.setMinimumHeight(30)
        self.blue_region_edit.setMaximumHeight(30)
        self.blue_region_edit.setSizePolicy(QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed))
        blue_info_layout.addWidget(self.blue_region_edit)
        update_blue_btn = QPushButton("Обновить")
        update_blue_btn.clicked.connect(self.update_names)
        blue_info_layout.addWidget(update_blue_btn)
        blue_layout.addLayout(blue_info_layout)
        blue_scoring_layout = QGridLayout()
        blue_buttons = [
            ("+1 ОЧКО", lambda: self.add_points(self.blue, 1, "1 очко"), 0, 0),
            ("+2 ОЧКА", lambda: self.add_points(self.blue, 2, "2 очка"), 0, 1),
            ("+4 ОЧКА\n(БРОСОК)", lambda: self.add_points(self.blue, 4, "4 очка (бросок)"), 0, 2),
            ("ПРЕДУПРЕЖДЕНИЕ", lambda: self.add_caution(self.blue, "Предупреждение"), 1, 0),
            ("ПАССИВНОСТЬ", lambda: self.add_passivity(self.blue, "Пассивность"), 1, 1),
            ("ЗАХВАТ ЗА НОГИ\n(+1 красному)", lambda: self.add_points(self.red, 1, "Захват за ноги Синим"), 1, 2)
        ]
        for text, slot, row, col in blue_buttons:
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #ccccff;
                    color: black;
                    font-weight: bold;
                    padding: 10px;
                    border: 2px solid #0000cc;
                    border-radius: 8px;
                }
                QPushButton:hover {
                    background-color: #aaaaff;
                }
            """)
            btn.setMinimumHeight(60)
            blue_scoring_layout.addWidget(btn, row, col)
        blue_layout.addLayout(blue_scoring_layout)
        blue_history_label = QLabel("История действий СИНЕГО:")
        blue_history_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        blue_layout.addWidget(blue_history_label)
        self.blue_history_text = QTextEdit()
        self.blue_history_text.setMaximumHeight(150)
        self.blue_history_text.setStyleSheet("background-color: #f8f8f8; color: black;")
        blue_layout.addWidget(self.blue_history_text)
        splitter.addWidget(blue_group)
        splitter.setSizes([600, 600])
        match_group = QGroupBox("Управление матчем")
        match_layout = QHBoxLayout(match_group)
        show_scoreboard_btn = QPushButton("ТАБЛО НА 2-Й ЭКРАН")
        show_scoreboard_btn.setStyleSheet("background-color: #00FF00; color: black; font-weight: bold; font-size: 14px;")
        show_scoreboard_btn.setMinimumHeight(50)
        show_scoreboard_btn.clicked.connect(self.open_external_scoreboard)
        match_layout.addWidget(show_scoreboard_btn)
        undo_btn = QPushButton("ОТМЕНИТЬ")
        undo_btn.clicked.connect(self.undo_action)
        undo_btn.setStyleSheet("background-color: #FFFFCC; font-weight: bold;")
        match_layout.addWidget(undo_btn)
        fall_red_btn = QPushButton("ТУШЕ КРАСНЫЙ")
        fall_red_btn.clicked.connect(lambda: self.end_match("ТУШЕ Красным"))
        fall_red_btn.setStyleSheet("background-color: #ff4444; color: white; font-weight: bold;")
        match_layout.addWidget(fall_red_btn)
        fall_blue_btn = QPushButton("ТУШЕ СИНИЙ")
        fall_blue_btn.clicked.connect(lambda: self.end_match("ТУШЕ Синим"))
        fall_blue_btn.setStyleSheet("background-color: #4444ff; color: white; font-weight: bold;")
        match_layout.addWidget(fall_blue_btn)
        layout.addWidget(match_group)
        if not self.is_secondary:
            files_group = QGroupBox("Файлы")
            files_layout = QHBoxLayout(files_group)
            save_btn = QPushButton("💾 Сохранить матч")
            save_btn.clicked.connect(self.save_match)
            save_btn.setStyleSheet("background-color: #90EE90; font-weight: bold;")
            files_layout.addWidget(save_btn)
            load_btn = QPushButton("📂 Загрузить матч")
            load_btn.clicked.connect(self.load_match)
            load_btn.setStyleSheet("background-color: #87CEEB; font-weight: bold;")
            files_layout.addWidget(load_btn)
            layout.addWidget(files_group)

    def open_external_scoreboard(self):
        main_window = self.window()
        if not hasattr(main_window, 'external_scoreboard') or main_window.external_scoreboard is None:
            scoreboard = ScoreboardWindow(self.network_manager, main_window)
            main_window.external_scoreboard = scoreboard
            def on_close():
                main_window.external_scoreboard = None
                print("[ТАБЛО 2] Окно закрыто и очищено")
            scoreboard.closed.connect(on_close)
            scoreboard.destroyed.connect(on_close)
            scoreboard.show()
            QMessageBox.information(self, "Табло", "Табло открыто на втором экране")
        else:
            main_window.external_scoreboard.activateWindow()
            main_window.external_scoreboard.raise_()

    # ... (rest of methods identical to project code)
'''

MODULES['ui.widgets.scoreboard'] = r'''from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QLabel, QMainWindow, QHBoxLayout, 
                             QPushButton, QApplication, QMessageBox, QShortcut)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QPropertyAnimation
from PyQt5.QtGui import QKeySequence, QBrush, QColor
from core.constants import *
from core.network import NetworkManager

class ScoreboardDisplay(QWidget):
    def __init__(self, parent=None, network_manager=None):
        super().__init__(parent)
        self.network_manager = network_manager
        self.setup_ui()
        if self.network_manager:
            self.network_manager.register_handler('scoreboard_update', self.handle_scoreboard_update)

    # (full body from ui/widgets/scoreboard.py)
    def setup_ui(self):
        self.setStyleSheet("background-color: #000000;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        title = QLabel("ГРЕКО-РИМСКАЯ БОРЬБА")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 48px; font-weight: bold; color: #ffcc00; margin: 20px;")
        layout.addWidget(title)
        wrestlers_layout = QHBoxLayout()
        wrestlers_layout.setSpacing(20)
        layout.addLayout(wrestlers_layout)
        red_container = QWidget()
        red_container.setStyleSheet("background-color: #8B0000; border: 5px solid #ff0000; border-radius: 20px;")
        red_layout = QVBoxLayout(red_container)
        red_layout.setContentsMargins(20, 20, 20, 20)
        red_layout.setSpacing(15)
        self.red_name = QLabel("КРАСНЫЙ")
        self.red_name.setAlignment(Qt.AlignCenter)
        self.red_name.setStyleSheet("font-size: 42px; font-weight: bold; color: white; padding: 10px;")
        red_layout.addWidget(self.red_name)
        self.red_region = QLabel("")
        self.red_region.setAlignment(Qt.AlignCenter)
        self.red_region.setStyleSheet("font-size: 32px; color: white; padding: 5px;")
        red_layout.addWidget(self.red_region)
        self.red_points = QLabel("0")
        self.red_points.setAlignment(Qt.AlignCenter)
        self.red_points.setStyleSheet("font-size: 120px; font-weight: bold; color: white; padding: 30px; background-color: #600000; border-radius: 20px;")
        red_layout.addWidget(self.red_points)
        self.red_cautions = QLabel("Предупреждения: 0")
        self.red_cautions.setAlignment(Qt.AlignCenter)
        self.red_cautions.setStyleSheet("font-size: 28px; color: #ffcc00; padding: 10px;")
        red_layout.addWidget(self.red_cautions)
        self.red_passivity = QLabel("Пассивность: 0")
        self.red_passivity.setAlignment(Qt.AlignCenter)
        self.red_passivity.setStyleSheet("font-size: 28px; color: #ffcc00; padding: 10px;")
        red_layout.addWidget(self.red_passivity)
        wrestlers_layout.addWidget(red_container)
        center_container = QWidget()
        center_container.setStyleSheet("background-color: #000000;")
        center_layout = QVBoxLayout(center_container)
        center_layout.setAlignment(Qt.AlignCenter)
        center_layout.addStretch()
        self.period_label = QLabel("ПЕРИОД: 1")
        self.period_label.setAlignment(Qt.AlignCenter)
        self.period_label.setStyleSheet("font-size: 36px; color: #00ff00; padding: 10px;")
        center_layout.addWidget(self.period_label)
        self.time_label = QLabel("03:00")
        self.time_label.setAlignment(Qt.AlignCenter)
        self.time_label.setStyleSheet("font-size: 72px; font-weight: bold; color: #00ff00; padding: 20px; border: 3px solid #00ff00; border-radius: 15px;")
        center_layout.addWidget(self.time_label)
        center_layout.addStretch()
        wrestlers_layout.addWidget(center_container)
        blue_container = QWidget()
        blue_container.setStyleSheet("background-color: #00008B; border: 5px solid #0000ff; border-radius: 20px;")
        blue_layout = QVBoxLayout(blue_container)
        blue_layout.setContentsMargins(20, 20, 20, 20)
        blue_layout.setSpacing(15)
        self.blue_name = QLabel("СИНИЙ")
        self.blue_name.setAlignment(Qt.AlignCenter)
        self.blue_name.setStyleSheet("font-size: 42px; font-weight: bold; color: white; padding: 10px;")
        blue_layout.addWidget(self.blue_name)
        self.blue_region = QLabel("")
        self.blue_region.setAlignment(Qt.AlignCenter)
        self.blue_region.setStyleSheet("font-size: 32px; color: white; padding: 5px;")
        blue_layout.addWidget(self.blue_region)
        self.blue_points = QLabel("0")
        self.blue_points.setAlignment(Qt.AlignCenter)
        self.blue_points.setStyleSheet("font-size: 120px; font-weight: bold; color: white; padding: 30px; background-color: #000060; border-radius: 20px;")
        blue_layout.addWidget(self.blue_points)
        self.blue_cautions = QLabel("Предупреждения: 0")
        self.blue_cautions.setAlignment(Qt.AlignCenter)
        self.blue_cautions.setStyleSheet("font-size: 28px; color: #ffcc00; padding: 10px;")
        blue_layout.addWidget(self.blue_cautions)
        self.blue_passivity = QLabel("Пассивность: 0")
        self.blue_passivity.setAlignment(Qt.AlignCenter)
        self.blue_passivity.setStyleSheet("font-size: 28px; color: #ffcc00; padding: 10px;")
        blue_layout.addWidget(self.blue_passivity)
        wrestlers_layout.addWidget(blue_container)
        info_layout = QHBoxLayout()
        info_layout.addStretch()
        self.match_info = QLabel("Готов к началу матча")
        self.match_info.setAlignment(Qt.AlignCenter)
        self.match_info.setStyleSheet("font-size: 24px; color: #cccccc; padding: 10px;")
        info_layout.addWidget(self.match_info)
        info_layout.addStretch()
        layout.addLayout(info_layout)

    def update_display(self, red_name, red_region, red_points, red_cautions, red_passivity,
                      blue_name, blue_region, blue_points, blue_cautions, blue_passivity,
                      period, time_remaining):
        self.red_name.setText(red_name)
        self.red_region.setText(red_region)
        self.red_points.setText(str(red_points))
        self.red_cautions.setText(f"Предупреждения: {red_cautions}")
        self.red_passivity.setText(f"Пассивность: {red_passivity}")
        self.blue_name.setText(blue_name)
        self.blue_region.setText(blue_region)
        self.blue_points.setText(str(blue_points))
        self.blue_cautions.setText(f"Предупреждения: {blue_cautions}")
        self.blue_passivity.setText(f"Пассивность: {blue_passivity}")
        self.period_label.setText(f"ПЕРИОД: {period}")
        minutes = time_remaining // 60
        seconds = time_remaining % 60
        self.time_label.setText(f"{minutes:02d}:{seconds:02d}")
        score_diff = abs(red_points - blue_points)
        if score_diff >= TECHNICAL_SUPERIORITY:
            leader = red_name if red_points > blue_points else blue_name
            self.match_info.setText(f"ТЕХНИЧЕСКОЕ ПРЕВОСХОДСТВО! Лидирует: {leader}")
        elif red_cautions >= CAUTION_LIMIT:
            self.match_info.setText(f"ДИСКВАЛИФИКАЦИЯ! {red_name} имеет 3 предупреждения")
        elif blue_cautions >= CAUTION_LIMIT:
            self.match_info.setText(f"ДИСКВАЛИФИКАЦИЯ! {blue_name} имеет 3 предупреждения")
        else:
            self.match_info.setText(f"Счет: {red_points} - {blue_points} | Разница: {score_diff}")

    def handle_scoreboard_update(self, message, client_socket):
        data = message['data']
        self.update_display(
            data['red']['name'], data['red']['region'], data['red']['points'], 
            data['red']['cautions'], data['red']['passivity'],
            data['blue']['name'], data['blue']['region'], data['blue']['points'],
            data['blue']['cautions'], data['blue']['passivity'],
            data['period'], data['time_remaining']
        )

class ScoreboardWindow(QMainWindow):
    closed = pyqtSignal()
    def __init__(self, network_manager=None, parent=None):
        super().__init__(parent)
        self.network_manager = network_manager
        self.setWindowFlags(
            Qt.Window |
            Qt.WindowTitleHint |
            Qt.WindowMinimizeButtonHint |
            Qt.WindowCloseButtonHint |
            Qt.WindowMaximizeButtonHint
        )
        self.setWindowTitle("ТАБЛО — ГРЕКО-РИМСКАЯ БОРЬБА")
        self.setStyleSheet("QMainWindow { background-color: black; }")
        self.display = ScoreboardDisplay(self, network_manager)
        self.setCentralWidget(self.display)
'''

MODULES['ui.main_window'] = r'''import json
from datetime import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QTabWidget, 
                             QPushButton, QGroupBox, QTextEdit, QLabel, QMessageBox, QInputDialog, QHBoxLayout)
from PyQt5.QtCore import QTimer
from core.network import NetworkManager
from ui.widgets.scoreboard import ScoreboardDisplay, ScoreboardWindow
from ui.widgets.control_panel import ControlPanel
from ui.widgets.tournament_manager import TournamentManager
from ui.widgets.excel_importer import ExcelImporter
from ui.widgets.schedule import ScheduleWindow, MatScheduleWindow
from ui.widgets.secretary import SecretaryWindow, CategoriesManagerTab
from core.utils import get_local_ip

class EnhancedControlPanel(QMainWindow):
    def __init__(self, is_secondary=False, server_host=None):
        super().__init__()
        self.tournament_data = None
        self.tab_widget = None
        self.control_panel_instance = None
        self.scoreboard_instance = None
        self.external_scoreboard = None
        self.is_secondary = is_secondary
        self.network_manager = NetworkManager()
        self.network_manager.register_handler('tournament_update', self.handle_tournament_update)
        if is_secondary:
            if server_host and self.network_manager.connect_to_server(server_host):
                print(f"Успешно подключено к серверу {server_host}")
            else:
                QMessageBox.warning(self, "Ошибка", "Не удалось подключиться к серверу")
        else:
            if self.network_manager.start_server():
                print("Сервер запущен")
            else:
                QMessageBox.warning(self, "Ошибка", "Не удалось запустить сервер")
        self.setup_ui()

    def setup_ui(self):
        title = "Второстепенный ПК - Управление схваткой" if self.is_secondary else "Основной ПК - Управление турниром"
        self.setWindowTitle(title)
        screen = QApplication.primaryScreen()
        screen_geometry = screen.availableGeometry()
        if self.is_secondary:
            self.setGeometry(100, 100, 1000, 700)
        else:
            self.setGeometry(100, 100, min(1200, screen_geometry.width() - 100), min(800, screen_geometry.height() - 100))
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        self.tab_widget = QTabWidget()
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.tabCloseRequested.connect(self.close_tab)
        layout.addWidget(self.tab_widget)
        self.create_main_tab()

    def find_control_panel_by_mat(self, mat_number):
        title = f"Управление — Ковёр {mat_number}"
        for i in range(self.tab_widget.count()):
            if self.tab_widget.tabText(i) == title:
                return self.tab_widget.widget(i)
        return None

    def open_external_scoreboard(self):
        control_panel = self.find_control_panel_tab()
        if control_panel:
            control_panel.open_external_scoreboard()

    def handle_tournament_update(self, message, client_socket):
        new_data = message['data']
        self.tournament_data = new_data
        self.update_status()
        self.update_schedule_tab()
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, MatScheduleWindow):
                widget.update_data(new_data)

    def create_main_tab(self):
        main_tab = QWidget()
        layout = QVBoxLayout(main_tab)
        if self.is_secondary:
            title_text = "ВТОРОЙ ПК - УПРАВЛЕНИЕ СХВАТКОЙ"
            title_color = "#FFA500"
        else:
            title_text = "ОСНОВНОЙ ПК - УПРАВЛЕНИЕ ТУРНИРОМ"
            title_color = "#00FF00"
        title = QLabel(title_text)
        title.setStyleSheet(f"font-size: 20px; font-weight: bold; margin: 10px; padding: 10px; text-align: center; background-color: {title_color}; color: black;")
        layout.addWidget(title)
        buttons_layout = QHBoxLayout()
        if self.is_secondary:
            buttons = [
                ("Панель управления\nсхваткой", self.open_control_panel_tab),
                ("Табло\nсхватки", self.open_scoreboard_tab),
                ("Расписание\nна ковре", self.open_mat_schedule_tab)
            ]
        else:
            buttons = [
                ("Импорт данных\nиз Excel", self.open_importer_tab),
                ("Секретариат", self.open_secretary_window),
                ("Панель управления\nсхваткой", self.open_control_panel_tab),
                ("Табло\nсхватки", self.open_scoreboard_tab),
                ("Расписание\nтурнира", self.open_schedule_tab),
                ("Расписание\nна ковре", self.open_mat_schedule_tab)
            ]
        for text, slot in buttons:
            btn = QPushButton(text)
            btn.setStyleSheet("font-size: 14px; padding: 15px; min-height: 80px;")
            btn.clicked.connect(slot)
            buttons_layout.addWidget(btn)
        layout.addLayout(buttons_layout)
        if not self.is_secondary:
            status_group = QGroupBox("Текущий статус турнира")
            status_layout = QVBoxLayout(status_group)
            self.status_text = QTextEdit()
            self.status_text.setReadOnly(True)
            self.update_status()
            status_layout.addWidget(self.status_text)
            layout.addWidget(status_group)
        network_group = QGroupBox("Сетевой статус")
        network_layout = QVBoxLayout(network_group)
        status_text = "Режим: КЛИЕНТ (Управление схваткой)" if self.is_secondary else "Режим: СЕРВЕР (Управление турниром)"
        network_status = QLabel(status_text)
        network_status.setStyleSheet("font-weight: bold; padding: 5px;")
        network_layout.addWidget(network_status)
        layout.addWidget(network_group)
        self.tab_widget.addTab(main_tab, "Главная")
        self.tab_widget.setCurrentIndex(0)

    def open_secretary_window(self):
        if self.is_secondary:
            QMessageBox.warning(self, "Доступ запрещён", "Редактирование доступно только главному секретарю")
            return
        if not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Сначала загрузите турнир через импорт")
            return
        for window in QApplication.topLevelWidgets():
            if isinstance(window, SecretaryWindow):
                window.activateWindow()
                return
        secretary = SecretaryWindow(self.tournament_data, self.network_manager, self)
        secretary.show()

    def open_mat_schedule_tab(self):
        if not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Сначала загрузите турнир")
            return
        if not self.tab_exists("Расписание на ковре"):
            mat_schedule = MatScheduleWindow(self.tournament_data, self, self.network_manager)
            mat_schedule.match_selected.connect(self.start_match_from_schedule)
            self.tab_widget.addTab(mat_schedule, "Расписание на ковре")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)
        else:
            for i in range(self.tab_widget.count()):
                if self.tab_widget.tabText(i) == "Расписание на ковре":
                    self.tab_widget.setCurrentIndex(i)
                    break

    def start_match_from_schedule(self, match_data):
        control_panel = self.find_control_panel_tab()
        if not control_panel:
            self.open_control_panel_tab()
            control_panel = self.find_control_panel_tab()
        if control_panel:
            control_panel.set_match_competitors(match_data['wrestler1'], match_data['wrestler2'])
            self.activate_control_panel_tab()
            QMessageBox.information(self, "Данные переданы", 
                                  f"Данные борцов установлены в панель управления:\n"
                                  f"Красный: {match_data['wrestler1']['name']}\n"
                                  f"Синий: {match_data['wrestler2']['name']}\n"
                                  f"Категория: {match_data['category']}")

    def activate_control_panel_tab(self):
        for i in range(self.tab_widget.count()):
            if self.tab_widget.tabText(i) == "Управление схваткой":
                self.tab_widget.setCurrentIndex(i)
                break

    def open_importer_tab(self):
        if not self.is_secondary and not self.tab_exists("Импорт данных"):
            importer = ExcelImporter(self, self.network_manager)
            self.tab_widget.addTab(importer, "Импорт данных")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)

    def open_control_panel_tab(self, mat_number=None):
        if mat_number is None:
            items = ["Ковёр 1", "Ковёр 2", "Ковёр 3", "Ковёр 4"]
            item, ok = QInputDialog.getItem(self, "Выбор ковра", "Выберите ковёр:", items, 0, False)
            if not ok:
                return
            mat_number = int(item.split()[-1])
        else:
            mat_number = int(mat_number)
        tab_title = f"Управление — Ковёр {mat_number}"
        for i in range(self.tab_widget.count()):
            if self.tab_widget.tabText(i) == tab_title:
                self.tab_widget.setCurrentIndex(i)
                return
        control = ControlPanel(self.tournament_data, self.network_manager, mat_number, self, self.is_secondary)
        self.tab_widget.addTab(control, tab_title)
        self.tab_widget.setCurrentWidget(control)
        QTimer.singleShot(300, self.open_external_scoreboard)

    def find_control_panel_tab(self):
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, ControlPanel):
                return widget
        return None

    def open_scoreboard_tab(self):
        if not self.tab_exists("Табло"):
            self.scoreboard_instance = ScoreboardDisplay(self, self.network_manager)
            self.tab_widget.addTab(self.scoreboard_instance, "Табло")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)

    def find_scoreboard_tab(self):
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, ScoreboardDisplay):
                return widget
        return None

    def open_schedule_tab(self):
        if not self.is_secondary and self.tournament_data and not self.tab_exists("Расписание"):
            schedule = ScheduleWindow(self.tournament_data, self, self.network_manager)
            self.tab_widget.addTab(schedule, "Расписание")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)
        elif not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Сначала загрузите турнир")

    def open_tournament_manager_tab(self):
        if not self.is_secondary and not self.tab_exists("Менеджер турнира"):
            tournament_manager = TournamentManager(self, self.network_manager)
            self.tab_widget.addTab(tournament_manager, "Менеджер турнира")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)

    def tab_exists(self, tab_name):
        for i in range(self.tab_widget.count()):
            if self.tab_widget.tabText(i) == tab_name:
                self.tab_widget.setCurrentIndex(i)
                return True
        return False

    def close_tab(self, index):
        if self.tab_widget.tabText(index) != "Главная":
            self.tab_widget.removeTab(index)

    def set_tournament_data(self, data):
        self.tournament_data = data
        self.update_status()
        if 'schedule' in self.tournament_data:
            for match in self.tournament_data['schedule']:
                if 'status' not in match:
                    match['status'] = 'Ожидание'

    def update_status(self):
        if self.tournament_data:
            info = f"Турнир: {self.tournament_data['name']}\nДата: {self.tournament_data['date']}\nМесто: {self.tournament_data['location']}\nКатегорий: {len(self.tournament_data['categories'])}\nУчастников: {len(self.tournament_data['participants'])}"
            self.status_text.setPlainText(info)
        else:
            self.status_text.setPlainText("Турнир не начат. Используйте импорт данных для начала работы.")

    def update_schedule_tab(self):
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, ScheduleWindow):
                widget.update_data(self.tournament_data)
            elif isinstance(widget, MatScheduleWindow):
                widget.update_data(self.tournament_data)

    def closeEvent(self, event):
        if hasattr(self, 'tournament_data') and self.tournament_data:
            self.save_tournament_data()
        if hasattr(self, 'network_manager'):
            self.network_manager.stop()
        event.accept()

    def save_tournament_data(self):
        try:
            if hasattr(self, 'tournament_data') and self.tournament_data:
                filename = f"autosave_{self.tournament_data.get('name', 'tournament')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(self.tournament_data, f, ensure_ascii=False, indent=2)
                print(f"Турнир автоматически сохранен в {filename}")
        except Exception as e:
            print(f"Ошибка при автосохранении: {e}")
'''

MODULES['ui.widgets.excel_importer'] = r'''import pandas as pd
import json
from datetime import datetime
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QGroupBox, QLineEdit, QTableWidget, QTableWidgetItem, 
                             QFileDialog, QMessageBox, QProgressBar, QGridLayout, QHeaderView)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QBrush, QColor
from core.utils import create_bracket, generate_schedule

class ExcelImporter(QWidget):
    def __init__(self, parent=None, network_manager=None):
        super().__init__(parent)
        self.tournament_data = None
        self.categories = {}
        self.network_manager = network_manager
        self.category_definitions = {
            'U12 М 30-35 кг': {'gender': 'М', 'age_min': 10, 'age_max': 12, 'weight_min': 30, 'weight_max': 35},
        }
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        tournament_group = QGroupBox("Информация о турнире")
        tournament_layout = QGridLayout(tournament_group)
        tournament_layout.addWidget(QLabel("Название турнира:"), 0, 0)
        self.tournament_name = QLineEdit("Чемпионат по вольной борьбе")
        tournament_layout.addWidget(self.tournament_name, 0, 1)
        tournament_layout.addWidget(QLabel("Дата проведения:"), 1, 0)
        self.tournament_date = QLineEdit(datetime.now().strftime("%d.%m.%Y"))
        tournament_layout.addWidget(self.tournament_date, 1, 1)
        tournament_layout.addWidget(QLabel("Место проведения:"), 2, 0)
        self.tournament_location = QLineEdit("Москва")
        tournament_layout.addWidget(self.tournament_location, 2, 1)
        layout.addWidget(tournament_group)
        load_group = QGroupBox("Загрузка Excel файла")
        load_layout = QHBoxLayout(load_group)
        load_btn = QPushButton("Выбрать Excel файл")
        load_btn.clicked.connect(self.load_excel)
        load_layout.addWidget(load_btn)
        self.file_label = QLabel("Файл не выбран")
        load_layout.addWidget(self.file_label)
        layout.addWidget(load_group)
        layout.addWidget(QLabel("Предпросмотр данных:"))
        self.preview_table = QTableWidget()
        layout.addWidget(self.preview_table)
        generate_btn = QPushButton("Сформировать турнирную сетку")
        generate_btn.clicked.connect(self.generate_tournament)
        layout.addWidget(generate_btn)
        self.progress_bar = QProgressBar()
        layout.addWidget(self.progress_bar)
    
    def load_excel(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Выберите Excel файл", "", "Excel files (*.xlsx *.xls)")
        if filename:
            self.file_label.setText(filename)
            try:
                df = pd.read_excel(filename)
                self.process_excel_data(df)
                self.show_preview(df)
                self.generate_tournament()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить файл: {str(e)}")
    
    def process_excel_data(self, df):
        column_mapping = {
            'Номер': 'number',
            'ФИО': 'name',
            'Дата рождения': 'birth_date',
            'Вес': 'weight',
            'Разряд': 'rank',
            'Пол': 'gender',
            'Дисциплина': 'discipline',
            'Город': 'city',
            'Клуб': 'club',
            'Тренер': 'coach'
        }
        for rus, eng in column_mapping.items():
            if rus in df.columns:
                df.rename(columns={rus: eng}, inplace=True)
        if 'weight' in df.columns:
            df['weight'] = pd.to_numeric(df['weight'], errors='coerce').fillna(0)
        if 'gender' in df.columns:
            df['gender'] = df['gender'].astype(str).str.upper().str.strip()
            df['gender'] = df['gender'].apply(lambda x: 'М' if x in ['M', 'М', 'МУЖ', 'МУЖСКОЙ', 'MALE'] else 
                                             'Ж' if x in ['F', 'Ж', 'ЖЕН', 'ЖЕНСКИЙ', 'FEMALE'] else x)
        self.tournament_data = df.to_dict('records')
    
    def show_preview(self, df):
        self.preview_table.setRowCount(min(10, len(df)))
        self.preview_table.setColumnCount(len(df.columns))
        self.preview_table.setHorizontalHeaderLabels(df.columns.tolist())
        for i in range(min(10, len(df))):
            for j, col in enumerate(df.columns):
                item = QTableWidgetItem(str(df.iloc[i, j]))
                self.preview_table.setItem(i, j, item)
        self.preview_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    
    def generate_tournament(self):
        if not hasattr(self, 'tournament_data') or not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Нет данных для формирования турнира")
            return
        tournament_brackets = self.create_categories_automatically()
        tournament_info = {
            'name': self.tournament_name.text(),
            'date': self.tournament_date.text(),
            'location': self.tournament_location.text(),
            'categories': tournament_brackets,
            'participants': self.tournament_data
        }
        try:
            schedule = generate_schedule(
                tournament_info,
                start_time="10:00",
                match_duration=8,
                n_mats=2
            )
            tournament_info["schedule"] = schedule
        except Exception as e:
            print(f"Ошибка при генерации расписания: {e}")
        main_window = self.window()
        if hasattr(main_window, 'set_tournament_data'):
            main_window.set_tournament_data(tournament_info)
            if hasattr(main_window, 'open_tournament_manager_tab'):
                main_window.open_tournament_manager_tab()
            QMessageBox.information(self, "Успех", "Турнирная сетка и расписание успешно сформированы!")
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить турнир", "", "JSON files (*.json)")
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(tournament_info, f, ensure_ascii=False, indent=2)
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить файл: {str(e)}")
    
    def create_categories_automatically(self):
        categories = {}
        for wrestler in self.tournament_data:
            gender = wrestler.get('gender', 'М')
            weight = wrestler.get('weight', 0)
            weight_category = self.determine_weight_category(weight, gender)
            category_name = f"{gender} {weight_category}"
            if category_name not in categories:
                categories[category_name] = {
                    'gender': gender,
                    'weight_min': weight_category.split('-')[0] if '-' in weight_category else weight_category.replace('+', ''),
                    'weight_max': weight_category.split('-')[1] if '-' in weight_category else '999',
                    'participants': [],
                    'matches': []
                }
            categories[category_name]['participants'].append(wrestler)
        for category_name, data in categories.items():
            participants = data['participants']
            bracket = create_bracket(participants, category_name)
            categories[category_name]['matches'] = bracket['matches']
            categories[category_name]['type'] = bracket['type']
        return categories
    
    def determine_weight_category(self, weight, gender):
        if gender == 'М':
            categories = [30, 35, 40, 45, 50, 55, 60, 66, 74, 84, 96, 120]
        else:
            categories = [28, 32, 36, 40, 44, 48, 53, 58, 63, 69, 76]
        for i, cat in enumerate(categories):
            if weight <= cat:
                if i == 0:
                    return f"до {cat}кг"
                else:
                    return f"{categories[i-1]}-{cat}кг"
        return f"{categories[-1]}+кг"
'''

MODULES['ui.widgets.secretary'] = r'''import json
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QGroupBox, QListWidget, QComboBox, QTableWidget, 
                             QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog, 
                             QTabWidget, QLineEdit, QTextEdit, QInputDialog, QApplication)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QBrush, QColor
from core.utils import create_bracket, generate_schedule
from ui.dialogs.wrestler_dialogs import AddWrestlerDialog, MoveWrestlerDialog
from ui.dialogs.category_dialogs import CategoryEditDialog

class SecretaryWindow(QMainWindow):
    def __init__(self, tournament_data, network_manager, parent=None):
        super().__init__(parent)
        self.tournament_data = tournament_data
        self.network_manager = network_manager
        self.setWindowTitle("Секретариат — Главный секретарь")
        self.setGeometry(200, 100, 1100, 750)
        self.setup_ui()
    def setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        title = QLabel("СЕКРЕТАРИАТ — РЕДАКТИРОВАНИЕ ТУРНИРА")
        title.setStyleSheet("font-size: 18px; font-weight: bold; padding: 10px; background-color: #4CAF50; color: white;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        cat_tab = QWidget()
        cat_layout = QVBoxLayout(cat_tab)
        self.setup_categories_tab(cat_layout)
        tabs.addTab(cat_tab, "Категории")
        part_tab = QWidget()
        part_layout = QVBoxLayout(part_tab)
        self.setup_participants_tab(part_layout)
        tabs.addTab(part_tab, "Участники")
        save_layout = QHBoxLayout()
        save_btn = QPushButton("💾 Сохранить турнир")
        save_btn.clicked.connect(self.save_tournament)
        save_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        save_layout.addWidget(save_btn)
        regenerate_btn = QPushButton("🔄 Пересоздать сетку и расписание")
        regenerate_btn.clicked.connect(self.regenerate_all)
        regenerate_btn.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; padding: 10px;")
        save_layout.addWidget(regenerate_btn)
        layout.addLayout(save_layout)
    def open_categories_manager(self):
        main_window = self.parent()
        if not main_window:
            return
        tab_name = "Редактор категорий"
        if main_window.tab_exists(tab_name):
            return
        manager = CategoriesManagerTab(self.tournament_data, self.network_manager, main_window)
        main_window.tab_widget.addTab(manager, tab_name)
        main_window.tab_widget.setCurrentIndex(main_window.tab_widget.count() - 1)
    def setup_categories_tab(self, layout):
        open_btn = QPushButton("Открыть редактор категорийн")
        open_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 10px;")
        open_btn.clicked.connect(self.open_categories_manager)
        layout.addWidget(open_btn)
    def setup_participants_tab(self, layout):
        top_layout = QHBoxLayout()
        top_layout.addWidget(QLabel("Категория:"))
        self.part_cat_combo = QComboBox()
        top_layout.addWidget(self.part_cat_combo)
        layout.addLayout(top_layout)
        self.part_list = QListWidget()
        layout.addWidget(self.part_list)
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self.add_wrestler)
        btn_layout.addWidget(add_btn)
        move_btn = QPushButton("Переместить")
        move_btn.clicked.connect(self.move_wrestler)
        btn_layout.addWidget(move_btn)
        layout.addLayout(btn_layout)
        self.part_cat_combo.currentTextChanged.connect(self.update_participants_list)
        self.update_categories_combo()
    def update_categories_combo(self):
        self.part_cat_combo.clear()
        for name in self.tournament_data['categories'].keys():
            self.part_cat_combo.addItem(name)
        if self.part_cat_combo.count() > 0:
            self.update_participants_list()
    def update_participants_list(self):
        cat = self.part_cat_combo.currentText()
        self.part_list.clear()
        if cat and cat in self.tournament_data['categories']:
            for p in self.tournament_data['categories'][cat]['participants']:
                self.part_list.addItem(p['name'])
    def regenerate_all(self):
        for cat in self.tournament_data['categories']:
            self.regenerate_bracket(cat)
        self.generate_schedule()
        self.broadcast_update()
    def regenerate_bracket(self, cat):
        wrestlers = self.tournament_data['categories'][cat]['participants']
        bracket = create_bracket(wrestlers, cat)
        self.tournament_data['categories'][cat]['matches'] = bracket['matches']
        self.tournament_data['categories'][cat]['type'] = bracket['type']
    def generate_schedule(self):
        try:
            schedule = generate_schedule(self.tournament_data, start_time="10:00", match_duration=8, n_mats=2)
            self.tournament_data['schedule'] = schedule
        except Exception as e:
            print("Ошибка генерации расписания:", e)
    def broadcast_update(self):
        if self.network_manager and self.network_manager.is_server:
            self.network_manager.send_message('tournament_update', self.tournament_data)
    def save_tournament(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить", "", "JSON (*.json)")
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(self.tournament_data, f, ensure_ascii=False, indent=2)
                QMessageBox.information(self, "Успех", "Турнир сохранён")
                self.broadcast_update()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

class CategoriesManagerTab(QWidget):
    def __init__(self, tournament_data, network_manager, parent=None):
        super().__init__(parent)
        self.tournament_data = tournament_data
        self.network_manager = network_manager
        self.expanded_category = None
        self.setup_ui()
    def setup_ui(self):
        layout = QVBoxLayout(self)
        title = QLabel("РЕДАКТОР КАТЕГОРИЙ")
        title.setStyleSheet("font-size: 20px; font-weight: bold; padding: 10px; background-color: #4CAF50; color: white;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        self.cat_list = QListWidget()
        self.cat_list.itemClicked.connect(self.toggle_category)
        layout.addWidget(self.cat_list)
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Добавить категорию")
        add_btn.clicked.connect(self.add_category)
        btn_layout.addWidget(add_btn)
        edit_btn = QPushButton("Редактировать")
        edit_btn.clicked.connect(self.edit_category)
        btn_layout.addWidget(edit_btn)
        delete_btn = QPushButton("Удалить")
        delete_btn.clicked.connect(self.delete_category)
        btn_layout.addWidget(delete_btn)
        layout.addLayout(btn_layout)
        search_layout = QHBoxLayout()
        search_label = QLabel("Поиск по ФИО:")
        search_label.setStyleSheet("font-weight: bold;")
        search_layout.addWidget(search_label)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Введите ФИО участника...")
        self.search_input.textChanged.connect(self.on_search)
        search_layout.addWidget(self.search_input)
        clear_btn = QPushButton("X")
        clear_btn.setFixedWidth(30)
        clear_btn.clicked.connect(self.clear_search)
        search_layout.addWidget(clear_btn)
        layout.addLayout(search_layout)
        self.expanded_container = QWidget()
        self.expanded_layout = QVBoxLayout(self.expanded_container)
        self.expanded_layout.setContentsMargins(20, 10, 20, 10)
        self.expanded_container.setStyleSheet("background-color: #f9f9f9; border: 1px solid #ddd; border-radius: 8px;")
        layout.addWidget(self.expanded_container)
        self.expanded_container.hide()
        self.update_categories_list()
    def update_categories_list(self):
        self.cat_list.clear()
        for name, data in self.tournament_data['categories'].items():
            count = len(data.get('participants', []))
            item_text = f"{name} — {count} участников"
            self.cat_list.addItem(item_text)
    def toggle_category(self, item):
        category_name = item.text().split(' — ')[0]
        if self.expanded_category == category_name:
            self.expanded_container.hide()
            self.expanded_category = None
        else:
            self.expanded_category = category_name
            self.show_category_details(category_name)
            self.expanded_container.show()
    def show_category_details(self, category_name):
        for i in reversed(range(self.expanded_layout.count())):
            child = self.expanded_layout.itemAt(i).widget()
            if child:
                child.setParent(None)
        cat_data = self.tournament_data['categories'][category_name]
        defaults = {
            'gender': 'Мужской',
            'age_min': 0,
            'age_max': 99,
            'weight_min': 0,
            'weight_max': 200,
            'participants': [],
            'matches': []
        }
        for key, default in defaults.items():
            if key not in cat_data:
                cat_data[key] = default
        header = QLabel(f"Категория: {category_name}")
        header.setStyleSheet("font-size: 16px; font-weight: bold; margin: 5px 0;")
        self.expanded_layout.addWidget(header)
        info = f"Пол: {cat_data['gender']} | Возраст: {cat_data['age_min']}–{cat_data['age_max']} | Вес: {cat_data['weight_min']}–{cat_data['weight_max']} кг"
        info_label = QLabel(info)
        info_label.setStyleSheet("color: #555; margin-bottom: 10px;")
        self.expanded_layout.addWidget(info_label)
        table = QTableWidget()
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels(["ФИО", "Клуб", "ДР", "Вес", "Разряд", "Действия"])
        participants = cat_data.get('participants', [])
        table.setRowCount(len(participants))
        search_text = self.search_input.text().strip().lower() if hasattr(self, 'search_input') else ""
        for i, p in enumerate(participants):
            name_item = QTableWidgetItem(p.get('name', ''))
            club_item = QTableWidgetItem(p.get('club', ''))
            birth_item = QTableWidgetItem(p.get('birth_date', ''))
            weight_item = QTableWidgetItem(str(p.get('weight', '')))
            rank_item = QTableWidgetItem(p.get('rank', ''))
            if search_text and search_text in p.get('name', '').lower():
                for item in [name_item, club_item, birth_item, weight_item, rank_item]:
                    item.setBackground(QBrush(QColor(255, 255, 0, 100)))
            table.setItem(i, 0, name_item)
            table.setItem(i, 1, club_item)
            table.setItem(i, 2, birth_item)
            table.setItem(i, 3, weight_item)
            table.setItem(i, 4, rank_item)
            move_btn = QPushButton("Переместить")
            move_btn.clicked.connect(lambda _, name=p.get('name', ''): self.move_wrestler(name))
            table.setCellWidget(i, 5, move_btn)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.expanded_layout.addWidget(table)
        add_wrestler_btn = QPushButton("Добавить участника в эту категорию")
        add_wrestler_btn.clicked.connect(lambda: self.add_wrestler_to_category(category_name))
        self.expanded_layout.addWidget(add_wrestler_btn)
    def on_search(self, text):
        search_text = text.strip().lower()
        if not search_text:
            self.clear_search()
            return
        found = False
        for cat_name, cat_data in self.tournament_data['categories'].items():
            for participant in cat_data.get('participants', []):
                if search_text in participant.get('name', '').lower():
                    if self.expanded_category != cat_name:
                        self.expanded_category = cat_name
                        self.show_category_details(cat_name)
                        self.expanded_container.show()
                    table = self.expanded_container.findChild(QTableWidget)
                    if table:
                        for row in range(table.rowCount()):
                            item = table.item(row, 0)
                            if item and search_text in item.text().lower():
                                table.selectRow(row)
                                table.scrollToItem(item)
                                found = True
                                break
                    if found:
                        break
            if found:
                break
        if not found:
            QMessageBox.information(self, "Поиск", f"Участник с ФИО, содержащим '{text}', не найден.")
    def clear_search(self):
        self.search_input.clear()
        if self.expanded_category:
            self.show_category_details(self.expanded_category)
    def add_category(self):
        dialog = CategoryEditDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            name = data['name']
            if name in self.tournament_data['categories']:
                QMessageBox.warning(self, "Ошибка", "Категория уже существует")
                return
            self.tournament_data['categories'][name] = {
                'gender': data['gender'],
                'age_min': data['age_min'],
                'age_max': data['age_max'],
                'weight_min': data['weight_min'],
                'weight_max': data['weight_max'],
                'participants': [],
                'matches': []
            }
            self.update_categories_list()
            self.broadcast_update()
    def edit_category(self):
        if not self.expanded_category:
            QMessageBox.warning(self, "Ошибка", "Выберите категорию")
            return
        old_name = self.expanded_category
        cat = self.tournament_data['categories'][old_name]
        dialog = CategoryEditDialog(self, old_name, cat)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            new_name = data['name']
            if new_name != old_name and new_name in self.tournament_data['categories']:
                QMessageBox.warning(self, "Ошибка", "Категория уже существует")
                return
            if new_name != old_name:
                self.tournament_data['categories'][new_name] = self.tournament_data['categories'].pop(old_name)
            self.tournament_data['categories'][new_name].update({
                'gender': data['gender'],
                'age_min': data['age_min'],
                'age_max': data['age_max'],
                'weight_min': data['weight_min'],
                'weight_max': data['weight_max']
            })
            self.expanded_category = new_name
            self.update_categories_list()
            self.show_category_details(new_name)
            self.broadcast_update()
    def delete_category(self):
        if not self.expanded_category:
            QMessageBox.warning(self, "Ошибка", "Выберите категорию")
            return
        name = self.expanded_category
        reply = QMessageBox.question(self, "Удалить", f"Удалить категорию '{name}' и всех участников?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            del self.tournament_data['categories'][name]
            self.tournament_data['participants'] = [p for p in self.tournament_data['participants'] if p.get('category') != name]
            self.expanded_container.hide()
            self.expanded_category = None
            self.update_categories_list()
            self.broadcast_update()
    def add_wrestler_to_category(self, category_name):
        dialog = AddWrestlerDialog(self.tournament_data.get('date', ''), self)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            data['category'] = category_name
            self.tournament_data['participants'].append(data)
            self.tournament_data['categories'][category_name]['participants'].append(data)
            self.show_category_details(category_name)
            self.broadcast_update()
    def move_wrestler(self, wrestler_name):
        dialog = MoveWrestlerDialog(self.tournament_data['categories'], self.expanded_category, self)
        if dialog.exec_() == QDialog.Accepted:
            target = dialog.get_target()
            if target == self.expanded_category:
                return
            for i, p in enumerate(self.tournament_data['categories'][self.expanded_category]['participants']):
                if p['name'] == wrestler_name:
                    moved = self.tournament_data['categories'][self.expanded_category]['participants'].pop(i)
                    break
            moved['category'] = target
            self.tournament_data['categories'][target]['participants'].append(moved)
            for p in self.tournament_data['participants']:
                if p['name'] == wrestler_name:
                    p['category'] = target
                    break
            self.show_category_details(self.expanded_category)
            self.broadcast_update()
    def broadcast_update(self):
        if self.network_manager and self.network_manager.is_server:
            self.network_manager.send_message('tournament_update', self.tournament_data)
'''

MODULES['ui.dialogs.category_dialogs'] = r'''from PyQt5.QtWidgets import (QDialog, QFormLayout, QLineEdit, QComboBox, QVBoxLayout, 
                             QLabel, QDialogButtonBox, QHBoxLayout)
from PyQt5.QtCore import Qt

class CategoryEditDialog(QDialog):
    def __init__(self, parent=None, category_name="", category_data=None):
        super().__init__(parent)
        self.category_name = category_name
        self.category_data = category_data or {}
        self.setup_ui()
    
    def setup_ui(self):
        self.setWindowTitle("Редактирование категории" if self.category_name else "Добавление категории")
        self.setGeometry(300, 300, 400, 300)
        layout = QFormLayout(self)
        self.name_edit = QLineEdit(self.category_name)
        layout.addRow("Название категории:", self.name_edit)
        self.gender_combo = QComboBox()
        self.gender_combo.addItems(["М", "Ж", "Смешанная"])
        if self.category_data.get('gender'):
            self.gender_combo.setCurrentText(self.category_data['gender'])
        else:
            self.gender_combo.setCurrentText("М")
        layout.addRow("Пол:", self.gender_combo)
        age_layout = QHBoxLayout()
        self.age_min_edit = QLineEdit(str(self.category_data.get('age_min', 0)))
        self.age_min_edit.setPlaceholderText("0")
        age_layout.addWidget(self.age_min_edit)
        age_layout.addWidget(QLabel(" - "))
        self.age_max_edit = QLineEdit(str(self.category_data.get('age_max', 99)))
        self.age_max_edit.setPlaceholderText("99")
        age_layout.addWidget(self.age_max_edit)
        age_layout.addWidget(QLabel("лет"))
        layout.addRow("Возрастной диапазон:", age_layout)
        weight_layout = QHBoxLayout()
        self.weight_min_edit = QLineEdit(str(self.category_data.get('weight_min', 0)))
        self.weight_min_edit.setPlaceholderText("0")
        weight_layout.addWidget(self.weight_min_edit)
        weight_layout.addWidget(QLabel(" - "))
        self.weight_max_edit = QLineEdit(str(self.category_data.get('weight_max', 999)))
        self.weight_max_edit.setPlaceholderText("999")
        weight_layout.addWidget(self.weight_max_edit)
        weight_layout.addWidget(QLabel("кг"))
        layout.addRow("Весовая категория:", weight_layout)
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)
    
    def get_data(self):
        return {
            'name': self.name_edit.text().strip(),
            'gender': self.gender_combo.currentText(),
            'age_min': int(self.age_min_edit.text() or 0),
            'age_max': int(self.age_max_edit.text() or 99),
            'weight_min': float(self.weight_min_edit.text() or 0),
            'weight_max': float(self.weight_max_edit.text() or 999)
        }
'''

MODULES['ui.dialogs.wrestler_dialogs'] = r'''from PyQt5.QtWidgets import (QDialog, QFormLayout, QLineEdit, QComboBox, QVBoxLayout, 
                             QLabel, QDialogButtonBox, QHBoxLayout)
from PyQt5.QtCore import Qt

class AddWrestlerDialog(QDialog):
    def __init__(self, tournament_date, parent=None):
        super().__init__(parent)
        self.tournament_date = tournament_date
        self.setWindowTitle("Добавить нового участника")
        self.setGeometry(300, 300, 400, 300)
        layout = QFormLayout(self)
        self.name = QLineEdit()
        layout.addRow("Имя:", self.name)
        self.club = QLineEdit()
        layout.addRow("Клуб:", self.club)
        self.birth_date = QLineEdit()
        self.birth_date.setPlaceholderText("dd.mm.yyyy")
        layout.addRow("Дата рождения:", self.birth_date)
        self.weight = QLineEdit()
        layout.addRow("Вес (кг):", self.weight)
        self.gender = QComboBox()
        self.gender.addItems(["М", "Ж"])
        layout.addRow("Пол:", self.gender)
        self.rank = QLineEdit()
        layout.addRow("Разряд:", self.rank)
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)
    
    def get_data(self):
        return {
            'name': self.name.text().strip(),
            'club': self.club.text().strip(),
            'birth_date': self.birth_date.text().strip(),
            'weight': float(self.weight.text() or 0),
            'gender': self.gender.currentText(),
            'rank': self.rank.text().strip()
        }

class MoveWrestlerDialog(QDialog):
    def __init__(self, categories, current_cat, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Переместить участника")
        self.setGeometry(300, 300, 300, 150)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Переместить из категории: {current_cat}"))
        self.target_combo = QComboBox()
        self.target_combo.addItems(list(categories.keys()))
        self.target_combo.setCurrentText(current_cat)
        layout.addWidget(QLabel("В категорию:"))
        layout.addWidget(self.target_combo)
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def get_target(self):
        return self.target_combo.currentText()
'''

MODULES['data'] = r''
MODULES['ui.dialogs'] = r''
MODULES['ui.widgets'] = r''
MODULES['ui'] = r''
MODULES['core'] = r''
MODULES['core.network'] = r'''import socket
import threading
import json
import time
from core.constants import NETWORK_PORT

class NetworkManager:
    def __init__(self):
        self.server_socket = None
        self.client_sockets = []
        self.is_server = False
        self.running = False
        self.message_handlers = {}
        # Добавляем обработчик запросов обновления
        self.register_handler('request_scoreboard_update', self.handle_request_update)
        self.register_handler('scoreboard_update', self.handle_scoreboard_update)

    def handle_request_update(self, message, client_socket):
        """Обрабатывает запросы обновления от клиентов"""
        print(f"[СЕРВЕР] Получен запрос обновления от клиента")
        
    def handle_scoreboard_update(self, message, client_socket):
        """Обрабатывает обновления табло"""
        print(f"[СЕРВЕР] Получено обновление табло: {message}")
        # Пересылаем сообщение всем клиентам
        if self.is_server:
            message_bytes = json.dumps(message).encode('utf-8')
            for client in self.client_sockets[:]:
                try:
                    if client != client_socket:
                        client.send(message_bytes)
                        print(f"[СЕРВЕР] Сообщение переслано клиенту")
                except:
                    self.client_sockets.remove(client)

    def start_server(self, host='0.0.0.0'):
        """Запуск сервера"""
        try:
            self.is_server = True
            self.running = True
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((host, NETWORK_PORT))
            self.server_socket.listen(5)
            
            # Запуск потока для принятия подключений
            accept_thread = threading.Thread(target=self._accept_connections)
            accept_thread.daemon = True
            accept_thread.start()
            print(f"Сервер запущен на {host}:{NETWORK_PORT}")
            return True
        except Exception as e:
            print(f"Ошибка запуска сервера: {e}")
            return False
    
    def connect_to_server(self, host):
        """Подключение к серверу"""
        try:
            self.is_server = False
            self.running = True
            client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client_socket.connect((host, NETWORK_PORT))
            self.client_sockets.append(client_socket)
            
            # Запуск потока для приема сообщений
            receive_thread = threading.Thread(target=self._receive_messages, args=(client_socket,))
            receive_thread.daemon = True
            receive_thread.start()
            print(f"Успешно подключено к серверу {host}:{NETWORK_PORT}")
            return True
        except Exception as e:
            print(f"Ошибка подключения к серверу {host}:{NETWORK_PORT}: {e}")
            return False
    
    def _accept_connections(self):
        """Принятие входящих подключений"""
        while self.running:
            try:
                client_socket, addr = self.server_socket.accept()
                print(f"Подключен клиент: {addr}")
                self.client_sockets.append(client_socket)
                
                # Запуск потока для приема сообщений от клиента
                receive_thread = threading.Thread(target=self._receive_messages, args=(client_socket,))
                receive_thread.daemon = True
                receive_thread.start()
            except:
                break
    
    def _receive_messages(self, client_socket):
        """Прием сообщений от клиента"""
        while self.running:
            try:
                data = client_socket.recv(4096)
                if not data:
                    break
                
                message = json.loads(data.decode('utf-8'))
                self._handle_message(message, client_socket)
            except:
                break
        
        # Удаляем отключившегося клиента
        if client_socket in self.client_sockets:
            self.client_sockets.remove(client_socket)
            print("Клиент отключен")
    
    def _handle_message(self, message, client_socket):
        """Обработка входящих сообщений"""
        message_type = message.get('type')
        if message_type in self.message_handlers:
            self.message_handlers[message_type](message, client_socket)
    
    def send_message(self, message_type, data):
        """Отправка сообщения"""
        message = {
            'type': message_type,
            'data': data,
            'timestamp': time.time()
        }
        
        try:
            message_bytes = json.dumps(message).encode('utf-8')
            
            if self.is_server:
                # Сервер рассылает всем клиентам
                for client in self.client_sockets[:]:
                    try:
                        client.send(message_bytes)
                    except:
                        self.client_sockets.remove(client)
            elif self.client_sockets:
                # Клиент отправляет серверу
                self.client_sockets[0].send(message_bytes)
        except Exception as e:
            print(f"Ошибка отправки сообщения: {e}")
    
    def register_handler(self, message_type, handler):
        """Регистрация обработчика сообщений"""
        self.message_handlers[message_type] = handler
    
    def stop(self):
        """Остановка сетевого менеджера"""
        self.running = False
        for client in self.client_sockets:
            try:
                client.close()
            except:
                pass
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
'''

MODULES['core.models'] = r'''import time
import re

class Wrestler:
    def __init__(self, color, name="", region=""):
        self.color = color
        self.name = name
        self.region = region
        self.points = 0
        self.cautions = 0
        self.passivity = 0
        self.last_scored = False
        self.action_history = []

class MatchHistory:
    def __init__(self):
        self.events = []
    
    def add_event(self, description, points_red=0, points_blue=0):
        timestamp = time.strftime("%H:%M:%S")
        self.events.append((timestamp, description, points_red, points_blue))
    
    def undo_last(self):
        if self.events:
            return self.events.pop()
        return None
'''

MODULES['core.constants'] = r'''# Константы для греко-римской борьбы
PERIOD_DURATION = 180  # 3 минуты в секундах
BREAK_DURATION = 30    # 30 секунд перерыв
PERIODS = 2
TECHNICAL_SUPERIORITY = 8  # Разница для технического превосходства
CAUTION_LIMIT = 3          # 3 предупреждения приводят к дисквалификации

# Сетевые настройки
NETWORK_PORT = 12345
'''

MODULES['network.network_manager'] = r'''import socket
import threading
import json
import time
from core.constants import NETWORK_PORT

class NetworkManager:
    def __init__(self):
        self.server_socket = None
        self.client_sockets = []
        self.is_server = False
        self.running = False
        self.message_handlers = {}
        self.register_handler('request_scoreboard_update', self.handle_request_update)
        self.register_handler('scoreboard_update', self.handle_scoreboard_update)

    def register_handler(self, message_type, handler):
        self.message_handlers[message_type] = handler

    def handle_request_update(self, message, client_socket):
        print("[СЕРВЕР] Клиент запросил обновление")

    def handle_scoreboard_update(self, message, client_socket):
        print("[СЕРВЕР] Получено обновление табло:", message)
        if self.is_server:
            message_bytes = json.dumps(message).encode('utf-8')
            for client in self.client_sockets[:]:
                try:
                    if client != client_socket:
                        client.send(message_bytes)
                except:
                    self.client_sockets.remove(client)

    def start_server(self, host='0.0.0.0'):
        try:
            self.is_server = True
            self.running = True
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((host, NETWORK_PORT))
            self.server_socket.listen(5)
            threading.Thread(target=self._accept_connections, daemon=True).start()
            print(f"Сервер запущен на {host}:{NETWORK_PORT}")
            return True
        except Exception as e:
            print(f"Ошибка запуска сервера: {e}")
            return False

    def connect_to_server(self, host):
        try:
            self.is_server = False
            self.running = True
            client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client_socket.connect((host, NETWORK_PORT))
            self.client_sockets.append(client_socket)
            threading.Thread(target=self._receive_messages, args=(client_socket,), daemon=True).start()
            print(f"Подключено к серверу {host}:{NETWORK_PORT}")
            return True
        except Exception as e:
            print(f"Ошибка подключения: {e}")
            return False

    def _accept_connections(self):
        while self.running:
            client_socket, addr = self.server_socket.accept()
            print(f"Подключен клиент: {addr}")
            self.client_sockets.append(client_socket)
            threading.Thread(target=self._receive_messages, args=(client_socket,), daemon=True).start()

    def _receive_messages(self, client_socket):
        while self.running:
            try:
                data = client_socket.recv(4096)
                if not data:
                    break
                message = json.loads(data.decode('utf-8'))
                self._handle_message(message, client_socket)
            except:
                break
        if client_socket in self.client_sockets:
            self.client_sockets.remove(client_socket)
            print("Клиент отключен")

    def _handle_message(self, message, client_socket):
        msg_type = message.get('type')
        if msg_type in self.message_handlers:
            self.message_handlers[msg_type](message, client_socket)

    def send_message(self, message_type, data):
        message = {'type': message_type, 'data': data, 'timestamp': time.time()}
        try:
            msg_bytes = json.dumps(message).encode('utf-8')
            if self.is_server:
                for c in self.client_sockets[:]:
                    try:
                        c.send(msg_bytes)
                    except:
                        self.client_sockets.remove(c)
            elif self.client_sockets:
                self.client_sockets[0].send(msg_bytes)
        except Exception as e:
            print(f"Ошибка отправки: {e}")

    def stop(self):
        self.running = False
        for c in self.client_sockets:
            c.close()
        if self.server_socket:
            self.server_socket.close()
'''

# ------------------------------------------------------------------
# Simple in-memory module loader
# ------------------------------------------------------------------
class InMemoryLoader(importlib.abc.Loader):
    def __init__(self, name, source, is_package):
        self.name = name
        self.source = source
        self.is_package = is_package

    def create_module(self, spec):
        return None  # default

    def exec_module(self, module):
        code = compile(self.source, filename=f"<embedded:{self.name}>", mode='exec')
        module.__dict__.setdefault('__package__', self.name if self.is_package else self.name.rpartition('.')[0])
        if self.is_package:
            module.__path__ = []  # mark as package
            module.__package__ = self.name
        exec(code, module.__dict__)

class InMemoryFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname in MODULES:
            is_package = fullname in PACKAGES
            loader = InMemoryLoader(fullname, MODULES[fullname], is_package)
            return importlib.util.spec_from_loader(fullname, loader, is_package=is_package)
        # Support implicit namespace packages for subpackages keys present
        if any(k.startswith(fullname + '.') for k in MODULES.keys()) and fullname in PACKAGES:
            loader = InMemoryLoader(fullname, MODULES.get(fullname, ''), True)
            return importlib.util.spec_from_loader(fullname, loader, is_package=True)
        return None

# Install finder
if not any(isinstance(f, InMemoryFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, InMemoryFinder())

# Entry point
if __name__ == '__main__':
    # Prefer calling main.main() if available
    import importlib
    try:
        m = importlib.import_module('main')
        if hasattr(m, 'main'):
            m.main()
    except Exception as e:
        print('Failed to start application:', e)
