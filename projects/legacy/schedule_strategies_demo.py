#!/usr/bin/env python3
"""
Интерактивная демонстрация стратегий планирования расписания матчей
с использованием реальных данных из Excel файла
"""
import json
import sys
import os
import argparse
from pathlib import Path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from PyQt5.QtWidgets import QApplication, QFileDialog
from ui.widgets.excel_importer import ExcelImporter
from core.utils import generate_schedule, create_bracket
from core.settings import get_settings

def load_tournament_data(excel_file=None):
    """Загрузка данных турнира из Excel файла"""
    filename = excel_file

    # Если файл не указан или не найден, открываем диалог выбора файла
    if not filename or not Path(filename).exists():
        # Создаем QApplication для диалога
        app = QApplication.instance()
        if app is None:
            app = QApplication(sys.argv)

        print("Выберите Excel файл с данными участников...")
        filename, _ = QFileDialog.getOpenFileName(
            None,
            "Выберите файл с участниками",
            "",
            "Таблицы (*.xlsx *.xls *.csv)",
        )

        if not filename:
            print("Файл не выбран. Выход.")
            return None

    print(f"Загрузка файла: {filename}")

    try:
        suffix = Path(filename).suffix.lower()

        if suffix in [".xlsx", ".xls"]:
            df_raw = pd.read_excel(filename)
            df_raw.columns = [str(c) for c in df_raw.columns]
        elif suffix == ".csv":
            df_raw = pd.read_csv(filename, header=None, encoding='utf-8-sig', dtype=str, keep_default_na=False)
            # Определяем количество столбцов и назначаем имена
            num_cols = df_raw.shape[1]
            if num_cols == 4:
                df_raw.columns = ["last_name", "first_name", "extra", "weight_text"]
            elif num_cols == 6:
                df_raw.columns = ["last_name", "first_name", "age_text", "weight_text", "experience_text", "coach"]
            else:
                df_raw.columns = ["last_name", "first_name", "age_text", "weight_text", "experience_text", "coach"] + [f"col_{i}" for i in range(6, num_cols)]
        else:
            print("Неподдерживаемый формат файла")
            return None

        # Простая обработка данных (адаптированная логика из ExcelImporter)
        df = df_raw.copy()

        # Строковые поля
        for col in df.columns:
            df[col] = df[col].astype(str).replace('nan', '').replace('None', '').str.strip()

        # Обработка веса
        if "weight_text" in df.columns:
            def parse_weight(text):
                if not text or text.strip() == "":
                    return 0.0
                try:
                    return float(text.replace(",", "."))
                except:
                    import re
                    m = re.search(r'(\d+(?:\.\d+)?)', str(text))
                    return float(m.group(1)) if m else 0.0

            df["weight"] = df["weight_text"].apply(parse_weight)
        else:
            df["weight"] = 0.0

        # ФИО
        if "first_name" in df.columns and "last_name" in df.columns:
            df["name"] = (df["last_name"] + " " + df["first_name"]).str.strip()
        else:
            df["name"] = df.get("last_name", "") + " " + df.get("first_name", "")
            df["name"] = df["name"].str.strip()

        # Пол по умолчанию
        df["gender"] = "М"

        # Клуб
        df["club"] = df.get("coach", "")

        tournament_data = df.to_dict('records')

        # Формируем категории автоматически
        print("Формирование турнирных сеток...")
        categories = create_categories_from_participants(tournament_data)

        tournament = {
            'name': 'Турнир из Excel',
            'date': 'Сегодня',
            'location': '',
            'categories': categories,
            'participants': tournament_data
        }

        print(f"Загружено участников: {len(tournament_data)}")
        print(f"Сформировано категорий: {len(categories)}")

        total_matches = sum(len(cat_data.get('matches', [])) for cat_data in categories.values())
        print(f"Всего матчей: {total_matches}")

        return tournament

    except Exception as e:
        print(f"Ошибка загрузки файла: {e}")
        import traceback
        traceback.print_exc()
        return None


def create_categories_from_participants(participants):
    """Создание категорий на основе участников (упрощенная версия)"""
    categories = {}

    # Группируем по весу
    weight_groups = {}
    for participant in participants:
        weight = float(participant.get('weight', 0))
        if weight > 0:
            # Определяем весовую категорию
            if weight <= 30:
                cat_name = "до 30 кг"
            elif weight <= 35:
                cat_name = "30-35 кг"
            elif weight <= 40:
                cat_name = "35-40 кг"
            elif weight <= 45:
                cat_name = "40-45 кг"
            else:
                cat_name = "45+ кг"

            if cat_name not in weight_groups:
                weight_groups[cat_name] = []
            weight_groups[cat_name].append(participant)

    # Создаем простые матчи для каждой категории (имитация реальной турнирной сетки)
    match_counter = 1
    for cat_name, wrestlers in weight_groups.items():
        if len(wrestlers) >= 2:
            matches = []

            if len(wrestlers) == 3:
                # Для 3 участников: раунд 1 - все матчи, раунд 2 - финал
                matches.extend([
                    {"id": f"m{match_counter}", "wrestler1": wrestlers[0]["name"], "wrestler2": wrestlers[1]["name"], "round": 1, "original_round": 1},
                    {"id": f"m{match_counter+1}", "wrestler1": wrestlers[0]["name"], "wrestler2": wrestlers[2]["name"], "round": 1, "original_round": 1},
                    {"id": f"m{match_counter+2}", "wrestler1": wrestlers[1]["name"], "wrestler2": wrestlers[2]["name"], "round": 1, "original_round": 1},
                    {"id": f"m{match_counter+3}", "wrestler1": wrestlers[0]["name"], "wrestler2": wrestlers[1]["name"], "round": 2, "original_round": 2},  # Финал
                ])
                match_counter += 4
            elif len(wrestlers) >= 5:
                # Для 5+ участников: только раунд 1 матчи (без зависимостей для простоты)
                for i in range(len(wrestlers)):
                    for j in range(i + 1, len(wrestlers)):
                        matches.append({
                            "id": f"m{match_counter}",
                            "wrestler1": wrestlers[i]["name"],
                            "wrestler2": wrestlers[j]["name"],
                            "round": 1,
                            "original_round": 1
                        })
                        match_counter += 1
            else:
                # Для других случаев - простые пары в одном раунде
                for i in range(0, len(wrestlers) - 1, 2):
                    if i + 1 < len(wrestlers):
                        matches.append({
                            "id": f"m{match_counter}",
                            "wrestler1": wrestlers[i]["name"],
                            "wrestler2": wrestlers[i+1]["name"],
                            "round": 1,
                            "original_round": 1
                        })
                        match_counter += 1

            categories[cat_name] = {
                "gender": "М",
                "age": None,
                "weight_min": 0,
                "weight_max": 999,
                "experience": "",
                "participants": wrestlers,
                "matches": matches,
                "type": "round_robin"
            }

    return categories

