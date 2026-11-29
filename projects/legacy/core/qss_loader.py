"""
Утилита для загрузки QSS стилей из файла
"""
import os
from pathlib import Path


def load_qss_file(qss_file_path=None):
    """
    Загружает QSS стили из файла
    
    :param qss_file_path: Путь к QSS файлу. Если None, используется ui/styles.qss
    :return: Строка с QSS стилями или None в случае ошибки
    """
    if qss_file_path is None:
        # Определяем путь к файлу стилей относительно корня проекта
        current_dir = Path(__file__).parent.parent
        qss_file_path = current_dir / "ui" / "styles.qss"
    else:
        qss_file_path = Path(qss_file_path)
    
    try:
        if not qss_file_path.exists():
            print(f"Предупреждение: Файл стилей не найден: {qss_file_path}")
            return None
        
        with open(qss_file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        print(f"Ошибка при загрузке QSS файла: {e}")
        return None


def apply_qss_to_app(app, qss_file_path=None):
    """
    Применяет QSS стили к QApplication
    
    :param app: Экземпляр QApplication
    :param qss_file_path: Путь к QSS файлу. Если None, используется ui/styles.qss
    """
    qss_content = load_qss_file(qss_file_path)
    if qss_content:
        app.setStyleSheet(qss_content)
        print(f"QSS стили успешно загружены из файла")
    else:
        print("Не удалось загрузить QSS стили, используются стили по умолчанию")

