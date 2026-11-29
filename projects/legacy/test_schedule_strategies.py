#!/usr/bin/env python3
"""
Тестовый скрипт для демонстрации различных стратегий планирования расписания матчей
"""
import json
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from core.utils import generate_schedule

# Тестовые данные
test_tournament = {
    "categories": {
        "U12 М 30-35 кг": {
            "matches": [
                {"id": "m1", "wrestler1": "A1", "wrestler2": "A2", "round": 1},
                {"id": "m2", "wrestler1": "A3", "wrestler2": "A4", "round": 1},
                {"id": "m3", "wrestler1": "A1", "wrestler2": "A3", "round": 2},
                {"id": "m4", "wrestler1": "A2", "wrestler2": "A4", "round": 2}
            ]
        },
        "U12 М 35-40 кг": {
            "matches": [
                {"id": "m5", "wrestler1": "B1", "wrestler2": "B2", "round": 1},
                {"id": "m6", "wrestler1": "B3", "wrestler2": "B4", "round": 1},
                {"id": "m7", "wrestler1": "B1", "wrestler2": "B3", "round": 2}
            ]
        },
        "U12 М 40-45 кг": {
            "matches": [
                {"id": "m8", "wrestler1": "C1", "wrestler2": "C2", "round": 1},
                {"id": "m9", "wrestler1": "C3", "wrestler2": "C4", "round": 1}
            ]
        }
    },
    "participants": []  # Пустой список для простоты
}

def print_schedule(schedule, strategy_name):
    print(f"\n=== Стратегия: {strategy_name} ===")
    for match in schedule:
        print(f"Время: {match['time']}, Ковёр: {match['mat']}, Категория: {match['category']}, Раунд: {match['round']}")
        print(f"  {match['wrestler1']} vs {match['wrestler2']}")
    print(f"Всего матчей: {len(schedule)}")

def main():
    strategies = ['sequential', 'interleave', 'balanced_rounds', 'priority_queue']

    for strategy in strategies:
        try:
            # Создаем копию данных для каждой стратегии
            tournament_copy = json.loads(json.dumps(test_tournament))
            schedule = generate_schedule(
                tournament_copy,
                start_time="10:00",
                match_duration=8,
                n_mats=2,
                strategy=strategy
            )
            print_schedule(schedule, strategy)
        except Exception as e:
            print(f"Ошибка в стратегии {strategy}: {e}")

if __name__ == "__main__":
    main()
