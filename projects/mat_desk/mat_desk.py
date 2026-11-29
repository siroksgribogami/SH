import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from uuid import uuid4

from PyQt5.QtCore import QLockFile, Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QShortcut, QSpinBox, QVBoxLayout, QWidget,
)
from PyQt5.QtGui import QKeySequence


STYLE = """
QWidget { background: #14233a; color: #f2f6ff; font: 14px 'Segoe UI'; }
QPushButton, QComboBox, QSpinBox, QLineEdit, QListWidget {
    background: #243b5b; border: 1px solid #476588; border-radius: 6px; padding: 7px;
}
QPushButton:disabled { color: #9faec2; background: #1a2c44; }
QPushButton:focus, QLineEdit:focus { border: 2px solid #8bcaff; }
QLabel#clock { font-size: 52px; font-weight: bold; }
QLabel#score { font-size: 40px; font-weight: bold; }
QLabel#names { font-size: 20px; font-weight: bold; }
"""


class ServerError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def request_json(server, key, path, data=None):
    headers = {"Authorization": f"Bearer {key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(server + path, headers=headers,
                      data=None if data is None else json.dumps(data).encode("utf-8"))
    try:
        with urlopen(request, timeout=2) as response:
            return json.load(response)
    except HTTPError as error:
        with error:
            try:
                message = json.load(error).get("error")
            except (ValueError, AttributeError):
                message = None
        raise ServerError(error.code, message or f"Ошибка сервера {error.code}") from error


