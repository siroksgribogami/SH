import sys
import argparse

def main():
    from PyQt5.QtWidgets import QApplication
    from ui.main_window import EnhancedControlPanel
    from core.utils import get_local_ip
    from core.qss_loader import apply_qss_to_app

    app = QApplication(sys.argv)
    
    # Аргументы командной строки
    parser = argparse.ArgumentParser(description='Система управления борьбой')
    parser.add_argument('--secondary', action='store_true', help='Запуск в режиме второго ПК')
    parser.add_argument('--server', type=str, help='IP адрес сервера для подключения', default=get_local_ip())
    args = parser.parse_args()
    
    # Загрузка стилей из файла
    apply_qss_to_app(app)
    
    # Запуск приложения в соответствующем режиме
    if args.secondary:
        print(f"Запуск в режиме второго ПК. Подключение к серверу: {args.server}")
        main_window = EnhancedControlPanel(is_secondary=True, server_host=args.server)
    else:
        local_ip = get_local_ip()
        print(f"Запуск в режиме основного ПК. IP сервера: {local_ip}")
        print(f"Для подключения второго ПК используйте: python main.py --secondary --server {local_ip}")
        main_window = EnhancedControlPanel(is_secondary=False)
    
    main_window.show()
    
    return app.exec_()

if __name__ == "__main__":
    sys.exit(main())
