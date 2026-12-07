# Программа проведения турниров

## Настольные приложения

На компьютере секретариата запустите [MVPSportV2-Secretariat.exe](dist/MVPSportV2-Secretariat.exe). На судейских компьютерах запустите [MVPSportV2-MatDesk.exe](dist/MVPSportV2-MatDesk.exe) и введите адрес из окна секретариата. [Инструкция для настольной версии](docs/DESKTOP_APPS.md)

## Сетевая версия с браузерным секретариатом

1. На компьютере секретариата запустите [TournamentServer.exe](releases/pilot/TournamentServer.exe).
2. На каждом судейском компьютере запустите [MatDesk.exe](releases/pilot/MatDesk.exe).
3. Введите адрес сервера и ключ ковра из окна сервера. Для первой проверки можно загрузить [пример списка участников](samples/participants/pilot-roster.csv).

[Инструкция по запуску и проведению турнира](docs/README_pilot.md) · [Архитектура и бизнес-процессы](docs/ARCHITECTURE.md)

## Папки

| Папка | Содержимое |
|---|---|
| [releases/pilot](releases/pilot/) | Готовые EXE сервера и пульта |
| [projects/server](projects/server/) | Сервер API, SQLite, браузерный секретариат, расписание и сетевое табло |
| [projects/mat_desk](projects/mat_desk/) | Настольный судейский пульт и HDMI-табло |
| [projects/shared](projects/shared/) | Общие алгоритмы жеребьёвки и расписания |
| [projects/legacy](projects/legacy/) | Исходники прежней версии, её настройки, локальная база и сценарии проверки |
| [releases/legacy](releases/legacy/) | Готовый EXE прежней версии |
| [docs](docs/) | Инструкции и описание архитектуры |
| [samples](samples/) | Примеры списков участников, старых JSON-турниров и протоколов |
| [assets](assets/) | Общая иконка для сборок |
| [archive](archive/) | Исходный RAR-архив |

В `.build` находятся служебные материалы сборки и старое окружение. Для запуска из исходников создайте новое окружение по инструкции. Сервер, запущенный двойным щелчком, создаёт конфигурацию и рабочую SQLite рядом с EXE. Судейский пульт хранит ожидающие результаты в `%LOCALAPPDATA%\MVPSportV2`.
