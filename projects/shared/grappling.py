"""Российский грэпплинг. Приказ Минспорта № 6, часть IV, статьи 5, 7, 24, 31–32."""
from collections import defaultdict
from itertools import combinations

AGES = ((12, 13), (14, 15), (16, 17), (18, 20), (20, 120))
WEIGHTS = (
    ((27, 30, 34, 42, 46, 50, 55, 66), (27, 30, 34, 38, 46, 55, 60)),
    ((32, 35, 38, 42, 47, 53, 59, 66, 73), (30, 32, 34, 37, 40, 44, 48, 52, 57)),
    ((42, 46, 50, 54, 58, 63, 69, 76, 85), (38, 40, 43, 46, 49, 52, 56, 60, 65)),
    ((58, 62, 66, 71, 77, 84, 92), (49, 53, 58, 64, 71)),
    ((62, 66, 71, 77, 84, 92, 100), (53, 58, 64, 71)),
)
REASONS = {"По очкам": 3, "По критериям": 3, "Техническое преимущество": 4,
           "Сдача": 5, "Дисквалификация": 5, "Неявка": 5, "Невозможность продолжать": 5,
           "Несоответствие экипировки": 5, "Дополнительное время": 2}


def catalog():
    result = {}
    for discipline in ("Грэпплинг", "Грэпплинг-ги"):
        for i, (young, old) in enumerate(AGES):
            age = f"{young}–{old}" if old < 120 else "20+"
            for sex_index, sex in enumerate(("М", "Ж")):
                limits = WEIGHTS[i][sex_index]
                if i == 0 and discipline == "Грэпплинг-ги":
                    limits = ((27, 30, 34, 42, 46, 50, 55, 62, 66), (27, 30, 34, 38, 46, 60))[sex_index]
                previous = 0
                for upper in (*limits, *((None,) if i else ())):
                    weight = f"{upper} кг" if upper else f"{previous}+ кг"
                    name = f"{discipline} · {sex} · {age} · {weight}"
                    result[name] = dict(category=name, discipline=discipline, sex=sex, age=age,
                                        weight=weight, low=previous, high=upper, young=young, old=old,
                                        seconds=240 if i < 2 else 300)
                    previous = upper
    return result


CATEGORIES = catalog()

SIBERIA_WEIGHTS = (
    (6, 7, (18, 21, 25, 27, 30, None), (18, 20, 22, 25, 28, None)),
    (8, 9, (21, 25, 27, 30, 34, 38, 42, None), (21, 25, 27, 30, 34, 38, 42, None)),
    (10, 11, (25, 27, 30, 34, 38, 42, 46, 50, None), (25, 27, 30, 34, 38, 42, 46, 50, None)),
    (12, 13, (27, 30, 34, 38, 42, 46, 50, 55, 60, 66, 72, 90), (27, 30, 34, 38, 42, 46, 50, 72)),
    (14, 15, (29, 32, 35, 38, 42, 47, 53, 59, 66, 73, 100), (28, 30, 32, 34, 37, 40, 44, 48, 52, 57, 80)),
    (16, 17, (39, 42, 46, 50, 54, 58, 63, 69, 76, 85, 110), (36, 38, 40, 43, 46, 49, 52, 56, 60, 65, 90)),
    (18, 20, (58, 62, 66, 71, 77, 84, 92, 130), (49, 53, 58, 64, 71, 90)),
    (20, 120, (62, 66, 71, 77, 84, 92, 100, 130), (53, 58, 64, 71, 90)),
)


def siberia_catalog():
    categories = {}
    discipline = "Грэпплинг-ги"
    for young, old, boys, girls in SIBERIA_WEIGHTS:
        age = f"{young}–{old}" if old < 120 else "20+"
        seconds = 180 if young < 12 else 240 if young < 16 else 300
        for sex, limits in (("М", boys), ("Ж", girls)):
            low = 0
            for high in limits:
                weight = f"{high} кг" if high is not None else f"{low}+ кг"
                name = f"{discipline} · {sex} · {age} · {weight}"
                categories[name] = dict(category=name, discipline=discipline, sex=sex, age=age,
                                        weight=weight, low=low, high=high, young=young, old=old,
                                        seconds=seconds)
                low = high
    return categories


for rule in siberia_catalog().values():
    if rule["young"] < 12:
        for discipline in ("Грэпплинг", "Грэпплинг-ги"):
            name = rule["category"].replace(rule["discipline"], discipline)
            CATEGORIES[name] = dict(rule, category=name, discipline=discipline)

CATALOGS = {"full-contact": {}, "standard": CATEGORIES, "siberia-2026": siberia_catalog()}


UWW_REASONS = {
    "По очкам": 3, "По критериям": 3, "Сдача": 5, "Дисквалификация": 5,
    "Неявка": 3, "Невозможность продолжать": 5, "Несоответствие экипировки": 3,
    "По предупреждениям": 3, "Дополнительное время": 2,
}


FULL_CONTACT_REASONS = dict.fromkeys(
    ("Активное действие", "Нокаут", "Досрочная победа", "Дисквалификация"), 0
)


