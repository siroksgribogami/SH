import sys
import math
import socket
import re
from collections import deque
from datetime import datetime, timedelta


def create_bracket(wrestlers, category_name, bracket_type=None):
    """
    Создаёт турнирную сетку для категории.

    :param wrestlers: список участников (dict с ключами как минимум "name")
    :param category_name: название категории
    :param bracket_type: если 'round_robin', принудительно создаётся круговая система.
                         Если None, то до 5 участников — круговая, иначе олимпийка.
    """
    # Определяем тип сетки
    if bracket_type is None:
        bracket_type = "round_robin" if len(wrestlers) <= 5 else "elimination"

    bracket = {
        "participants": wrestlers,
        "matches": [],
        "type": bracket_type,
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
                if w1.get("name", "") == "ПРОПУСК" or w2.get("name", "") == "ПРОПУСК":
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
    real_wrestlers = [w for w in sorted_wrestlers if w.get("name", "") != "ПРОПУСК"]

    # Если участников нет — возвращаем пустую сетку
    if len(real_wrestlers) < 2:
        return {
            "participants": real_wrestlers,
            "matches": [],
            "type": "elimination",
            "num_participants": len(real_wrestlers),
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

def extract_weight(category_name):
    """Извлекает вес из названия категории (например, '22 кг' -> 22, '28 кг №2' -> 28)"""
    match = re.search(r'(\d+)', str(category_name))
    if match:
        return int(match.group(1))
    return 9999  # Если не найдено, ставим в конец

def generate_schedule(tournament_data, start_time="10:00", match_duration=8, n_mats=3, strategy='sequential'):
    """
    Формирует расписание матчей для всех категорий турнира с различными стратегиями планирования.

    Стратегии:
    - 'sequential': каждая категория на одном ковре подряд (текущий алгоритм)
    - 'interleave': чередование матчей по категориям (round-robin)
    - 'balanced_rounds': распределение по раундам глобально
    - 'priority_queue': приоритетная очередь по готовности матчей

    Параметры:
    - tournament_data: данные турнира
    - start_time: время начала (строка "HH:MM")
    - match_duration: длительность матча в минутах
    - n_mats: количество ковров
    - strategy: стратегия планирования ('sequential', 'interleave', 'balanced_rounds', 'priority_queue')

    Возвращает: список schedule с матчами
    """
    if n_mats < 1 or match_duration <= 0:
        raise ValueError("Количество ковров и длительность матча должны быть положительными")

    schedule = []

    # Сортируем категории по весу (от меньшей к большей)
    categories_sorted = sorted(
        tournament_data["categories"].items(),
        key=lambda x: extract_weight(x[0])
    )

    # Собираем все матчи из всех категорий в отсортированном порядке
    all_matches = []
    for category_name, cat_data in categories_sorted:
        for match in cat_data.get("matches", []):
            # Получаем имена участников из матча
            w1_name = match.get("wrestler1", "")
            w2_name = match.get("wrestler2", "")

            club1 = match.get("club1", "")
            club2 = match.get("club2", "")
            color1 = match.get("color1", "")
            color2 = match.get("color2", "")

            participants = cat_data.get("participants") or tournament_data.get("participants", [])
            for participant in participants:
                name = participant.get("name")
                if name and name == w1_name:
                    club1 = club1 or participant.get("club", "")
                    color1 = color1 or participant.get("color", "")
                if name and name == w2_name:
                    club2 = club2 or participant.get("club", "")
                    color2 = color2 or participant.get("color", "")

            all_matches.append({
                "category": category_name,
                "wrestler1": w1_name,
                "wrestler2": w2_name,
                "club1": club1,
                "club2": club2,
                "match_id": match["id"],
                "color1": color1,
                "color2": color2,
                "round": match.get("round", 1),  # Раунд матча
                "original_round": match.get("round", 1)  # Сохраняем оригинальный раунд
            })

    if not all_matches:
        tournament_data["schedule"] = schedule
        return schedule

    # Группируем матчи по категориям
    matches_by_category = {}
    for match in all_matches:
        category = match["category"]
        if category not in matches_by_category:
            matches_by_category[category] = []
        matches_by_category[category].append(match)

    # Выбираем стратегию планирования
    if strategy == 'sequential':
        schedule = _generate_schedule_sequential(matches_by_category, start_time, match_duration, n_mats, extract_weight)
    elif strategy == 'interleave':
        schedule = _generate_schedule_interleave(matches_by_category, start_time, match_duration, n_mats, extract_weight)
    elif strategy == 'balanced_rounds':
        schedule = _generate_schedule_balanced_rounds(matches_by_category, start_time, match_duration, n_mats, extract_weight)
    elif strategy == 'priority_queue':
        schedule = _generate_schedule_priority_queue(matches_by_category, start_time, match_duration, n_mats, extract_weight)
    else:
        raise ValueError(f"Неизвестная стратегия: {strategy}")

    # Сортируем расписание по времени, затем по ковру
    start_minutes = datetime.strptime(start_time, "%H:%M")
    schedule.sort(key=lambda x: (
        (datetime.strptime(x["time"], "%H:%M") - start_minutes) % timedelta(days=1),
        x["mat"],
    ))

    # Сохраняем в данные турнира
    tournament_data["schedule"] = schedule
    return schedule


def _generate_schedule_sequential(matches_by_category, start_time, match_duration, n_mats, extract_weight):
    """Стратегия: каждая категория на одном ковре подряд (текущий алгоритм)"""
    schedule = []

    # Сортируем категории по весу
    categories_list = sorted(matches_by_category.keys(), key=extract_weight)

    # Жадное распределение категорий по коврам
    categories_per_mat = [[] for _ in range(n_mats)]
    mat_match_counts = [0] * n_mats

    categories_with_counts = [(cat, len(matches_by_category[cat])) for cat in categories_list]
    categories_with_counts.sort(key=lambda x: x[1], reverse=True)

    for category, match_count in categories_with_counts:
        mat_index = min(range(n_mats), key=lambda i: mat_match_counts[i])
        categories_per_mat[mat_index].append(category)
        mat_match_counts[mat_index] += match_count

    # Генерируем расписание
    for mat_index in range(n_mats):
        current_time = datetime.strptime(start_time, "%H:%M")
        for category in categories_per_mat[mat_index]:
            matches = sorted(matches_by_category[category], key=lambda x: x["original_round"])
            for match in matches:
                schedule.append(_schedule_entry(match, current_time, mat_index + 1))
                current_time += timedelta(minutes=match_duration)

    return schedule


def _generate_schedule_interleave(matches_by_category, start_time, match_duration, n_mats, extract_weight):
    queues = deque(
        deque(sorted(matches, key=lambda match: match["original_round"]))
        for _, matches in sorted(matches_by_category.items(), key=lambda item: extract_weight(item[0]))
    )
    schedule = []
    slot_time = datetime.strptime(start_time, "%H:%M")
    duration = timedelta(minutes=match_duration)
    while queues:
        for mat in range(1, min(n_mats, len(queues)) + 1):
            queue = queues.popleft()
            schedule.append(_schedule_entry(queue.popleft(), slot_time, mat))
            if queue:
                queues.append(queue)
        slot_time += duration
    return schedule


def _schedule_entry(match, slot_time, mat):
    return {
        "time": slot_time.strftime("%H:%M"),
        "mat": mat,
        "category": match["category"],
        "wrestler1": match["wrestler1"],
        "wrestler2": match["wrestler2"],
        "club1": match["club1"],
        "club2": match["club2"],
        "match_id": match["match_id"],
        "round": match["original_round"],
    }


def _generate_schedule_balanced_rounds(matches_by_category, start_time, match_duration, n_mats, extract_weight):
    rounds = {}
    for category in sorted(matches_by_category, key=extract_weight):
        for match in matches_by_category[category]:
            rounds.setdefault(match["original_round"], []).append(match)

    schedule = []
    slot_time = datetime.strptime(start_time, "%H:%M")
    duration = timedelta(minutes=match_duration)
    for round_number in sorted(rounds):
        matches = rounds[round_number]
        for index, match in enumerate(matches):
            schedule.append(_schedule_entry(match, slot_time + (index // n_mats) * duration, index % n_mats + 1))
        slot_time += ((len(matches) + n_mats - 1) // n_mats) * duration
    return schedule


def _generate_schedule_priority_queue(matches_by_category, start_time, match_duration, n_mats, extract_weight):
    start = datetime.strptime(start_time, "%H:%M")
    duration = timedelta(minutes=match_duration)
    mat_ready = [start] * n_mats
    wrestler_ready = {}
    ready_rounds = {}
    pending_rounds = {}
    category_ready = {}

    for category, matches in matches_by_category.items():
        rounds = {}
        for match in matches:
            rounds.setdefault(match["original_round"], []).append(match)
        pending_rounds[category] = deque(rounds[number] for number in sorted(rounds))
        ready_rounds[category] = pending_rounds[category].popleft()
        category_ready[category] = start

    schedule = []
    while ready_rounds:
        mat_index = min(range(n_mats), key=mat_ready.__getitem__)
        candidates = []
        for category, matches in ready_rounds.items():
            for index, match in enumerate(matches):
                participants = [name for name in (match["wrestler1"], match["wrestler2"])
                                if name and name != "ПРОПУСК"]
                slot_time = max(mat_ready[mat_index], category_ready[category],
                                *(wrestler_ready.get(name, start) for name in participants))
                candidates.append((slot_time, extract_weight(category), match["original_round"],
                                   category, index, participants))

        slot_time, _, _, category, index, participants = min(candidates)
        match = ready_rounds[category].pop(index)
        schedule.append(_schedule_entry(match, slot_time, mat_index + 1))
        end_time = slot_time + duration
        mat_ready[mat_index] = end_time
        for name in participants:
            wrestler_ready[name] = end_time

        if not ready_rounds[category]:
            if pending_rounds[category]:
                ready_rounds[category] = pending_rounds[category].popleft()
                category_ready[category] = end_time
            else:
                del ready_rounds[category]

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