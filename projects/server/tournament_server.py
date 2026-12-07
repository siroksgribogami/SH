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


def import_roster(file):
    if file.filename.lower().endswith(".json"):
        source = json.load(file.stream)
        if not isinstance(source, dict) or not isinstance(source.get("categories"), dict):
            raise ValueError("В JSON турнира отсутствуют категории.")
        rows = [("name", "category", "club", "age", "weight", "weight_group")]
        for category, group in source["categories"].items():
            if not isinstance(group, dict) or not isinstance(group.get("participants"), list):
                raise ValueError(f"В категории «{category}» отсутствует список участников.")
            for person in group["participants"]:
                if not isinstance(person, dict):
                    raise ValueError(f"Проверьте участников категории «{category}».")
                if person.get("name") != "ПРОПУСК":
                    rows.append((person.get("name"), category, person.get("club"), person.get("age"),
                                 person.get("weight"), person.get("weight_group")))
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
    headers = [str(value or "").strip().lower() for value in rows[0]]
    headers = [aliases.get(value, value) for value in headers]
    if not {"name", "category"}.issubset(headers):
        raise ValueError("Нужны колонки name и category или ФИО и Категория.")
    seen = set()
    for line, row in enumerate(rows[1:], 2):
        if not any(value is not None and str(value).strip() for value in row):
            continue
        fields = {key: str(value if value is not None else "").strip() for key, value in zip(headers, row)}
        name, category = fields.get("name"), fields.get("category")
        if not name or not category or name.upper() == "ПРОПУСК":
            raise ValueError(f"Строка {line}: проверьте ФИО и категорию.")
        key = (category.casefold(), name.casefold())
        if key in seen:
            raise ValueError(f"Строка {line}: повтор ФИО в категории.")
        seen.add(key)
        try:
            age = optional_number(fields.get("age"), 120, integer=True)
            weight = optional_number(fields.get("weight"), 500)
        except ValueError as error:
            raise ValueError(f"Строка {line}: {error}") from error
        roster[uuid4().hex] = {"name": name, "category": category, "club": fields.get("club", ""),
                               "admitted": False, "weight": weight, "age": age,
                               "weight_group": fields.get("weight_group", "")}
    if not roster:
        raise ValueError("В файле нет заявок.")
    return roster


def category_matrix(roster):
    groups = {}
    for person in roster.values():
        category = person["category"]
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


