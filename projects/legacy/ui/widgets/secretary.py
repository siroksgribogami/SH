import json
from copy import deepcopy
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QGroupBox, QListWidget, QComboBox, QTableWidget, 
                             QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog, 
                             QTabWidget, QLineEdit, QTextEdit, QInputDialog, QApplication, QDialog)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QBrush, QColor
from core.utils import create_bracket, generate_schedule
from core.settings import get_settings
from core.tournament import category_counts, ensure_roster_editable, transfer
from ui.dialogs.wrestler_dialogs import AddWrestlerDialog
from ui.dialogs.category_dialogs import CategoryEditDialog


def transfer_participant(parent, tournament, source, wrestler, exchange=False):
    categories = tournament["categories"]
    options = [name for name, group in categories.items() if name != source and
               (not exchange or any(person.get("name") != "ПРОПУСК" for person in group["participants"]))]
    try:
        ensure_roster_editable(tournament)
        if not options:
            raise ValueError("Нет подходящей категории.")
        target, accepted = QInputDialog.getItem(parent, "Перенос между сетками", "Категория", options, editable=False)
        if not accepted:
            return None
        other = None
        if exchange:
            names = [person["name"] for person in categories[target]["participants"] if person["name"] != "ПРОПУСК"]
            other, accepted = QInputDialog.getItem(parent, "Обмен участниками", "Участник", names, editable=False)
            if not accepted:
                return None
        updated = deepcopy(tournament)
        transfer(updated, source, wrestler, target, other, get_settings().get("tournament", "number_of_mats", 2))
        main = next((widget for widget in (parent.window(), parent.window().parent())
                     if hasattr(widget, "set_tournament_data")), None)
        return updated if main and main.set_tournament_data(updated) else None
    except ValueError as error:
        QMessageBox.warning(parent, "Категории", str(error))
        return None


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

        # === Заголовок ===
        title = QLabel("СЕКРЕТАРИАТ — РЕДАКТИРОВАНИЕ ТУРНИРА")
        title.setObjectName("secretary-title")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # === Вкладки ===
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # --- Вкладка: Категории ---
        cat_tab = QWidget()
        cat_layout = QVBoxLayout(cat_tab)
        self.setup_categories_tab(cat_layout)
        tabs.addTab(cat_tab, "Категории")

        # --- Вкладка: Участники ---
        part_tab = QWidget()
        part_layout = QVBoxLayout(part_tab)
        self.setup_participants_tab(part_layout)
        tabs.addTab(part_tab, "Участники")
        self.matrix = QTableWidget()
        self.matrix.setEditTriggers(QTableWidget.NoEditTriggers)
        self.matrix.setAlternatingRowColors(True)
        tabs.addTab(self.matrix, "Матрица возраста и веса")
        self.refresh_matrix()

        # --- Кнопки сохранения ---
        save_layout = QHBoxLayout()
        save_btn = QPushButton("💾 Сохранить турнир")
        save_btn.clicked.connect(self.save_tournament)
        save_btn.setObjectName("secretary-save-btn")
        save_layout.addWidget(save_btn)

        regenerate_btn = QPushButton("🔄 Пересоздать сетку и расписание")
        regenerate_btn.clicked.connect(self.regenerate_all)
        regenerate_btn.setObjectName("secretary-regenerate-btn")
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
        # Убираем старый список — всё будет в отдельной вкладке
        open_btn = QPushButton("Открыть редактор категорий")
        open_btn.setObjectName("secretary-open-btn")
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
        exchange_btn = QPushButton("Обменять")
        exchange_btn.clicked.connect(lambda: self.move_wrestler(exchange=True))
        btn_layout.addWidget(exchange_btn)

        layout.addLayout(btn_layout)

        self.part_cat_combo.currentTextChanged.connect(self.update_participants_list)
        self.update_categories_combo()

    def update_categories_list(self):
        self.cat_list.clear()
        for name, data in self.tournament_data['categories'].items():
            count = len(data.get('participants', []))
            item = f"{name} — {count} участников"
            self.cat_list.addItem(item)

    def update_categories_combo(self):
        selected = self.part_cat_combo.currentText()
        self.part_cat_combo.clear()
        for name in self.tournament_data['categories'].keys():
            self.part_cat_combo.addItem(name)
        if selected in self.tournament_data['categories']:
            self.part_cat_combo.setCurrentText(selected)
        if self.part_cat_combo.count() > 0:
            self.update_participants_list()

    def update_participants_list(self):
        cat = self.part_cat_combo.currentText()
        self.part_list.clear()
        if cat and cat in self.tournament_data['categories']:
            for p in self.tournament_data['categories'][cat]['participants']:
                self.part_list.addItem(p['name'])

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
            self.update_categories_combo()

    def edit_category(self):
        item = self.cat_list.currentItem()
        if not item:
            return
        old_name = item.text().split(' — ')[0]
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
            self.update_categories_list()
            self.update_categories_combo()

    def delete_category(self):
        item = self.cat_list.currentItem()
        if not item:
            return
        name = item.text().split(' — ')[0]
        reply = QMessageBox.question(self, "Удалить", f"Удалить категорию '{name}' и всех участников?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            del self.tournament_data['categories'][name]
            self.tournament_data['participants'] = [p for p in self.tournament_data['participants'] if p.get('category') != name]
            self.regenerate_all()
            self.update_categories_list()
            self.update_categories_combo()

    def add_wrestler(self):
        cat = self.part_cat_combo.currentText()
        if not cat:
            return
        try:
            ensure_roster_editable(self.tournament_data)
        except ValueError as error:
            QMessageBox.warning(self, "Категории", str(error))
            return
        dialog = AddWrestlerDialog(self.tournament_data['date'], self)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            data['category'] = cat
            self.tournament_data['participants'].append(data)
            self.tournament_data['categories'][cat]['participants'].append(data)
            self.regenerate_bracket(cat)
            self.generate_schedule()
            self.broadcast_update()

    def move_wrestler(self, exchange=False):
        cat = self.part_cat_combo.currentText()
        item = self.part_list.currentItem()
        if not cat or not item:
            return
        transfer_participant(self, self.tournament_data, cat, item.text(), exchange)

    def set_tournament_data(self, tournament):
        self.tournament_data = tournament
        self.update_categories_combo()
        self.refresh_matrix()

    def refresh_matrix(self):
        counts = category_counts(self.tournament_data)
        ages = sorted({age for age, _, _ in counts}, key=lambda age: (not age[0].isdigit(), age.zfill(3)))
        categories = list(dict.fromkeys((category, weight) for _, category, weight in counts))
        categories += [(name, "") for name in self.tournament_data["categories"]
                       if all(category != name for category, _ in categories)]
        self.matrix.setRowCount(len(ages))
        self.matrix.setColumnCount(len(categories) + 1)
        self.matrix.setHorizontalHeaderLabels(
            [f"{category} · {weight}" if weight else category for category, weight in categories] + ["Всего"])
        self.matrix.setVerticalHeaderLabels(["Возраст не указан" if age == "—" else age for age in ages])
        for row, age in enumerate(ages):
            values = [counts[age, category, weight] for category, weight in categories]
            for column, count in enumerate([*values, sum(values)]):
                cell = QTableWidgetItem(str(count))
                cell.setTextAlignment(Qt.AlignCenter)
                self.matrix.setItem(row, column, cell)
        self.matrix.resizeColumnsToContents()

    def regenerate_bracket(self, cat):
        wrestlers = self.tournament_data['categories'][cat]['participants']
        bracket = create_bracket(wrestlers, cat)
        self.tournament_data['categories'][cat]['matches'] = bracket['matches']
        self.tournament_data['categories'][cat]['type'] = bracket['type']

    def regenerate_all(self):
        try:
            ensure_roster_editable(self.tournament_data)
        except ValueError as error:
            QMessageBox.warning(self, "Категории", str(error))
            return
        for cat in self.tournament_data['categories']:
            self.regenerate_bracket(cat)
        self.generate_schedule()
        self.broadcast_update()

    def generate_schedule(self):
        try:
            settings = get_settings()
            n_mats = settings.get("tournament", "number_of_mats", 2)
            schedule = generate_schedule(self.tournament_data, start_time="10:00", match_duration=8, n_mats=n_mats)
            self.tournament_data['schedule'] = schedule
        except Exception as e:
            print("Ошибка генерации расписания:", e)

    def broadcast_update(self):
        """Отправляет обновлённые данные турнира всем клиентам"""
        if self.parent():
            self.parent().set_tournament_data(self.tournament_data)

    def save_tournament(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить", "", "JSON (*.json)")
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(self.tournament_data, f, ensure_ascii=False, indent=2, default=str)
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

        # Заголовок
        title = QLabel("РЕДАКТОР КАТЕГОРИЙ")
        title.setObjectName("secretary-categories-title")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Список категорий
        self.cat_list = QListWidget()
        self.cat_list.itemClicked.connect(self.toggle_category)
        layout.addWidget(self.cat_list)

        # Кнопки управления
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

                # Поиск по ФИО
        search_layout = QHBoxLayout()
        search_label = QLabel("Поиск по ФИО:")
        search_label.setObjectName("secretary-search-label")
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

        # Контейнер для раскрытой категории
        self.expanded_container = QWidget()
        self.expanded_layout = QVBoxLayout(self.expanded_container)
        self.expanded_layout.setContentsMargins(20, 10, 20, 10)
        self.expanded_container.setObjectName("secretary-expanded-container")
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
        # Очищаем предыдущее содержимое
        for i in reversed(range(self.expanded_layout.count())):
            child = self.expanded_layout.itemAt(i).widget()
            if child:
                child.setParent(None)

        cat_data = self.tournament_data['categories'][category_name]

        # === ЗАЩИТА: добавляем недостающие поля, если их нет ===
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

        # Заголовок категории
        header = QLabel(f"Категория: {category_name}")
        header.setObjectName("secretary-category-header")
        self.expanded_layout.addWidget(header)

        # Информация — теперь безопасно
        info = f"Пол: {cat_data['gender']} | Возраст: {cat_data['age_min']}–{cat_data['age_max']} | Вес: {cat_data['weight_min']}–{cat_data['weight_max']} кг"
        info_label = QLabel(info)
        info_label.setObjectName("secretary-category-info")
        self.expanded_layout.addWidget(info_label)

        # Таблица участников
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

            # Подсветка, если совпадает с поиском
            if search_text and search_text in p.get('name', '').lower():
                for item in [name_item, club_item, birth_item, weight_item, rank_item]:
                    item.setBackground(QBrush(QColor(255, 255, 0, 100)))

            table.setItem(i, 0, name_item)
            table.setItem(i, 1, club_item)
            table.setItem(i, 2, birth_item)
            table.setItem(i, 3, weight_item)
            table.setItem(i, 4, rank_item)  # Правильно: колонка 4

            # Кнопка "Переместить"
            move_btn = QPushButton("Переместить")
            move_btn.clicked.connect(lambda _, name=p.get('name', ''): self.move_wrestler(name))
            table.setCellWidget(i, 5, move_btn)

        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.expanded_layout.addWidget(table)

        # Кнопка "Добавить участника"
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
                    # Раскрываем категорию
                    if self.expanded_category != cat_name:
                        self.expanded_category = cat_name
                        self.show_category_details(cat_name)
                        self.expanded_container.show()

                    # Прокручиваем таблицу к участнику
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
            self.show_category_details(self.expanded_category)  # Перерисовываем без выделения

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
        transfer_participant(self, self.tournament_data, self.expanded_category, wrestler_name)

    def broadcast_update(self):
        if self.network_manager and self.network_manager.is_server:
            self.network_manager.send_message('tournament_update', self.tournament_data)