class MatDesk(QWidget):
    def __init__(self, server, mat, key, storage):
        super().__init__()
        self.server, self.mat, self.key, self.storage = server, mat, key, storage
        self.state = {"server": server, "mat": mat, "match": None, "pending": None}
        if storage.exists():
            self.state = json.loads(storage.read_text(encoding="utf-8"))
            if (self.state["server"], self.state["mat"]) != (server, mat):
                raise ValueError("Файл восстановления принадлежит другому серверу или ковру.")
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.next_poll = 0
        self.deadline = None
        self.conflict = False
        self.connection_error = False
        self.queue_signature = None
        self.setWindowTitle(f"Судейский пульт · Ковёр {mat}")
        self.resize(820, 660)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Ковёр {mat} · {server}"))
        self.status = QLabel("Подключение…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.queue = QListWidget()
        layout.addWidget(self.queue)
        self.open_match = QPushButton("Принять выбранную схватку")
        self.open_match.clicked.connect(self.start_match)
        self.queue.currentItemChanged.connect(self.update_controls)
        layout.addWidget(self.open_match)

        self.names = QLabel()
        self.names.setObjectName("names")
        self.names.setAlignment(Qt.AlignCenter)
        self.names.setWordWrap(True)
        self.clock = QLabel()
        self.clock.setObjectName("clock")
        self.clock.setAlignment(Qt.AlignCenter)
        self.score = QLabel()
        self.score.setObjectName("score")
        self.score.setAlignment(Qt.AlignCenter)
        for label in (self.names, self.clock, self.score):
            label.setTextFormat(Qt.PlainText)
            layout.addWidget(label)

        scoring = QHBoxLayout()
        self.red_score, self.blue_score = QSpinBox(), QSpinBox()
        for label, spin in (("Красный · F2 +1", self.red_score), ("Синий · F3 +1", self.blue_score)):
            spin.setRange(0, 999)
            spin.valueChanged.connect(self.save_controls)
            scoring.addWidget(QLabel(label))
            scoring.addWidget(spin)
        self.period = QSpinBox()
        self.period.setRange(1, 9)
        self.period.valueChanged.connect(self.save_controls)
        scoring.addWidget(QLabel("Период"))
        scoring.addWidget(self.period)
        layout.addLayout(scoring)

        timing = QHBoxLayout()
        self.remaining = QSpinBox()
        self.remaining.setRange(0, 3600)
        self.remaining.setSuffix(" с")
        self.remaining.valueChanged.connect(self.save_controls)
        self.toggle = QPushButton("Старт / пауза · F4")
        self.toggle.clicked.connect(self.toggle_clock)
        display = QPushButton("Открыть табло")
        display.clicked.connect(self.show_display)
        for widget in (QLabel("Осталось"), self.remaining, self.toggle, display):
            timing.addWidget(widget)
        layout.addLayout(timing)

        finishing = QHBoxLayout()
        self.winner = QComboBox()
        for value, label in (("", "Исход"), ("red", "Красный"), ("blue", "Синий"), ("draw", "Ничья")):
            self.winner.addItem(label, value)
        self.winner.currentIndexChanged.connect(self.save_controls)
        self.reason = QLineEdit()
        self.reason.setPlaceholderText("Основание завершения")
        self.reason.setMaxLength(200)
        self.reason.textChanged.connect(self.save_controls)
        self.finish = QPushButton("Сдать результат")
        self.finish.clicked.connect(self.submit_result)
        for widget in (self.winner, self.reason, self.finish):
            finishing.addWidget(widget)
        layout.addLayout(finishing)

        self.display = QWidget()
        self.display.setWindowTitle(f"Табло · Ковёр {mat}")
        self.display.setStyleSheet(STYLE + """
            QLabel#clock { font-size: 105px; }
            QLabel#score { font-size: 130px; }
            QLabel#names { font-size: 38px; }
        """)
        display_layout = QVBoxLayout(self.display)
        self.display_labels = []
        for name in ("names", "clock", "score"):
            label = QLabel()
            label.setObjectName(name)
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignCenter)
            label.setWordWrap(True)
            display_layout.addWidget(label)
            self.display_labels.append(label)
        QShortcut(QKeySequence("Escape"), self.display, self.display.hide)
        for key_name, spin in (("F2", self.red_score), ("F3", self.blue_score)):
            QShortcut(QKeySequence(key_name), self, lambda field=spin: self.add_point(field))
        QShortcut(QKeySequence("F4"), self, self.toggle_clock)

        self.load_controls()
        self.update_controls()
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.tick)
        self.ticker.start(100)

    def persist(self):
        self.storage.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.storage.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(self.state, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(self.storage)

    def record(self):
        match = self.state["match"]
        if match:
            match.update(remaining=self.seconds_left(), red_score=self.red_score.value(),
                         blue_score=self.blue_score.value(), period=self.period.value(),
                         winner=self.winner.currentData(), reason=self.reason.text())
        self.persist()

    def load_controls(self):
        match = self.state["match"] or {}
        for widget in (self.remaining, self.red_score, self.blue_score, self.period, self.winner, self.reason):
            widget.blockSignals(True)
        self.remaining.setValue(match.get("remaining", 180))
        self.red_score.setValue(match.get("red_score", 0))
        self.blue_score.setValue(match.get("blue_score", 0))
        self.period.setValue(match.get("period", 1))
        self.winner.setCurrentIndex(max(0, self.winner.findData(match.get("winner", ""))))
        self.reason.setText(match.get("reason", ""))
        for widget in (self.remaining, self.red_score, self.blue_score, self.period, self.winner, self.reason):
            widget.blockSignals(False)

    def save_controls(self):
        if self.state["match"] and not self.state["pending"]:
            try:
                self.record()
            except OSError as error:
                self.status.setText(f"Локальное состояние не сохранено. {error}")
        self.render_score()

    def seconds_left(self):
        if self.deadline is not None:
            return max(0, int(self.deadline - monotonic() + 0.999))
        return self.remaining.value()

    def toggle_clock(self):
        if not self.toggle.isEnabled():
            return
        if self.deadline is None and self.remaining.value():
            self.deadline = monotonic() + self.remaining.value()
        elif self.deadline is not None:
            left = self.seconds_left()
            self.deadline = None
            self.remaining.setValue(left)
        self.save_controls()
        self.update_controls()

    def add_point(self, field):
        if field.isEnabled():
            field.stepUp()

    def render_score(self):
        match = self.state["match"]
        names = f'{match["red"]}   —   {match["blue"]}' if match else "Ожидание схватки"
        minutes, seconds = divmod(self.seconds_left(), 60)
        clock = f"{minutes:02}:{seconds:02}  ·  Период {self.period.value()}"
        score = f"{self.red_score.value()} : {self.blue_score.value()}"
        for label, display_label, value in zip((self.names, self.clock, self.score),
                                               self.display_labels, (names, clock, score)):
            label.setText(value)
            display_label.setText(value)

    def show_display(self):
        screens = QApplication.screens()
        screen = next((item for item in screens if item is not self.screen()), None)
        if screen:
            self.display.setGeometry(screen.geometry())
            self.display.showFullScreen()
        else:
            self.display.resize(760, 430)
            self.display.showNormal()

    def update_controls(self):
        active = bool(self.state["match"] and not self.state["pending"])
        self.open_match.setEnabled(bool(self.queue.currentItem() and not self.state["match"] and not self.state["pending"]))
        for widget in (self.red_score, self.blue_score, self.period, self.toggle, self.reason, self.winner, self.finish):
            widget.setEnabled(active)
        self.remaining.setEnabled(active and self.deadline is None)

    def enqueue(self, match, action, **fields):
        self.state["pending"] = {"id": match["id"], "action": action,
                                 "data": {"operation": uuid4().hex, "version": match["version"], **fields}}
        try:
            self.persist()
        except OSError as error:
            self.state["pending"] = None
            self.status.setText(f"Локальная запись недоступна. Команда не отправлена. {error}")
            return
        self.next_poll = 0
        self.status.setText("Сохранено на пульте. Ожидается подтверждение сервера.")
        self.update_controls()

    def start_match(self):
        item = self.queue.currentItem()
        if item:
            self.enqueue(item.data(Qt.UserRole), "start")

    def submit_result(self):
        if not self.winner.currentData() or not self.reason.text().strip():
            self.status.setText("Выберите исход и укажите основание завершения.")
            return
        if QMessageBox.question(self, "Сдать результат",
                                f"Подтвердить счёт {self.red_score.value()} : {self.blue_score.value()}?") != QMessageBox.Yes:
            return
        if self.deadline is not None:
            self.toggle_clock()
        self.enqueue(self.state["match"], "result", red_score=self.red_score.value(), blue_score=self.blue_score.value(),
                     winner=self.winner.currentData(), reason=self.reason.text().strip())

    def apply_queue(self, data):
        waiting = sorted((match for match in data["matches"] if match["status"] == "waiting"),
                         key=lambda match: match["time"])
        if waiting == self.queue_signature:
            return
        self.queue_signature = waiting
        self.queue.clear()
        for match in waiting:
            item = QListWidgetItem(f'{match["time"]} · {match["category"]} · {match["red"]} — {match["blue"]}')
            item.setData(Qt.UserRole, match)
            self.queue.addItem(item)
        self.queue.setCurrentRow(0)

    def finish_request(self):
        pending = self.request_pending
        future, self.future = self.future, None
        try:
            result = future.result()
            if pending:
                old_state = self.state.copy()
                self.state["match"] = result if pending["action"] == "start" else None
                self.state["pending"] = None
                try:
                    self.persist()
                except OSError:
                    self.state = old_state
                    raise
                self.load_controls()
                self.queue.clear()
                self.queue_signature = None
                self.status.setText("Схватка принята." if self.state["match"] else "Результат подтверждён сервером.")
            else:
                if "matches" in result:
                    self.apply_queue(result)
                if self.connection_error:
                    self.status.setText("Связь с сервером восстановлена.")
                elif self.status.text() == "Подключение…":
                    self.status.setText("Связь с сервером установлена.")
            self.connection_error = False
        except ServerError as error:
            self.connection_error = error.status >= 500
            if self.connection_error and pending:
                self.status.setText(f"Итог или команда сохранены. Ожидается повторная отправка. {error}")
            else:
                self.status.setText(str(error))
            if pending and error.status in (400, 409):
                if pending["action"] == "start":
                    self.state["pending"] = None
                    try:
                        self.persist()
                    except OSError as storage_error:
                        self.state["pending"] = pending
                        self.status.setText(f"Локальная запись недоступна. {storage_error}")
                else:
                    self.conflict = True
                    self.status.setText(f"{error} Итог сохранён на пульте. Обратитесь к секретарю.")
        except (OSError, ValueError) as error:
            self.connection_error = True
            self.status.setText(f"Нет подтверждения. Повтор через несколько секунд. {error}")
        self.update_controls()

    def tick(self):
        if self.deadline is not None:
            left = self.seconds_left()
            self.remaining.setValue(left)
            if left == 0:
                self.deadline = None
                self.update_controls()
        self.render_score()
        if self.future:
            if self.future.done():
                self.finish_request()
            return
        if self.conflict or monotonic() < self.next_poll:
            return
        path = f"/api/mats/{self.mat}"
        pending = self.state["pending"]
        match = self.state["match"]
        self.next_poll = monotonic() + (1 if match and not pending and not self.connection_error else 2.5)
        self.request_pending = pending
        if pending:
            self.future = self.executor.submit(request_json, self.server, self.key,
                                               f'{path}/matches/{pending["id"]}/{pending["action"]}', pending["data"])
        elif match:
            data = {"id": match["id"], "remaining": self.seconds_left(), "period": self.period.value(),
                    "red_score": self.red_score.value(), "blue_score": self.blue_score.value()}
            self.future = self.executor.submit(request_json, self.server, self.key, path + "/live", data)
        else:
            self.future = self.executor.submit(request_json, self.server, self.key, path + "/queue")

    def closeEvent(self, event):
        try:
            if self.state["match"] and not self.state["pending"]:
                self.record()
        except OSError as error:
            self.status.setText(f"Не удалось сохранить текущую схватку. {error}")
            event.ignore()
            return
        self.ticker.stop()
        self.display.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)


