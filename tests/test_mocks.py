import sys
import subprocess
import os
import shutil
import socket
import json
import time
import unittest
from tests.mocks.websocket_server import WebSocketServer
from tests.mocks import input_emulator
from tests.mocks import power_controller

class TestMocks(unittest.TestCase):
    def test_gradlew_stub(self):
        apk_dir = os.path.join("client", "build", "outputs", "apk", "debug")
        apk_path = os.path.join(apk_dir, "app-debug.apk")
        if os.path.exists(apk_path):
            os.remove(apk_path)
        if os.path.exists(os.path.join("client", "build")):
            shutil.rmtree(os.path.join("client", "build"))

        if sys.platform == "win32":
            script = os.path.abspath(os.path.join("client", "gradlew.bat"))
            res = subprocess.run([script, "assembleDebug"], capture_output=True, text=True, shell=True)
        else:
            script = os.path.abspath(os.path.join("client", "gradlew"))
            os.chmod(script, 0o755)
            res = subprocess.run([script, "assembleDebug"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertTrue(os.path.exists(apk_path))

    def test_websocket_server(self):
        server = WebSocketServer(port=8082)
        server.start()
        client = None
        try:
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client.connect(("127.0.0.1", 8082))
            
            handshake = (
                "GET / HTTP/1.1\r\n"
                "Host: localhost:8082\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            client.sendall(handshake.encode("utf-8"))
            
            response = client.recv(4096).decode("utf-8")
            self.assertIn("101 Switching Protocols", response)
            self.assertIn("Sec-WebSocket-Accept: mhDbYEt9iwTLkFkSOzbh2Wt6G3E=", response)
            
            msg = '{"type": "mouse_move"}'
            msg_bytes = msg.encode("utf-8")
            
            mask = b"\x01\x02\x03\x04"
            masked_payload = bytearray(msg_bytes[i] ^ mask[i % 4] for i in range(len(msg_bytes)))
            
            frame = bytearray()
            frame.append(0x81)
            frame.append(0x80 | len(msg_bytes))
            frame.extend(mask)
            frame.extend(masked_payload)
            
            client.sendall(frame)
            
            time.sleep(0.2)
            
            history = server.get_history()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0], {"type": "mouse_move"})
            
            server.send_text("hello from server")
            
            res_header = client.recv(2)
            self.assertEqual(len(res_header), 2)
            self.assertEqual(res_header[0], 0x81)
            payload_len = res_header[1] & 0x7F
            res_payload = client.recv(payload_len)
            self.assertEqual(res_payload.decode("utf-8"), "hello from server")
        finally:
            if client:
                try:
                    client.close()
                except Exception:
                    pass
            server.stop()

    def test_input_emulator(self):
        input_emulator.event_log.clear()
        input_emulator.patch_modules()
        try:
            import pyautogui as pg
            pg.moveTo(100, 200)
            pg.click(100, 200, button="right")
            
            import mouse as m
            m.click(button="left")
            
            import keyboard as k
            k.write("hello")
            
            events = input_emulator.event_log.get_events()
            self.assertEqual(len(events), 4)
            self.assertEqual(events[0], {"type": "mouse_move", "x": 100, "y": 200, "duration": 0.0})
            self.assertEqual(events[1], {"type": "mouse_click", "x": 100, "y": 200, "button": "right"})
            self.assertEqual(events[2], {"type": "mouse_click", "button": "left"})
            self.assertEqual(events[3], {"type": "keyboard_write", "text": "hello", "delay": 0})
        finally:
            input_emulator.unpatch_modules()

    def test_power_controller(self):
        os.environ["DRY_RUN"] = "1"
        
        if os.path.exists(power_controller.LOG_PATH):
            os.remove(power_controller.LOG_PATH)
            
        self.assertTrue(power_controller.shutdown())
        self.assertTrue(power_controller.reboot())
        self.assertTrue(power_controller.sleep())
        self.assertTrue(power_controller.lock())
        
        self.assertTrue(os.path.exists(power_controller.LOG_PATH))
        with open(power_controller.LOG_PATH, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
        self.assertEqual(len(lines), 4)
        cmds = [json.loads(line)["command"] for line in lines]
        self.assertEqual(cmds, ["shutdown", "reboot", "sleep", "lock"])
        
        power_controller.patch_system_calls()
        try:
            os.system("shutdown /s /t 0")
            subprocess.run(["shutdown", "/r", "/t", "0"])
            
            with open(power_controller.LOG_PATH, "r", encoding="utf-8") as f:
                lines = f.readlines()
            
            self.assertEqual(len(lines), 6)
            cmds = [json.loads(line)["command"] for line in lines]
            self.assertEqual(cmds[-2], "shutdown")
            self.assertEqual(cmds[-1], "reboot")
        finally:
            power_controller.unpatch_system_calls()
