"""Local snapshots and verified import of tournament records."""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4


class Snapshots:
    def __init__(self, database):
        self.database = Path(database)
        self.folder = self.database.parent / (self.database.stem + "-backups")
        self.lock = Lock()
        self.status = ""
        self.last_revision = None

    def save(self, required=False):
        with self.lock:
            try:
                self.folder.mkdir(exist_ok=True)
                stamp = datetime.now()
                name = stamp.strftime("copy-%Y%m%d-%H%M%S-%f.sqlite3")
                with TemporaryDirectory(dir=self.folder) as temp:
                    path = Path(temp) / "snapshot.db"
                    with closing(sqlite3.connect(self.database)) as src, closing(sqlite3.connect(path)) as dst:
                        revision = json.loads(src.execute("SELECT state FROM tournament WHERE id=1").fetchone()[0])["revision"]
                        if self.last_revision == revision and self.last_file.exists():
                            return
                        src.backup(dst)
                    path.replace(self.folder / name)
                self.last_revision = revision
                self.last_file = self.folder / name
                self.status = "Копия " + stamp.strftime("%d.%m %H:%M:%S")
                for old in sorted(self.folder.glob("copy-*.sqlite3"))[:-30]:
                    old.unlink()
            except (OSError, sqlite3.Error) as error:
                self.status = "Ошибка резервного копирования: " + str(error)
                if required:
                    raise ValueError(self.status) from error


def read_copy(upload, validate):
    with TemporaryDirectory() as temp:
        path = Path(temp) / "upload.db"
        upload.save(path)
        try:
            with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as conn:
                conn.execute("PRAGMA trusted_schema=OFF")
                if conn.execute("SELECT type FROM sqlite_master WHERE name='tournament'").fetchone() != ("table",):
                    raise ValueError()
                if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError()
                records = {}
                for key, raw in conn.execute("SELECT id,state FROM tournament"):
                    state = json.loads(raw)
                    if type(key) is not int or key < 1 or type(state["revision"]) is not int:
                        raise ValueError()
                    if not isinstance(state["operations"], dict) or not isinstance(state["name"], str):
                        raise ValueError()
                    validate(state)
                    records[key] = state
                if 1 not in records:
                    raise ValueError()
                return records
        except (sqlite3.Error, TypeError, IndexError, KeyError, AttributeError, ValueError) as error:
            raise ValueError("Копия повреждена или несовместима с этой версией.") from error


def persistent_keys(directory, count):
    import secrets
    path = directory / "local-access.json"
    if not path.exists():
        temp = directory / (uuid4().hex + ".tmp")
        try:
            keys = dict(admin_key=secrets.token_urlsafe(32),
                        mat_keys=[secrets.token_urlsafe(32) for _ in range(count)])
            temp.write_text(json.dumps(keys), encoding="utf8")
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
        finally:
            temp.unlink(missing_ok=True)
    keys = json.loads(path.read_text(encoding="utf8"))
    return keys["admin_key"], dict(enumerate(keys["mat_keys"], 1))


def standby(directory):
    from getpass import getpass
    from time import sleep
    from urllib.request import Request, urlopen
    from urllib.parse import urlsplit

    server = input("Адрес основного сервера (http://...): ").strip().rstrip("/")
    if urlsplit(server).scheme not in ("http", "https") or not urlsplit(server).hostname:
        raise ValueError("Проверьте адрес сервера.")
    import sys
    key = getpass("Ключ секретариата: ").strip() if sys.stdin.isatty() else input().strip()
    folder = directory / "standby"
    folder.mkdir(exist_ok=True)
    revision = None
    while True:
        try:
            headers = {"Authorization": "Bearer " + key}
            with urlopen(Request(server + "/api/admin", headers=headers), timeout=10) as response:
                current = json.load(response)["revision"]
            if current != revision:
                with TemporaryDirectory(dir=folder) as temp:
                    target = Path(temp) / "copy.db"
                    with urlopen(Request(server + "/api/admin/backup", headers=headers), timeout=60) as response:
                        target.write_bytes(response.read())
                    with closing(sqlite3.connect(target)) as conn:
                        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
                            raise ValueError("Ошибка проверки копии")
                        saved = json.loads(conn.execute("SELECT state FROM tournament WHERE id=1").fetchone()[0])
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                    target.replace(folder / f"standby-{stamp}.sqlite3")
                    revision = saved["revision"]
                    print(f"Копия {stamp}: {saved['name']} · версия {revision}", flush=True)
                    for old in sorted(folder.glob("standby-*.sqlite3"))[:-15]:
                        old.unlink()
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as error:
            print(f"Проверка резервного сервера: {error}. Повтор через 10 секунд.", flush=True)
        sleep(10)

