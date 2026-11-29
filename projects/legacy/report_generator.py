import json
import math
from datetime import datetime
from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QGroupBox, QLineEdit, QFileDialog, QMessageBox,
                             QCheckBox, QComboBox, QScrollArea, QSizePolicy,
                             QTextEdit)
from PyQt5.QtCore import Qt, pyqtSignal, QUrl
from PyQt5.QtGui import QPixmap, QImage, QPainter, QDesktopServices
from fpdf import FPDF
import fpdf
import pandas as pd
import io
import os
import tempfile

fpdf.set_global("FPDF_CACHE_MODE", 1)

class PDF(FPDF):
    def __init__(self, orientation='P', unit='mm', format='A4', title_text=""):
        super().__init__(orientation, unit, format)
        self.title_text = title_text
        self.alias_nb_pages()
    def _split_text_to_lines(self, text, max_width, line_height):
        """
        Разбивает текст на строки так, чтобы они помещались в заданную ширину.
        Используется для переноса слов внутри одной ячейки таблицы.
        """
        if text is None:
            text = ""
        text = str(text)
        if not text:
            return [""]

        words = text.split(" ")
        lines = []
        current_line = ""

        for word in words:
            # Если слово само по себе длиннее ячейки — разрезаем по символам
            if self.get_string_width(word) > max_width:
                # Сначала сохраняем текущую строку
                if current_line:
                    lines.append(current_line)
                    current_line = ""
                chunk = ""
                for ch in word:
                    if self.get_string_width(chunk + ch) <= max_width:
                        chunk += ch
                    else:
                        lines.append(chunk)
                        chunk = ch
                if chunk:
                    current_line = chunk
            else:
                tentative = (current_line + " " + word).strip()
                if self.get_string_width(tentative) <= max_width:
                    current_line = tentative
                else:
                    if current_line:
                        lines.append(current_line)
                    current_line = word

        if current_line:
            lines.append(current_line)

        return lines or [""]

    def _calculate_row_height(self, cells, col_width, line_height=5):
        """
        Вычисляет высоту строки на основе максимального количества строк в ячейках.
        """
        effective_width = col_width - 2  # небольшой внутренний отступ
        max_lines = 1

        for value in cells:
            text = "" if value is None else str(value)
            lines = self._split_text_to_lines(text, effective_width, line_height)
            if len(lines) > max_lines:
                max_lines = len(lines)

        return max_lines * line_height + 2  # +2 для небольшого вертикального отступа

    def _draw_row_with_wrap(self, cells, col_width, line_height=5, is_header=False, align="L"):
        """
        Рисует строку таблицы с переносом текста внутри ячеек.
        """
        # Вычисляем высоту строки заранее
        row_height = self._calculate_row_height(cells, col_width, line_height)

        # Проверяем, помещается ли строка на странице; если нет — добавляем новую страницу
        if self.get_y() + row_height > self.page_break_trigger:
            self.add_page()

        # Начальная позиция строки
        x_start = self.get_x()
        y_start = self.get_y()

        # Вычисляем строки для каждой ячейки
        all_cell_lines = []
        effective_width = col_width - 2

        for value in cells:
            text = "" if value is None else str(value)
            lines = self._split_text_to_lines(text, effective_width, line_height)
            all_cell_lines.append(lines)

        # Теперь рисуем каждую ячейку
        for idx, lines in enumerate(all_cell_lines):
            x = x_start + idx * col_width
            y = y_start

            # Рисуем рамку ячейки
            self.rect(x, y, col_width, row_height)

            # Позиционируем текст внутри ячейки
            self.set_xy(x + 1, y + 1)

            if is_header:
                self.set_font('DejaVu', 'B', 10)
            else:
                self.set_font('DejaVu', '', 10)

            for line in lines:
                self.cell(col_width - 2, line_height, line, 0, 2, align)

        # Переходим на следующую строку
        self.set_xy(x_start, y_start + row_height)

    def header(self):
        self.set_font('DejaVu', 'B', 12)
        self.cell(0, 10, self.title_text, 0, 1, 'C')
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font('DejaVu', 'I', 8)
        self.cell(0, 10, f'Страница {self.page_no()}', 0, 0, 'C')

    def chapter_title(self, title):
        self.set_font('DejaVu', 'B', 12)
        self.set_fill_color(200, 220, 255)
        self.cell(0, 8, title, 0, 1, 'L', 1)
        self.ln(4)

    def chapter_body(self, body):
        self.set_font('DejaVu', '', 10)
        self.multi_cell(0, 6, body)
        self.ln()

    def add_table_data(self, headers, data):
        """
        Таблица с автоматическим переносом строк внутри ячеек.
        Значения не «вылезают» из ячейки и не создают новые ячейки.
        """
        if not headers:
            return

        # Немного уменьшаем общую ширину, чтобы оставить поля слева/справа
        total_width = self.w - 2 * self.l_margin
        col_count = len(headers)
        col_width = total_width / col_count

        # Заголовок
        self._draw_row_with_wrap(headers, col_width, line_height=6, is_header=True, align="C")

        # Данные
        for row in data:
            self._draw_row_with_wrap(row, col_width, line_height=5, is_header=False, align="L")

        self.ln(2)

    def add_image_centered(self, image_path, width=50):
        if image_path and os.path.exists(image_path):
            x = (self.w - width) / 2
            self.image(image_path, x=x, w=width)
            self.ln(5)
    
    def add_image_with_page_break(self, image_path, max_width=None, scale_factor=1.0):
        """
        Добавляет изображение в PDF с автоматическим разбиением на несколько страниц,
        если изображение не помещается на одной странице.
        
        :param image_path: путь к изображению
        :param max_width: максимальная ширина изображения (при None используется ширина страницы минус поля)
        :param scale_factor: коэффициент масштабирования (1.0 = оригинальный размер)
        """
        if not image_path or not os.path.exists(image_path):
            return
        
        # Загружаем изображение один раз
        qimg = QImage(image_path)
        if qimg.isNull():
            return
        
        img_width_px = qimg.width()
        img_height_px = qimg.height()
        
        # Конвертация пикселей в мм (при 96 DPI: 1 пиксель = 0.264583 мм)
        img_width_mm = img_width_px * 0.264583
        img_height_mm = img_height_px * 0.264583
        
        # Применяем масштабирование
        img_width_mm *= scale_factor
        img_height_mm *= scale_factor
        
        # Определяем доступную ширину и высоту страницы
        if max_width is None:
            max_width = self.w - 2 * self.l_margin
        
        # Вычисляем высоту изображения с учетом масштабирования по ширине
        if img_width_mm > max_width:
            scale_ratio = max_width / img_width_mm
            display_width = max_width
            display_height = img_height_mm * scale_ratio
        else:
            display_width = img_width_mm
            display_height = img_height_mm
        
        # Доступная высота на странице (минус отступы сверху и снизу, минус место для заголовка)
        # Учитываем текущую позицию Y на странице, откуда будет вставляться изображение.
        # 20 мм - это примерный размер для заголовка "Графическая сетка" и небольшого отступа
        current_y_pos = self.get_y()
        available_height_current_page = self.h - current_y_pos - self.b_margin - 10  # 10 мм запас снизу
        available_height_new_page = self.h - self.t_margin - self.b_margin - 10  # На новых страницах больше места
        
        # Если изображение помещается на одной странице
        if display_height <= available_height_current_page:
            x = (self.w - display_width) / 2  # Центрируем
            self.image(image_path, x=x, w=display_width)
            self.ln(5)
        else:
            # Расчет частей изображения для первой страницы
            part_height_px_first_page = int((available_height_current_page / display_height) * img_height_px)
            if part_height_px_first_page <= 0: # Если на текущей странице совсем нет места, сразу переходим на новую
                self.add_page()
                self.chapter_title("Графическая сетка")
                part_height_px_first_page = 0 # Не добавляем ничего на "первую" часть текущей страницы
            
            current_y_px = 0
            
            # Масштаб преобразования пикселей в мм для отображения
            px_to_mm_scale_ratio = display_height / img_height_px
            
            # Добавляем первую часть на текущей странице (если есть место)
            if part_height_px_first_page > 0:
                cropped_qimg = qimg.copy(0, current_y_px, img_width_px, part_height_px_first_page)
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                    tmp_filename = tmp_file.name
                    cropped_qimg.save(tmp_filename, 'PNG')
                
                # Высота этой части в мм для отображения
                display_part_height_mm = part_height_px_first_page * px_to_mm_scale_ratio
                
                x_pos = (self.w - display_width) / 2
                self.image(tmp_filename, x=x_pos, w=display_width, h=display_part_height_mm)
                
                try:
                    os.unlink(tmp_filename)
                except OSError:
                    pass
                
                current_y_px += part_height_px_first_page

            # Расчет частей изображения для последующих страниц
            remaining_height_px = img_height_px - current_y_px
            
            if remaining_height_px > 0:
                num_additional_pages = math.ceil((remaining_height_px * px_to_mm_scale_ratio) / available_height_new_page)
                
                for part_num in range(num_additional_pages):
                    self.add_page()
                    self.chapter_title("Графическая сетка")
                    
                    part_height_px_on_new_page = int((available_height_new_page / display_height) * img_height_px)
                    
                    # Если это последняя часть, берем оставшуюся высоту
                    if part_num == num_additional_pages - 1:
                        part_height_px_actual = img_height_px - current_y_px
                    else:
                        part_height_px_actual = part_height_px_on_new_page
                    
                    if part_height_px_actual <= 0:
                        break # Больше нет частей для добавления
                        
                    cropped_qimg = qimg.copy(0, current_y_px, img_width_px, part_height_px_actual)
                    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                        tmp_filename = tmp_file.name
                        cropped_qimg.save(tmp_filename, 'PNG')
                    
                    display_part_height_mm = part_height_px_actual * px_to_mm_scale_ratio
                    
                    x_pos = (self.w - display_width) / 2
                    self.image(tmp_filename, x=x_pos, w=display_width, h=display_part_height_mm)
                    
                    try:
                        os.unlink(tmp_filename)
                    except OSError:
                        pass
                    
                    current_y_px += part_height_px_actual
                    
                    # Проверяем, не вышли ли за границы изображения
                    if current_y_px >= img_height_px:
                        break

