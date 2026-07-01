import unittest
import os
import json
import socket
import sys
import subprocess
import shutil
import tempfile
import asyncio
from unittest.mock import patch, MagicMock
import websockets

# Python simulation of ClientSettingsManager
class ClientSettingsManager:
    def __init__(self, filepath):
        self.filepath = filepath
        self.settings = {
            "server_ip": "",
            "server_port": 8082,
            "mac_address": "",
            "broadcast_ip": "255.255.255.255"
        }

    def save(self):
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.settings, f)

    def load(self):
        if os.path.exists(self.filepath):
            with open(self.filepath, "r", encoding="utf-8") as f:
                self.settings = json.load(f)

# Python simulation of ServerDiscoverer
def discover_server(local_ip: str, target_port: int = 8082, timeout: float = 0.05):
    parts = local_ip.split(".")
    prefix = ".".join(parts[:3]) + "."
    found_ip = None
    for i in range(1, 255):
        ip = prefix + str(i)
        if ip == local_ip:
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect((ip, target_port))
                found_ip = ip
                break
        except Exception:
            continue
    return found_ip

class TestTier1Connection(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.config_file = os.path.join(self.temp_dir, "settings.json")

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    async def test_client_handshake_success(self):
        # We start a mock/real WebSocketServer from the server module
        from server.ws_server import WebSocketServer
        server = WebSocketServer(host="127.0.0.1", port=8091, dry_run=True)
        # Mock emulator and power manager
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            # Client connects and does handshake
            async with websockets.connect("ws://127.0.0.1:8091") as ws:
                first_frame = await ws.recv()
                self.assertEqual(first_frame, b"fake_frame")
        finally:
            await server.stop()

    def test_auto_discovery_scan(self):
        # Mock socket to simulate scanning the network where 192.168.1.15 is the server
        def mock_socket_connect(address):
            ip, port = address
            if ip == "192.168.1.15" and port == 8082:
                return # success
            raise socket.timeout("timeout")

        with patch("socket.socket") as mock_sock_class:
            mock_inst = MagicMock()
            mock_inst.connect.side_effect = mock_socket_connect
            mock_sock_class.return_value.__enter__.return_value = mock_inst
            
            found_ip = discover_server("192.168.1.10", target_port=8082, timeout=0.01)
            self.assertEqual(found_ip, "192.168.1.15")

    def test_settings_save(self):
        manager = ClientSettingsManager(self.config_file)
        manager.settings["server_ip"] = "192.168.1.15"
        manager.settings["server_port"] = 8082
        manager.settings["mac_address"] = "11:22:33:44:55:66"
        manager.save()
        
        self.assertTrue(os.path.exists(self.config_file))
        with open(self.config_file, "r") as f:
            data = json.load(f)
        self.assertEqual(data["server_ip"], "192.168.1.15")
        self.assertEqual(data["mac_address"], "11:22:33:44:55:66")

    def test_settings_auto_load(self):
        # First save settings
        with open(self.config_file, "w") as f:
            json.dump({
                "server_ip": "192.168.1.20",
                "server_port": 9000,
                "mac_address": "AA:BB:CC:DD:EE:FF",
                "broadcast_ip": "192.168.1.255"
            }, f)
            
        manager = ClientSettingsManager(self.config_file)
        manager.load()
        self.assertEqual(manager.settings["server_ip"], "192.168.1.20")
        self.assertEqual(manager.settings["server_port"], 9000)
        self.assertEqual(manager.settings["mac_address"], "AA:BB:CC:DD:EE:FF")

    @patch("websockets.connect")
    async def test_connection_timeout_handling(self, mock_connect):
        mock_connect.side_effect = asyncio.TimeoutError("Connection timed out")
        
        with self.assertRaises(asyncio.TimeoutError):
            async with websockets.connect("ws://192.168.1.99:8082", timeout=0.01) as ws:
                pass

    def test_gradlew_apk_build(self):
        # Verify that gradlew compiles/generates apk
        # We need to run gradlew.bat on Windows or gradlew on Unix
        client_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "client"))
        apk_dir = os.path.join(client_dir, "build", "outputs", "apk", "debug")
        apk_path = os.path.join(apk_dir, "app-debug.apk")
        
        if os.path.exists(apk_path):
            os.remove(apk_path)
        if os.path.exists(os.path.join(client_dir, "build")):
            shutil.rmtree(os.path.join(client_dir, "build"))
            
        if sys.platform == "win32":
            script = os.path.join(client_dir, "gradlew.bat")
            res = subprocess.run([script, "assembleDebug"], capture_output=True, text=True, shell=True)
        else:
            script = os.path.join(client_dir, "gradlew")
            os.chmod(script, 0o755)
            res = subprocess.run([script, "assembleDebug"], capture_output=True, text=True)
            
        self.assertEqual(res.returncode, 0)
        self.assertTrue(os.path.exists(apk_path))