def demo_strategy(tournament_data, strategy_name, description):
    print(f"\n{'='*60}")
    print(f"СТРАТЕГИЯ: {strategy_name}")
    print(f"{'='*60}")
    print(description)
    print()

    # Получаем настройки для количества ковров
    settings = get_settings()
    n_mats = settings.get("tournament", "number_of_mats", 2)

    # Для демонстрации используем 2 ковра, если в настройках меньше
    n_mats = max(n_mats, 2)

    print(f"Применяем стратегию: {strategy_name} (ковров: {n_mats})")

    schedule = generate_schedule(
        tournament_data,
        start_time="10:00",
        match_duration=8,
        n_mats=n_mats,
        strategy=strategy_name
    )

    print(f"Сгенерировано матчей: {len(schedule)}")

    # Вывод в читаемом формате
    print("РАСПИСАНИЕ:")
    current_time = None
    for match in schedule:
        if current_time != match['time']:
            print(f"\n--- {match['time']} ---")
            current_time = match['time']

        print(f"  Ковёр {match['mat']}: {match['category']} | Раунд {match['round']}")
        print(f"    {match['wrestler1']} vs {match['wrestler2']}")

    print(f"\nВсего матчей: {len(schedule)}")
    print(f"Количество ковров: {n_mats}")

    # Статистика по категориям
    category_stats = {}
    for match in schedule:
        cat = match['category']
        if cat not in category_stats:
            category_stats[cat] = {'count': 0, 'rounds': set()}
        category_stats[cat]['count'] += 1
        category_stats[cat]['rounds'].add(match['round'])

    print("\nСТАТИСТИКА ПО КАТЕГОРИЯМ:")
    for cat, stats in category_stats.items():
        print(f"  {cat}: {stats['count']} матчей, раунды: {sorted(stats['rounds'])}")

def main():
    parser = argparse.ArgumentParser(description='Демонстрация стратегий планирования расписания матчей')
    parser.add_argument('--file', '-f', help='Путь к Excel файлу с данными участников')
    parser.add_argument('--strategy', '-s', choices=['sequential', 'interleave', 'balanced_rounds', 'priority_queue'],
                       help='Выбрать конкретную стратегию для демонстрации')
    parser.add_argument('--no-gui', action='store_true', help='Не использовать графический интерфейс для выбора файла')

    args = parser.parse_args()

    print("ИНТЕРАКТИВНАЯ ДЕМОНСТРАЦИЯ СТРАТЕГИЙ ПЛАНИРОВАНИЯ РАСПИСАНИЯ МАТЧЕЙ")
    print("="*80)
    print("Работает с реальными данными из Excel файла")
    print()

    # Загружаем данные
    tournament_data = load_tournament_data(args.file)

    if not tournament_data:
        print("Не удалось загрузить данные турнира")
        return

    # Получаем список доступных стратегий
    strategies = [
        ('sequential', "ПОСЛЕДОВАТЕЛЬНАЯ: Каждая категория целиком на одном ковре подряд.\n"
                      "Это текущий алгоритм - обеспечивает минимальные задержки,\n"
                      "но создает длинные блоки одной категории."),
        ('interleave', "ЧЕРЕДОВАНИЕ: Матчи из разных категорий чередуются (round-robin).\n"
                      "Избегает длинных блоков, но может увеличить общее время турнира.\n"
                      "Учитывает зависимости раундов в категориях."),
        ('balanced_rounds', "ПО РАУНДАМ: Все матчи одного раунда идут параллельно,\n"
                           "затем следующий раунд. Максимальный параллелизм,\n"
                           "но игнорирует категориальную структуру."),
        ('priority_queue', "ПРИОРИТЕТНАЯ ОЧЕРЕДЬ: Матчи планируются по приоритету\n"
                          "(вес категории, затем раунд). Учитывает зависимости\n"
                          "и обеспечивает справедливое распределение.")
    ]

    # Если указана конкретная стратегия, показываем только её
    if args.strategy:
        strategy_name, description = next((s for s in strategies if s[0] == args.strategy), (None, None))
        if strategy_name:
            demo_strategy(tournament_data, strategy_name, description)
        else:
            print(f"Стратегия '{args.strategy}' не найдена")
    else:
        # Показываем все стратегии
        print("\n" + "="*80)
        print("СРАВНЕНИЕ ВСЕХ СТРАТЕГИЙ")
        print("="*80)

        for strategy_name, description in strategies:
            demo_strategy(tournament_data, strategy_name, description)
            print("\n" + "-"*80)

if __name__ == "__main__":
    main()
