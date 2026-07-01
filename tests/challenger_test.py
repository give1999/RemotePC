import asyncio
import json
import unittest
from unittest.mock import MagicMock, patch
import ctypes
import websockets

from server.input_emulation import InputEmulator
from server.power import PowerManager
from server.ws_server import WebSocketServer

class TestInputEmulatorEdgeCases(unittest.TestCase):
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move_clamping(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test negative coordinates (should clamp to 0)
        emulator.handle_mouse_move(-0.5, -2.0)
        mock_set_pos.assert_called_with(0, 0)
        
        # Test large coordinates (should clamp to width-1, height-1)
        emulator.handle_mouse_move(1.5, 3.0)
        mock_set_pos.assert_called_with(1919, 1079)
        
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move_nan_inf(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test NaN: should raise ValueError
        with self.assertRaises(ValueError):
            emulator.handle_mouse_move(float("nan"), 0.5)
        self.assertFalse(mock_set_pos.called)
            
        # Test Infinity: should raise OverflowError
        with self.assertRaises(OverflowError):
            emulator.handle_mouse_move(float("inf"), 0.5)
        self.assertFalse(mock_set_pos.called)

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag_clamping(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test negative coordinates for drag start (should clamp to 0)
        emulator.handle_mouse_drag(-0.5, -2.0, "start")
        mock_set_pos.assert_called_with(0, 0)
        
        # Test large coordinates for drag move (should clamp to width-1, height-1)
        emulator.handle_mouse_drag(1.5, 3.0, "move")
        mock_set_pos.assert_called_with(1919, 1079)

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag_nan_inf(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test NaN for drag: should raise ValueError
        with self.assertRaises(ValueError):
            emulator.handle_mouse_drag(float("nan"), 0.5, "move")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)
            
        # Test Infinity for drag: should raise OverflowError
        with self.assertRaises(OverflowError):
            emulator.handle_mouse_drag(float("inf"), 0.5, "move")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)

    @patch("server.input_emulation.SendInput")
    def test_key_press_edge_cases(self, mock_send_input):
        emulator = InputEmulator()
        
        # Test None and empty string: should not call SendInput or crash
        emulator.handle_key_press(None)
        emulator.handle_key_press("")
        self.assertFalse(mock_send_input.called)
        
        # Test long string
        emulator.handle_key_press("A" * 100)
        self.assertTrue(mock_send_input.called)
        self.assertEqual(mock_send_input.call_count, 100)
        
        # Test unexpected types (should raise AttributeError as they lack .lower())
        with self.assertRaises(AttributeError):
            emulator.handle_key_press(123)
        self.assertFalse(mock_send_input.called)
        with self.assertRaises(AttributeError):
            emulator.handle_key_press([123])
        self.assertFalse(mock_send_input.called)
        
        # Empty list evaluates to falsy and should return early without throwing
        emulator.handle_key_press([])

class TestPowerManagerEdgeCases(unittest.TestCase):
    def test_power_manager_invalid_commands(self):
        for dry_run in [True, False]:
            manager = PowerManager(dry_run=dry_run)
            
            # Test invalid commands (should log error and return False safely)
            self.assertFalse(manager.execute_command("invalid_command"))
            self.assertFalse(manager.execute_command(""))
            
            # Test None command (should log error and return False safely)
            self.assertFalse(manager.execute_command(None))
            
            # Test unexpected types (should log error and return False safely)
            self.assertFalse(manager.execute_command(123))
            self.assertFalse(manager.execute_command([]))

class TestWebSocketConcurrency(unittest.IsolatedAsyncioTestCase):
    async def test_rapid_concurrency(self):
        server = WebSocketServer(host="127.0.0.1", port=8084, dry_run=True)
        # Mock emulator and power manager to avoid actual OS input simulation
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        
        # Mock screen capturer to avoid CPU/IO overhead and dependency on GUI session
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_jpeg")
        
        await server.start()
        
        async def mock_client():
            try:
                async with websockets.connect("ws://127.0.0.1:8084") as ws:
                    # Read a frame
                    frame = await ws.recv()
                    self.assertEqual(frame, b"fake_jpeg")
                    # Send a control command
                    cmd = {"type": "mouse_move", "x": 0.5, "y": 0.5}
                    await ws.send(json.dumps(cmd))
                    # Wait briefly to simulate interaction
                    await asyncio.sleep(0.01)
            except Exception:
                pass

        # Spawn 50 concurrent client connections
        num_clients = 50
        tasks = [asyncio.create_task(mock_client()) for _ in range(num_clients)]
        
        # Wait for all clients to finish. Set a 5.0 second timeout to detect deadlocks.
        try:
            await asyncio.wait_for(asyncio.gather(*tasks), timeout=5.0)
        except asyncio.TimeoutError:
            self.fail("Concurrent WebSocket connections deadlocked or timed out")
        
        # Give the server loop a moment to handle all disconnections and run finalizers
        await asyncio.sleep(0.1)
        
        # Verify no clients remain registered
        self.assertEqual(len(server.clients), 0, f"Leaked clients: {len(server.clients)}")
        
        await server.stop()

if __name__ == "__main__":
    unittest.main()