def valid_address(server):
    try:
        address = urlsplit(server)
        return (address.scheme in ("http", "https") and bool(address.hostname) and not address.path
                and not address.query and not address.fragment and not address.username
                and not address.password and (address.port is None or address.port > 0))
    except ValueError:
        return False


def connect_dialog():
    dialog = QDialog()
    dialog.setWindowTitle("Подключение судейского пульта")
    dialog.setMinimumWidth(390)
    dialog.setStyleSheet(STYLE)
    form = QFormLayout(dialog)
    address = QLineEdit("http://127.0.0.1:8000")
    number = QSpinBox()
    number.setRange(1, 100)
    secret = QLineEdit()
    secret.setEchoMode(QLineEdit.Password)
    error = QLabel()
    error.setWordWrap(True)
    form.addRow("Адрес сервера", address)
    form.addRow("Ковёр", number)
    form.addRow("Ключ ковра", secret)
    form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("Подключить")
    buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
    form.addRow(buttons)

    def accept():
        if not valid_address(address.text().strip().rstrip("/")):
            error.setText("Укажите адрес в формате http://192.168.10.10:8000.")
        elif not secret.text().strip() or not secret.text().strip().isascii():
            error.setText("Введите ключ ковра из окна сервера.")
        else:
            dialog.accept()

    buttons.accepted.connect(accept)
    buttons.rejected.connect(dialog.reject)
    if dialog.exec_() != QDialog.Accepted:
        return None
    return address.text().strip().rstrip("/"), number.value(), secret.text().strip()


