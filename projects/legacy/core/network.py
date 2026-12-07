import codecs
import socket
import threading
import json
import time
from core.constants import NETWORK_PORT

class NetworkManager:
    def __init__(self):
        self.server_socket = None
        self.client_sockets = []
        self.is_server = False
        self.running = False
        self.message_handlers = {}
        self.send_lock = threading.Lock()
        # Добавляем обработчик запросов обновления
        self.register_handler('request_scoreboard_update', self.handle_request_update)
        self.register_handler('scoreboard_update', self.handle_scoreboard_update)

    def handle_request_update(self, message, client_socket):
        """Обрабатывает запросы обновления от клиентов"""
        print(f"[СЕРВЕР] Получен запрос обновления от клиента")
        
    def handle_scoreboard_update(self, message, client_socket):
        """Обрабатывает обновления табло"""
        print(f"[СЕРВЕР] Получено обновление табло: {message}")
        # Пересылаем сообщение всем клиентам
        if self.is_server:
            message_bytes = json.dumps(message, default=str).encode('utf-8')
            self._send_to_clients(message_bytes, exclude=client_socket)

    def _send_to_clients(self, payload, exclude=None):
        with self.send_lock:
            for client in self.client_sockets[:]:
                if client is exclude:
                    continue
                try:
                    client.sendall(payload)
                except OSError:
                    client.close()

    def start_server(self, host='0.0.0.0', port=NETWORK_PORT):
        """Запуск сервера"""
        try:
            self.is_server = True
            self.running = True
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((host, port))
            self.server_socket.listen(5)
            
            # Запуск потока для принятия подключений
            accept_thread = threading.Thread(target=self._accept_connections)
            accept_thread.daemon = True
            accept_thread.start()
            print(f"Сервер запущен на {host}:{port}")
            return True
        except Exception as e:
            print(f"Ошибка запуска сервера: {e}")
            self.running = False
            self.is_server = False
            if self.server_socket is not None:
                self.server_socket.close()
                self.server_socket = None
            return False
    
    def connect_to_server(self, host, port=NETWORK_PORT):
        """Подключение к серверу"""
        try:
            self.is_server = False
            self.running = True
            client_socket = socket.create_connection((host, port), timeout=1)
            client_socket.settimeout(None)
            self.client_sockets.append(client_socket)
            
            # Запуск потока для приема сообщений
            receive_thread = threading.Thread(target=self._receive_messages, args=(client_socket,))
            receive_thread.daemon = True
            receive_thread.start()
            print(f"Успешно подключено к серверу {host}:{port}")
            return True
        except Exception as e:
            self.running = False
            print(f"Ошибка подключения к серверу {host}:{port}: {e}")
            return False
    
    def _accept_connections(self):
        """Принятие входящих подключений"""
        while self.running:
            try:
                client_socket, addr = self.server_socket.accept()
                print(f"Подключен клиент: {addr}")
                self.client_sockets.append(client_socket)
                
                # Запуск потока для приема сообщений от клиента
                receive_thread = threading.Thread(target=self._receive_messages, args=(client_socket,))
                receive_thread.daemon = True
                receive_thread.start()
            except:
                break
    
    def _receive_messages(self, client_socket):
        """Прием сообщений от клиента"""
        decoder = json.JSONDecoder()
        utf8 = codecs.getincrementaldecoder("utf-8")()
        pending = ""
        try:
            while self.running:
                data = client_socket.recv(4096)
                if not data:
                    break
                pending += utf8.decode(data)
                while pending:
                    pending = pending.lstrip()
                    try:
                        message, end = decoder.raw_decode(pending)
                    except json.JSONDecodeError:
                        break
                    pending = pending[end:]
                    if isinstance(message, dict):
                        self._handle_message(message, client_socket)
                if len(pending) > 16 * 1024 * 1024:
                    break
        except (OSError, UnicodeError):
            pass
        finally:
            with self.send_lock:
                if client_socket in self.client_sockets:
                    self.client_sockets.remove(client_socket)
                client_socket.close()

    def _handle_message(self, message, client_socket):
        """Обработка входящих сообщений"""
        message_type = message.get('type')
        if message_type in self.message_handlers:
            self.message_handlers[message_type](message, client_socket)
    
    def send_message(self, message_type, data, recipient=None):
        """Отправка сообщения"""
        message = {
            'type': message_type,
            'data': data,
            'timestamp': time.time()
        }
        
        try:
            message_bytes = json.dumps(message, default=str).encode('utf-8')
            
            if recipient is None:
                self._send_to_clients(message_bytes)
            else:
                with self.send_lock:
                    recipient.sendall(message_bytes)
        except Exception as e:
            print(f"Ошибка отправки сообщения: {e}")
    
    def register_handler(self, message_type, handler):
        """Регистрация обработчика сообщений"""
        self.message_handlers[message_type] = handler
    
    def stop(self):
        """Остановка сетевого менеджера"""
        self.running = False
        for client in self.client_sockets[:]:
            try:
                client.close()
            except:
                pass
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
