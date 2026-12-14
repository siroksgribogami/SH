# SHARK

Локальная система турниров. [Инструкция со снимками экранов (PDF)](SHARK.pdf) · [Текстовая версия](INSTRUCTION_FOR_MISHA.txt).

- `SharkServer.exe` — сервер с веб-секретариатом, расписанием и табло.
- `SharkDesk.exe` — судейский пульт Windows.
- `projects/server`, `projects/mat_desk`, `projects/shared` — сервер, пульт и общая логика.

## Сборка в Windows из корня проекта

Закрой обе программы перед заменой файлов.

```powershell
python -m pip install -r requirements-pilot.txt pyinstaller
python -m PyInstaller --noconfirm --distpath . --workpath .build projects/server/TournamentServer.spec
python -m PyInstaller --noconfirm --distpath . --workpath .build projects/mat_desk/MatDesk.spec
```

По умолчанию сервер слушает порт 18763. Используй доверенную локальную сеть.
База и ключи создаются локально. Для переноса турнира нужна резервная копия.
Старые идентификаторы настроек и формата JSON сохранены для совместимости.