def launch_desk(app, server, mat, key, storage, on_error):
    try:
        storage.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(storage) + ".lock")
        if not lock.tryLock():
            on_error("Это локальное хранилище уже открыто другим пультом.")
            return 1
        try:
            window = MatDesk(server, mat, key, storage)
            window.show()
            return app.exec_()
        finally:
            lock.unlock()
    except (ValueError, OSError, KeyError, TypeError) as error:
        on_error(f"Не удалось открыть файл состояния: {error}")
        return 1


def main(argv=None):
    if getattr(sys, "frozen", False) and not (sys.argv[1:] if argv is None else argv):
        app = QApplication([sys.argv[0]])
        settings = connect_dialog()
        if settings is None:
            return 0
        server, mat, key = settings
        identity = sha256(server.encode()).hexdigest()[:12]
        directory = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MVPSportV2"
        return launch_desk(app, server, mat, key, directory / f"pilot-{identity}-mat-{mat}.json",
                           lambda message: QMessageBox.critical(None, "Судейский пульт", message))

    parser = argparse.ArgumentParser(description="Судейский пульт локального турнира")
    parser.add_argument("--server", required=True)
    parser.add_argument("--mat", type=int, required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--state", type=Path)
    args = parser.parse_args(argv)
    server = args.server.rstrip("/")
    if not valid_address(server):
        parser.error("Укажите адрес сервера в формате http://192.168.10.10:8000.")
    if args.mat < 1:
        parser.error("Номер ковра должен быть положительным.")
    key = args.key_file.read_text(encoding="utf-8-sig").strip()
    if not key or not key.isascii():
        parser.error("Файл должен содержать непустой ASCII-ключ ковра.")
    app = QApplication([sys.argv[0]])
    storage = args.state or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MVPSportV2" / f"pilot-mat-{args.mat}.json"
    return launch_desk(app, server, args.mat, key, storage, parser.error)


if __name__ == "__main__":
    sys.exit(main())
