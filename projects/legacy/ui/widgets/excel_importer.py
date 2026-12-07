import pandas as pd
import json
import re
import requests
import io
from datetime import datetime
from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QGroupBox, QLineEdit, QTableWidget, QTableWidgetItem,
                             QFileDialog, QMessageBox, QProgressBar, QGridLayout,
                             QHeaderView, QCheckBox, QSplitter, QMenuBar, QMenu,
                             QAction, QShortcut, QApplication, QInputDialog, QTextEdit,
                             QDialog, QDialogButtonBox, QWidgetAction, QComboBox)
from PyQt5.QtCore import Qt, QMimeData, QSignalBlocker, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QKeySequence, QFont, QClipboard
from core.utils import create_bracket, generate_schedule
from core.settings import get_settings
import math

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
        layout.setSpacing(8)  # Фиксированное расстояние 8px между элементами

        # Информация о турнире
        tournament_group = QGroupBox("Информация о турнире")
        tournament_layout = QGridLayout(tournament_group)

        tournament_layout.addWidget(QLabel("Название турнира:"), 0, 0)
        self.tournament_name = QLineEdit("")
        tournament_layout.addWidget(self.tournament_name, 0, 1)

        tournament_layout.addWidget(QLabel("Дата проведения:"), 1, 0)
        self.tournament_date = QLineEdit(datetime.now().strftime("%d.%m.%Y"))
        tournament_layout.addWidget(self.tournament_date, 1, 1)

        tournament_layout.addWidget(QLabel("Место проведения:"), 2, 0)
        self.tournament_location = QLineEdit("")
        tournament_layout.addWidget(self.tournament_location, 2, 1)

        tournament_layout.addWidget(QLabel("Алгоритм расписания:"), 3, 0)
        self.strategy_combo = QComboBox()
        self.strategy_combo.addItem("Автоматически", "auto")
        self.strategy_combo.addItem("Последовательная", "sequential")
        self.strategy_combo.addItem("Чередование", "interleave")
        self.strategy_combo.addItem("Сбалансированные раунды", "balanced_rounds")
        self.strategy_combo.addItem("Приоритетная очередь", "priority_queue")
        tournament_layout.addWidget(self.strategy_combo, 3, 1)

        layout.addWidget(tournament_group)

        # Загрузка файла
        load_group = QGroupBox("Загрузка файла участников (Excel / CSV)")
        load_layout = QVBoxLayout(load_group)

        # Локальная загрузка файла
        local_load_layout = QHBoxLayout()
        load_btn = QPushButton("Выбрать файл")
        load_btn.clicked.connect(self.load_excel)
        local_load_layout.addWidget(load_btn)

        self.file_label = QLabel("Файл не выбран")
        local_load_layout.addWidget(self.file_label)
        load_layout.addLayout(local_load_layout)

        layout.addWidget(load_group)

        # Excel редактор - занимает максимально доступное пространство
        self.excel_editor = ExcelEditor()
        self.excel_editor.data_changed.connect(self.on_data_changed)
        # Устанавливаем политику размера для максимального расширения
        from PyQt5.QtWidgets import QSizePolicy
        self.excel_editor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.excel_editor)

        # Переключатель автоматического формирования категорий по пустым строкам
        self.use_group_by_empty_rows = QCheckBox(
            "Автоматически формировать категории по группам,\n"
            "разделённым пустыми строками (название = средний вес группы)"
        )
        self.use_group_by_empty_rows.setChecked(True)
        layout.addWidget(self.use_group_by_empty_rows)

        # Кнопки управления данными
        buttons_layout = QHBoxLayout()

        # Кнопка применения изменений
        apply_btn = QPushButton("Применить изменения")
        apply_btn.clicked.connect(self.apply_changes)
        buttons_layout.addWidget(apply_btn)

        # Кнопка формирования турнира
        generate_btn = QPushButton("Сформировать турнирную сетку")
        generate_btn.clicked.connect(self.generate_tournament)
        buttons_layout.addWidget(generate_btn)

        layout.addLayout(buttons_layout)

        # Прогресс
        self.progress_bar = QProgressBar()
        layout.addWidget(self.progress_bar)

    def load_excel(self):
        """
        Загрузка файла с участниками.
        Поддерживаются:
        - Excel (.xlsx, .xls) с заголовками столбцов
        - Excel/CSV без заголовков: Фамилия, Имя, Возраст, Вес, Стаж, Тренер
        """
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите файл с участниками",
            "",
            "Таблицы (*.xlsx *.xls *.csv *.json)",
        )
        if not filename:
            return

        self.file_label.setText(filename)
        try:
            suffix = Path(filename).suffix.lower()
            if suffix in (".xlsx", ".csv") and self.load_category_table(filename, suffix):
                self.generate_tournament()
                return

            if suffix in [".xlsx", ".xls"]:
                engine = "xlrd" if suffix == ".xls" else "openpyxl"
                df_raw = pd.read_excel(filename, engine=engine)

                headers = [str(column).strip().strip('"') for column in df_raw.columns]
                header_mapping = {
                    "фамилия": "last_name",
                    "имя": "first_name",
                    "возраст": "age_text",
                    "вес": "weight_text",
                    "стаж": "experience_text",
                    "тренер": "coach",
                }
                header_keys = {header_mapping.get(value.lower(), value.lower()) for value in headers}
                if any("фио" in value.lower() for value in headers):
                    df_raw.columns = headers
                elif {"last_name", "first_name"} <= header_keys:
                    df_raw.columns = [header_mapping.get(value.lower(), value.lower()) for value in headers]
                else:
                    df_raw = pd.read_excel(filename, header=None, engine=engine)
                    if df_raw.shape[1] == 4:
                        df_raw.columns = ["last_name", "first_name", "extra", "weight_text"]
                    elif df_raw.shape[1] == 6:
                        df_raw.columns = ["last_name", "first_name", "age_text", "weight_text", "experience_text", "coach"]
                    else:
                        raise ValueError(f"Неожиданное количество столбцов: {df_raw.shape[1]}")

                self.excel_editor.load_dataframe(df_raw)
                self.process_csv_data(self._clean_header_rows(df_raw))
            elif suffix == ".csv":
                # Пробуем разные кодировки
                df_raw = None
                for encoding in ["utf-8-sig", "utf-8", "cp1251", "windows-1251"]:
                    try:
                        df_raw = pd.read_csv(
                            filename,
                            header=None,
                            encoding=encoding,
                            keep_default_na=False,
                            dtype=str  # Читаем все колонки как строки, чтобы избежать проблем с типами
                        )
                        break
                    except:
                        continue
                
                if df_raw is None:
                    QMessageBox.critical(self, "Ошибка", "Не удалось прочитать CSV файл")
                    return
                
                # Определяем количество столбцов и назначаем имена
                num_cols = df_raw.shape[1]
                # Устанавливаем названия столбцов в зависимости от количества
                if num_cols == 4:
                    # Новый формат: Фамилия, Имя, что-то, Вес (столбец D)
                    df_raw.columns = ["last_name", "first_name", "extra", "weight_text"]
                elif num_cols == 6:
                    # Старый формат: Фамилия, Имя, Возраст, Вес, Стаж, Тренер
                    df_raw.columns = ["last_name", "first_name", "age_text", "weight_text", "experience_text", "coach"]
                elif num_cols == 10:
                    # Формат MVPSportSite без заголовков: id, ФИО, Вес, Возраст, Пол, Город, Клуб, Тренер, Категория, Стаж
                    df_raw.columns = ["number", "name", "weight_text", "age_text", "gender", "city", "club", "coach", "category_text", "experience_text"]
                elif num_cols == 11:
                    # Формат MVPSportSite без заголовков с разрядом: id, ФИО, Вес, Возраст, Пол, Город, Клуб, Тренер, Категория, Стаж, Разряд
                    df_raw.columns = ["number", "name", "weight_text", "age_text", "gender", "city", "club", "coach", "category_text", "experience_text", "rank"]
                elif num_cols == 12:
                    # Полный формат MVPSportSite без заголовков: id, ФИО, Вес, Возраст, Пол, Город, Клуб, Тренер, Категория, Стаж, Разряд, Действия
                    df_raw.columns = ["number", "name", "weight_text", "age_text", "gender", "city", "club", "coach", "category_text", "experience_text", "rank", "actions"]
                else:
                    # Для других случаев - используем стандартные названия
                    if num_cols >= 6:
                        df_raw.columns = ["last_name", "first_name", "age_text", "weight_text", "experience_text", "coach"] + [f"col_{i}" for i in range(6, num_cols)]
                    else:
                        QMessageBox.critical(self, "Ошибка", f"Неожиданное количество столбцов: {num_cols}")
                        return
                
                # Проверяем и очищаем заголовки, если они попали в данные
                df_raw = self._clean_header_rows(df_raw)
                # Загружаем в редактор до обработки (с пустыми строками)
                self.excel_editor.load_dataframe(df_raw)
                df = self.process_csv_data(df_raw)
            elif suffix == ".json":
                self.load_tournament_json(filename)
                return
            else:
                QMessageBox.critical(self, "Ошибка", "Неподдерживаемый формат файла")
                return

            # АВТОМАТИЧЕСКОЕ ФОРМИРОВАНИЕ ТУРНИРА ПОСЛЕ ЗАГРУЗКИ
            self.generate_tournament()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить файл: {str(e)}")

    def load_category_table(self, filename, suffix):
        if suffix == ".xlsx":
            table = pd.read_excel(filename, dtype=str, keep_default_na=False)
        else:
            for encoding in ("utf-8-sig", "cp1251"):
                try:
                    table = pd.read_csv(filename, encoding=encoding, sep=None, engine="python",
                                        dtype=str, keep_default_na=False)
                    break
                except UnicodeDecodeError:
                    continue
                except (pd.errors.EmptyDataError, pd.errors.ParserError):
                    return False
            else:
                return False
        aliases = {"фио": "name", "категория": "category", "возраст": "age", "вес": "weight",
                   "клуб": "club", "весовая категория": "weight_group"}
        table.columns = [aliases.get(str(column).strip().lower(), str(column).strip().lower())
                         for column in table.columns]
        if not {"name", "category"} <= set(table.columns):
            return False
        self.tournament_data = table.to_dict("records")
        self.excel_editor.load_dataframe(table)
        return True

    def load_from_mvpsportsite(self):
        """Загрузка данных турнира из MVPSportSite"""
        site_url = self.site_url.text().strip()
        tournament_id = self.tournament_id.text().strip()

        if not site_url or not tournament_id:
            QMessageBox.warning(self, "Внимание", "Введите URL сайта и ID турнира")
            return

        try:
            # Формируем URL для загрузки Excel файла
            url = f"{site_url}/api/tournament/{tournament_id}/export/excel"

            # Загружаем файл
            response = requests.get(url, stream=True)
            response.raise_for_status()

            # Сохраняем во временный файл
            temp_file = Path("temp_tournament.xlsx")
            with open(temp_file, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            # Загружаем в pandas
            df = pd.read_excel(temp_file)

            # Проверяем и очищаем заголовки, если они попали в данные
            df = self._clean_header_rows(df)

            # Загружаем в редактор
            self.excel_editor.load_dataframe(df)
            self.tournament_data = df.to_dict('records')

            # Обновляем информацию о файле
            self.file_label.setText(f"Загружено из сайта: турнир {tournament_id}")

            # Удаляем временный файл
            temp_file.unlink(missing_ok=True)

            QMessageBox.information(self, "Успех", f"Данные турнира {tournament_id} загружены из MVPSportSite")

        except requests.exceptions.RequestException as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить данные из сайта: {str(e)}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось обработать данные: {str(e)}")

    def upload_to_mvpsportsite(self):
        """Отправка измененных данных обратно на MVPSportSite"""
        site_url = self.site_url.text().strip()
        tournament_id = self.tournament_id.text().strip()

        if not site_url or not tournament_id:
            QMessageBox.warning(self, "Внимание", "Введите URL сайта и ID турнира")
            return

        df = self.excel_editor.get_dataframe()
        if df is None:
            QMessageBox.warning(self, "Внимание", "Нет данных для отправки")
            return

        try:
            # Сохраняем DataFrame во временный Excel файл
            temp_file = Path("temp_upload.xlsx")
            df.to_excel(temp_file, index=False)

            # Отправляем файл на сайт
            url = f"{site_url}/api/tournament/{tournament_id}/import/excel"

            with open(temp_file, 'rb') as f:
                files = {'file': ('tournament_data.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
                response = requests.post(url, files=files)

            response.raise_for_status()
            result = response.json()

            # Удаляем временный файл
            temp_file.unlink(missing_ok=True)

            QMessageBox.information(
                self, "Успех",
                f"Данные успешно отправлены на сайт!\n"
                f"Обновлено: {result.get('updated', 0)}\n"
                f"Создано: {result.get('created', 0)}"
            )

        except requests.exceptions.RequestException as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось отправить данные на сайт: {str(e)}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось обработать данные: {str(e)}")

    def process_excel_data(self, df):
        # Стандартизация названий столбцов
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
        
        # Переименование столбцов
        for rus, eng in column_mapping.items():
            if rus in df.columns:
                df.rename(columns={rus: eng}, inplace=True)
        
        # Обработка весовых данных
        if 'weight' in df.columns:
            df['weight'] = pd.to_numeric(df['weight'], errors='coerce').fillna(0)
        
        # Обработка пола
        if 'gender' in df.columns:
            df['gender'] = df['gender'].astype(str).str.upper().str.strip()
            # Стандартизация значений пола
            df['gender'] = df['gender'].apply(lambda x: 'М' if x in ['M', 'М', 'МУЖ', 'МУЖСКОЙ', 'MALE'] else 
                                             'Ж' if x in ['F', 'Ж', 'ЖЕН', 'ЖЕНСКИЙ', 'FEMALE'] else x)
        
        # Для Excel ожидаем, что есть поле name (ФИО)
        # Если Фамилия/Имя раздельно — можно будет доработать при необходимости.

        # Если включена опция группировки по пустым строкам — пытаемся разметить группы
        if hasattr(self, "use_group_by_empty_rows") and self.use_group_by_empty_rows.isChecked():
            # Для определения "пустых" строк используем все пользовательские поля, кроме номера
            data_cols = [c for c in df.columns if c not in ('number',)]
            df = self._add_group_index_by_empty_rows(df, data_cols)

        self.tournament_data = df.to_dict('records')
        return df

    def process_csv_data(self, df):
        """
        Обработка формата CSV.
        Поддерживает:
        - Новый формат (4 колонки): Фамилия, Имя, что-то, Возраст
        - Старый формат (6 колонок): Фамилия, Имя, Возраст, Вес, Стаж, Тренер
        - Формат экспорта из MVPSportSite: №, ФИО, Вес, Возраст, Пол, Город, Клуб, Тренер, Категория, Стаж, Разряд, Действия
        """
        # Определяем формат по заголовкам столбцов
        column_names = [str(col).strip().strip('"') for col in df.columns]
        print(f"DEBUG: process_csv_data - Initial columns: {df.columns.tolist()}")
        print(f"DEBUG: process_csv_data - First 5 rows of df:\n{df.head().to_string()}")

        # Проверяем, является ли это экспортом из MVPSportSite
        if any('ФИО' in name for name in column_names):
            # Формат экспорта из MVPSportSite
            return self._process_mvpsportsite_csv(df)
        elif "extra" in df.columns and "weight_text" in df.columns and "age_text" not in df.columns:
            # Новый формат: last_name, first_name, extra, weight_text (столбец D - вес)
            data_cols = ["last_name", "first_name", "extra", "weight_text"]
            # Заполняем недостающие колонки пустыми значениями
            for col in ["age_text", "experience_text", "coach"]:
                if col not in df.columns:
                    df[col] = ""
        else:
            # Старый формат: last_name, first_name, age_text, weight_text, experience_text, coach
            data_cols = ["last_name", "first_name", "age_text", "weight_text", "experience_text", "coach"]
            if "extra" not in df.columns:
                df["extra"] = ""

        # Строковые поля - сначала преобразуем все в строки, чтобы избежать проблем с типами
        for col in data_cols:
            if col in df.columns:
                # Преобразуем в строку, обрабатывая NaN и числовые значения
                df[col] = df[col].astype(str).replace('nan', '').replace('None', '').str.strip()

        # Определяем группы участников по пустым строкам
        df = self._add_group_index_by_empty_rows(df, data_cols)

        # Если есть столбец с ФИО, разделяем его на фамилию и имя
        name_column = None
        for col in df.columns:
            col_str = str(col).strip().strip('"').lower()
            if col_str in ['фио', 'name', 'фамилия имя', 'full_name']:
                name_column = col
                break

        if name_column and name_column in df.columns:
            # Разделяем ФИО на фамилию и имя: last_name, first_name = name.split()[:2]
            def split_name_simple(name):
                parts = str(name).strip().split()[:2]
                if len(parts) >= 2:
                    return parts[0], parts[1]
                elif len(parts) == 1:
                    return parts[0], ""
                else:
                    return "", ""

            df[['last_name', 'first_name']] = df[name_column].apply(split_name_simple).apply(pd.Series)
            # Удаляем исходный столбец с ФИО, чтобы не было дублирования
            df = df.drop(columns=[name_column])
            print(f"DEBUG: After splitting name_column. Columns: {df.columns.tolist()}")
            print(f"DEBUG: Sample names after split: last_name='{df['last_name'].iloc[0]}', first_name='{df['first_name'].iloc[0]}')")
        elif "last_name" not in df.columns or "first_name" not in df.columns:
            # Если нет столбцов last_name/first_name, создаем пустые
            if "last_name" not in df.columns:
                df["last_name"] = ""
            if "first_name" not in df.columns:
                df["first_name"] = ""

        # ФИО
        df["name"] = (df["last_name"] + " " + df["first_name"]).str.strip()
        print(f"DEBUG: Final 'name' column created. Sample name: '{df['name'].iloc[0]}'")

        # Возраст в годах (берём первое число из строки или просто число)
        def parse_age(text):
            if pd.isna(text) or str(text).strip() == "":
                return None
            m = re.search(r"(\d+)", str(text))
            return int(m.group(1)) if m else None

        # Возраст - только если есть колонка age_text
        if "age_text" in df.columns:
            df["age"] = df["age_text"].apply(parse_age)
        else:
            df["age"] = None

        # Вес — число (берём число, запятую меняем на точку)
        # В новом формате вес находится в столбце D (weight_text)
        def parse_weight(text):
            if pd.isna(text) or str(text).strip() == "" or str(text).strip().lower() == "nan":
                return 0.0
            # Если это уже число, просто возвращаем его
            try:
                return float(text)
            except (ValueError, TypeError):
                pass
            # Иначе пытаемся извлечь число из строки
            text = str(text).replace(",", ".")
            m = re.search(r"(\d+(?:\.\d+)?)", text)
            return float(m.group(1)) if m else 0.0

        if "weight_text" in df.columns:
            df["weight"] = df["weight_text"].apply(parse_weight)
        elif "extra" in df.columns:
            # Пытаемся извлечь вес из extra
            df["weight"] = df["extra"].apply(parse_weight)
        else:
            df["weight"] = 0.0

        # Стаж/опыт — оставляем как есть (для разделения категорий по опыту)
        if "experience_text" in df.columns:
            df["experience"] = df["experience_text"]
        else:
            df["experience"] = ""

        # Тренер
        if "coach" in df.columns:
            df["coach"] = df["coach"]
        else:
            df["coach"] = ""

        # Для таких фестивалей чаще всего все — мальчики, ставим 'М' по умолчанию
        df["gender"] = "М"

        # Клуб можно не указывать, но поле должно быть, чтобы расписание и табло работали
        if "club" not in df.columns:
            df["club"] = ""

        # Если тренер интерпретируется как клуб (по примеру) — присваиваем в club
        if "coach" in df.columns and df["coach"].notna().any():
            df["club"] = df["coach"]

        self.tournament_data = df.to_dict('records')
        return df

    def _add_group_index_by_empty_rows(self, df, columns):
        """
        Помечает группы участников по пустым строкам.
        Пустая строка = все указанные columns пустые/NaN.

        Возвращает датафрейм только с непустыми строками и полем group_index.
        """
        group_indices = []
        separator_rows = set()

        for idx, row in df.iterrows():
            is_empty = all(
                not str(row.get(col, "")).strip() or str(row.get(col, "")).strip() == 'nan'
                for col in columns
                if col in df.columns
            )
            if is_empty:
                separator_rows.add(idx)

        group_index = -1
        for idx, row in df.iterrows():
            if idx in separator_rows:
                continue
            if group_index == -1 or (idx - 1) in separator_rows:
                group_index += 1
            group_indices.append((idx, group_index))

        if group_indices:
            valid_indices, groups = zip(*group_indices)
            df_new = df.loc[list(valid_indices)].copy()
            df_new["group_index"] = list(groups)
            return df_new

        # Если нет групп/пустых строк — просто возвращаем копию без group_index
        return df.copy()
    
    def on_data_changed(self):
        """Обработчик изменения данных в редакторе"""
        # Обновляем tournament_data при изменении данных в редакторе
        df = self.excel_editor.get_dataframe()
        if df is not None:
            self.tournament_data = df.to_dict('records')
    
    def apply_changes(self):
        """Применение изменений из редактора к данным турнира"""
        df = self.excel_editor.get_dataframe()
        if df is not None:
            self.tournament_data = df.to_dict('records')
            QMessageBox.information(self, "Успех", "Изменения применены к данным турнира")
        else:
            QMessageBox.warning(self, "Внимание", "Нет данных для применения")

    def generate_tournament(self):
        if not hasattr(self, 'tournament_data') or not self.tournament_data:
            QMessageBox.warning(self, "Внимание", "Нет данных для формирования турнира")
            return
        
        # Автоматическое создание категорий на основе данных
        try:
            tournament_brackets = self.create_categories_automatically()
        except (ValueError, TypeError, OverflowError) as error:
            QMessageBox.warning(self, "Проверьте данные", f"Не удалось сформировать категории: {error}")
            return
        print(f"Создано категорий: {len(tournament_brackets)}")
        total_matches = sum(len(cat.get('matches', [])) for cat in tournament_brackets.values())
        print(f"Всего матчей в категориях: {total_matches}")

        # Вывод информации о категориях для отладки
        for cat_name, cat_data in tournament_brackets.items():
            matches_count = len(cat_data.get('matches', []))
            participants_count = len(cat_data.get('participants', []))
            print(f"  Категория '{cat_name}': {participants_count} участников, {matches_count} матчей")

        # Сохранение турнира
        tournament_info = {
            'name': self.tournament_name.text(),
            'date': self.tournament_date.text(),
            'location': self.tournament_location.text(),
            'categories': tournament_brackets,
            'participants': self.tournament_data
        }
        
        # ГЕНЕРАЦИЯ РАСПИСАНИЯ
        try:
            settings = get_settings()
            n_mats = settings.get("tournament", "number_of_mats", 2)

            # Выбор стратегии планирования
            selected_strategy = self.strategy_combo.currentData()
            if selected_strategy == "auto":
                # Автоматический выбор стратегии на основе количества категорий и матчей
                num_categories = len(tournament_brackets)
                total_matches = sum(len(cat_data.get('matches', [])) for cat_data in tournament_brackets.values())

                if num_categories <= 2:
                    strategy = "sequential"  # Для малого количества категорий - традиционная
                elif total_matches > 20:
                    strategy = "interleave"  # Для больших турниров - чередование
                else:
                    strategy = "balanced_rounds"  # Для средних - параллельные раунды
            else:
                strategy = selected_strategy

            schedule = generate_schedule(
                tournament_info,
                start_time="10:00",
                match_duration=8,
                n_mats=n_mats,
                strategy=strategy
            )
            tournament_info["schedule"] = schedule

            print(f"Расписание сгенерировано: {len(schedule)} матчей, стратегия '{strategy}'")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка расписания", f"Не удалось сформировать расписание: {e}")
            return
        
        # АВТОМАТИЧЕСКАЯ ПЕРЕДАЧА ДАННЫХ В МЕНЕДЖЕР ТУРНИРА
        main_window = self.window()
        if hasattr(main_window, 'set_tournament_data'):
            if main_window.set_tournament_data(tournament_info) is False:
                return
            # АВТОМАТИЧЕСКОЕ ОТКРЫТИЕ МЕНЕДЖЕРА ТУРНИРА
            if hasattr(main_window, 'open_tournament_manager_tab'):
                main_window.open_tournament_manager_tab()
            
            QMessageBox.information(self, "Успех", "Турнирная сетка и расписание успешно сформированы!")
        
        # Дополнительно сохраняем в файл
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить турнир", "", "JSON files (*.json)")
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(tournament_info, f, ensure_ascii=False, indent=2, default=str)
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить файл: {str(e)}")

    def load_tournament_json(self, filename):
        """Загрузка готового турнира из JSON (как в менеджере турниров)."""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                tournament_info = json.load(f)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось прочитать JSON: {e}")
            return

        if (not isinstance(tournament_info, dict) or not isinstance(tournament_info.get('categories'), dict)
                or not all(isinstance(group, dict) and isinstance(group.get("participants"), list)
                           for group in tournament_info["categories"].values())):
            QMessageBox.critical(self, "Ошибка", "Некорректный формат файла турнира")
            return

        self.tournament_data = tournament_info.setdefault('participants', [
            {**person, "category": category} for category, group in tournament_info["categories"].items()
            for person in group["participants"] if isinstance(person, dict) and person.get("name") != "ПРОПУСК"
        ])
        if "schedule" not in tournament_info:
            n_mats = get_settings().get("tournament", "number_of_mats", 2)
            generate_schedule(tournament_info, n_mats=n_mats)
        # Загружаем данные участников в редактор, если есть
        if self.tournament_data:
            df_preview = pd.DataFrame(self.tournament_data)
            self.excel_editor.load_dataframe(df_preview)
        else:
            # Очищаем редактор
            self.excel_editor.df = None
            self.excel_editor.table.setRowCount(0)
            self.excel_editor.table.setColumnCount(0)

        main_window = self.window()
        if hasattr(main_window, 'set_tournament_data'):
            if main_window.set_tournament_data(tournament_info) is False:
                return
            if hasattr(main_window, 'open_tournament_manager_tab'):
                main_window.open_tournament_manager_tab()
        self.file_label.setText(filename)
        QMessageBox.information(self, "Успех", "Турнир загружен из JSON")
    
    def create_categories_automatically(self):
        """Автоматическое создание категорий на основе данных участников.

        Если включён переключатель \"Автоматически формировать категории по группам\"
        и в данных есть поле group_index (CSV с пустыми строками между группами),
        то каждая группа соответствует отдельной категории, название которой —
        средний алгебраический вес участников в группе.

        Иначе используется автоматическое разбиение по возрасту, весу и стажу.
        """

        # Если включена группировка по пустым строкам и есть group_index — используем её
        if any("category" in person for person in self.tournament_data):
            groups = {}
            seen = set()
            for line, raw in enumerate(self.tournament_data, 2):
                person = dict(raw)
                name = str(person.get("name") or "").strip()
                category = str(person.get("category") or "").strip()
                if not name and not category:
                    continue
                key = (name.casefold(), category.casefold())
                if not name or not category or name.upper() == "ПРОПУСК" or key in seen:
                    raise ValueError(f"Строка {line}: проверьте ФИО, категорию и дубликаты.")
                seen.add(key)
                weight = str(person.get("weight") or "").strip().lower().removesuffix("кг").replace(",", ".")
                person.update(name=name, category=category, weight=float(weight) if weight else None)
                if person["weight"] is not None and (not math.isfinite(person["weight"]) or person["weight"] <= 0):
                    raise ValueError(f"Строка {line}: проверьте вес.")
                groups.setdefault(category, []).append(person)
            if not groups:
                raise ValueError("В таблице нет участников.")
            return {category: create_bracket(people[:], category) for category, people in groups.items()}
        if (
            hasattr(self, "use_group_by_empty_rows")
            and self.use_group_by_empty_rows.isChecked()
            and any("group_index" in w for w in self.tournament_data)
        ):
            return self._create_categories_by_groups()

        # Иначе — старый режим: по возрасту, весу и стажу
        return self._create_categories_by_auto_params()

    def _create_categories_by_groups(self):
        """Создание категорий по группам (group_index), разделённым пустыми строками в CSV.

        Название категории = средняя арифметическая весов участников в группе,
        с округлением в большую сторону если нужно (math.ceil).
        """
        categories = {}

        # Группируем участников по group_index
        groups = {}
        for wrestler in self.tournament_data:
            g_idx = wrestler.get("group_index")
            if g_idx is None:
                continue
            groups.setdefault(g_idx, []).append(wrestler)

        name_counts = {}

        # Идём по группам в порядке их индекса
        for g_idx in sorted(groups.keys()):
            wrestlers = groups[g_idx]
            if not wrestlers:
                continue

            weights = [float(w.get("weight", 0) or 0) for w in wrestlers]
            if not weights:
                # если по какой-то причине нет весов — пропускаем группу
                continue

            avg_weight = sum(weights) / len(weights)
            # Округляем в большую сторону
            weight_class = math.ceil(avg_weight)
            base_name = f"{weight_class} кг"

            if base_name not in name_counts:
                name_counts[base_name] = 0
            name_counts[base_name] += 1

            if name_counts[base_name] > 1:
                category_name = f"{base_name} №{name_counts[base_name]}"
            else:
                category_name = base_name

            # Создаём структуру категории
            categories[category_name] = {
                "gender": wrestlers[0].get("gender", "М"),
                "age": wrestlers[0].get("age"),
                "weight_min": min(weights) if weights else 0,
                "weight_max": max(weights) if weights else 0,
                "experience": wrestlers[0].get("experience", ""),
                "participants": wrestlers,
                "matches": [],
            }

        # Создаём круговую сетку для каждой категории
        for category_name, data in categories.items():
            participants = data["participants"]
            bracket = create_bracket(participants, category_name, bracket_type="round_robin")
            categories[category_name]["matches"] = bracket["matches"]
            categories[category_name]["type"] = bracket["type"]

        return categories

    def _create_categories_by_auto_params(self):
        """Создание категорий по возрасту, весу и стажу (старый режим)."""
        categories = {}

        # Группируем участников по возрасту, весу и стажу
        for wrestler in self.tournament_data:
            gender = wrestler.get('gender', 'М')
            weight = float(wrestler.get('weight', 0) or 0)
            age = wrestler.get('age')
            experience = wrestler.get('experience', '')

            # Определяем весовую категорию
            weight_category = self.determine_weight_category(weight, gender)

            # Текст возраста
            age_text = f"{age} лет" if age is not None else "возраст не указан"

            # Название категории: пример — "6 лет, до 24кг, 1 год - 2 года"
            if experience:
                category_name = f"{age_text}, {weight_category}, {experience}"
            else:
                category_name = f"{age_text}, {weight_category}"
            
            if category_name not in categories:
                categories[category_name] = {
                    'gender': gender,
                    'age': age,
                    'weight_min': weight_category.split('-')[0] if '-' in weight_category else weight_category.replace('+', '').replace('до ', '').replace('кг', ''),
                    'weight_max': weight_category.split('-')[1] if '-' in weight_category else '999',
                    'experience': experience,
                    'participants': [],
                    'matches': []
                }
            
            categories[category_name]['participants'].append(wrestler)
        
        # Создаем матчи (круговые сетки) для каждой категории
        for category_name, data in categories.items():
            participants = data['participants']
            # Принудительно создаём круговую систему
            bracket = create_bracket(participants, category_name, bracket_type='round_robin')
            categories[category_name]['matches'] = bracket['matches']
            categories[category_name]['type'] = bracket['type']
        
        return categories
    
    def determine_weight_category(self, weight, gender):
        """Определяет весовую категорию по весу и полу"""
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

    def _process_mvpsportsite_csv(self, df):
        """
        Обработка CSV файла, экспортированного из веб-интерфейса MVPSportSite.
        Формат: №, ФИО, Вес, Возраст, Пол, Город, Клуб, Тренер, Категория, Стаж, Разряд, Действия
        """
        # Очищаем заголовки, если они попали в данные
        df = self._clean_header_rows(df)
        print(f"DEBUG: _process_mvpsportsite_csv - After cleaning headers. Columns: {df.columns.tolist()}")
        print(f"DEBUG: _process_mvpsportsite_csv - First 5 rows of df:\n{df.head().to_string()}")

        # Переименовываем столбцы в стандартные названия
        column_mapping = {}
        for col in df.columns:
            col_str = str(col).strip().strip('"')  # Убираем кавычки
            if 'ФИО' in col_str:
                column_mapping[col] = 'name'
            elif 'Вес' in col_str:
                column_mapping[col] = 'weight_text'
            elif 'Возраст' in col_str:
                column_mapping[col] = 'age_text'
            elif 'Пол' in col_str:
                column_mapping[col] = 'gender'
            elif 'Город' in col_str:
                column_mapping[col] = 'city'
            elif 'Клуб' in col_str:
                column_mapping[col] = 'club'
            elif 'Тренер' in col_str:
                column_mapping[col] = 'coach'
            elif 'Категория' in col_str:
                column_mapping[col] = 'category_text'
            elif 'Стаж' in col_str:
                column_mapping[col] = 'experience_text'
            elif 'Разряд' in col_str:
                column_mapping[col] = 'rank'
            elif '№' in col_str:
                column_mapping[col] = 'number'
            else:
                column_mapping[col] = col_str.lower().replace(' ', '_')

        df = df.rename(columns=column_mapping)

        # Обрабатываем столбец ФИО - очищаем от HTML форматирования и переносов строк
        if 'name' in df.columns:
            df['name'] = df['name'].astype(str).apply(self._clean_name_field)
            print(f"DEBUG: _process_mvpsportsite_csv - After cleaning name field. Sample name: '{df['name'].iloc[0]}'")

        # Обрабатываем столбец Вес - извлекаем числовое значение
        if 'weight_text' in df.columns:
            df['weight_text'] = df['weight_text'].astype(str).apply(self._extract_weight)

        # Заполняем недостающие стандартные колонки
        for col in ['last_name', 'first_name', 'age_text', 'experience_text']:
            if col not in df.columns:
                df[col] = ""

        # Разделяем ФИО на фамилию и имя
        if 'name' in df.columns:
            def split_name(name):
                parts = str(name).strip().split()
                if len(parts) >= 2:
                    last_name, first_name = parts[0], parts[1]
                elif len(parts) == 1:
                    last_name, first_name = parts[0], ""
                else:
                    last_name, first_name = "", ""
                return last_name, first_name

            df[['last_name', 'first_name']] = df['name'].apply(split_name).apply(pd.Series)
            print(f"DEBUG: _process_mvpsportsite_csv - After splitting name to last/first. Sample last_name: '{df['last_name'].iloc[0]}', first_name: '{df['first_name'].iloc[0]}'")

        # Строковые поля - очищаем от лишних символов
        text_columns = ['name', 'gender', 'city', 'club', 'coach', 'category_text', 'experience_text', 'rank']
        for col in text_columns:
            if col in df.columns:
                df[col] = df[col].astype(str).replace('nan', '').replace('None', '').str.strip()

        # Определяем группы участников по пустым строкам
        data_cols = ['name', 'weight_text', 'age_text', 'gender', 'city', 'club', 'coach']
        df = self._add_group_index_by_empty_rows(df, data_cols)

        # ФИО (если не заполнено)
        if 'name' not in df.columns or df['name'].str.strip().eq('').all():
            df["name"] = (df["last_name"] + " " + df["first_name"]).str.strip()

        print(f"DEBUG: _process_mvpsportsite_csv - Before finalizing CSV processing. Sample name: '{df['name'].iloc[0]}'")
        return self._finalize_csv_processing(df)

    def _clean_name_field(self, name_text):
        """Очищает поле ФИО от HTML форматирования и переносов строк"""
        if pd.isna(name_text) or not name_text:
            return ""

        # Удаляем кавычки в начале и конце
        name_text = str(name_text).strip('"')

        # Разделяем по переносам строк и берем первую непустую строку
        lines = [line.strip() for line in name_text.split('\n') if line.strip()]

        # Ищем строку, которая выглядит как имя (содержит пробелы и буквы)
        for line in lines:
            if ' ' in line and any(c.isalpha() for c in line):
                return line

        # Если не нашли подходящую строку, берем первую непустую
        return lines[0] if lines else ""

    def _extract_weight(self, weight_text):
        """Извлекает числовое значение веса из текста типа '22.0 кг'"""
        if pd.isna(weight_text) or not weight_text:
            return ""

        weight_text = str(weight_text).strip()

        # Ищем число с возможной точкой
        import re
        match = re.search(r'(\d+(?:\.\d+)?)', weight_text)
        return match.group(1) if match else ""

    def _finalize_csv_processing(self, df):
        """Завершающая обработка CSV данных"""
        # Возраст в годах (берём первое число из строки или просто число)
        print(f"DEBUG: _finalize_csv_processing - Initial df head:\n{df.head().to_string()}")
        def parse_age(text):
            if pd.isna(text) or str(text).strip() == "" or str(text).strip() == "-":
                return None
            m = re.search(r"(\d+)", str(text))
            return int(m.group(1)) if m else None

        # Возраст
        if "age_text" in df.columns:
            df["age"] = df["age_text"].apply(parse_age)
        else:
            df["age"] = None

        # Вес — число (берём число из строки)
        def parse_weight(text):
            if pd.isna(text) or str(text).strip() == "" or str(text).strip() == "-":
                return 0.0
            # Если это уже число, просто возвращаем его
            try:
                return float(text)
            except (ValueError, TypeError):
                pass
            # Иначе пытаемся извлечь число из строки
            text = str(text).replace(",", ".")
            m = re.search(r"(\d+(?:\.\d+)?)", text)
            return float(m.group(1)) if m else 0.0

        if "weight_text" in df.columns:
            df["weight"] = df["weight_text"].apply(parse_weight)
        else:
            df["weight"] = 0.0

        # Стаж/опыт — оставляем как есть
        if "experience_text" in df.columns:
            df["experience"] = df["experience_text"]
        else:
            df["experience"] = ""

        # Тренер
        if "coach" in df.columns:
            df["coach"] = df["coach"]
        else:
            df["coach"] = ""

        # Для таких фестивалей чаще всего все — мальчики, ставим 'М' по умолчанию
        # Но если есть столбец gender, используем его
        if "gender" in df.columns:
            df["gender"] = df["gender"].astype(str).str.upper().str.strip()
            # Стандартизация значений пола
            df["gender"] = df["gender"].apply(lambda x: 'М' if x in ['M', 'М', 'МУЖ', 'МУЖСКОЙ', 'MALE'] else
                                             'Ж' if x in ['F', 'Ж', 'ЖЕН', 'ЖЕНСКИЙ', 'FEMALE'] else 'М')
        else:
            df["gender"] = "М"

        # Клуб можно не указывать, но поле должно быть, чтобы расписание и табло работали
        if "club" not in df.columns:
            df["club"] = ""

        # Категория/разряд
        if "category_text" in df.columns:
            df["rank"] = df["category_text"]
        elif "rank" not in df.columns:
            df["rank"] = ""

        self.tournament_data = df.to_dict('records')
        print(f"DEBUG: _finalize_csv_processing - Final tournament_data set. Sample name: '{self.tournament_data[0].get('name', '')}'")
        return df

    def _clean_header_rows(self, df):
        """
        Очищает строки, которые содержат заголовки таблицы вместо данных участников.
        Возвращает DataFrame без строк-заголовков.
        """
        if df.empty:
            return df

        # Список возможных заголовков, которые могут попасть в данные
        header_keywords = [
            '№', 'Номер', 'ФИО', 'Имя', 'Фамилия', 'Вес', 'Возраст',
            'Пол', 'Город', 'Клуб', 'Тренер', 'Стаж', 'Разряд',
            'Действия', 'Actions', 'Редактировать', 'Удалить'
        ]

        rows_to_remove = []

        for idx, row in df.iterrows():
            # Проверяем, содержит ли строка ключевые слова заголовков
            row_text = ' '.join([str(val).strip() for val in row.values if pd.notna(val)]).lower()

            # Считаем количество совпадений с ключевыми словами
            header_matches = 0
            for keyword in header_keywords:
                if keyword.lower() in row_text:
                    header_matches += 1

            # Если найдено 3 или более совпадений, считаем строку заголовком
            if header_matches >= 3:
                rows_to_remove.append(idx)
                print(f"Удалена строка-заголовок: {row_text[:100]}...")
            else:
                # Прерываем проверку после первой строки с данными
                break

        # Удаляем найденные строки-заголовки
        if rows_to_remove:
            df = df.drop(rows_to_remove).reset_index(drop=True)
            print(f"Удалено {len(rows_to_remove)} строк-заголовков")

        return df


class ExcelEditor(QWidget):
    """Полнофункциональный Excel редактор с возможностями редактирования данных"""

    data_changed = pyqtSignal()  # Сигнал об изменении данных

    def __init__(self, parent=None):
        super().__init__(parent)
        self.df = None
        self.clipboard_data = None
        self.undo_stack = []
        self.redo_stack = []
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # Меню редактора
        self.setup_menu_bar()
        layout.addWidget(self.menu_bar)

        # Основная область с таблицей
        self.setup_table_area()
        layout.addWidget(self.table_area)

        # Статус бар
        self.setup_status_bar()
        layout.addWidget(self.status_bar)

    def setup_menu_bar(self):
        self.menu_bar = QMenuBar(self)

        # Меню Файл
        file_menu = self.menu_bar.addMenu("Файл")
        self.save_action = file_menu.addAction("Сохранить")
        self.save_action.triggered.connect(self.save_file)
        self.save_action.setShortcut(QKeySequence.Save)
        self.save_action.setEnabled(False)

        file_menu.addSeparator()
        self.export_action = file_menu.addAction("Экспорт в CSV")
        self.export_action.triggered.connect(self.export_csv)
        self.export_action.setEnabled(False)

        # Меню Правка
        edit_menu = self.menu_bar.addMenu("Правка")
        self.undo_action = edit_menu.addAction("Отменить")
        self.undo_action.triggered.connect(self.undo)
        self.undo_action.setShortcut(QKeySequence.Undo)
        self.undo_action.setEnabled(False)

        self.redo_action = edit_menu.addAction("Повторить")
        self.redo_action.triggered.connect(self.redo)
        self.redo_action.setShortcut(QKeySequence.Redo)
        self.redo_action.setEnabled(False)

        edit_menu.addSeparator()
        self.cut_action = edit_menu.addAction("Вырезать")
        self.cut_action.triggered.connect(self.cut)
        self.cut_action.setShortcut(QKeySequence.Cut)

        self.copy_action = edit_menu.addAction("Копировать")
        self.copy_action.triggered.connect(self.copy)
        self.copy_action.setShortcut(QKeySequence.Copy)

        self.paste_action = edit_menu.addAction("Вставить")
        self.paste_action.triggered.connect(self.paste)
        self.paste_action.setShortcut(QKeySequence.Paste)

        edit_menu.addSeparator()
        self.find_action = edit_menu.addAction("Найти и заменить")
        self.find_action.triggered.connect(self.find_replace)
        self.find_action.setShortcut(QKeySequence.Find)

        # Меню Вид
        view_menu = self.menu_bar.addMenu("Вид")
        self.freeze_first_row_action = view_menu.addAction("Закрепить первую строку")
        self.freeze_first_row_action.setCheckable(True)
        self.freeze_first_row_action.triggered.connect(self.toggle_freeze_first_row)

        self.freeze_first_col_action = view_menu.addAction("Закрепить первый столбец")
        self.freeze_first_col_action.setCheckable(True)
        self.freeze_first_col_action.triggered.connect(self.toggle_freeze_first_col)

        self.search_menu = self.menu_bar.addMenu("Поиск")
        self.search_action = QWidgetAction(self)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Поиск...")
        self.search_input.setMaximumWidth(200)
        self.search_input.textChanged.connect(self.search_text)
        self.search_action.setDefaultWidget(self.search_input)
        self.search_menu.addAction(self.search_action)
        # Стили меню загружаются из QSS файла

    def add_toolbar_button(self, text, callback, icon_name=None):
        button = QPushButton(text)
        if icon_name:
            # В будущем можно добавить иконки
            pass
        button.clicked.connect(callback)
        self.toolbar.layout().addWidget(button)
        return button

    def setup_table_area(self):
        self.table_area = QWidget()
        layout = QVBoxLayout(self.table_area)

        # Таблица
        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectItems)
        self.table.setSelectionMode(QTableWidget.ContiguousSelection)

        # Подключаем обработчики событий
        self.table.itemChanged.connect(self.on_item_changed)
        self.table.itemSelectionChanged.connect(self.on_selection_changed)
        self.table.cellDoubleClicked.connect(self.on_cell_double_clicked)

        # Настраиваем заголовки
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(self.table)

    def setup_status_bar(self):
        self.status_bar = QWidget()
        status_layout = QHBoxLayout(self.status_bar)
        status_layout.setContentsMargins(5, 2, 5, 2)

        self.status_label = QLabel("Готово")
        status_layout.addWidget(self.status_label)

        status_layout.addStretch()

        self.cell_info_label = QLabel("")
        status_layout.addWidget(self.cell_info_label)

    def load_dataframe(self, df):
        """Загрузка данных из DataFrame"""
        self.df = df.astype(object)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.update_undo_actions()
        self.update_table_from_df()
        self.save_action.setEnabled(True)
        self.export_action.setEnabled(True)
        self.status_label.setText(f"Загружено {len(df)} строк, {len(df.columns)} столбцов")

    def update_table_from_df(self):
        """Обновление таблицы из DataFrame"""
        if self.df is None:
            return

        blocker = QSignalBlocker(self.table)
        rows, cols = self.df.shape
        self.table.setRowCount(rows)
        self.table.setColumnCount(cols)

        # Устанавливаем заголовки
        self.table.setHorizontalHeaderLabels([str(col) for col in self.df.columns])

        # Заполняем таблицу данными
        for i in range(rows):
            for j in range(cols):
                value = self.df.iloc[i, j]
                if pd.isna(value):
                    value = ""
                else:
                    value = str(value)
                item = QTableWidgetItem(value)
                self.table.setItem(i, j, item)

        # Автоподбор ширины столбцов
        self.table.resizeColumnsToContents()
        blocker.unblock()

    def on_item_changed(self, item):
        """Обработчик изменения ячейки"""
        if self.df is None:
            return

        row, col = item.row(), item.column()
        new_value = item.text()

        # Сохраняем старое значение для отмены
        old_value = self.df.iat[row, col]
        old_text = "" if pd.isna(old_value) else str(old_value)
        if old_text != new_value:
            value = new_value or None
            column = self.df.columns[col]
            try:
                if value is not None and column in ("age", "group_index"):
                    value = int(value)
                elif value is not None and column == "weight":
                    value = float(value.replace(",", "."))
                    if not math.isfinite(value) or value < 0:
                        raise ValueError
            except ValueError:
                blocker = QSignalBlocker(self.table)
                item.setText(old_text)
                blocker.unblock()
                self.status_label.setText(f"Строка {row + 1}: введите корректное число.")
                return
            # Добавляем в стек отмены
            self.undo_stack.append(('edit_cell', row, col, old_value, value))
            self.redo_stack.clear()
            self.update_undo_actions()

            # Обновляем DataFrame
            self.df.iat[row, col] = value
            blocker = QSignalBlocker(self.table)
            item.setText("" if value is None else str(value))
            blocker.unblock()
            self.data_changed.emit()

    def on_selection_changed(self):
        """Обработчик изменения выделения"""
        selected_items = self.table.selectedItems()
        if selected_items:
            item = selected_items[0]
            row = item.row()
            col = item.column()
            col_name = self.df.columns[col] if self.df is not None else f"Col{col}"
            self.cell_info_label.setText(f"Ячейка {col_name}{row + 1}")
        else:
            self.cell_info_label.setText("")

    def on_cell_double_clicked(self, row, col):
        """Обработчик двойного клика по ячейке"""
        if self.table.item(row, col):
            self.table.editItem(self.table.item(row, col))

    def undo(self):
        """Отмена последнего действия"""
        if not self.undo_stack:
            return

        action = self.undo_stack.pop()
        action_type = action[0]

        if action_type == 'edit_cell':
            _, row, col, old_value, new_value = action
            self.df.iat[row, col] = old_value
            blocker = QSignalBlocker(self.table)
            self.table.item(row, col).setText("" if pd.isna(old_value) else str(old_value))
            blocker.unblock()
            self.redo_stack.append(action)

        self.update_undo_actions()
        self.data_changed.emit()

    def redo(self):
        """Повтор последнего отмененного действия"""
        if not self.redo_stack:
            return

        action = self.redo_stack.pop()
        action_type = action[0]

        if action_type == 'edit_cell':
            _, row, col, old_value, new_value = action
            self.df.iat[row, col] = new_value
            blocker = QSignalBlocker(self.table)
            self.table.item(row, col).setText("" if new_value is None else str(new_value))
            blocker.unblock()
            self.undo_stack.append(action)

        self.update_undo_actions()
        self.data_changed.emit()

    def update_undo_actions(self):
        """Обновление состояния кнопок отмены/повтора"""
        self.undo_action.setEnabled(len(self.undo_stack) > 0)
        self.redo_action.setEnabled(len(self.redo_stack) > 0)

    def copy(self):
        """Копирование выделенных ячеек"""
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            return

        range_obj = selected_ranges[0]
        row_start, row_end = range_obj.topRow(), range_obj.bottomRow()
        col_start, col_end = range_obj.leftColumn(), range_obj.rightColumn()

        # Собираем данные для копирования
        data = []
        for row in range(row_start, row_end + 1):
            row_data = []
            for col in range(col_start, col_end + 1):
                item = self.table.item(row, col)
                value = item.text() if item else ""
                row_data.append(value)
            data.append(row_data)

        # Сохраняем в буфер обмена
        self.clipboard_data = data

        # Также копируем в системный буфер обмена
        text_data = "\n".join(["\t".join(row) for row in data])
        clipboard = QApplication.clipboard()
        clipboard.setText(text_data)

    def paste(self):
        """Вставка данных"""
        # Сначала пробуем из внутреннего буфера
        if self.clipboard_data:
            self.paste_from_data(self.clipboard_data)
            return

        # Пробуем из системного буфера обмена
        clipboard = QApplication.clipboard()
        text_data = clipboard.text()
        if text_data:
            # Разбираем табличные данные
            rows = text_data.split('\n')
            data = [row.split('\t') for row in rows if row.strip()]
            if data:
                self.paste_from_data(data)

    def paste_from_data(self, data):
        """Вставка данных из массива"""
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            return

        range_obj = selected_ranges[0]
        start_row, start_col = range_obj.topRow(), range_obj.leftColumn()

        # Вставляем данные
        for i, row_data in enumerate(data):
            for j, value in enumerate(row_data):
                target_row = start_row + i
                target_col = start_col + j

                if target_row < self.table.rowCount() and target_col < self.table.columnCount():
                    # Сохраняем старое значение
                    old_item = self.table.item(target_row, target_col)
                    old_value = old_item.text() if old_item else ""

                    # Создаем новую ячейку
                    new_item = QTableWidgetItem(value)
                    self.table.setItem(target_row, target_col, new_item)

                    # Добавляем в стек отмены
                    self.undo_stack.append(('edit_cell', target_row, target_col, old_value, value))
                    self.redo_stack.clear()

                    # Обновляем DataFrame
                    self.df.iloc[target_row, target_col] = value if value else None

        self.update_undo_actions()
        self.data_changed.emit()

    def cut(self):
        """Вырезание выделенных ячеек"""
        self.copy()
        # Очищаем выделенные ячейки
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            return

        range_obj = selected_ranges[0]
        row_start, row_end = range_obj.topRow(), range_obj.bottomRow()
        col_start, col_end = range_obj.leftColumn(), range_obj.rightColumn()

        for row in range(row_start, row_end + 1):
            for col in range(col_start, col_end + 1):
                if self.table.item(row, col):
                    self.table.item(row, col).setText("")
                    self.df.iloc[row, col] = None

        self.data_changed.emit()

    def find_replace(self):
        """Диалог поиска и замены"""
        dialog = QDialog(self)
        dialog.setWindowTitle("Найти и заменить")
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)

        # Поля ввода
        find_layout = QHBoxLayout()
        find_layout.addWidget(QLabel("Найти:"))
        find_input = QLineEdit()
        find_layout.addWidget(find_input)
        layout.addLayout(find_layout)

        replace_layout = QHBoxLayout()
        replace_layout.addWidget(QLabel("Заменить на:"))
        replace_input = QLineEdit()
        replace_layout.addWidget(replace_input)
        layout.addLayout(replace_layout)

        # Кнопки
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            Qt.Horizontal, dialog
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec_() == QDialog.Accepted:
            find_text = find_input.text()
            replace_text = replace_input.text()
            self.perform_find_replace(find_text, replace_text)

    def perform_find_replace(self, find_text, replace_text):
        """Выполнение поиска и замены"""
        if not find_text:
            return

        replaced_count = 0
        for row in range(self.table.rowCount()):
            for col in range(self.table.columnCount()):
                item = self.table.item(row, col)
                if item and find_text in item.text():
                    old_text = item.text()
                    new_text = old_text.replace(find_text, replace_text)
                    item.setText(new_text)

                    # Обновляем DataFrame
                    self.df.iloc[row, col] = new_text if new_text else None
                    replaced_count += 1

        self.status_label.setText(f"Заменено {replaced_count} вхождений")
        if replaced_count > 0:
            self.data_changed.emit()

    def search_text(self, text):
        """Поиск текста в таблице"""
        if not text:
            # Снимаем выделение
            self.table.clearSelection()
            return

        # Ищем первое вхождение
        for row in range(self.table.rowCount()):
            for col in range(self.table.columnCount()):
                item = self.table.item(row, col)
                if item and text.lower() in item.text().lower():
                    self.table.setCurrentCell(row, col)
                    self.table.selectRow(row)
                    return

    def save_file(self):
        """Сохранение файла"""
        if self.df is None:
            return

        filename, _ = QFileDialog.getSaveFileName(
            self, "Сохранить файл", "",
            "Excel files (*.xlsx);;CSV files (*.csv);;JSON files (*.json)"
        )

        if not filename:
            return

        try:
            suffix = Path(filename).suffix.lower()
            if suffix == '.xlsx':
                self.df.to_excel(filename, index=False)
            elif suffix == '.csv':
                self.df.to_csv(filename, index=False, encoding='utf-8-sig')
            elif suffix == '.json':
                self.df.to_json(filename, orient='records', force_ascii=False, indent=2)
            else:
                QMessageBox.warning(self, "Ошибка", "Неподдерживаемый формат файла")
                return

            self.status_label.setText(f"Файл сохранен: {filename}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить файл: {str(e)}")

    def export_csv(self):
        """Экспорт в CSV"""
        if self.df is None:
            return

        filename, _ = QFileDialog.getSaveFileName(
            self, "Экспорт в CSV", "", "CSV files (*.csv)"
        )

        if not filename:
            return

        try:
            self.df.to_csv(filename, index=False, encoding='utf-8-sig')
            self.status_label.setText(f"Экспортировано в CSV: {filename}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось экспортировать: {str(e)}")

    def toggle_freeze_first_row(self, checked):
        """Закрепление первой строки"""
        # Реализация закрепления строк требует более сложной логики с QSplitter
        # Пока оставим как заглушку
        pass

    def toggle_freeze_first_col(self, checked):
        """Закрепление первого столбца"""
        # Реализация закрепления столбцов требует более сложной логики с QSplitter
        # Пока оставим как заглушку
        pass

    def get_dataframe(self):
        """Получение текущего DataFrame"""
        return self.df.copy() if self.df is not None else None
