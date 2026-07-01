import asyncio
import json
import logging
import unittest
from unittest.mock import MagicMock, patch

import ctypes
import websockets

from server.input_emulation import InputEmulator
from server.power import PowerManager
from server.ws_server import WebSocketServer


class TestInputEmulatorAdversarial(unittest.TestCase):
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move_extreme_values(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()

        # 1. Negative coordinates: should clamp to 0
        emulator.handle_mouse_move(-0.5, -100.0)
        mock_set_pos.assert_called_with(0, 0)

        # 2. Coordinates greater than 1.0: should clamp to screen_dimension - 1
        emulator.handle_mouse_move(1.5, 2.0)
        mock_set_pos.assert_called_with(1919, 1079)

        # 3. NaN coordinates: should handle safely without exceptions and not set position
        mock_set_pos.reset_mock()
        emulator.handle_mouse_move(float("nan"), 0.5)
        self.assertFalse(mock_set_pos.called)
        emulator.handle_mouse_move(0.5, float("nan"))
        self.assertFalse(mock_set_pos.called)

        # 4. Infinity coordinates: should handle safely without exceptions and not set position
        emulator.handle_mouse_move(float("inf"), 0.5)
        self.assertFalse(mock_set_pos.called)
        emulator.handle_mouse_move(0.5, float("-inf"))
        self.assertFalse(mock_set_pos.called)

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag_extreme_values(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1000 if code == 0 else 1000
        emulator = InputEmulator()

        # 1. Negative coordinates
        emulator.handle_mouse_drag(-0.1, -0.2, "start")
        mock_set_pos.assert_called_with(0, 0)
        self.assertTrue(mock_send_input.called)

        # 2. Coordinates greater than 1.0
        emulator.handle_mouse_drag(1.1, 1.2, "move")
        mock_set_pos.assert_called_with(999, 999)

        # 3. NaN coordinates: should handle safely without exceptions and not set position
        mock_set_pos.reset_mock()
        mock_send_input.reset_mock()
        emulator.handle_mouse_drag(float("nan"), 0.5, "move")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)

        # 4. Infinity coordinates: should handle safely without exceptions and not set position
        emulator.handle_mouse_drag(float("inf"), 0.5, "end")
        self.assertFalse(mock_set_pos.called)
        self.assertFalse(mock_send_input.called)

    @patch("server.input_emulation.SendInput")
    def test_key_press_unexpected_and_long(self, mock_send_input):
        emulator = InputEmulator()

        # Empty key press: should return early
        emulator.handle_key_press("")
        self.assertFalse(mock_send_input.called)

        # Long strings: should process and call SendInput for each char without crashing
        long_str = "A" * 1000
        emulator.handle_key_press(long_str)
        self.assertTrue(mock_send_input.called)
        # 1000 unicode characters = 1000 down + 1000 up inputs, but SendInput is called per char
        self.assertEqual(mock_send_input.call_count, 1000)

        # Unexpected unicode chars (e.g. Emoji / high code points)
        mock_send_input.reset_mock()
        emulator.handle_key_press("😊")
        self.assertFalse(mock_send_input.called)


class TestPowerManagerAdversarial(unittest.TestCase):
    def test_power_manager_invalid_commands_dry_run(self):
        manager = PowerManager(dry_run=True)
        # Send None
        self.assertFalse(manager.execute_command(None))
        # Send empty command
        self.assertFalse(manager.execute_command(""))
        # Send invalid command
        self.assertFalse(manager.execute_command("explode"))
        # Send non-string objects
        self.assertFalse(manager.execute_command(12345))
        self.assertFalse(manager.execute_command(["shutdown"]))

    @patch("subprocess.run")
    def test_power_manager_invalid_commands_real(self, mock_run):
        manager = PowerManager(dry_run=False)
        # Send None: should log error and return False without running shell commands
        self.assertFalse(manager.execute_command(None))
        self.assertFalse(manager.execute_command("invalid"))
        self.assertFalse(mock_run.called)


class TestWebSocketServerAdversarial(unittest.IsolatedAsyncioTestCase):
    async def test_websocket_graceful_handling_nan_inf(self):
        # We test that sending NaN/Infinity over websocket is caught by ws_server and doesn't crash the handler.
        server = WebSocketServer(host="127.0.0.1", port=8086, dry_run=True)
        # Mock screen capture to prevent actual capturing
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_jpeg")
        
        await server.start()

        try:
            async with websockets.connect("ws://127.0.0.1:8086") as ws:
                # Receive initial frame
                frame = await ws.recv()
                self.assertEqual(frame, b"fake_jpeg")

                # Send command with NaN/Infinity representation strings
                # route_command will call float("nan") resulting in float nan, 
                # which causes InputEmulator to throw ValueError.
                # The server's main loop should catch the exception and log it.
                cmd_nan = {"type": "mouse_move", "x": "nan", "y": 0.5}
                await ws.send(json.dumps(cmd_nan))
                
                # Sleep briefly to let the event loop route the command
                await asyncio.sleep(0.05)

                # Send another valid command to ensure connection is still alive
                cmd_valid = {"type": "mouse_click", "button": "left", "action": "click"}
                await ws.send(json.dumps(cmd_valid))
                await asyncio.sleep(0.05)
                
                # Connection should still be open (no crash)
                self.assertEqual(ws.state, websockets.State.OPEN)
        finally:
            await server.stop()

    async def test_concurrent_connections_no_deadlock(self):
        # Setup WebSocketServer on port 8087
        server = WebSocketServer(host="127.0.0.1", port=8087, dry_run=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")

        await server.start()

        num_clients = 30
        connection_tasks = []

        async def client_lifecycle(client_id):
            try:
                async with websockets.connect("ws://127.0.0.1:8087") as ws:
                    # Read at least one frame from the capture stream
                    frame = await ws.recv()
                    self.assertEqual(frame, b"fake_frame")
                    
                    # Optionally send a command
                    cmd = {"type": "mouse_move", "x": 0.1, "y": 0.2}
                    await ws.send(json.dumps(cmd))
                    
                    # Short sleep to overlap with other connections
                    await asyncio.sleep(0.02)
            except (websockets.exceptions.InvalidStatus, websockets.exceptions.InvalidStatusCode) as e:
                # We expect status code 503 for concurrent connections rejection
                status_code = getattr(e, "status_code", None) or e.response.status_code
                self.assertEqual(status_code, 503)
            except Exception as e:
                # We do not expect connection errors
                self.fail(f"Client {client_id} encountered exception: {e}")

        # Launch all client lifecycles concurrently
        for i in range(num_clients):
            connection_tasks.append(asyncio.create_task(client_lifecycle(i)))

        await asyncio.gather(*connection_tasks)

        # After all clients disconnect, server active clients set must be empty
        self.assertEqual(len(server.clients), 0)

        # Stop server
        await server.stop()


if __name__ == "__main__":
    unittest.main()
