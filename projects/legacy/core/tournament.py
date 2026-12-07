from collections import Counter
from datetime import datetime

from core.utils import create_bracket, generate_schedule


def category_counts(tournament):
    counts = Counter()
    for name, category in tournament["categories"].items():
        age_range = (category.get("age_min"), category.get("age_max"))
        age_label = category.get("age")
        if not age_label and None not in age_range and age_range != (0, 99):
            age_label = f"{age_range[0]}–{age_range[1]}"
        for person in category.get("participants", []):
            if person.get("name") and person["name"] != "ПРОПУСК":
                weight = str(person.get("weight_group") or "").strip()
                if not weight and "кг" not in name.lower():
                    lower, upper = category.get("weight_min"), category.get("weight_max")
                    if lower is not None and upper is not None and (lower, upper) != (0, 200):
                        weight = f"{lower}–{upper} кг" if lower != upper else f"{upper} кг"
                    elif person.get("weight"):
                        weight = f"{person['weight']} кг"
                counts[(str(age_label or person.get("age") or "—"), name, weight)] += 1
    return counts


def ensure_roster_editable(tournament):
    if any(match.get("completed") for category in tournament["categories"].values()
           for match in category.get("matches", [])) or any(
               match.get("status", "Ожидание") != "Ожидание" for match in tournament.get("schedule", [])):
        raise ValueError("Состав категорий можно менять до начала схваток.")


def transfer(tournament, source, name, target, exchange, mats):
    ensure_roster_editable(tournament)
    if source == target:
        raise ValueError("Выберите другую категорию.")
    categories = tournament["categories"]
    source_group, target_group = (categories[category]["participants"] for category in (source, target))

    def find(group, wrestler):
        indexes = [index for index, person in enumerate(group) if person.get("name") == wrestler]
        if len(indexes) != 1 or wrestler == "ПРОПУСК":
            raise ValueError("Участник отсутствует или его ФИО повторяется.")
        return indexes[0]

    first = find(source_group, name)
    second = find(target_group, exchange) if exchange else None
    if any(index != second and person["name"].casefold() == name.casefold()
           for index, person in enumerate(target_group)) or (exchange and any(
               index != first and person["name"].casefold() == exchange.casefold()
               for index, person in enumerate(source_group))):
        raise ValueError("В выбранной категории уже есть участник с таким ФИО.")
    participant = source_group.pop(first)
    if second is not None:
        source_group.insert(first, target_group.pop(second))
    target_group.insert(second if second is not None else len(target_group), participant)

    for category in (source, target):
        group = categories[category]
        group["participants"] = [person for person in group["participants"] if person.get("name") != "ПРОПУСК"]
        bracket = create_bracket(group["participants"][:], category, group.get("type"))
        group.update(matches=bracket["matches"], type=bracket["type"])
    tournament["participants"] = [
        {**person, "category": category} for category, group in categories.items()
        for person in group.get("participants", []) if person.get("name") != "ПРОПУСК"
    ]
    generate_schedule(tournament, n_mats=mats)


def reschedule(tournament, match_id, mat, time, duration=8):
    schedule = tournament.get("schedule", [])
    match = next((item for item in schedule if item.get("match_id") == match_id), None)
    if not match or match.get("status", "Ожидание") != "Ожидание":
        raise ValueError("Можно перенести только ожидающую схватку.")
    if (match["mat"], match["time"]) == (mat, time):
        return
    other = next((item for item in schedule if (item["mat"], item["time"]) == (mat, time)), None)
    if other is not None and other.get("status", "Ожидание") != "Ожидание":
        raise ValueError("Выбранное место занимает начатая или завершённая схватка.")
    if other is not None:
        other["mat"], other["time"] = match["mat"], match["time"]
    match["mat"], match["time"] = mat, time

    def minutes(slot):
        hour, minute = map(int, slot["time"].split(":"))
        return hour * 60 + minute

    for changed in (match, other) if other is not None else (match,):
        competitors = {changed["wrestler1"], changed["wrestler2"]}
        for item in schedule:
            if item is changed:
                continue
            gap = (minutes(changed) - minutes(item)) % 1440
            if min(gap, 1440 - gap) < duration and (
                    item["mat"] == changed["mat"] or competitors & {item["wrestler1"], item["wrestler2"]}):
                raise ValueError("Назначение пересекается с другой схваткой на ковре или у участника.")


def apply_result(tournament, result):
    if not tournament or tournament.get("tournament_id") != result.get("tournament_id"):
        raise ValueError("Результат относится к другому турниру.")
    category = tournament["categories"].get(result.get("category"), {})
    match = next((match for match in category.get("matches", [])
                  if match.get("id") == result.get("match_id")), None)
    if not match or any(match.get(field) != result.get(field) for field in ("wrestler1", "wrestler2")):
        raise ValueError("Состав схватки изменился.")
    scores = tuple(result.get(field) for field in ("score1", "score2"))
    winner = result.get("winner")
    if (any(type(score) is not int or score < 0 for score in scores)
            or winner not in (None, match.get("wrestler1"), match.get("wrestler2"))):
        raise ValueError("Проверьте счёт и победителя.")
    if match.get("completed"):
        if (match.get("score1"), match.get("score2"), match.get("winner")) == (*scores, winner):
            return
        raise ValueError("У схватки уже сохранён другой результат.")
    match.update(score1=scores[0], score2=scores[1], winner=winner, completed=True,
                 winner_points=int(winner is not None), loser_points=0)
    for slot in tournament.get("schedule", []):
        if slot.get("match_id") == result["match_id"]:
            slot.update(score1=scores[0], score2=scores[1], winner=winner, status="Завершен",
                        completed_at=datetime.now().strftime("%H:%M"))