def result_reasons(profile, category):
    if profile == "full-contact":
        return FULL_CONTACT_REASONS
    if profile != "siberia-2026":
        return REASONS
    young = CATALOGS[profile][category]["young"]
    excluded = {"Сдача", "По предупреждениям", "Дополнительное время"} if young == 6 else set()
    if young <= 12:
        excluded.add("Дополнительное время")
    return {reason: value for reason, value in UWW_REASONS.items() if reason not in excluded}


def validate_result(red, blue, winner, reason, reasons=REASONS):
    if winner not in ("red", "blue") or reason not in reasons:
        raise ValueError("Выберите победителя и основание из списка.")
    if reasons is FULL_CONTACT_REASONS and (red or blue):
        raise ValueError("В фулл-контакте баллы не выставляются.")
    margin = (red - blue) if winner == "red" else (blue - red)
    if reason == "Техническое преимущество" and margin < 15:
        raise ValueError("Для технического преимущества требуется разница минимум 15 баллов.")
    if reason == "По очкам" and (margin <= 0 or reasons is REASONS and margin >= 15):
        raise ValueError("Проверьте победителя по очкам и разницу счёта.")
    if reason in ("По критериям", "Дополнительное время") and margin:
        raise ValueError("Проверьте счёт основного времени.")
    points = reasons[reason]
    earns_losing_point = reason in ("По очкам", "По критериям", "Техническое преимущество")
    loser_points = int(earns_losing_point and (blue if winner == "red" else red) > 0)
    return (points, loser_points) if winner == "red" else (loser_points, points)


def ranking(names, matches):
    stats = {name: [0] * 6 for name in names}
    head = {}
    for m in matches:
        winner = None if m["winner"] == "draw" else m[m["winner"]]
        head[frozenset((m["red"], m["blue"]))] = winner
        for side, other in (("red", "blue"), ("blue", "red")):
            row = stats[m[side]]
            won = m[side] == winner
            for i, value in enumerate((won, m[side + "_class"], won and m["reason"] == "Сдача",
                                       won and m["reason"] == "Техническое преимущество",
                                       m[side + "_score"], -m[other + "_score"])):
                row[i] += value
    tied = defaultdict(list)
    for name in names:
        tied[tuple(stats[name][:2])].append(name)
    def key(name):
        group = tied[tuple(stats[name][:2])]
        direct = len(group) == 2 and head.get(frozenset(group)) == name
        return (*stats[name][:2], direct, *stats[name][2:], -names.index(name))
    return sorted(names, key=key, reverse=True)


def pool_rounds(group):
    orientation = {frozenset(pair): pair for pair in combinations(group, 2)}
    slots = list(group)
    if len(slots) % 2:
        slots.append(None)
    for number in range(1, len(slots)):
        for i in range(len(slots) // 2):
            a, b = slots[i], slots[-1 - i]
            if a is not None and b is not None:
                yield number, orientation[frozenset((a, b))]
        slots[1:] = slots[-1:] + slots[1:-1]


def next_pairs(names, matches):
    """Replay the draw using immutable bout results. Return newly resolved bouts."""
    known = {(m["stage"], m["red"], m["blue"]): m for m in matches}
    ready = []
    def bout(stage, a, b):
        if not a or not b:
            return a or b
        m = known.get((stage, a, b))
        if m is None:
            ready.append((stage, a, b))
        elif m["status"] == "completed":
            return m[m["winner"]]
        return None

    def pool(group, stage):
        # Keep the original pair orientation so saved bouts still match the draw.
        for _, pair in pool_rounds(group):
            bout(stage, *pair)
        done = [m for m in matches if m["stage"] == stage and m["status"] == "completed"]
        if len(done) == len(group) * (len(group) - 1) // 2:
            return ranking(group, done)
    if len(names) < 6:
        pool(names, "Круг")
    elif len(names) < 8:
        a, b = pool(names[::2], "Группа А"), pool(names[1::2], "Группа Б")
        if a and b:
            pairs = [(a[0], b[1]), (b[0], a[1])]
            winners = [bout("Полуфинал", *p) for p in pairs]
            if all(winners):
                losers = [next(x for x in p if x != w) for p, w in zip(pairs, winners)]
                bout("За бронзу", *losers)
                bout("Финал", *winners)
    else:
        size = 1 << (len(names) - 1).bit_length()
        byes = size - len(names)
        field = [x for name in names[:byes] for x in (name, None)] + names[byes:]
        while len(field) > 2:
            stage = f"1/{len(field) // 2}"
            field = [bout(stage, *field[i:i+2]) for i in range(0, len(field), 2)]
            if not all(field):
                return ready
        bout("Финал", *field)
        for finalist in field:
            opponents = [m["blue"] if m["red"] == finalist else m["red"] for m in
                         sorted(matches, key=lambda m: -int(m["stage"][2:]) if m["stage"].startswith("1/") else 0)
                         if m["stage"].startswith("1/") and m["status"] == "completed" and m[m["winner"]] == finalist]
            survivor = opponents[0]
            for i, opponent in enumerate(opponents[1:], 1):
                survivor = bout(f"Утешение {i}", survivor, opponent)
                if survivor is None:
                    break
    return ready
