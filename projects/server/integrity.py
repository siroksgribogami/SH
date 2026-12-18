"""Integrity checks shared by imports, restored databases and live updates."""
from itertools import combinations
from uuid import uuid4

from projects.shared.grappling import next_pairs


def check_entries(roster):
    identities = set()
    for person in roster.values():
        identity = person.get("athlete_id")
        if identity:
            key = person["category"].casefold(), identity
            if key in identities:
                raise ValueError(f"В категории «{person['category']}» повторяется ID спортсмена {identity}.")
            identities.add(key)


def check_journal(events, red, blue):
    limits = {"red": (0, 999), "blue": (0, 999), "period": (1, 9), "remaining": (0, 3600)}
    if not isinstance(events, list) or len(events) > 10000:
        raise ValueError("Проверьте журнал счёта.")
    for event in events:
        if not isinstance(event, dict) or any(
                type(event.get(k)) is not int or not low <= event[k] <= high
                for k, (low, high) in limits.items()):
            raise ValueError("Проверьте период, время и баллы в журнале счёта.")
    if events and (events[-1]["red"], events[-1]["blue"]) != (red, blue):
        raise ValueError("Последняя запись журнала не совпадает с итоговым счётом.")


def check_state(state):
    check_entries(state["roster"])
    roster = {}
    for p in state["roster"].values():
        if p["admitted"] and not p.get("absent"):
            roster.setdefault(p["category"], []).append(p["name"])
    grouped = {}
    active = set()
    for m in state["matches"].values():
        if m["status"] not in ("waiting", "active", "completed"):
            raise ValueError()
        if any(type(m[field]) is not int or m[field] < 1 for field in ("version", "mat")):
            raise ValueError()
        if m["status"] == "active":
            if m["mat"] in active:
                raise ValueError()
            active.add(m["mat"])
        if m["red"] == m["blue"] or any(not isinstance(m[k], str) or not m[k] for k in ("red", "blue", "category")):
            raise ValueError()
        if m["status"] == "completed":
            if m["winner"] not in (("red", "blue") if "draws" in state and not m.get("legacy_id") else ("red", "blue", "draw")):
                raise ValueError()
            if any(type(m[k]) is not int or not 0 <= m[k] <= 999 for k in ("red_score", "blue_score")):
                raise ValueError()
            original = m["corrections"][0]["before"] if m.get("corrections") else m
            check_journal(m.get("score_events", []), original["red_score"], original["blue_score"])
            if "draws" in state and any(type(m[k]) is not int for k in ("red_class", "blue_class")):
                raise ValueError()
        grouped.setdefault(m["category"], []).append(m)
    if "draws" not in state:
        return
    if set(grouped) - set(state["draws"]) or (
            not state.get("manual_draw") and set(roster) - set(state["draws"])):
        raise ValueError()
    for category, names in state["draws"].items():
        if not isinstance(names, list) or sorted(names) != sorted(roster.get(category, [])) or len(names) != len(set(names)):
            raise ValueError()
        bouts = grouped.get(category, [])
        if category in state.get("fixed_pools", []):
            pairs = {frozenset((m["red"], m["blue"])) for m in bouts}
            if len(pairs) != len(bouts) or pairs != {frozenset(pair) for pair in combinations(names, 2)}:
                raise ValueError()
            continue
        known = {(m["stage"], m["red"], m["blue"]): m for m in bouts}
        replayed = []
        while True:
            ready = next_pairs(names, replayed)
            if not ready:
                break
            replayed.extend(known[pair] for pair in ready)
            if len(replayed) > len(bouts):
                raise ValueError()
        if len(replayed) != len(bouts):
            raise ValueError()


def migrate_legacy(source, roster, mats):
    """Keep the original payload alongside editable bouts and queue assignments."""
    schedule = {}
    for index, slot in enumerate(source.get("schedule") or [], 1):
        key = slot["category"].strip().casefold(), str(slot["match_id"])
        if key in schedule:
            raise ValueError("Повтор встречи в расписании.")
        schedule[key] = (index, slot)
    people = {(p["category"].casefold(), p["name"].casefold()): p for p in roster.values()}
    draws, matches = {}, {}
    for raw, group in source["categories"].items():
        group_key = raw.strip().casefold()
        for entry in group["participants"]:
            name = (entry.get("name") or " ".join(entry.get(k, "") for k in ("last_name", "first_name"))).strip()
            if name.casefold() == "пропуск":
                continue
            person = people[group_key, name.casefold()]
            person["legacy_fields"] = entry
            if person["admitted"]:
                draws.setdefault(person["category"], []).append(person["name"])
        for bout in group.get("matches", []):
            key = group_key, str(bout["id"])
            index, slot = schedule.pop(key, (len(source.get("schedule") or []) + len(matches) + 1, {}))
            red, blue = [people[group_key, bout[k].strip().casefold()] for k in ("wrestler1", "wrestler2")]
            category = red["category"]
            mat = int(slot.get("mat", bout.get("mat", 1)))
            if mat not in mats:
                raise ValueError(f"Для переноса нужен ковёр № {mat}.")
            if any(slot.get(k, bout[k]) != bout[k] for k in ("wrestler1", "wrestler2")):
                raise ValueError("Состав пары в расписании отличается от сетки.")
            stage = "Круг" if group.get("type", "round_robin") == "round_robin" else str(bout.get("round", "Схватки"))
            m = dict(category=category, red=red["name"], blue=blue["name"], mat=mat,
                     stage=stage, round=bout.get("round", slot.get("round", 1)),
                     time=slot.get("time", bout.get("time", "")), queue_order=index, version=1,
                     status="waiting", legacy_id=bout["id"], seconds=bout.get("seconds", 240))
            if bout.get("completed") or slot.get("status") in ("Завершен", "Завершён"):
                result = bout if bout.get("completed") else slot
                a, b = result["score1"], result["score2"]
                winner = result.get("winner")
                if slot.get("completed_at"):
                    m["completed_at"] = slot["completed_at"]
                if winner in (red["name"], "red", 1):
                    side = "red"
                elif winner in (blue["name"], "blue", 2):
                    side = "blue"
                elif winner is None or winner == "Ничья":
                    side = "draw"
                else:
                    raise ValueError("Не определён победитель завершённой встречи.")
                reason = bout.get("reason") or "Перенос из старой версии"
                won = bout.get("winner_points", int(side != "draw"))
                lost = bout.get("loser_points", 0)
                points = (bout.get("red_class", won if side == "red" else lost),
                          bout.get("blue_class", won if side == "blue" else lost))
                m.update(status="completed", red_score=a, blue_score=b, winner=side, reason=reason,
                         red_class=points[0], blue_class=points[1], result_id=uuid4().hex,
                         score_events=bout.get("score_events", []))
            matches[uuid4().hex] = m
    if schedule:
        raise ValueError("В расписании есть встречи без записи в сетке.")
    result = {"legacy_source": source, "matches": matches}
    if matches and all(m["stage"] == "Круг" for m in matches.values()):
        result.update(draws=draws, fixed_pools=list(draws))
    return result
