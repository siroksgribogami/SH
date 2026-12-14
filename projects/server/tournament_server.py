import argparse
import csv
import hmac
import json
import re
import secrets
import sqlite3
import sys
import webbrowser
from collections import Counter
from contextlib import closing
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path
from threading import Lock
from time import time
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from flask import Flask, abort, jsonify, render_template, request, send_file, url_for
from werkzeug.exceptions import HTTPException

from projects.server.integrity import check_entries, check_journal, check_state, migrate_legacy
from projects.server.recovery import Snapshots, read_copy, persistent_keys
from projects.shared.grappling import CATALOGS, CATEGORIES, next_pairs, ranking, result_reasons, validate_result
from projects.shared.scheduling import create_bracket, generate_schedule, get_local_ip


def optional_number(value, maximum, integer=False):
    if value is None or value == "":
        return None
    try:
        number = (int if integer else float)(str(value).replace(",", "."))
    except ValueError:
        number = None
    if number is None or not 0 < number <= maximum:
        raise ValueError("Проверьте возраст и вес.")
    return number


def application_rows(rows, catalog):
    headers = [str(cell or "").strip().casefold() for cell in rows[0]]
    required = {"фамилия", "имя", "дата рождения", "дисциплина", "пол", "тэг", "вес"}
    if not required.issubset(headers):
        return None
    normalized = [("name", "category", "club", "age", "weight", "weight_group",
                   "birth_year", "discipline", "sex", "registered_weight", "source_id", "review")]
    for line, row in enumerate(rows[1:], 2):
        if not any(value is not None and str(value).strip() for value in row):
            continue
        values = {k: str(v).strip() if v is not None else "" for k, v in zip(headers, row)}
        try:
            birth = datetime.strptime(values["дата рождения"].split()[0], "%d.%m.%Y" if "." in values["дата рождения"] else "%Y-%m-%d")
            event = datetime.strptime(values["тэг"], "%d-%m-%Y")
            age = event.year - birth.year
            weight = optional_number(values["вес"], 500)
            discipline = {"грэпплинг": "Грэпплинг", "грэпплинг-ги": "Грэпплинг-ги"}[values["дисциплина"].casefold()]
            sex = {"мужской": "М", "женский": "Ж"}[values["пол"].casefold()]
            if not values["фамилия"] or not values["имя"] or not 1 <= age <= 120 or weight is None:
                raise ValueError()
        except (ValueError, KeyError, IndexError) as error:
            raise ValueError(f"Строка {line}: проверьте ФИО, даты, дисциплину, пол и заявленный вес.") from error
        rule = next((rule for rule in catalog.values() if rule["discipline"] == discipline and
                     rule["sex"] == sex and rule["young"] <= age <= rule["old"] and
                     rule["low"] < weight <= (rule["high"] or 200)), None)
        name = " ".join(values.get(k, "") for k in ("фамилия", "имя", "отчество")).strip()
        normalized.append((name, rule["category"] if rule else "Требуется назначить категорию",
                           values.get("клуб"), age, None, rule["weight"] if rule else "",
                           birth.year, discipline, sex, weight, values.get("id"),
                           "" if rule else "Заявленный вес или возраст вне справочника"))
    return normalized


ROSTER_FIELDS = ("name", "category", "club", "age", "weight", "weight_group", "birth_year",
                 "discipline", "sex", "registered_weight", "source_id", "review", "athlete_id", "absent", "merged_from", "merged_into", "checked_at")


def import_roster(file, profile="standard"):
    metadata = {}

    if file.filename.lower().endswith(".json"):
        source = json.load(file.stream)
        if not isinstance(source, dict):
            raise ValueError("Проверьте структуру JSON.")
        if source.get("format") == "istok-roster":
            if source.get("version") != 1 or not isinstance(source.get("participants"), list):
                raise ValueError("Ожидается список участников JSON версии 1.")
            if not isinstance(source.get("profile"), str) or source["profile"] not in CATALOGS or not isinstance(source.get("name"), str):
                raise ValueError("Проверьте название и профиль в JSON.")
            metadata = {"name": source["name"].strip(), "profile": source["profile"]}
            rows = [ROSTER_FIELDS]
            for person in source["participants"]:
                if not isinstance(person, dict):
                    raise ValueError("Запись участника JSON должна быть объектом.")
                rows.append(tuple(person.get(key) for key in ROSTER_FIELDS))
        else:
            if not isinstance(source.get("categories"), dict):
                raise ValueError("В JSON турнира отсутствуют категории.")
            metadata["legacy"] = source
            metadata["name"] = str(source.get("name") or "").strip() or Path(file.filename).stem
            rows = [ROSTER_FIELDS]
            for category, group in source["categories"].items():
                if not isinstance(group, dict) or not isinstance(group.get("participants"), list):
                    raise ValueError(f"В категории «{category}» отсутствует список участников.")
                for person in group["participants"]:
                    if not isinstance(person, dict):
                        raise ValueError(f"Проверьте участников категории «{category}».")
                    name = str(person.get("name") or " ".join(
                        str(person.get(key) or "").strip() for key in ("last_name", "first_name"))).strip()
                    if name.casefold() != "пропуск":
                        fields = {**person, "category": category, "name": name}
                        rows.append(tuple(fields.get(key) for key in ROSTER_FIELDS))
    elif file.filename.lower().endswith(".xlsx"):
        from openpyxl import load_workbook

        from zipfile import BadZipFile
        from openpyxl.utils.exceptions import InvalidFileException

        try:
            workbook = load_workbook(BytesIO(file.read()), read_only=True, data_only=True)
            try:
                rows = list(workbook.active.values)
            finally:
                workbook.close()
        except (BadZipFile, InvalidFileException, KeyError, OSError, ParseError) as error:
            raise ValueError("Не удалось прочитать книгу XLSX.") from error
    elif file.filename.lower().endswith(".csv"):
        raw = file.read()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("cp1251")
        first_line = content.splitlines()[0] if content.splitlines() else ""
        rows = list(csv.reader(StringIO(content), delimiter=";" if ";" in first_line else ","))
    else:
        raise ValueError("Выберите CSV, XLSX или JSON.")

    roster = {}
    aliases = {"имя": "name", "фио": "name", "категория": "category", "клуб": "club",
               "возраст": "age", "вес": "weight", "весовая категория": "weight_group"}
    if not rows:
        raise ValueError("Файл пуст.")
    is_application = application_rows(rows, CATALOGS[profile])
    if is_application is not None:
        rows = is_application
    headers = [str(value or "").strip().lower() for value in rows[0]]
    headers = [aliases.get(value, value) for value in headers]
    if not {"name", "category"}.issubset(headers):
        raise ValueError("Нужны колонки name и category или ФИО и Категория.")
    categories = {name.casefold(): name for name in CATALOGS[metadata.get("profile", profile)]}
    seen = set()
    for line, row in enumerate(rows[1:], 2):
        if not any(value is not None and str(value).strip() for value in row):
            continue
        fields = {key: str(value if value is not None else "").strip() for key, value in zip(headers, row)}
        name, category = fields.get("name"), fields.get("category")
        if not name or not category or name.upper() == "ПРОПУСК":
            raise ValueError(f"Строка {line}: проверьте ФИО и категорию.")
        category = categories.setdefault(category.casefold(), category)
        key = (category.casefold(), name.casefold())
        if key in seen:
            raise ValueError(f"Строка {line}: повтор ФИО в категории.")
        seen.add(key)
        try:
            age = optional_number(fields.get("age"), 120, integer=True)
            weight = optional_number(fields.get("weight"), 500)
            registered_weight = optional_number(fields.get("registered_weight"), 500)
        except ValueError as error:
            raise ValueError(f"Строка {line}: {error}") from error
        roster[uuid4().hex] = {"name": name, "category": category, "club": fields.get("club", ""),
                               "admitted": False, "weight": weight, "age": age,
                               "weight_group": fields.get("weight_group", "")}
        person = roster[next(reversed(roster))]
        if fields.get("birth_year"):
            person["birth_year"] = optional_number(fields["birth_year"], 9999, integer=True)
        if registered_weight is not None:
            person["registered_weight"] = registered_weight
        absent = fields.get("absent", "").casefold()
        if absent not in ("", "false", "true", "0", "1"):
            raise ValueError(f"Строка {line}: проверьте отметку о неявке.")
        if absent in ("true", "1"):
            person["absent"] = True
        for field in ("discipline", "sex", "source_id", "review", "athlete_id", "merged_from", "merged_into", "checked_at"):
            if fields.get(field):
                person[field] = fields[field]
    if not roster:
        raise ValueError("В файле нет заявок.")
    check_entries(roster)
    return roster, metadata