def create_app(database, admin_key, mat_keys):
    if not admin_key or not mat_keys or len(set([admin_key, *mat_keys.values()])) != len(mat_keys) + 1:
        raise ValueError("У секретариата и каждого ковра должны быть разные непустые ключи.")
    if any(not key or not key.isascii() for key in [admin_key, *mat_keys.values()]):
        raise ValueError("Ключи должны состоять из символов ASCII.")
    if sorted(mat_keys) != list(range(1, len(mat_keys) + 1)):
        raise ValueError("Ковры нумеруются подряд с единицы.")
    app = Flask(__name__, template_folder="tournament_web", static_folder="tournament_web/static")
    app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
    live = {}
    live_lock = Lock()
    empty = {"name": "", "revision": 0, "roster": {}, "matches": {}, "operations": {}}
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS tournament (id INTEGER PRIMARY KEY, state TEXT NOT NULL)")
        connection.execute("INSERT OR IGNORE INTO tournament VALUES (1, ?)", (json.dumps(empty),))

    def transact(change=None):
        with closing(sqlite3.connect(database, timeout=5)) as connection, connection:
            if change:
                connection.execute("BEGIN IMMEDIATE")
            state = json.loads(connection.execute("SELECT state FROM tournament WHERE id = 1").fetchone()[0])
            if not change:
                return state
            result = change(state)
            connection.execute("UPDATE tournament SET state = ? WHERE id = 1", (json.dumps(state),))
            return result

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

    def public_state(state):
        matches = [{"id": match_id, **match} for match_id, match in state["matches"].items()]
        return {"name": state["name"], "revision": state["revision"], "matches": matches}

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

    @app.get("/api/display/mats/<int:mat>")
    def display_state(mat):
        if mat not in mat_keys:
            abort(404, "Ковёр отсутствует.")
        active = next(((key, match) for key, match in transact()["matches"].items()
                       if match["mat"] == mat and match["status"] == "active"), None)
        if not active:
            return jsonify(match=None, live=None)
        match_id, match = active
        with live_lock:
            update = live.get(mat)
        if not update or update["id"] != match_id or time() - update["updated"] > 8:
            update = None
        return jsonify(match=match, live=update)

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
        with live_lock:
            live[mat] = {"id": match_id, "updated": time(), **{field: data[field] for field in limits}}
        return jsonify(ok=True)

    @app.get("/api/admin")
    def admin_state():
        authorize(admin_key)
        state = transact()
        return jsonify(**public_state(state), roster=state["roster"], mats=sorted(mat_keys),
                       matrix=category_matrix(state["roster"]))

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

    @app.post("/api/admin/import")
    def import_file():
        authorize(admin_key)
        file = request.files.get("file")
        name = request.form.get("name", "").strip()
        if not file or not name:
            raise ValueError("Укажите название турнира и файл заявок.")
        roster = import_roster(file)

        def save(state):
            if state["roster"] or state["matches"]:
                abort(409, "Турнир уже загружен. Для другого турнира запустите сервер с отдельной базой.")
            state.update(name=name, roster=roster, revision=state["revision"] + 1)
            return {"count": len(roster)}

        return jsonify(transact(save)), 201

    @app.post("/api/admin/roster/<person_id>")
    def admit(person_id):
        authorize(admin_key)
        data = payload()
        category = data.get("category")
        weight = data.get("weight")
        age = data.get("age")
        weight_group = data.get("weight_group", "")
        if not isinstance(category, str) or not category.strip() or type(data.get("admitted")) is not bool:
            raise ValueError("Проверьте категорию и допуск.")
        if weight is not None and (type(weight) not in (int, float) or not 0 < weight <= 500):
            raise ValueError("Проверьте фактический вес.")
        if data["admitted"] and weight is None:
            raise ValueError("Для допуска укажите фактический вес.")
        if (age is not None and (type(age) is not int or not 1 <= age <= 120)) or not isinstance(weight_group, str):
            raise ValueError("Проверьте возраст и весовую группу.")

        def save(state):
            person = state["roster"].get(person_id)
            if not person:
                abort(404, "Заявка отсутствует.")
            if state["matches"]:
                abort(409, "Расписание опубликовано.")
            if any(key != person_id and other["name"].casefold() == person["name"].casefold()
                   and other["category"].casefold() == category.strip().casefold()
                   for key, other in state["roster"].items()):
                abort(409, "Спортсмен уже заявлен в эту категорию.")
            person.update(category=category.strip(), admitted=data["admitted"], weight=weight,
                          checked_at=datetime.now().isoformat(timespec="seconds"))
            if "age" in data:
                person["age"] = age
            if "weight_group" in data:
                person["weight_group"] = weight_group.strip()
            state["revision"] += 1
            return person

        return jsonify(transact(save))

    @app.post("/api/admin/draw")
    def draw():
        authorize(admin_key)
        data = payload()
        start = data.get("start")
        duration = data.get("duration")
        if not isinstance(start, str) or type(duration) is not int or not 1 <= duration <= 60:
            raise ValueError("Укажите время начала и длительность слота от 1 до 60 минут.")
        datetime.strptime(start, "%H:%M")

        def save(state):
            if state["matches"]:
                abort(409, "Расписание уже опубликовано.")
            state["matches"] = create_matches(state["roster"], len(mat_keys), start, duration)
            state["duration"] = duration
            state["revision"] += 1
            return public_state(state)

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
                person.update(category=category, weight_group=weight_group, admitted=False, checked_at=None)
            state["revision"] += 1
            return {"ok": True}

        return jsonify(transact(save))

    @app.post("/api/admin/matches/<match_id>/move")
    def move(match_id):
        authorize(admin_key)
        data = payload()
        target = data.get("mat")
        slot = data.get("time")
        swap_id = data.get("swap_id")
        if type(target) is not int or target not in mat_keys or not isinstance(slot, str):
            raise ValueError("Укажите ковёр и время.")
        slot = datetime.strptime(slot, "%H:%M").strftime("%H:%M")

        def check_slot(match, others, duration):
            hour, minute = map(int, match["time"].split(":"))
            start = hour * 60 + minute
            competitors = {match["red"].casefold(), match["blue"].casefold()}
            for other in others:
                other_hour, other_minute = map(int, other["time"].split(":"))
                difference = (start - other_hour * 60 - other_minute) % 1440
                if min(difference, 1440 - difference) >= duration:
                    continue
                if match["mat"] == other["mat"]:
                    abort(409, "Назначение пересекается с другой схваткой на этом ковре.")
                if competitors & {other["red"].casefold(), other["blue"].casefold()}:
                    abort(409, "Участник уже назначен на схватку в это время.")

        def save(state):
            match = state["matches"].get(match_id)
            if not match:
                abort(404, "Схватка отсутствует.")
            validate_version(match, data)
            if match["status"] != "waiting":
                abort(409, "Перенос доступен для ожидающей схватки.")
            updates = {match_id: {**match, "mat": target, "time": slot, "version": match["version"] + 1}}
            if swap_id is not None:
                if not isinstance(swap_id, str) or swap_id == match_id:
                    raise ValueError("Выберите другую схватку для обмена.")
                other = state["matches"].get(swap_id)
                if not other or other["status"] != "waiting" or (other["mat"], other["time"]) != (target, slot):
                    abort(409, "Схватка для обмена больше недоступна на выбранном месте.")
                validate_version(other, {"version": data.get("swap_version")})
                updates[swap_id] = {**other, "mat": match["mat"], "time": match["time"],
                                    "version": other["version"] + 1}
            proposed = {**state["matches"], **updates}
            for key, assignment in updates.items():
                check_slot(assignment, (item for item_id, item in proposed.items() if item_id != key),
                           state.get("duration", 1))
            state["matches"].update(updates)
            state["revision"] += 1
            return updates[match_id]

        return jsonify(transact(save))

    @app.get("/api/mats/<int:mat>/queue")
    def queue(mat):
        authorize(mat_keys.get(mat))
        state = public_state(transact())
        state["matches"] = [match for match in state["matches"] if match["mat"] == mat]
        return jsonify(state)

    @app.post("/api/mats/<int:mat>/matches/<match_id>/<action>")
    def match_action(mat, match_id, action):
        authorize(mat_keys.get(mat))
        data = payload()
        if action not in ("start", "result"):
            abort(404)
        operation = data.get("operation")
        if not isinstance(operation, str) or not 1 <= len(operation) <= 100:
            raise ValueError("Требуется идентификатор операции.")

        def save(state):
            signature = [mat, match_id, action, data]
            existing = state["operations"].get(operation)
            if existing:
                if existing["request"] != signature:
                    abort(409, "Идентификатор операции уже использован.")
                return existing["response"]
            match = state["matches"].get(match_id)
            if not match or match["mat"] != mat:
                abort(409, "Матч отсутствует в очереди этого ковра.")
            validate_version(match, data)
            if action == "start":
                if match["status"] != "waiting":
                    abort(409, "Схватка уже начата или завершена.")
                competitors = {match["red"].casefold(), match["blue"].casefold()}
                for other in state["matches"].values():
                    occupied = {other["red"].casefold(), other["blue"].casefold()}
                    if other["status"] == "active" and (other["mat"] == mat or competitors & occupied):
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
                match.update(status="completed", red_score=red, blue_score=blue,
                             winner=winner, reason=reason.strip(), result_id=uuid4().hex,
                             completed_at=datetime.now().astimezone().isoformat(timespec="seconds"))
            match["version"] += 1
            state["revision"] += 1
            response = {"id": match_id, **match}
            state["operations"][operation] = {"request": signature, "response": response}
            return response

        return jsonify(transact(save))

    return app


def main():
    from waitress import create_server

    quick_start = getattr(sys, "frozen", False) and len(sys.argv) == 1
    directory = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
    parser = argparse.ArgumentParser(description="Локальный сервер турнира")
    parser.add_argument("--config", required=not quick_start, type=Path, default=directory / "pilot-config.json")
    parser.add_argument("--db", type=Path, default=directory / "tournament-pilot.sqlite3")
    parser.add_argument("--host", default="0.0.0.0" if quick_start else "127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()
    if quick_start and not args.config.exists():
        config = {"admin_key": secrets.token_urlsafe(24), "mat_keys": [secrets.token_urlsafe(24) for _ in range(2)]}
        with args.config.open("x", encoding="utf-8") as stream:
            json.dump(config, stream, indent=2)
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    mats = {index: key for index, key in enumerate(config["mat_keys"], 1)}
    app = create_app(args.db, config["admin_key"], mats)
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
    print(f"Секретариат: {url}", flush=True)
    if quick_start:
        print(f"Адрес для пультов: http://{get_local_ip()}:{port}")
        print(f"Ключ секретариата: {config['admin_key']}")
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
