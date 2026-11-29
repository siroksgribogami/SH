import copy
import json
import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from core.network import NetworkManager
from core.utils import create_bracket, generate_schedule
from test_schedule_strategies import test_tournament

for strategy in ('sequential', 'interleave', 'balanced_rounds', 'priority_queue'):
    for mats in (1, 2, 6):
        reference = copy.deepcopy(test_tournament)
        schedule = generate_schedule(reference, n_mats=mats, strategy=strategy)
        assert sorted(event['match_id'] for event in schedule) == [f'm{i}' for i in range(1, 10)]
        assert len({(entry['time'], entry['mat']) for entry in schedule}) == 9
        for category in reference['categories']:
            first = [entry['time'] for entry in schedule if entry['category'] == category and entry['round'] == 1]
            second = [entry['time'] for entry in schedule if entry['category'] == category and entry['round'] == 2]
            assert not second or max(first) < min(second)
    print('PASS', strategy)
assert not create_bracket([{'name': 'А'}], '30 кг', 'elimination')['matches']
empty = {'categories': {}, 'schedule': ['old']}
assert generate_schedule(empty) == empty['schedule'] == []
print('PASS empty and single participant')

network = NetworkManager()
network.running = True
observed = []
network.register_handler('test', lambda message, _: observed.append(message['data']))
left, right = socket.socketpair()
receiver = threading.Thread(target=network._receive_messages, args=(left,), daemon=True)
receiver.start()
payload = ''.join(json.dumps({'type': 'test', 'data': data}, ensure_ascii=False) for data in ('я' * 5000, 'готово', 'ещё')).encode()
for offset in range(0, len(payload), 127):
    right.sendall(payload[offset:offset + 127])
right.close()
receiver.join(4)
assert observed == ['я' * 5000, 'готово', 'ещё']
print('PASS framed TCP stream')

import openpyxl
import xlwt
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox
from core.qss_loader import apply_qss_to_app
from ui.main_window import EnhancedControlPanel
from ui.widgets.excel_importer import ExcelImporter
from ui.widgets.tournament_manager import TournamentManager
from report_generator import ReportGenerator
from core import db

app = QApplication([])
qt_errors = []
def report_qt_error(kind, error, tb):
    traceback.print_exception(kind, error, tb)
    qt_errors.append(error)
sys.excepthook = report_qt_error
apply_qss_to_app(app)
assert app.styleSheet()
QMessageBox.information = lambda *args, **kwargs: QMessageBox.Ok
QMessageBox.question = lambda *args, **kwargs: QMessageBox.Yes
def reject(*args, **kwargs):
    raise AssertionError(args[1:])
QMessageBox.critical = QMessageBox.warning = reject

outputs = root / '.build' / 'smoke'
outputs.mkdir(exist_ok=True)
os.chdir(outputs)
window = EnhancedControlPanel()
window.show()
window.open_importer_tab()
importer = window.findChild(ExcelImporter)
assert importer is not None
xlsx = outputs / 'participants.xlsx'
xls = outputs / 'participants.xls'
rows = [['Иванов', 'Иван', 12, 32, 1, 'Тренер'], ['Петров', 'Пётр', 12, 33, 1, 'Тренер']]
book = openpyxl.Workbook()
for row in rows:
    book.active.append(row)
book.save(xlsx)
old_book = xlwt.Workbook()
sheet = old_book.add_sheet('Test')
for row_index, row in enumerate(rows):
    for col, value in enumerate(row):
        sheet.write(row_index, col, value)
old_book.save(str(xls))
QFileDialog.getSaveFileName = lambda *args, **kwargs: ('', '')
window.open_report_generator_tab()
for file in (root / 'test_participants.csv', xlsx, xls):
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (str(file), '')
    importer.load_excel()
    assert len(window.tournament_data['participants']) >= 2
    print('PASS GUI import', file.suffix)
dataset = window.tournament_data
assert dataset['schedule']
assert window.findChild(TournamentManager).tournament_data is dataset
window.open_mat_schedule_tab()
mat_schedule = window.tab_widget.currentWidget()
mat_schedule.start_match(0)
assert dataset['schedule'][0]['status'] == 'В процессе'
panel = window.find_control_panel_by_mat(dataset['schedule'][0]['mat'])
assert panel.current_match_category == dataset['schedule'][0]['category']
mat_schedule.complete_match(0)
assert dataset['schedule'][0]['status'] == 'Завершен'
mat_schedule.reset_match(0)
assert dataset['schedule'][0]['status'] == 'Ожидание'
print('PASS GUI match start, complete, reset')
db.get_db_path = lambda: str(outputs / 'smoke.db')
panel.red.points = 3
panel.blue.points = 1
window.open_scoreboard_tab()
panel.send_scoreboard_update()
assert window.find_scoreboard_tab().red_points.text() == '3'
panel.save_current_match_result()
with db.get_connection() as connection:
    saved = connection.execute("SELECT score1, score2, winner FROM matches").fetchone()
    assert tuple(saved) == (3, 1, panel.red.name)
print('PASS saving match result to SQLite')
secondary = EnhancedControlPanel(is_secondary=True, server_host='127.0.0.1')
print('secondary constructed')
deadline = time.monotonic() + 3
while not secondary.tournament_data and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert secondary.tournament_data['schedule'][0]['match_id'] == dataset['schedule'][0]['match_id']
print('secondary received tournament')
secondary.open_scoreboard_tab()
panel.send_scoreboard_update()
deadline = time.monotonic() + 3
while secondary.find_scoreboard_tab().red_points.text() != '3' and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert secondary.find_scoreboard_tab().red_points.text() == '3'
print('PASS local and network scoreboards')
secondary.network_manager.send_message('match_control', {'command': 'start_timer', 'mat': panel.mat_number})
deadline = time.monotonic() + 3
while not panel.timer.isActive() and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert panel.timer.isActive()
panel.pause_timer()
secondary.close()
print('PASS secondary PC tournament synchronization and mat command')
report = window.findChild(ReportGenerator)
assert report.tournament_data is dataset
pdf = outputs / 'protocol.pdf'
QFileDialog.getSaveFileName = lambda *args, **kwargs: (str(pdf), '')
report.generate_report()
assert pdf.read_bytes().startswith(b'%PDF')
print('PASS PDF from independent work directory')
window.close()
assert not qt_errors