def category_matrix(roster, catalog=CATEGORIES):
    groups = {}
    for person in roster.values():
        if person.get("absent"):
            continue
        category = person["category"]
        if category in catalog:
            rule = catalog[category]
            cell = groups.setdefault(category, dict(age=rule["age"], weight=rule["weight"],
                category=category, total=0, admitted=0))
            cell["total"] += 1
            cell["admitted"] += int(person["admitted"])
            continue
        age_match = re.search(r"\b(\d{1,2}(?:\s*[-–]\s*\d{1,2})?)\s*(?:лет|год(?:а)?)\b", category, re.I)
        weight_match = re.search(r"([+−-]?\d+(?:[.,]\d+)?)\s*кг\b", category, re.I)
        age = (age_match[1].replace("–", "-").replace(" ", "") if age_match
               else str(person.get("age") or "—"))
        weight = person.get("weight_group") or (f"{weight_match[1]} кг" if weight_match else "—")
        key = (age, weight, category)
        cell = groups.setdefault(key, {"age": age, "weight": weight, "category": category, "total": 0, "admitted": 0})
        cell["total"] += 1
        cell["admitted"] += int(person["admitted"])
    return list(groups.values())


def create_matches(roster, mats, start, duration):
    grouped = {}
    for person in roster.values():
        if person["admitted"]:
            grouped.setdefault(person["category"], []).append(person)
    if any(len(people) > 5 for people in grouped.values()):
        raise ValueError("Пилот поддерживает круговую систему до 5 допущенных в категории.")
    categories = {name: create_bracket(people, name, "round_robin") for name, people in grouped.items()}
    schedule = generate_schedule({"categories": categories}, start, duration, mats)
    if not schedule:
        raise ValueError("Для жеребьёвки допустите хотя бы двух участников одной категории.")
    if max(Counter(row["mat"] for row in schedule).values()) * duration > 1440:
        raise ValueError("Расписание превышает сутки. Сократите слот или добавьте ковры.")
    return {uuid4().hex: {"category": row["category"], "red": row["wrestler1"],
                         "blue": row["wrestler2"], "time": row["time"], "mat": row["mat"],
                         "round": row["round"], "status": "waiting", "version": 1}
            for row in schedule}


def match_order(match):
    if "queue_order" in match:
        return match["queue_order"]
    if "minute" in match:
        return match["minute"]
    hour, _, minute = (match.get("time") or "00:00").partition(":")
    return int(hour) * 60 + int(minute)


def match_position(matches, match_id, mat):
    ordered = sorted((key for key, match in matches.items() if match["mat"] == mat),
                     key=lambda key: match_order(matches[key]))
    return ordered.index(match_id) + 1


def reasons_for(state, category):
    profile = state.get("profile", "standard")
    return result_reasons(profile if category in CATALOGS[profile] else "standard", category)


def included_in_draw(person, catalog):
    if person.get("absent"):
        return False
    category = person["category"]
    return category in catalog or (
        category != "Требуется назначить категорию" and not person.get("review"))


def bind_competitors(state):
    by_entry = {}
    counts = Counter()
    for entry, person in state["roster"].items():
        name = person["name"].casefold()
        counts[name] += 1
        by_entry[person["category"], name] = (entry, person)
    for match in state["matches"].values():
        for side in ("red", "blue"):
            name = match[side].casefold()
            entry, person = by_entry.get((match["category"], name), (None, {}))
            explicit = person.get("athlete_id")
            match.pop(side + "_id", None)
            if explicit:
                match[side + "_id"] = "athlete:" + explicit
            elif entry and counts[name] == 1:
                match[side + "_id"] = "entry:" + entry


def same_competitor(first, second):
    for left in ("red", "blue"):
        for right in ("red", "blue"):
            a, b = first.get(left + "_id"), second.get(right + "_id")
            if a and b:
                if a == b:
                    return True
            elif first[left].casefold() == second[right].casefold():
                return True
    return False


