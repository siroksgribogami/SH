import json
import re
import sqlite3
from copy import deepcopy
from datetime import datetime
from uuid import uuid4
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QTabWidget, 
                             QPushButton, QGroupBox, QTextEdit, QLabel, QMessageBox, QInputDialog, QHBoxLayout)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal
from core.network import NetworkManager
from core.constants import NETWORK_PORT
from core.db import load_active_tournament, pending_results, save_active_tournament
from core.tournament import apply_result
from ui.widgets.scoreboard import ScoreboardDisplay, ScoreboardWindow
from ui.widgets.control_panel import ControlPanel
from ui.widgets.tournament_manager import TournamentManager
from ui.widgets.excel_importer import ExcelImporter
from ui.widgets.schedule import ScheduleWindow, MatScheduleWindow, ScheduleMainWindow
from ui.widgets.secretary import SecretaryWindow, CategoriesManagerTab
from ui.widgets.settings_window import SettingsWindow
from report_generator import ReportGenerator
from core.utils import get_local_ip
from core.app_paths import user_data_path

class EnhancedControlPanel(QMainWindow):
    tournament_update_received = pyqtSignal(dict, object)
    match_control_received = pyqtSignal(dict, object)
    tournament_requested = pyqtSignal()
    scoreboard_update_received = pyqtSignal(dict)
    result_received = pyqtSignal(dict, object)
    result_acknowledged = pyqtSignal(dict)

    def __init__(self, is_secondary=False, server_host=None, port=None):
        super().__init__()
        self.tournament_data = None
        self.tab_widget = None
        self.control_panel_instance = None
        self.scoreboard_instance = None
        self.external_scoreboard = None
        self.is_secondary = is_secondary
        self.network_manager = NetworkManager()
        self.server_host = server_host
        self.network_port = port or NETWORK_PORT
        self.result_received.connect(self.receive_result, Qt.QueuedConnection)
        self.result_acknowledged.connect(self.acknowledge_result, Qt.QueuedConnection)
        self.network_manager.register_handler("match_result", self.result_received.emit)
        self.network_manager.register_handler("result_saved", lambda message, _: self.result_acknowledged.emit(message))
        self.tournament_update_received.connect(self.handle_tournament_update, Qt.QueuedConnection)
        self.match_control_received.connect(self.handle_match_control, Qt.QueuedConnection)
        self.tournament_requested.connect(self.send_tournament_update, Qt.QueuedConnection)
        self.network_manager.register_handler(
            "request_tournament_update", lambda _message, _socket: self.tournament_requested.emit()
        )
        self.network_manager.register_handler('tournament_update', self.tournament_update_received.emit)
        self.network_manager.register_handler('match_control', self.match_control_received.emit)
        self.scoreboard_update_received.connect(self.update_scoreboards, Qt.QueuedConnection)
        self.network_manager.register_handler('scoreboard_update', self.handle_network_scoreboard_update)
        
        # Настройка сетевого взаимодействия
        network_warning = ""
        if is_secondary:
            if server_host and self.network_manager.connect_to_server(server_host, self.network_port):
                print(f"Успешно подключено к серверу {server_host}")
            else:
                network_warning = "Не удалось подключиться к серверу. Проверьте адрес и сеть."
        else:
            started = self.network_manager.start_server(port=self.network_port)
            if not started and port is None:
                self.network_port = 18001
                started = self.network_manager.start_server(port=self.network_port)
            if started:
                network_warning = f"Адрес для пульта: {get_local_ip()}:{self.network_port}"
            else:
                network_warning = "Сетевой порт недоступен. Открыт режим локальной работы."
        
        self.setup_ui()
        if network_warning:
            self.statusBar().showMessage(network_warning)
        if self.is_secondary:
            self.result_timer = QTimer(self)
            self.result_timer.timeout.connect(self.sync_results)
            self.result_timer.start(3000)
            if self.network_manager.client_sockets:
                self.network_manager.send_message("request_tournament_update", {})
        else:
            try:
                active = load_active_tournament()
                if active:
                    self.set_tournament_data(active)
            except (OSError, sqlite3.Error, ValueError) as error:
                self.statusBar().showMessage(f"Не удалось восстановить турнир: {error}")

    def setup_ui(self):
        title = "Ковры — управление схватками" if self.is_secondary else "Секретариат — управление турниром"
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

    def open_external_scoreboard(self):
        """Открывает внешнее табло (для вызова из других мест)"""
        control_panel = self.find_control_panel_tab()
        if control_panel:
            control_panel.open_external_scoreboard()

    def handle_tournament_update(self, message, client_socket):
        """Получение обновлённых данных турнира от секретаря"""
        if self.is_secondary and isinstance(message.get("data"), dict):
            self.set_tournament_data(message["data"])

    def sync_results(self):
        if not self.server_host:
            return
        if not self.network_manager.client_sockets:
            if not self.network_manager.connect_to_server(self.server_host, self.network_port):
                return
            self.network_manager.send_message("request_tournament_update", {})
        try:
            address = f"{self.server_host}:{self.network_port}"
            for result in pending_results():
                if result.get("address") == address:
                    self.network_manager.send_message("match_result", result)
        except sqlite3.Error as error:
            self.statusBar().showMessage(f"Не удалось прочитать очередь результатов: {error}")

    def save_scheduled_result(self, category, match, scores, winner):
        result = {
            "operation": uuid4().hex, "tournament_id": self.tournament_data.get("tournament_id"),
            "category": category, "match_id": match.get("id"), "wrestler1": match.get("wrestler1"),
            "wrestler2": match.get("wrestler2"), "score1": scores[0], "score2": scores[1], "winner": winner,
        }
        try:
            updated = deepcopy(self.tournament_data)
            apply_result(updated, result)
            if self.is_secondary:
                result["address"] = f"{self.server_host}:{self.network_port}"
                pending_results(result=result)
                self.set_tournament_data(updated)
                self.statusBar().showMessage("Результат сохранён на пульте. Ожидается подтверждение.")
                if self.network_manager.client_sockets:
                    self.network_manager.send_message("match_result", result)
                return True
            if self.set_tournament_data(updated):
                self.statusBar().showMessage("Результат сохранён в базе.")
                return True
        except (sqlite3.Error, ValueError) as error:
            self.statusBar().showMessage(f"Результат не сохранён: {error}")
        return False

    def receive_result(self, message, client):
        result = message.get("data")
        if self.is_secondary or not isinstance(result, dict):
            return
        if not all(isinstance(result.get(field), str) for field in ("operation", "category", "match_id")):
            return
        try:
            updated = deepcopy(self.tournament_data)
            apply_result(updated, result)
            if updated != self.tournament_data and not self.set_tournament_data(updated):
                return
            response = {"operation": result["operation"]}
        except ValueError as error:
            response = {"operation": result["operation"], "error": str(error)}
        self.network_manager.send_message("result_saved", response, recipient=client)

    def acknowledge_result(self, message):
        result = message.get("data")
        if not self.is_secondary or not isinstance(result, dict) or not isinstance(result.get("operation"), str):
            return
        if result.get("error"):
            self.statusBar().showMessage(f"Результат сохранён на пульте. {result['error']}")
            return
        try:
            pending_results(acknowledged=result["operation"])
            self.statusBar().showMessage("Результат подтверждён секретариатом.")
        except sqlite3.Error as error:
            self.statusBar().showMessage(f"Не удалось обновить очередь результатов: {error}")

    def send_tournament_update(self):
        if not self.is_secondary and self.tournament_data:
            self.network_manager.send_message("tournament_update", self.tournament_data)

    def handle_match_control(self, message, client_socket):
        mat = message['data'].get('mat')
        panel = self.find_control_panel_by_mat(mat) if mat is not None else self.find_control_panel_tab()
        if panel:
            panel.handle_match_control(message, client_socket)

    def handle_network_scoreboard_update(self, message, client_socket):
        self.network_manager.handle_scoreboard_update(message, client_socket)
        self.scoreboard_update_received.emit(message)

    def update_scoreboards(self, message):
        data = message.get("data")
        if not self.is_secondary and self.tournament_data and isinstance(data, dict) and data.get("match_id"):
            for match in self.tournament_data.get("schedule", []):
                if match.get("match_id") == data["match_id"] and match.get("mat") == data.get("mat"):
                    if match.get("status", "Ожидание") == "Ожидание":
                        updated = deepcopy(self.tournament_data)
                        slot = next(item for item in updated["schedule"] if item.get("match_id") == data["match_id"])
                        slot.update(status="В процессе", started_at=datetime.now().strftime("%H:%M"))
                        self.set_tournament_data(updated)
                    break
        scoreboard = self.find_scoreboard_tab()
        if scoreboard:
            scoreboard.handle_scoreboard_update(message)
        if self.external_scoreboard:
            self.external_scoreboard.handle_scoreboard_update(message)

    def create_main_tab(self):
        """Создает главную вкладку с кнопками управления"""
        main_tab = QWidget()
        layout = QVBoxLayout(main_tab)
        
        # Заголовок с указанием режима
        if self.is_secondary:
            title_text = "ВТОРОЙ ПК - УПРАВЛЕНИЕ СХВАТКОЙ"
            title_color = "#FFA500"
        else:
            title_text = "ОСНОВНОЙ ПК - УПРАВЛЕНИЕ ТУРНИРОМ"
            title_color = "#00FF00"
        
        title = QLabel(title_text)
        title.setObjectName("main-window-title")
        # Динамический цвет фона устанавливаем через setStyleSheet, так как он зависит от режима
        title.setStyleSheet(f"background-color: {title_color};")
        layout.addWidget(title)
        
        buttons_layout = QHBoxLayout()
        
        if self.is_secondary:
            buttons = [
                ("Панель управления\nсхваткой", self.open_control_panel_tab),
                ("Табло\nсхватки", self.open_scoreboard_tab),
                ("Расписание\nна ковре", self.open_mat_schedule_tab)  # Добавляем кнопку для второго ПК
            ]
        else:
            buttons = [
                ("Импорт данных\nиз Excel", self.open_importer_tab),
                ("Секретариат", self.open_secretary_window),
                ("Настройки", self.open_settings_window),
                ("Панель управления\nсхваткой", self.open_control_panel_tab),
                ("Табло\nсхватки", self.open_scoreboard_tab),
                ("Расписание\nтурнира", self.open_schedule_tab),
                ("Расписание\nна ковре", self.open_mat_schedule_tab),
                ("Генератор\nОтчетов", self.open_report_generator_tab)
            ]
        
        for text, slot in buttons:
            btn = QPushButton(text)
            btn.setObjectName("main-window-button")
            btn.clicked.connect(slot)
            buttons_layout.addWidget(btn)
        
        layout.addLayout(buttons_layout)
        
        # Статус турнира (только для основного ПК)
        if not self.is_secondary:
            status_group = QGroupBox("Текущий статус турнира")
            status_layout = QVBoxLayout(status_group)
            
            self.status_text = QTextEdit()
            self.status_text.setReadOnly(True)
            self.update_status()
            status_layout.addWidget(self.status_text)
            
            layout.addWidget(status_group)
        
        # Сетевой статус
        network_group = QGroupBox("Сетевой статус")
        network_layout = QVBoxLayout(network_group)
        
        if self.is_secondary:
            status_text = "Режим: КЛИЕНТ (Управление схваткой)"
        else:
            status_text = "Режим: СЕРВЕР (Управление турниром)"
        
        network_status = QLabel(status_text)
        network_status.setObjectName("network-status")
        network_layout.addWidget(network_status)
        
        layout.addWidget(network_group)
        
        self.tab_widget.addTab(main_tab, "Главная")
        self.tab_widget.setCurrentIndex(0)
    
    def open_secretary_window(self):
        """Открывает окно секретаря только на основном ПК"""
        if self.is_secondary:
            QMessageBox.warning(self, "Доступ запрещён", "Редактирование доступно только главному секретарю")
            return
        if not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Сначала загрузите турнир через импорт")
            return
        # Проверяем, не открыто ли уже
        for window in QApplication.topLevelWidgets():
            if isinstance(window, SecretaryWindow):
                window.activateWindow()
                return
        secretary = SecretaryWindow(self.tournament_data, self.network_manager, self)
        secretary.show()
    
    def open_settings_window(self):
        """Открывает окно настроек"""
        settings_window = SettingsWindow(self)
        settings_window.exec_()

    def open_mat_schedule_tab(self):
        """Открывает вкладку с расписанием на ковре"""
        if not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Сначала загрузите турнир")
            return
            
        if not self.tab_exists("Расписание на ковре"):
            mat_schedule = MatScheduleWindow(self.tournament_data, self, self.network_manager)
            mat_schedule.match_selected.connect(self.start_match_from_schedule)
            self.tab_widget.addTab(mat_schedule, "Расписание на ковре")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)
        else:
            # Если вкладка уже открыта, переключаемся на нее
            for i in range(self.tab_widget.count()):
                if self.tab_widget.tabText(i) == "Расписание на ковре":
                    self.tab_widget.setCurrentIndex(i)
                    break
    
    def start_match_from_schedule(self, match_data):
        """Запускает схватку из расписания на ковре"""
        # Находим или создаем панель управления
        control_panel = self.find_control_panel_tab()
        if not control_panel:
            self.open_control_panel_tab()
            control_panel = self.find_control_panel_tab()
        
        if control_panel:
            # Устанавливаем данных борцов в панель управления
            control_panel.set_match_competitors(match_data['wrestler1'], match_data['wrestler2'])
            
            # Переключаемся на вкладку управления
            self.activate_control_panel_tab()
            
            # Показываем информационное сообщение
            QMessageBox.information(self, "Данные переданы", 
                                  f"Данные борцов установлены в панель управления:\n"
                                  f"Красный: {match_data['wrestler1']['name']}\n"
                                  f"Синий: {match_data['wrestler2']['name']}\n"
                                  f"Категория: {match_data['category']}")
    
    def activate_control_panel_tab(self):
        """Активирует вкладку управления схваткой"""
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
        """Открывает панель управления для конкретного ковра"""
        if mat_number is None or isinstance(mat_number, bool):
            # Диалог выбора ковра
            items = ["Ковёр 1", "Ковёр 2", "Ковёр 3", "Ковёр 4"]
            item, ok = QInputDialog.getItem(self, "Выбор ковра", "Выберите ковёр:", items, 0, False)
            if not ok:
                return
            mat_number = int(item.split()[-1])  # "Ковёр 1" → 1
        else:
            mat_number = int(mat_number)

        tab_title = f"Управление — Ковёр {mat_number}"

        # Проверяем, есть ли уже вкладка
        for i in range(self.tab_widget.count()):
            if self.tab_widget.tabText(i) == tab_title:
                self.tab_widget.setCurrentIndex(i)
                return

        # Создаём новую панель - передаем is_secondary
        control = ControlPanel(self.tournament_data, self.network_manager, mat_number, self, self.is_secondary)
        self.tab_widget.addTab(control, tab_title)
        self.tab_widget.setCurrentWidget(control)

        # Автооткрытие табло
        QTimer.singleShot(300, control.open_external_scoreboard)

    def find_control_panel_tab(self):
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, ControlPanel):
                return widget
        return None

    def activate_control_panel_tab(self):
        """Активирует вкладку управления схваткой"""
        for i in range(self.tab_widget.count()):
            if self.tab_widget.tabText(i) == "Управление схваткой":
                self.tab_widget.setCurrentIndex(i)
                break

    def open_scoreboard_tab(self):
        if not self.tab_exists("Табло"):
            self.scoreboard_instance = ScoreboardDisplay(self, self.network_manager)
            self.tab_widget.addTab(self.scoreboard_instance, "Табло")
        self.tab_widget.setCurrentWidget(self.scoreboard_instance)

    def find_scoreboard_tab(self):
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, ScoreboardDisplay):
                return widget
        return None

    def open_schedule_tab(self):
        """Открывает расписание турнира в отдельном окне"""
        if not self.is_secondary and self.tournament_data:
            if getattr(self, "_schedule_window", None) and self._schedule_window.isVisible():
                self._schedule_window.activateWindow()
                self._schedule_window.raise_()
                return

            # Создаем новое окно расписания
            self._schedule_window = ScheduleMainWindow(self.tournament_data, self, self.network_manager)
            self._schedule_window.closed.connect(self.on_schedule_window_closed)
            self._schedule_window.show()
        elif not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Сначала загрузите турнир")
    
    def on_schedule_window_closed(self):
        """Обработчик закрытия окна расписания"""
        self._schedule_window = None

    def open_tournament_manager_tab(self):
        if not self.is_secondary and not self.tab_exists("Менеджер турнира"):
            tournament_manager = TournamentManager(self, self.network_manager)
            if self.tournament_data:
                tournament_manager.set_tournament_data(self.tournament_data)
            self.tab_widget.addTab(tournament_manager, "Менеджер турнира")
            self.tab_widget.setCurrentIndex(self.tab_widget.count() - 1)

    def open_report_generator_tab(self):
        if not self.is_secondary and not self.tab_exists("Генератор Отчетов"):
            report_generator = ReportGenerator(tournament_data=self.tournament_data, parent=self)
            self.tab_widget.addTab(report_generator, "Генератор Отчетов")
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
        if not self.is_secondary:
            data.setdefault("tournament_id", uuid4().hex)
            try:
                save_active_tournament(data)
            except (OSError, sqlite3.Error) as error:
                self.statusBar().showMessage(f"Не удалось сохранить турнир: {error}")
                return False
        self.tournament_data = data
        self.update_status()
        # Инициализируем статусы матчей если их нет
        if 'schedule' in self.tournament_data:
            for match in self.tournament_data['schedule']:
                if 'status' not in match:
                    match['status'] = 'Ожидание'

        # Обновляем открытые окна ReportGenerator
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, ReportGenerator):
                widget.load_tournament_data(self.tournament_data)
            elif isinstance(widget, TournamentManager):
                widget.set_tournament_data(self.tournament_data)
            elif isinstance(widget, ControlPanel):
                widget.tournament_data = self.tournament_data
            elif isinstance(widget, CategoriesManagerTab):
                widget.tournament_data = self.tournament_data
                widget.update_categories_list()
                if widget.expanded_category in self.tournament_data.get("categories", {}):
                    widget.show_category_details(widget.expanded_category)
        for window in QApplication.topLevelWidgets():
            if isinstance(window, SecretaryWindow) and window.parent() is self:
                window.set_tournament_data(self.tournament_data)
        self.update_schedule_tab()
        self.send_tournament_update()
        return True

    def update_status(self):
        if not hasattr(self, 'status_text'):
            return
        if self.tournament_data:
            data = self.tournament_data
            info = (f"Турнир: {data.get('name', '')}\nДата: {data.get('date', '')}\nМесто: {data.get('location', '')}"
                    f"\nКатегорий: {len(data.get('categories', {}))}\nУчастников: {len(data.get('participants', []))}")
            self.status_text.setPlainText(info)
        else:
            self.status_text.setPlainText("Турнир не начат. Используйте импорт данных для начала работы.")

    def update_schedule_tab(self):
        """Обновляет окно расписания если оно открыто"""
        # Обновляем отдельное окно расписания, если оно открыто
        for window in QApplication.topLevelWidgets():
            if isinstance(window, ScheduleMainWindow):
                window.update_data(self.tournament_data)
        
        # Обновляем вкладки расписания на ковре
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if isinstance(widget, MatScheduleWindow):
                widget.update_data(self.tournament_data)

    def closeEvent(self, event):
        """Обработчик закрытия приложения"""
        if hasattr(self, 'tournament_data') and self.tournament_data:
            self.save_tournament_data()
        
        if hasattr(self, 'network_manager'):
            self.network_manager.stop()
        
        event.accept()

    def save_tournament_data(self):
        try:
            if hasattr(self, 'tournament_data') and self.tournament_data:
                name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', self.tournament_data.get('name') or 'tournament')
                filename = user_data_path(f"autosave_{name[:80]}_{datetime.now():%Y%m%d_%H%M%S_%f}.json", ".")
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(self.tournament_data, f, ensure_ascii=False, indent=2, default=str)
                print(f"Турнир автоматически сохранен в {filename}")
        except Exception as e:
            print(f"Ошибка при автосохранении: {e}")
    
    def find_control_panel_by_mat(self, mat_number):
        for index in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(index)
            if isinstance(widget, ControlPanel) and widget.mat_number == mat_number:
                return widget
        return None
