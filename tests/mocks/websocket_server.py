import socket
import threading
import hashlib
import base64
import struct
import json

class WebSocketServer:
    def __init__(self, host="127.0.0.1", port=8082):
        self.host = host
        self.port = port
        self.server_socket = None
        self.clients = []
        self.history = []
        self.history_lock = threading.Lock()
        self.clients_lock = threading.Lock()
        self.thread = None
        self.running = False

    def start(self):
        self.running = True
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        self.thread = threading.Thread(target=self._accept_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass
        with self.clients_lock:
            for client in self.clients:
                try:
                    client.close()
                except Exception:
                    pass
            self.clients.clear()
        if self.thread:
            self.thread.join(timeout=1.0)

    def _accept_loop(self):
        while self.running:
            try:
                client_socket, addr = self.server_socket.accept()
                if not self.running:
                    client_socket.close()
                    break
                t = threading.Thread(target=self._client_handler, args=(client_socket,), daemon=True)
                t.start()
            except Exception:
                break

    def _client_handler(self, client_socket):
        try:
            request = client_socket.recv(4096).decode("utf-8", errors="ignore")
            if not request:
                client_socket.close()
                return

            headers = {}
            for line in request.split("\r\n")[1:]:
                if not line:
                    continue
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            key = headers.get("sec-websocket-key")
            if not key:
                client_socket.close()
                return

            guid = "258EAFA5-E914-47DA-95CA-C5ABDC48B446"
            accept_val = base64.b64encode(hashlib.sha1((key + guid).encode("utf-8")).digest()).decode("utf-8")

            handshake_response = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_val}\r\n\r\n"
            )
            client_socket.sendall(handshake_response.encode("utf-8"))

            with self.clients_lock:
                self.clients.append(client_socket)

            while self.running:
                header = self._recv_exact(client_socket, 2)
                if not header:
                    break
                b1, b2 = header
                opcode = b1 & 0x0F
                masked = (b2 & 0x80) != 0
                payload_len = b2 & 0x7F

                if opcode == 8:
                    break

                if payload_len == 126:
                    len_bytes = self._recv_exact(client_socket, 2)
                    if not len_bytes:
                        break
                    payload_len = struct.unpack("!H", len_bytes)[0]
                elif payload_len == 127:
                    len_bytes = self._recv_exact(client_socket, 8)
                    if not len_bytes:
                        break
                    payload_len = struct.unpack("!Q", len_bytes)[0]

                mask_key = None
                if masked:
                    mask_key = self._recv_exact(client_socket, 4)
                    if not mask_key:
                        break

                payload = self._recv_exact(client_socket, payload_len)
                if payload is None:
                    break

                if masked and mask_key:
                    payload = bytearray(payload[i] ^ mask_key[i % 4] for i in range(payload_len))

                if opcode == 1:
                    text_data = payload.decode("utf-8", errors="ignore")
                    try:
                        json_data = json.loads(text_data)
                        with self.history_lock:
                            self.history.append(json_data)
                    except json.JSONDecodeError:
                        with self.history_lock:
                            self.history.append(text_data)
                elif opcode == 2:
                    with self.history_lock:
                        self.history.append({"type": "binary", "data_len": len(payload)})
        except Exception:
            pass
        finally:
            with self.clients_lock:
                if client_socket in self.clients:
                    self.clients.remove(client_socket)
            try:
                client_socket.close()
            except Exception:
                pass

    def _recv_exact(self, sock, num_bytes):
        data = bytearray()
        while len(data) < num_bytes:
            packet = sock.recv(num_bytes - len(data))
            if not packet:
                return None
            data.extend(packet)
        return data

    def send_frame(self, opcode, payload):
        header = bytearray()
        header.append(0x80 | opcode)
        payload_len = len(payload)

        if payload_len <= 125:
            header.append(payload_len)
        elif payload_len <= 65535:
            header.append(126)
            header.extend(struct.pack("!H", payload_len))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", payload_len))

        frame = header + payload

        with self.clients_lock:
            for client in list(self.clients):
                try:
                    client.sendall(frame)
                except Exception:
                    try:
                        client.close()
                    except Exception:
                        pass
                    if client in self.clients:
                        self.clients.remove(client)

    def send_text(self, text):
        self.send_frame(1, text.encode("utf-8"))

    def send_binary(self, data):
        self.send_frame(2, data)

    def get_history(self):
        with self.history_lock:
            return list(self.history)

    def clear_history(self):
        with self.history_lock:
            self.history.clear()