def advance(state, category, mats):
    profile = state.get("profile", "standard")
    rule = CATALOGS[profile].get(category)
    matches = state["matches"]
    played = [match for match in matches.values() if match["category"] == category]
    waiting = dict.fromkeys(mats, 0)
    for match in matches.values():
        if match["mat"] in waiting and match["status"] != "completed":
            waiting[match["mat"]] += 1
    order = max((match_order(match) for match in matches.values()), default=0)
    seconds = rule["seconds"] if rule else 240
    previous_mat = played[-1]["mat"] if played else None
    mat = previous_mat if previous_mat in waiting else min(waiting, key=waiting.get)
    for stage, red, blue in next_pairs(state["draws"][category], played):
        order += 1
        matches[uuid4().hex] = dict(category=category, red=red, blue=blue, mat=mat,
            stage=stage, round=stage, queue_order=order, seconds=seconds,
            reasons=list(reasons_for(state, category)),
            extra_seconds=120 if rule and profile == "siberia-2026" and seconds >= 240 else 60,
            status="waiting", version=1)


def create_app(database, admin_key, mat_keys):
    if not admin_key or not mat_keys or len(set([admin_key, *mat_keys.values()])) != len(mat_keys) + 1:
        raise ValueError("У секретариата и каждого ковра должны быть разные непустые ключи.")
    if any(not key or not key.isascii() for key in [admin_key, *mat_keys.values()]):
        raise ValueError("Ключи должны состоять из символов ASCII.")
    if sorted(mat_keys) != list(range(1, len(mat_keys) + 1)):
        raise ValueError("Ковры нумеруются подряд с единицы.")
    app = Flask(__name__, template_folder="tournament_web", static_folder="tournament_web/static")
    app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
    snapshots = Snapshots(database)
    seen = {}
    live = {}
    live_path = Path(database).with_suffix(".display.json")
    if live_path.exists():
        try:
            live = {int(k): dict(v, updated=0) for k, v in json.loads(live_path.read_text("utf8")).items()}
        except (ValueError, TypeError, OSError, AttributeError):
            live = {}
    live_lock = Lock()
    empty = {"name": "", "revision": 0, "roster": {}, "matches": {}, "operations": {}}
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS tournament (id INTEGER PRIMARY KEY, state TEXT NOT NULL)")
        connection.execute("INSERT OR IGNORE INTO tournament VALUES (1, ?)", (json.dumps(empty),))

    @app.before_request
    def before_important_change():
        if request.method == "POST" and request.path.endswith(("/archive", "/correct")):
            authorize(admin_key)
            snapshots.save(required=True)

    @app.after_request
    def snapshot_changes(response):
        if request.method == "POST" and response.status_code < 300 and not request.path.endswith(("/live", "/preview")):
            snapshots.save()
        return response

    def transact(change=None):
        with closing(sqlite3.connect(database, timeout=5)) as connection, connection:
            if change:
                connection.execute("BEGIN IMMEDIATE")
            state = json.loads(connection.execute("SELECT state FROM tournament WHERE id = 1").fetchone()[0])
            catalog = CATALOGS[state.get("profile", "standard")]
            for person in state["roster"].values():
                person["admitted"] = included_in_draw(person, catalog)
            bind_competitors(state)
            if not change:
                return state
            reserved = {k: m.copy() for k, m in state["matches"].items() if m.get("reserved")}
            result = change(state)
            check_entries(state["roster"])
            for key, before in reserved.items():
                current = state["matches"].get(key)
                if current != before and not (current and current["status"] == "active" and
                                              current.get("reserved") is None):
                    abort(409, "Схватка закреплена за пультом. Завершите резерв на ковре.")
            connection.execute("UPDATE tournament SET state = ? WHERE id = 1", (json.dumps(state),))
            return result

    def rebuild_waiting_categories(state, categories):
        if "draws" not in state:
            return
        state["matches"] = {key: match for key, match in state["matches"].items()
                            if match["category"] not in categories}
        for category in sorted(categories):
            names = [person["name"] for person in state["roster"].values()
                     if person["admitted"] and person["category"] == category]
            secrets.SystemRandom().shuffle(names)
            state["draws"][category] = names
            advance(state, category, mat_keys)

    def authorize(key):
        candidate = request.headers.get("Authorization", "").encode()
        if not key or not hmac.compare_digest(candidate, f"Bearer {key}".encode()):
            abort(401, "Проверьте ключ доступа.")

    def validate_version(match, data):
        if type(data.get("version")) is not int or data["version"] != match["version"]:
            abort(409, "Назначение изменилось. Обновите очередь.")

    def payload():
        data = request.get_json()
        if not isinstance(data, dict):
            raise ValueError("Ожидается объект JSON.")
        return data

    def public_state(state, detailed=False):
        matches = []
        positions = {}
        for match_id, match in sorted(state["matches"].items(), key=lambda item: match_order(item[1])):
            mat = match["mat"]
            positions[mat] = positions.get(mat, 0) + 1
            visible = {k: v for k, v in match.items() if k != "reserved"} if detailed else {k: v for k, v in match.items()
                if k not in ("red_id", "blue_id", "corrections", "score_events", "reserved")}
            matches.append({"id": match_id, "locked": bool(match.get("reserved")), **visible, "position": positions[mat]})
        places = {}
        for category, names in state.get("draws", {}).items():
            bouts = [m for m in matches if m["category"] == category]
            if not bouts or any(m["status"] != "completed" for m in bouts):
                continue
            if len(names) < 6 or category in state.get("fixed_pools", []):
                places[category] = list(enumerate(ranking(names, bouts), 1))
            else:
                final = next((m for m in bouts if m["stage"] == "Финал"), None)
                if final:
                    gold = final[final["winner"]]
                    silver = final["blue"] if final["winner"] == "red" else final["red"]
                    podium = [(1, gold), (2, silver)]
                    if len(names) < 8:
                        bronze = next(m for m in bouts if m["stage"] == "За бронзу")
                        podium.append((3, bronze[bronze["winner"]]))
                    else:
                        for finalist in (gold, silver):
                            lost = {m["blue"] if m["red"] == finalist else m["red"] for m in bouts
                                    if m["stage"].startswith("1/") and m[m["winner"]] == finalist}
                            for m in bouts:
                                if m["stage"].startswith("Утешение"):
                                    lost.discard(m["blue"] if m["winner"] == "red" else m["red"])
                            podium.extend((3, name) for name in sorted(lost))
                    places[category] = podium
        return {"name": state["name"], "revision": state["revision"], "matches": matches, "places": places,
                "mats": sorted(set(mat_keys) | set(positions))}

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(ValueError)
    def bad_input(error):
        return jsonify(error=str(error)), 400

    @app.get("/")
    @app.get("/admin")
    def admin_page():
        return render_template("index.html", mode="admin")

    @app.get("/schedule")
    def schedule_page():
        return render_template("index.html", mode="schedule")

    @app.get("/schedule/qr.svg")
    def schedule_qr():
        from qrcode import make
        from qrcode.image.svg import SvgPathImage

        image = make(url_for("schedule_page", _external=True), image_factory=SvgPathImage)
        return send_file(BytesIO(image.to_string()), mimetype="image/svg+xml", max_age=0)

    @app.get("/display/mats/<int:mat>")
    def display_page(mat):
        if mat not in mat_keys:
            abort(404, "Ковёр отсутствует.")
        return render_template("display.html", mat=mat)

    @app.get("/api/schedule")
    def schedule():
        return jsonify(public_state(transact()))

    @app.get("/schedule/timetable.pdf")
    def timetable_pdf():
        from projects.server.timetable import timetable
        return send_file(timetable(public_state(transact())), mimetype="application/pdf",
                         as_attachment=True, download_name="Расписание по коврам.pdf", max_age=0)

    @app.get("/api/display/mats/<int:mat>")
    def display_state(mat):
        if mat not in mat_keys:
            abort(404, "Ковёр отсутствует.")
        matches = transact()["matches"]
        active = next(((key, match) for key, match in matches.items()
                       if match["mat"] == mat and match["status"] == "active"), None)
        if not active:
            return jsonify(match=None, live=None)
        match_id, match = active
        with live_lock:
            update = live.get(mat)
        if update and update["id"] != match_id:
            update = None
        return jsonify(match={**{k: v for k, v in match.items() if k not in ("red_id", "blue_id")}, "position": match_position(matches, match_id, mat)}, live=update, stale=bool(update and time() - update["updated"] > 8))

    @app.post("/api/mats/<int:mat>/live")
    def live_update(mat):
        authorize(mat_keys.get(mat))
        data = payload()
        match_id = data.get("id")
        if not isinstance(match_id, str):
            raise ValueError("Требуется идентификатор схватки.")
        match = transact()["matches"].get(match_id)
        if not match or match["mat"] != mat or match["status"] != "active":
            abort(409, "Схватка уже закрыта или недоступна.")
        limits = {"red_score": (0, 999), "blue_score": (0, 999), "period": (1, 9), "remaining": (0, 3600)}
        for field, (minimum, maximum) in limits.items():
            value = data.get(field)
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError("Проверьте состояние табло.")
        markers = {field: data.get(field, 0) for field in ("red_passivity", "blue_passivity")}
        running = data.get("running", False)
        if any(type(value) is not int or not 0 <= value <= 3 for value in markers.values()) or type(running) is not bool:
            raise ValueError("Проверьте состояние табло.")
        with live_lock:
            seen[mat] = time()
            live[mat] = {"id": match_id, "updated": time(), "running": running, **markers,
                         **{field: data[field] for field in limits}}
            try:
                temporary = live_path.with_suffix(".tmp")
                temporary.write_text(json.dumps(live), encoding="utf8")
                temporary.replace(live_path)
            except OSError:
                app.logger.warning("Не удалось сохранить состояние экрана")
        return jsonify(ok=True)

    @app.get("/api/admin")
    def admin_state():
        authorize(admin_key)
        state = transact()
        profile = state.get("profile", "standard")
        catalog = CATALOGS[profile]
        with live_lock:
            connected = {mat: time() - seen.get(mat, 0) < 10 for mat in mat_keys}
        return jsonify(connected=connected, backup_status=snapshots.status, has_original="legacy_source" in state, **public_state(state, detailed=True), roster=state["roster"], assignable_mats=sorted(mat_keys), profile=profile,
                       matrix=category_matrix(state["roster"], catalog), catalog=list(catalog.values()), published="draws" in state, legacy=bool(state["matches"]) and "draws" not in state)

    @app.get("/api/admin/rounds.pdf")
    @app.get("/api/admin/rounds.docx")
    def rounds_report():
        from projects.server.timetable import round_sheets
        authorize(admin_key)
        source = request.args.get("archive")
        if source:
            if not source.isdecimal() or len(source) > 16:
                abort(400, "Проверьте номер архивного турнира.")
            with closing(sqlite3.connect(database)) as conn:
                row = conn.execute("SELECT state FROM tournament WHERE id=? AND id>1", (int(source),)).fetchone()
            if not row:
                abort(404, "Турнир отсутствует в архиве.")
            state = json.loads(row[0])
        else:
            state = transact()
        snapshot = public_state(state)
        if request.path.endswith(".docx"):
            from projects.server.round_form import blank_rounds
            document = blank_rounds(state, snapshot["matches"], request.args.get("category"))
            return send_file(document, as_attachment=True, download_name="Сетки по кругам.docx",
                             mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                             max_age=0)
        pdf = round_sheets(state, snapshot["matches"], request.args.get("category"), snapshot["places"])
        return send_file(pdf, mimetype="application/pdf", as_attachment=True,
                         download_name="Сетки по кругам.pdf", max_age=0)

    @app.get("/api/admin/archive")
    def archive_list():
        authorize(admin_key)
        with closing(sqlite3.connect(database)) as conn:
            return jsonify([{"id": key, "name": json.loads(raw)["name"]} for key, raw in
                            conn.execute("SELECT id,state FROM tournament WHERE id>1 ORDER BY id DESC")])

    @app.get("/api/admin/archive/<int:key>")
    def archive_read(key):
        authorize(admin_key)
        with closing(sqlite3.connect(database)) as conn:
            row = conn.execute("SELECT state FROM tournament WHERE id=? AND id>1", (key,)).fetchone()
        if not row:
            abort(404)
        saved = json.loads(row[0])
        return jsonify(**public_state(saved, detailed=True), roster=saved["roster"], has_original="legacy_source" in saved)

    @app.post("/api/admin/archive")
    def archive_current():
        authorize(admin_key)
        revision = payload().get("revision")
        with closing(sqlite3.connect(database)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            raw = conn.execute("SELECT state FROM tournament WHERE id=1").fetchone()[0]
            state = json.loads(raw)
            if revision != state["revision"] or not state["matches"] or any(
                    m["status"] != "completed" for m in state["matches"].values()):
                abort(409, "Архивирование доступно после завершения всех схваток.")
            conn.execute("INSERT INTO tournament(state) VALUES (?)", (raw,))
            conn.execute("UPDATE tournament SET state=? WHERE id=1",
                         (json.dumps({**empty, "revision": revision + 1}),))
        return jsonify(ok=True)

    @app.get("/api/admin/backup")
    def backup():
        from tempfile import TemporaryDirectory
        authorize(admin_key)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "tournament.sqlite3"
            with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(path)) as target:
                source.backup(target)
            contents = BytesIO(path.read_bytes())
        return send_file(contents, as_attachment=True, download_name="tournament-backup.sqlite3",
                         mimetype="application/octet-stream")

    def validate_copy(state):
        check_state(state)
        category_matrix(state["roster"], CATALOGS[state.get("profile", "standard")])
        public_state(state)

    @app.post("/api/admin/backup/preview")
    def preview_backup():
        authorize(admin_key)
        request.max_content_length = 128 * 1024 * 1024
        records = read_copy(request.files["file"], validate_copy)
        state = records[1]
        matches = list(state["matches"].values())
        return jsonify(name=state["name"], people=len(state["roster"]),
            completed=sum(m["status"] == "completed" for m in matches),
            active=[f"Ковёр {m['mat']}: {m['red']} — {m['blue']}" for m in matches if m["status"] == "active"],
            archived=len(records) - 1)

    @app.post("/api/admin/restore")
    def restore():
        authorize(admin_key)
        request.max_content_length = 128 * 1024 * 1024
        records = read_copy(request.files["file"], validate_copy)
        restored = records[1]
        if any(m["mat"] not in mat_keys for m in restored["matches"].values()):
            raise ValueError("Настройте все ковры из копии перед восстановлением.")
        with closing(sqlite3.connect(database)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            current = json.loads(conn.execute("SELECT state FROM tournament WHERE id=1").fetchone()[0])
            if str(current["revision"]) != request.form.get("revision"):
                abort(409, "Турнир изменился. Проверьте копию повторно.")
            if any(m.get("reserved") or m["status"] == "active" for m in current["matches"].values()):
                abort(409, "Завершите активные и зарезервированные встречи перед заменой базы.")
            snapshots.save(required=True)
            restored["revision"] = max(current["revision"], restored["revision"]) + 1
            conn.execute("DELETE FROM tournament")
            conn.executemany("INSERT INTO tournament VALUES (?,?)",
                             [(key, json.dumps(value)) for key, value in records.items()])
        with live_lock:
            live.clear()
            live_path.unlink(missing_ok=True)
        return jsonify(ok=True)

    @app.get("/api/admin/results.csv")
    def export_results():
        authorize(admin_key)
        output = StringIO()
        writer = csv.writer(output, delimiter=";")
        writer.writerow(("Категория", "Ковёр", "Красный", "Синий", "Счёт красного", "Счёт синего", "Исход", "Основание"))
        for match in transact()["matches"].values():
            if match["status"] == "completed":
                winner = {"red": match["red"], "blue": match["blue"], "draw": "Ничья"}[match["winner"]]
                fields = [match["category"], match["mat"], match["red"], match["blue"],
                          match["red_score"], match["blue_score"], winner, match["reason"]]
                writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(
                    ("=", "+", "-", "@")) else value for value in fields])
        return send_file(BytesIO(output.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                         as_attachment=True, download_name="results.csv", max_age=0)

    @app.get("/api/admin/original.json")
    def original_tournament():
        authorize(admin_key)
        archive = request.args.get("archive")
        if archive:
            with closing(sqlite3.connect(database)) as conn:
                row = conn.execute("SELECT state FROM tournament WHERE id=? AND id>1", (archive,)).fetchone()
            if not row:
                abort(404)
            source = json.loads(row[0]).get("legacy_source")
        else:
            source = transact().get("legacy_source")
        if source is None:
            abort(404, "Для этого турнира нет исходного JSON.")
        return jsonify(source)

    @app.get("/api/admin/roster.json")
    def export_roster():
        authorize(admin_key)
        state = transact()
        data = {"format": "istok-roster", "version": 1, "name": state["name"],
                "profile": state.get("profile", "standard"),
                "participants": [{key: person[key] for key in ROSTER_FIELDS if key in person}
                                 for person in state["roster"].values()]}
        return send_file(BytesIO(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")),
                         as_attachment=True, download_name="shark-roster.json",
                         mimetype="application/json", max_age=0)

    @app.post("/api/admin/import")
    def import_file():
        authorize(admin_key)
        file = request.files.get("file")
        name = request.form.get("name", "").strip()
        if not file:
            raise ValueError("Выберите файл заявок.")
        profile = request.form.get("profile", "standard")
        if profile not in CATALOGS:
            raise ValueError("Выберите профиль турнира.")
        try:
            roster, metadata = import_roster(file, profile)
        except (UnicodeDecodeError, csv.Error, AttributeError, TypeError, OverflowError) as error:
            raise ValueError("Не удалось прочитать файл заявок.") from error
        name = name or metadata.get("name", "")
        profile = metadata.get("profile", profile)
        if not name:
            raise ValueError("Укажите название турнира.")

        for person in roster.values():
            person["admitted"] = included_in_draw(person, CATALOGS[profile])
        migrated = {}
        if "legacy" in metadata:
            try:
                migrated = migrate_legacy(metadata["legacy"], roster, mat_keys)
                validate_copy({**empty, **migrated, "profile": profile, "roster": roster})
            except (TypeError, KeyError, IndexError, AttributeError, OverflowError) as error:
                raise ValueError("Не удалось сопоставить состав, сетку и расписание старого турнира.") from error
        with closing(sqlite3.connect(database, timeout=5)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            raw = conn.execute("SELECT state FROM tournament WHERE id=1").fetchone()[0]
            state = json.loads(raw)
            if state["roster"] or state["matches"]:
                if request.form.get("replace_revision") != str(state["revision"]):
                    abort(409, "Текущий турнир изменился. Обновите страницу и подтвердите замену ещё раз.")
                if any(match["status"] == "active" or match.get("reserved") for match in state["matches"].values()):
                    abort(409, "Завершите схватки, которые сейчас идут на коврах, перед загрузкой другого турнира.")
                snapshots.save(required=True)
                conn.execute("INSERT INTO tournament(state) VALUES (?)", (raw,))
            next_state = {**empty, **migrated, "name": name, "roster": roster, "profile": profile,
                          "revision": state["revision"] + 1}
            conn.execute("UPDATE tournament SET state=? WHERE id=1", (json.dumps(next_state),))
        return jsonify(count=len(roster), matches=len(migrated.get("matches", {}))), 201

    @app.post("/api/admin/roster/<person_id>")
    def update_participant(person_id):
        authorize(admin_key)
        data = payload()
        category = data.get("category")
        weight = data.get("weight")
        age = data.get("age")
        weight_group = data.get("weight_group", "")
        if not isinstance(category, str) or not category.strip():
            raise ValueError("Проверьте категорию.")
        if weight is not None and (type(weight) not in (int, float) or not 0 < weight <= 500):
            raise ValueError("Проверьте фактический вес.")
        absent = data.get("absent", False)
        if type(absent) is not bool:
            raise ValueError("Проверьте отметку о неявке.")
        if (age is not None and (type(age) is not int or not 1 <= age <= 120)) or not isinstance(weight_group, str):
            raise ValueError("Проверьте возраст и весовую группу.")

        def save(state):
            person = state["roster"].get(person_id)
            if not person:
                abort(404, "Заявка отсутствует.")
            target = next((p["category"] for k, p in state["roster"].items()
                           if k != person_id and p["category"].casefold() == category.strip().casefold()), category.strip())
            affected = {person["category"], target}
            if affected.intersection(state.get("fixed_pools", [])) and (
                    target != person["category"] or absent != bool(person.get("absent"))):
                abort(409, "Состав перенесённой сетки зафиксирован.")
            published = "draws" in state
            if (state["matches"] and not published) or (published and any(
                    m["status"] != "waiting" and m["category"] in affected for m in state["matches"].values())):
                abort(409, "В категории уже шли схватки. Состав зафиксирован.")
            if any(key != person_id and other["name"].casefold() == person["name"].casefold()
                   and other["category"].casefold() == target.casefold()
                   for key, other in state["roster"].items()):
                abort(409, "Спортсмен уже заявлен в эту категорию.")
            if data.get("revision", state["revision"]) != state["revision"]:
                abort(409, "Список изменился. Обновите страницу.")
            if "athlete_id" in data:
                identity = data["athlete_id"]
                if not isinstance(identity, str) or len(identity) > 100:
                    raise ValueError("Проверьте ID спортсмена.")
                person["athlete_id"] = identity.strip()
            moved = target != person["category"]
            attendance_changed = absent != bool(person.get("absent"))
            catalog = CATALOGS[state.get("profile", "standard")]
            rule = catalog.get(target)
            if moved:
                person.pop("merged_into", None)
                person.pop("merged_from", None)
            person.update(category=target, absent=absent, weight=weight,
                          checked_at=datetime.now().isoformat(timespec="seconds"))
            if "age" in data:
                person["age"] = age
            if rule:
                person["weight_group"] = rule["weight"]
            elif "weight_group" in data:
                person["weight_group"] = weight_group.strip()
            person["admitted"] = included_in_draw(person, catalog)
            state["revision"] += 1
            if moved or attendance_changed:
                rebuild_waiting_categories(state, affected)
            return person

        return jsonify(transact(save))

    @app.post("/api/admin/draw")
    def draw():
        authorize(admin_key)
        def save(state):
            if state["matches"] or "draws" in state:
                abort(409, "Расписание уже опубликовано.")
            check_entries(state["roster"])
            groups = {}
            catalog = CATALOGS[state.get("profile", "standard")]
            for person in state["roster"].values():
                if person["admitted"]:
                    category = person["category"]
                    groups.setdefault(category, []).append(person["name"])
            if not any(len(names) >= 2 for names in groups.values()):
                raise ValueError("Нужны как минимум два участника одной категории.")
            state["draws"] = groups
            for category, names in sorted(groups.items(), key=lambda item: catalog.get(item[0], {}).get("young", 0)):
                secrets.SystemRandom().shuffle(names)
                advance(state, category, mat_keys)
            state["revision"] += 1
            return public_state(state)

        return jsonify(transact(save))

    @app.post("/api/admin/roster/merge")
    def merge_roster():
        authorize(admin_key)
        data = payload()
        source, target = data.get("source"), data.get("target")
        if not all(isinstance(value, str) and value for value in (source, target)) or source == target:
            raise ValueError("Выберите две разные категории.")

        def save(state):
            if data.get("revision") != state["revision"]:
                abort(409, "Список изменился. Повторите перенос.")
            if "draws" in state or state["matches"]:
                abort(409, "Объединение категорий доступно до публикации расписания.")
            catalog = CATALOGS[state.get("profile", "standard")]
            origin, destination = catalog.get(source), catalog.get(target)
            if not origin or not destination or any(origin[key] != destination[key] for key in ("sex", "discipline")):
                raise ValueError("Для объединения выберите категории одного пола и дисциплины.")
            people = [p for p in state["roster"].values() if p["category"] == source and not p.get("absent")]
            existing = {p["name"].casefold() for p in state["roster"].values() if p["category"] == target}
            if any(p["name"].casefold() in existing for p in people):
                abort(409, "В целевой категории уже есть участник с таким ФИО.")
            if not people:
                raise ValueError("В исходной категории нет участников для переноса.")
            for person in people:
                original = person.get("merged_from", source) if person.get("merged_into") == source else source
                person.update(category=target, weight_group=destination["weight"], admitted=True, checked_at=None,
                              merged_from=original, merged_into=target)
            state["revision"] += 1
            return {"count": len(people)}

        return jsonify(transact(save))

    @app.post("/api/admin/roster/exchange")
    def exchange_roster():
        authorize(admin_key)
        data = payload()
        first_id, second_id = data.get("first"), data.get("second")
        if not all(isinstance(value, str) for value in (first_id, second_id)) or first_id == second_id:
            raise ValueError("Выберите двух разных участников.")

        def save(state):
            if state["matches"]:
                abort(409, "Обмен категориями доступен до публикации расписания.")
            if type(data.get("revision")) is not int or data["revision"] != state["revision"]:
                abort(409, "Список заявок изменился. Обновите список и повторите обмен.")
            roster = state["roster"]
            first, second = roster.get(first_id), roster.get(second_id)
            if first is None or second is None:
                abort(404, "Заявка отсутствует.")
            if first["category"].casefold() == second["category"].casefold():
                raise ValueError("Выберите участников из разных категорий.")
            assignments = [(first, second["category"], second.get("weight_group", "")),
                           (second, first["category"], first.get("weight_group", ""))]
            for person, category, weight_group in assignments:
                if any(key not in (first_id, second_id) and other["name"].casefold() == person["name"].casefold()
                       and other["category"].casefold() == category.casefold() for key, other in roster.items()):
                    abort(409, "После обмена в категории появится повтор ФИО.")
                person.update(category=category, weight_group=weight_group, checked_at=None)
                person["admitted"] = included_in_draw(person, CATALOGS[state.get("profile", "standard")])
            state["revision"] += 1
            return {"ok": True}

        return jsonify(transact(save))

    @app.post("/api/admin/matches/<match_id>/move")
    def move(match_id):
        authorize(admin_key)
        data = payload()
        target = data.get("mat")
        position = data.get("position")
        if type(target) is not int or target not in mat_keys or type(position) is not int or position < 1:
            raise ValueError("Укажите ковёр и номер в очереди.")

        def save(state):
            matches = state["matches"]
            match = matches.get(match_id)
            if not match:
                abort(404, "Схватка отсутствует.")
            validate_version(match, data)
            if data.get("revision") != state["revision"]:
                abort(409, "Очередь изменилась. Обновите расписание и повторите перенос.")
            if match["status"] != "waiting":
                abort(409, "Перенос доступен для ожидающей схватки.")
            ordered = sorted((item for key, item in matches.items() if key != match_id and item["mat"] == target),
                             key=match_order)
            if position > len(ordered) + 1:
                raise ValueError(f"Допустимый номер в очереди: от 1 до {len(ordered) + 1}.")
            ordered.insert(position - 1, match)
            match.update(mat=target, version=match["version"] + 1)
            for index, item in enumerate(ordered, 1):
                item["queue_order"] = index
            state["revision"] += 1
            return match

        return jsonify(transact(save))

    @app.get("/api/mats/<int:mat>/queue")
    def queue(mat):
        authorize(mat_keys.get(mat))
        with live_lock:
            seen[mat] = time()
        state = public_state(transact())
        state["matches"] = [match for match in state["matches"] if match["mat"] == mat]
        return jsonify(state)

    @app.post("/api/mats/<int:mat>/reserve")
    def reserve(mat):
        authorize(mat_keys.get(mat))
        with live_lock:
            seen[mat] = time()
        data = payload()
        token = data.get("token")
        if not isinstance(token, str) or not re.fullmatch("[a-f0-9]{32}", token):
            raise ValueError("Некорректный номер резерва.")

        def save(state):
            matches = state["matches"]
            locked = [m for m in matches.values() if m.get("reserved") or m["status"] == "active"]
            existing = [m for m in locked if m["mat"] == mat]
            if any(m.get("reserved") != token for m in existing):
                abort(409, "На ковре уже есть резерв или активная встреча.")
            if not existing:
                if data.get("revision") != state["revision"]:
                    abort(409, "Очередь изменилась. Обновите список.")
                for m in sorted(matches.values(), key=match_order):
                    if m["mat"] != mat or m["status"] != "waiting":
                        continue
                    if any(same_competitor(m, other) for other in locked):
                        continue
                    m["reserved"] = token
                    m["version"] += 1
                    locked.append(m)
                    existing.append(m)
                    if len(existing) == 3:
                        break
                if not existing:
                    abort(409, "Нет свободных пар для резерва.")
                state["revision"] += 1
            return [{"id": key, **m, "position": match_position(matches, key, mat)}
                    for key, m in matches.items() if m.get("reserved") == token and m["mat"] == mat]
        return jsonify(transact(save))

    @app.post("/api/admin/matches/<match_id>/correct")
    def correct_result(match_id):
        authorize(admin_key)
        data = payload()

        def save(state):
            match = state["matches"].get(match_id)
            if not match or match["status"] != "completed":
                abort(409, "Выберите завершённую схватку.")
            validate_version(match, data)
            fields = ("red_score", "blue_score", "winner", "reason")
            before = {field: match[field] for field in fields}
            red, blue, winner, reason = (data.get(key) for key in fields)
            if any(type(n) is not int or not 0 <= n <= 999 for n in (red, blue)):
                raise ValueError("Проверьте счёт.")
            for key in ("author", "comment", "reason"):
                if not isinstance(data.get(key), str) or not 0 < len(data[key].strip()) <= 200:
                    raise ValueError("Укажите основание, автора и причину исправления.")
            category = match["category"]
            if "draws" in state:
                match["red_class"], match["blue_class"] = validate_result(
                    red, blue, winner, reason, reasons_for(state, category))
            elif winner not in ("red", "blue", "draw"):
                raise ValueError("Проверьте победителя.")
            after = {field: data[field] for field in fields}
            if after == before:
                raise ValueError("Результат не изменён.")
            match.update(after)
            if "draws" in state and category not in state.get("fixed_pools", []):
                bouts = { (m["stage"], m["red"], m["blue"]): (key, m)
                          for key, m in state["matches"].items() if m["category"] == category }
                reachable = {}
                while True:
                    pairs = next_pairs(state["draws"][category], list(reachable.values()))
                    found = [pair for pair in pairs if pair in bouts and pair not in reachable]
                    if not found:
                        break
                    reachable.update((pair, bouts[pair][1]) for pair in found)
                for pair in bouts.keys() - reachable.keys():
                    key, obsolete = bouts[pair]
                    if obsolete["status"] != "waiting":
                        abort(409, f"Пересмотр затрагивает начатую схватку: {pair[0]}, {pair[1]} — {pair[2]}.")
                    del state["matches"][key]
                advance(state, category, mat_keys)
            match.setdefault("corrections", []).append(dict(before=before, after=after,
                author=data["author"].strip(), comment=data["comment"].strip(),
                at=datetime.now().astimezone().isoformat(timespec="seconds")))
            match["version"] += 1
            state["revision"] += 1
            return {"ok": True}
        return jsonify(transact(save))

    @app.post("/api/mats/<int:mat>/matches/<match_id>/<action>")
    def match_action(mat, match_id, action):
        authorize(mat_keys.get(mat))
        with live_lock:
            seen[mat] = time()
        data = payload()
        if action not in ("start", "result"):
            abort(404)
        operation = data.get("operation")
        if not isinstance(operation, str) or not 1 <= len(operation) <= 100:
            raise ValueError("Требуется идентификатор операции.")

        def save(state):
            signature = [mat, match_id, action, data]
            existing = state["operations"].get(operation)
            if not existing and match_id not in state["matches"]:
                with closing(sqlite3.connect(database)) as conn:
                    for raw, in conn.execute("SELECT state FROM tournament WHERE id>1 ORDER BY id DESC"):
                        existing = json.loads(raw)["operations"].get(operation)
                        if existing:
                            break
            if existing:
                if existing["request"] != signature:
                    abort(409, "Идентификатор операции уже использован.")
                return existing["response"]
            match = state["matches"].get(match_id)
            if not match or match["mat"] != mat:
                abort(409, "Матч отсутствует в очереди этого ковра.")
            validate_version(match, data)
            if action == "start":
                if match.get("red_id") and match.get("red_id") == match.get("blue_id"):
                    abort(409, "Один спортсмен не может занимать оба угла.")
                if match.get("reserved") != data.get("token"):
                    abort(409, "Эта пара закреплена за автономным пультом.")
                match.pop("reserved", None)
                if match["status"] != "waiting":
                    abort(409, "Схватка уже начата или завершена.")
                for other in state["matches"].values():
                    if (other["status"] == "active" and other["mat"] == mat) or ((other["status"] == "active" or other.get("reserved")) and same_competitor(match, other)):
                        abort(409, "Ковёр или участник занят другой схваткой.")
                match["status"] = "active"
            else:
                if match["status"] != "active":
                    abort(409, "Сначала начните схватку.")
                red, blue = data.get("red_score"), data.get("blue_score")
                winner, reason = data.get("winner"), data.get("reason")
                if any(type(score) is not int or not 0 <= score <= 999 for score in (red, blue)):
                    raise ValueError("Проверьте итоговый счёт.")
                if winner not in ("red", "blue", "draw") or not isinstance(reason, str) or not reason.strip() or len(reason) > 200:
                    raise ValueError("Укажите исход и основание.")
                if "draws" in state:
                    reasons = reasons_for(state, match["category"])
                    match["red_class"], match["blue_class"] = validate_result(red, blue, winner, reason, reasons)
                events = data.get("score_events", [])
                check_journal(events, red, blue)
                match["score_events"] = [{k: e[k] for k in ("red", "blue", "period", "remaining")} for e in events]
                match.update(status="completed", red_score=red, blue_score=blue,
                             winner=winner, reason=reason.strip(), result_id=uuid4().hex,
                             completed_at=datetime.now().astimezone().isoformat(timespec="seconds"))
                if "draws" in state and match["category"] not in state.get("fixed_pools", []):
                    advance(state, match["category"], mat_keys)
            match["version"] += 1
            state["revision"] += 1
            response = {"id": match_id, **match}
            if action == "start":
                response["position"] = match_position(state["matches"], match_id, mat)
            state["operations"][operation] = {"request": signature, "response": response}
            return response

        return jsonify(transact(save))

    return app


def startup_keys(config_path, quick_start):
    if not quick_start:
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
        return config["admin_key"], dict(enumerate(config["mat_keys"], 1))
    config = json.loads(config_path.read_text(encoding="utf-8-sig")) if config_path.exists() else {}
    mat_count = max(3, len(config.get("mat_keys", [])))
    return persistent_keys(config_path.parent, mat_count)


def main():
    from waitress import create_server

    quick_start = getattr(sys, "frozen", False) and len(sys.argv) == 1
    directory = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
    if sys.argv[1:] == ["--standby"]:
        from projects.server.recovery import standby
        standby(directory)
        return
    parser = argparse.ArgumentParser(description="SHARK · Сервер турнира")
    parser.add_argument("--config", required=not quick_start, type=Path, default=directory / "pilot-config.json")
    parser.add_argument("--db", type=Path, default=directory / "tournament-pilot.sqlite3")
    parser.add_argument("--host", default="0.0.0.0" if quick_start else "127.0.0.1")
    parser.add_argument("--port", default=18763, type=int)
    args = parser.parse_args()
    admin_key, mats = startup_keys(args.config, quick_start)
    app = create_app(args.db, admin_key, mats)
    print(f"Автокопии: {args.db.parent / (args.db.stem + '-backups')}", flush=True)
    try:
        server = create_server(app, host=args.host, port=args.port)
    except OSError as error:
        if not quick_start:
            parser.exit(1, f"Не удалось открыть порт {args.port}: {error}\n")
        for fallback_port in (18000, 0):
            try:
                server = create_server(app, host=args.host, port=fallback_port)
            except OSError:
                continue
            break
        else:
            parser.exit(1, f"Не удалось запустить сервер: {error}\n")
        print(f"Порт {args.port} недоступен. Используется порт {server.effective_port}.", flush=True)
    port = server.effective_port
    local_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    url = f"http://{local_host}:{port}/admin"
    print(f"SHARK · Секретариат: {url}", flush=True)
    if quick_start:
        print(f"Адрес для пультов: http://{get_local_ip()}:{port}")
        print(f"Ключ секретариата: {admin_key}")
        for mat, key in mats.items():
            print(f"Ключ ковра {mat}: {key}")
        print("Оставьте это окно открытым до завершения турнира.", flush=True)
        webbrowser.open(url)
    try:
        server.run()
    finally:
        server.close()


if __name__ == "__main__":
    main()
