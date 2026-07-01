import asyncio
import json
import subprocess
import unittest
from unittest.mock import MagicMock, patch

import ctypes
from server.screen import ScreenCapturer
from server.input_emulation import InputEmulator
from server.power import PowerManager
from server.ws_server import WebSocketServer

import websockets

class TestScreenCapturer(unittest.TestCase):
    def test_jpeg_capture_output(self):
        capturer = ScreenCapturer(quality=50)
        try:
            frame_bytes = capturer.capture()
            self.assertIsInstance(frame_bytes, bytes)
            self.assertTrue(len(frame_bytes) > 0)
            self.assertEqual(frame_bytes[:2], b"\xff\xd8")
        finally:
            capturer.close()

class TestPowerManager(unittest.TestCase):
    def test_dry_run_execution(self):
        manager = PowerManager(dry_run=True)
        self.assertTrue(manager.execute_command("shutdown"))
        self.assertTrue(manager.execute_command("reboot"))
        self.assertTrue(manager.execute_command("sleep"))
        self.assertTrue(manager.execute_command("lock"))
        self.assertFalse(manager.execute_command("invalid_command"))

    @patch("subprocess.run")
    def test_normal_execution(self, mock_run):
        manager = PowerManager(dry_run=False)
        self.assertTrue(manager.execute_command("lock"))
        mock_run.assert_called_once_with(
            ["rundll32.exe", "user32.dll,LockWorkStation"],
            check=True,
            shell=False
        )

class TestInputEmulator(unittest.TestCase):
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        emulator.handle_mouse_move(0.5, 0.5)
        mock_set_pos.assert_called_once_with(960, 540)

    @patch("server.input_emulation.SendInput")
    def test_mouse_click(self, mock_send_input):
        emulator = InputEmulator()
        
        emulator.handle_mouse_click("left", "click")
        self.assertTrue(mock_send_input.called)
        self.assertEqual(mock_send_input.call_args[0][0], 2)

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        emulator.handle_mouse_drag(0.2, 0.3, "start")
        mock_set_pos.assert_called_once_with(384, 324)
        self.assertTrue(mock_send_input.called)

    @patch("server.input_emulation.SendInput")
    def test_key_press_special(self, mock_send_input):
        emulator = InputEmulator()
        emulator.handle_key_press("enter")
        self.assertTrue(mock_send_input.called)
        
        args = mock_send_input.call_args[0]
        self.assertEqual(args[0], 2)
        inputs = args[1]
        self.assertEqual(inputs[0].ii.ki.wVk, 0x0D)

    @patch("server.input_emulation.SendInput")
    def test_key_press_unicode(self, mock_send_input):
        emulator = InputEmulator()
        emulator.handle_key_press("A")
        self.assertTrue(mock_send_input.called)
        
        args = mock_send_input.call_args[0]
        inputs = args[1]
        self.assertEqual(inputs[0].ii.ki.wScan, ord("A"))
        self.assertEqual(inputs[0].ii.ki.dwFlags & 0x0004, 0x0004)

class TestServerIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_websocket_routing(self):
        server = WebSocketServer(host="127.0.0.1", port=8083, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_jpeg")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8083") as ws:
                frame = await ws.recv()
                self.assertEqual(frame, b"fake_jpeg")
                
                cmd = {"type": "mouse_move", "x": 0.5, "y": 0.6}
                await ws.send(json.dumps(cmd))
                
                await asyncio.sleep(0.1)
                server.emulator.handle_mouse_move.assert_called_once_with(0.5, 0.6)
                
                cmd_power = {"type": "power", "command": "lock"}
                await ws.send(json.dumps(cmd_power))
                
                await asyncio.sleep(0.1)
                server.power_manager.execute_command.assert_called_once_with("lock")
        finally:
            await server.stop()

class TestAutostartScripts(unittest.TestCase):
    def test_install_script_exists_and_contains_keywords(self):
        import os
        script_path = os.path.join("server", "install_autostart.ps1")
        self.assertTrue(os.path.exists(script_path))
        with open(script_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        keywords = ["schtasks", "RemotePCServer", "/rl highest", "/sc onlogon"]
        for kw in keywords:
            self.assertIn(kw, content)

    def test_uninstall_script_exists_and_contains_keywords(self):
        import os
        script_path = os.path.join("server", "uninstall_autostart.ps1")
        self.assertTrue(os.path.exists(script_path))
        with open(script_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        keywords = ["schtasks", "RemotePCServer", "/delete"]
        for kw in keywords:
            self.assertIn(kw, content)

class TestServerSafetyHardening(unittest.IsolatedAsyncioTestCase):
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move_validation(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test NaN: should raise ValueError
        with self.assertRaises(ValueError):
            emulator.handle_mouse_move(float("nan"), 0.5)
        self.assertFalse(mock_set_pos.called)
        
        # Test Infinity: should raise OverflowError
        with self.assertRaises(OverflowError):
            emulator.handle_mouse_move(0.5, float("inf"))
        self.assertFalse(mock_set_pos.called)
        
        # Test non-convertible type: should raise ValueError
        with self.assertRaises(ValueError):
            emulator.handle_mouse_move("not_a_float", 0.5)
        self.assertFalse(mock_set_pos.called)

        # Test valid coordinate clamping
        emulator.handle_mouse_move(1.5, -0.5)
        # Should be clamped to 1.0, 0.0 -> pixel: 1919, 0
        mock_set_pos.assert_called_with(1919, 0)

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag_validation(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test NaN: should raise ValueError
        with self.assertRaises(ValueError):
            emulator.handle_mouse_drag(float("nan"), 0.5, "start")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)
        
        # Test Infinity: should raise OverflowError
        with self.assertRaises(OverflowError):
            emulator.handle_mouse_drag(0.5, float("-inf"), "move")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)
        
        # Test non-convertible type: should raise ValueError
        with self.assertRaises(ValueError):
            emulator.handle_mouse_drag("abc", 0.5, "end")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)

    @patch("server.input_emulation.SendInput")
    def test_key_press_non_string(self, mock_send_input):
        emulator = InputEmulator()
        
        # Test non-string input: should raise AttributeError
        with self.assertRaises(AttributeError):
            emulator.handle_key_press(12345)
        self.assertFalse(mock_send_input.called)
        
        with self.assertRaises(AttributeError):
            emulator.handle_key_press(["enter"])
        self.assertFalse(mock_send_input.called)

    async def test_concurrent_connection_rejection(self):
        server = WebSocketServer(host="127.0.0.1", port=8096, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            # Client 1 connects successfully
            ws1 = await websockets.connect("ws://127.0.0.1:8096")
            frame = await ws1.recv()
            self.assertEqual(frame, b"fake_frame")
            
            # Client 2 tries to connect and should be rejected/closed with 1013 during handshake
            try:
                await websockets.connect("ws://127.0.0.1:8096")
                self.fail("Concurrent connection was not rejected")
            except websockets.exceptions.InvalidStatusCode as e:
                self.assertEqual(e.status_code, 1013)
            
            await ws1.close()
        finally:
            await server.stop()

if __name__ == "__main__":
    unittest.main()