class ReportGenerator(QWidget):
    def __init__(self, tournament_data=None, parent=None):
        super().__init__(parent)
        self.tournament_data = tournament_data or {}
        self.settings = {}  # Placeholder for manual inputs
        self.last_generated_pdf = None
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # Tournament Info Group
        tournament_group = QGroupBox("Информация о турнире")
        tournament_layout = QVBoxLayout(tournament_group)

        self.tournament_name = QLineEdit(self.tournament_data.get('name', ''))
        tournament_layout.addWidget(QLabel("Название турнира:"))
        tournament_layout.addWidget(self.tournament_name)

        self.tournament_date = QLineEdit(self.tournament_data.get('date', ''))
        tournament_layout.addWidget(QLabel("Дата:"))
        tournament_layout.addWidget(self.tournament_date)

        self.tournament_location = QLineEdit(self.tournament_data.get('location', ''))
        tournament_layout.addWidget(QLabel("Место:"))
        tournament_layout.addWidget(self.tournament_location)

        layout.addWidget(tournament_group)

        # Manual Inputs
        manual_group = QGroupBox("Ручной ввод")
        manual_layout = QVBoxLayout(manual_group)

        self.director = QLineEdit()
        manual_layout.addWidget(QLabel("Директор турнира:"))
        manual_layout.addWidget(self.director)

        self.chief_judge = QLineEdit()
        manual_layout.addWidget(QLabel("Гл.судья:"))
        manual_layout.addWidget(self.chief_judge)

        self.chief_secretary = QLineEdit()
        manual_layout.addWidget(QLabel("Главный секретарь:"))
        manual_layout.addWidget(self.chief_secretary)

        self.judges_list = QTextEdit()
        manual_layout.addWidget(QLabel("Список судей (по строкам):"))
        manual_layout.addWidget(self.judges_list)

        layout.addWidget(manual_group)

        # Logos and Signatures
        images_group = QGroupBox("Логотипы и печати")
        images_layout = QHBoxLayout(images_group)

        self.logo_path = QLineEdit()
        logo_btn = QPushButton("Загрузить логотип")
        logo_btn.clicked.connect(lambda: self.load_image(self.logo_path))
        images_layout.addWidget(QLabel("Логотип:"))
        images_layout.addWidget(self.logo_path)
        images_layout.addWidget(logo_btn)

        self.stamp_path = QLineEdit()
        stamp_btn = QPushButton("Загрузить печать")
        stamp_btn.clicked.connect(lambda: self.load_image(self.stamp_path))
        images_layout.addWidget(QLabel("Печать:"))
        images_layout.addWidget(self.stamp_path)
        images_layout.addWidget(stamp_btn)

        layout.addWidget(images_group)

        # Generate Button
        gen_btn = QPushButton("Генерировать отчет")
        gen_btn.clicked.connect(self.generate_report)
        layout.addWidget(gen_btn)

        preview_btn = QPushButton("Предпросмотр")
        preview_btn.clicked.connect(self.preview_report)
        layout.addWidget(preview_btn)

    def load_tournament_data(self, tournament_data):
        self.tournament_data = tournament_data or {}
        self.tournament_name.setText(self.tournament_data.get('name') or '')
        self.tournament_date.setText(self.tournament_data.get('date') or '')
        self.tournament_location.setText(self.tournament_data.get('location') or '')

    def load_image(self, line_edit):
        file = QFileDialog.getOpenFileName(self, "Выбрать изображение", "", "Images (*.png *.jpg *.bmp)")[0]
        if file:
            line_edit.setText(file)

    def generate_report(self):
        # Collect manual settings
        self.settings = {
            'director': self.director.text(),
            'chief_judge': self.chief_judge.text(),
            'chief_secretary': self.chief_secretary.text(),
            'judges': self.judges_list.toPlainText().splitlines(),
            'logo': self.logo_path.text(),
            'stamp': self.stamp_path.text(),
        }

        # Set title
        report_title_text = "Всероссийская федерация грэпплинга\n" + self.tournament_name.text()
        pdf = PDF(title_text=report_title_text)

        # Add Unicode font (DejaVuSansCondensed)
        try:
            fonts = Path(__file__).resolve().parent / "fonts"
            pdf.add_font('DejaVu', '', str(fonts / 'DejaVuSansCondensed.ttf'), uni=True)
            pdf.add_font('DejaVu', 'B', str(fonts / 'DejaVuSansCondensed-Bold.ttf'), uni=True)
            pdf.add_font('DejaVu', 'I', str(fonts / 'DejaVuSansCondensed.ttf'), uni=True)
            pdf.set_font('DejaVu', '', 10)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка шрифтов", f"Не удалось загрузить шрифты DejaVu. Убедитесь, что файлы .ttf находятся рядом со скриптом. Ошибка: {e}")
            return

        pdf.add_page()

        # Add header info
        pdf.set_font('DejaVu', '', 12)
        pdf.multi_cell(0, 5, f"Дисциплина: Грэпплинг-ги\nСроки проведения: {self.tournament_date.text()}\nМесто проведения: {self.tournament_location.text()}\nБаза: СК 'ЮПИТЕР'\nДиректор турнира: {self.settings['director']}\nГл.судья: {self.settings['chief_judge']}\nГлавный секретарь: {self.settings['chief_secretary']}")

        pdf.ln(10)

        # Table of Contents (simplified)
        pdf.set_font('DejaVu', 'B', 12)
        pdf.cell(0, 10, 'Оглавление', 0, 1)
        pdf.set_font('DejaVu', '', 10)
        toc_items = [
            "Список регионов", "Командный зачёт", "Список судейской коллегии",
            "Алфавитный список спортсменов по «признаку клуб»"
        ]
        for item in toc_items:
            pdf.cell(0, 5, item, 0, 1)

        # Add regions list
        pdf.add_page()
        regions = self.get_regions()
        pdf.set_font('DejaVu', 'B', 12)
        pdf.cell(0, 10, 'Список регионов', 0, 1)
        pdf.set_font('DejaVu', '', 10)
        for region in regions:
            pdf.cell(0, 5, region, 0, 1)

        # Team scores
        pdf.add_page()
        team_scores = self.calculate_team_scores()
        pdf.set_font('DejaVu', 'B', 12)
        pdf.cell(0, 10, 'Командный зачёт', 0, 1)
        pdf.set_font('DejaVu', '', 10)
        for club, score in team_scores.items():
            pdf.cell(0, 5, f"{club}: {score}", 0, 1)

        # Judges
        pdf.add_page()
        pdf.set_font('DejaVu', 'B', 12)
        pdf.cell(0, 10, 'Список судейской коллегии', 0, 1)
        pdf.set_font('DejaVu', '', 10)
        for judge in self.settings['judges']:
            pdf.cell(0, 5, judge, 0, 1)

        # Alphabet list by club
        pdf.add_page()
        clubs = self.get_clubs()
        for club in sorted(clubs):
            pdf.set_font('DejaVu', 'B', 12)
            pdf.cell(0, 10, club, 0, 1)
            pdf.set_font('DejaVu', '', 10)
            participants = [p['name'] for p in self.tournament_data.get('participants', []) if p.get('club') == club]
            for p in sorted(participants):
                pdf.cell(0, 5, p, 0, 1)

        # Categories
        for cat_name, cat_data in self.tournament_data.get('categories', {}).items():
            pdf.add_page()
            pdf.set_font('DejaVu', 'B', 12)
            pdf.cell(0, 10, cat_name, 0, 1)

            # Placements
            placements = self.calculate_placements(cat_data.get('matches', []))
            pdf.set_font('DejaVu', 'B', 10)
            pdf.cell(0, 5, 'Распределение мест', 0, 1)
            pdf.set_font('DejaVu', '', 10)
            for place, winners in placements.items():
                pdf.cell(0, 5, f"{place} место: {', '.join(winners)}", 0, 1)

            # Bracket tables
            self.add_bracket_tables(pdf, cat_data.get('matches', []))

        # Add logo and stamp if provided
        if self.settings['logo']:
            pdf.image(self.settings['logo'], x=10, y=pdf.get_y() + 10, w=50)
        if self.settings['stamp']:
            pdf.image(self.settings['stamp'], x=100, y=pdf.get_y() + 10, w=50)

        # Save PDF - используем диалог сохранения файла
        default_filename = f"tournament_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        output_filename, _ = QFileDialog.getSaveFileName(
            self, 
            "Сохранить отчет как PDF", 
            default_filename,
            "PDF Files (*.pdf)"
        )
        
        if not output_filename:
            return  # Пользователь отменил сохранение
        
        try:
            # Нормализуем путь для Windows
            normalized_output_filename = os.path.normpath(output_filename)
            
            # Сохраняем PDF
            pdf.output(normalized_output_filename)
            
            # Проверяем, что файл действительно создан
            if os.path.exists(normalized_output_filename) and os.path.getsize(normalized_output_filename) > 0:
                self.last_generated_pdf = normalized_output_filename
                QMessageBox.information(
                    self, 
                    "Успех", 
                    f"Отчет успешно сохранен как:\n{normalized_output_filename}"
                )
            else:
                QMessageBox.critical(
                    self, 
                    "Ошибка сохранения", 
                    "Файл не был создан или имеет нулевой размер."
                )
        except Exception as e:
            QMessageBox.critical(
                self, 
                "Ошибка сохранения", 
                f"Не удалось сохранить PDF:\n{str(e)}"
            )

    def add_bracket_tables(self, pdf, matches):
        # Use the wrapped row drawing for brackets too
        pdf.set_font('DejaVu', 'B', 10)
        pdf.cell(0, 5, 'Турнирные таблицы', 0, 1)

        # Example columns for bracket table
        headers = ["Раунд", "Борец 1", "Борец 2", "Счет", "Победитель"]
        col_width = pdf.w / len(headers) - 2  # Adjust width

        # Draw header
        pdf._draw_row_with_wrap(headers, col_width, is_header=True)

        # Draw rows
        for match in matches:
            row = [
                match.get('round', ''),
                match.get('wrestler1', ''),
                match.get('wrestler2', ''),
                f"{match.get('score1', 0)}:{match.get('score2', 0)}",
                match.get('winner', '')
            ]
            pdf._draw_row_with_wrap(row, col_width)

    def get_regions(self):
        # Extract unique regions from participants' clubs or add logic
        return set(p.get('region', 'Неизвестно') for p in self.tournament_data.get('participants', []))

    def get_clubs(self):
        return set(p.get('club', 'Без клуба') for p in self.tournament_data.get('participants', []))

    def calculate_team_scores(self):
        team_scores = {}
        for cat_name, cat_data in self.tournament_data.get('categories', {}).items():
            placements = self.calculate_placements(cat_data.get('matches', []))
            for place, winners in placements.items():
                points = 0
                if place == "1": points = 5
                elif place == "2": points = 3
                elif place == "3": points = 1

                for winner_name in winners:
                    club = next((p.get('club', 'Без клуба') for p in self.tournament_data.get('participants', []) if p.get('name') == winner_name), 'Без клуба')
                    team_scores[club] = team_scores.get(club, 0) + points
        
        # Sort by score descending
        sorted_team_scores = dict(sorted(team_scores.items(), key=lambda item: item[1], reverse=True))
        return sorted_team_scores

    def calculate_placements(self, matches):
        if not matches:
            return {}

        # Group matches by round
        matches_by_round = {}
        for match in matches:
            r = match.get('round', 1)
            matches_by_round.setdefault(r, []).append(match)

        placements = {"1": [], "2": [], "3": []}

        max_round = max(matches_by_round.keys())

        # Determine 1st place (winners of the final round)
        final_round_winners = []
        for match in matches_by_round.get(max_round, []):
            if match.get('winner'):
                final_round_winners.append(match['winner'])
        placements["1"] = list(set(final_round_winners)) # Unique winners

        # Determine 2nd place (losers of the final round)
        final_round_losers = []
        for match in matches_by_round.get(max_round, []):
            if match.get('winner') == match.get('wrestler1') and match.get('wrestler2') not in placements["1"]:
                final_round_losers.append(match['wrestler2'])
            elif match.get('winner') == match.get('wrestler2') and match.get('wrestler1') not in placements["1"]:
                final_round_losers.append(match['wrestler1'])
        placements["2"] = list(set(final_round_losers))

        # Determine 3rd place (simplified: losers of semi-finals who didn't get 2nd)
        if max_round > 1:
            semifinal_round = max_round - 1
            semifinal_losers = []
            for match in matches_by_round.get(semifinal_round, []):
                if match.get('winner') == match.get('wrestler1') and match.get('wrestler2') not in placements["1"] and match.get('wrestler2') not in placements["2"]:
                    semifinal_losers.append(match['wrestler2'])
                elif match.get('winner') == match.get('wrestler2') and match.get('wrestler1') not in placements["1"] and match.get('wrestler1') not in placements["2"]:
                    semifinal_losers.append(match['wrestler1'])
            placements["3"] = list(set(semifinal_losers))
        
        # Filter out empty lists and ensure no duplicates across places
        final_placements = {}
        all_placed_wrestlers = set()

        for place in ["1", "2", "3"]:
            unique_winners_for_place = []
            for winner in placements[place]:
                if winner and winner not in all_placed_wrestlers:
                    unique_winners_for_place.append(winner)
                    all_placed_wrestlers.add(winner)
            if unique_winners_for_place:
                final_placements[place] = unique_winners_for_place

        return final_placements


    def preview_report(self):
        if hasattr(self, 'last_generated_pdf') and os.path.exists(self.last_generated_pdf):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.last_generated_pdf))
        else:
            QMessageBox.warning(self, "Предпросмотр", "Сначала сгенерируйте отчет.")

