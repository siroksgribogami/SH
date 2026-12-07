import sys
import argparse
from pathlib import Path

def main(argv=None):
    from PyQt5.QtWidgets import QApplication, QInputDialog
    from ui.main_window import EnhancedControlPanel
    from core.utils import get_local_ip
    from core.qss_loader import apply_qss_to_app

    app = QApplication(sys.argv)
    
    # Аргументы командной строки
    parser = argparse.ArgumentParser(description='Система управления борьбой')
    parser.add_argument('--secondary', action='store_true',
                        default=Path(sys.executable).stem.lower().endswith("-matdesk"),
                        help='Запуск в режиме второго ПК')
    parser.add_argument('--server', help='Адрес секретариата в формате IP или IP:порт')
    parser.add_argument('--port', type=int, help='Порт секретариата')
    args = parser.parse_args(argv)
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("Укажите порт от 1 до 65535.")
    
    # Загрузка стилей из файла
    apply_qss_to_app(app)
    
    # Запуск приложения в соответствующем режиме
    if args.secondary:
        address = args.server
        if not address:
            address, accepted = QInputDialog.getText(None, "Подключение к секретариату",
                                                     "IP-адрес или IP:порт:")
            if not accepted or not address.strip():
                return 0
        host, separator, port = address.strip().partition(":")
        if separator and (not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535):
            parser.error("Укажите порт от 1 до 65535.")
        main_window = EnhancedControlPanel(is_secondary=True, server_host=host,
                                           port=int(port) if separator else args.port)
    else:
        local_ip = get_local_ip()
        print(f"Запуск в режиме основного ПК. IP сервера: {local_ip}")
        print(f"Для подключения второго ПК используйте: python main.py --secondary --server {local_ip}")
        main_window = EnhancedControlPanel(is_secondary=False, port=args.port)
    
    main_window.show()
    
    return app.exec_()

if __name__ == "__main__":
    sys.exit(main())
