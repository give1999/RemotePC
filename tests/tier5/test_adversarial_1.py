import unittest
import asyncio
import json
import socket
import subprocess
import math
from unittest.mock import patch, MagicMock, AsyncMock
import websockets
from server.ws_server import WebSocketServer
from server.input_emulation import InputEmulator
from server.power import PowerManager
from tests.tier1.test_wol import build_magic_packet

def parse_and_validate_magic_packet(packet: bytes, expected_mac: str) -> bool:
    if len(packet) != 102:
        raise ValueError("Invalid packet length")
    if packet[:6] != b"\xff" * 6:
        raise ValueError("Invalid prefix")
    
    clean = expected_mac.replace(":", "").replace("-", "").strip()
    if len(clean) != 12:
        raise ValueError("Invalid MAC address length")
    mac_bytes = bytes.fromhex(clean)
    
    for i in range(16):
        offset = 6 + i * 6
        if packet[offset : offset + 6] != mac_bytes:
            raise ValueError(f"Incorrect MAC address repetition at index {i}")
    return True

class TestTier5Adversarial(unittest.IsolatedAsyncioTestCase):
    # --- 1. WebSocket Packets Tests ---
    
    async def test_ws_non_json_packet(self):
        server = WebSocketServer(host="127.0.0.1", port=8150, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8150") as ws:
                await ws.recv() # consume first frame
                
                # Send raw invalid string
                await ws.send("not a json string")
                
                # Send raw binary packet on text channel
                await ws.send(b"\x00\x01\x02\x03")
                
                # Verify server is still alive and processes a valid command after
                cmd = {"type": "mouse_move", "x": 0.5, "y": 0.5}
                await ws.send(json.dumps(cmd))
                await asyncio.sleep(0.05)
                server.emulator.handle_mouse_move.assert_called_once_with(0.5, 0.5)
        finally:
            await server.stop()

    async def test_ws_corrupt_json_packet(self):
        server = WebSocketServer(host="127.0.0.1", port=8151, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8151") as ws:
                await ws.recv()
                
                # Incomplete JSON
                await ws.send('{"type": "mouse_move", "x": 0.5')
                
                # Correct command next
                cmd = {"type": "mouse_move", "x": 0.2, "y": 0.2}
                await ws.send(json.dumps(cmd))
                await asyncio.sleep(0.05)
                server.emulator.handle_mouse_move.assert_called_once_with(0.2, 0.2)
        finally:
            await server.stop()

    async def test_ws_empty_packet(self):
        server = WebSocketServer(host="127.0.0.1", port=8152, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8152") as ws:
                await ws.recv()
                
                # Empty message
                await ws.send("")
                await ws.send("   ")
                await ws.send("{}")
                
                # Correct command next
                cmd = {"type": "mouse_move", "x": 0.3, "y": 0.3}
                await ws.send(json.dumps(cmd))
                await asyncio.sleep(0.05)
                server.emulator.handle_mouse_move.assert_called_once_with(0.3, 0.3)
        finally:
            await server.stop()

    async def test_ws_giant_packet(self):
        server = WebSocketServer(host="127.0.0.1", port=8153, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8153") as ws:
                await ws.recv()
                
                # Send 1MB of garbage JSON payload
                giant_payload = {"type": "key_press", "key": "A" * 1000000}
                await ws.send(json.dumps(giant_payload))
                
                # Correct command next
                cmd = {"type": "mouse_move", "x": 0.4, "y": 0.4}
                await ws.send(json.dumps(cmd))
                await asyncio.sleep(0.05)
                server.emulator.handle_mouse_move.assert_called_once_with(0.4, 0.4)
        finally:
            await server.stop()

    async def test_ws_json_injection(self):
        server = WebSocketServer(host="127.0.0.1", port=8154, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8154") as ws:
                await ws.recv()
                
                # JSON injection with prototype pollution keys or unexpected giant properties
                injection = {
                    "type": "mouse_move",
                    "x": 0.8,
                    "y": 0.9,
                    "__proto__": {"polluted": True},
                    "extra_key": "some_value" * 1000,
                    "cmd": "format C: /y"
                }
                await ws.send(json.dumps(injection))
                await asyncio.sleep(0.05)
                
                # Should process correct keys and ignore others
                server.emulator.handle_mouse_move.assert_called_once_with(0.8, 0.9)
                self.assertFalse(hasattr(object, "polluted"))
        finally:
            await server.stop()

    async def test_ws_incorrect_field_types(self):
        server = WebSocketServer(host="127.0.0.1", port=8155, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8155") as ws:
                await ws.recv()
                
                # Incorrect coordinate types (list, dict, None, string)
                payloads = [
                    {"type": "mouse_move", "x": [0.5], "y": 0.5},
                    {"type": "mouse_move", "x": 0.5, "y": {"val": 0.5}},
                    {"type": "mouse_move", "x": None, "y": 0.5},
                    {"type": "mouse_move", "x": "non-float", "y": 0.5},
                    {"type": "key_press", "key": 123},
                    {"type": "key_press", "key": None},
                    {"type": "power", "command": ["shutdown"]},
                    {"type": "power", "command": None}
                ]
                
                for p in payloads:
                    await ws.send(json.dumps(p))
                
                # Correct command next
                cmd = {"type": "mouse_move", "x": 0.1, "y": 0.1}
                await ws.send(json.dumps(cmd))
                await asyncio.sleep(0.05)
                server.emulator.handle_mouse_move.assert_called_once_with(0.1, 0.1)
        finally:
            await server.stop()

    # --- 2. UDP Magic Packets Tests ---
    
    def test_udp_wol_wrong_packet_length(self):
        mac = "AA:BB:CC:DD:EE:FF"
        correct_packet = build_magic_packet(mac)
        self.assertEqual(len(correct_packet), 102)
        self.assertTrue(parse_and_validate_magic_packet(correct_packet, mac))
        
        # Test wrong lengths
        with self.assertRaises(ValueError) as ctx:
            parse_and_validate_magic_packet(correct_packet[:101], mac)
        self.assertIn("Invalid packet length", str(ctx.exception))
        
        with self.assertRaises(ValueError) as ctx:
            parse_and_validate_magic_packet(correct_packet + b"\x00", mac)
        self.assertIn("Invalid packet length", str(ctx.exception))
        
        with self.assertRaises(ValueError) as ctx:
            parse_and_validate_magic_packet(b"", mac)
        self.assertIn("Invalid packet length", str(ctx.exception))

    def test_udp_wol_wrong_prefix(self):
        mac = "AA:BB:CC:DD:EE:FF"
        correct_packet = build_magic_packet(mac)
        
        # Modify prefix bytes
        wrong_prefix_packet = b"\xfe" + correct_packet[1:]
        with self.assertRaises(ValueError) as ctx:
            parse_and_validate_magic_packet(wrong_prefix_packet, mac)
        self.assertIn("Invalid prefix", str(ctx.exception))

    def test_udp_wol_incorrect_mac_repetition(self):
        mac = "AA:BB:CC:DD:EE:FF"
        correct_packet = build_magic_packet(mac)
        
        # Modify a byte in the MAC repetition section
        corrupted_mac_packet = bytearray(correct_packet)
        corrupted_mac_packet[50] = 0x00 # Mutate one of the MAC repetitions
        
        with self.assertRaises(ValueError) as ctx:
            parse_and_validate_magic_packet(bytes(corrupted_mac_packet), mac)
        self.assertIn("Incorrect MAC address repetition", str(ctx.exception))

    def test_udp_wol_invalid_mac_characters(self):
        # Validate that invalid MAC format throws error during parsing
        with self.assertRaises(ValueError):
            parse_and_validate_magic_packet(b"\xff"*102, "AA:BB:CC:DD:EE:GG") # 'G' is not hex

    # --- 3. Connection Loss, Drops, Timeouts, Out of Order ---
    
    async def test_connection_drop_during_streaming(self):
        server = WebSocketServer(host="127.0.0.1", port=8156, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            ws = await websockets.connect("ws://127.0.0.1:8156")
            await ws.recv() # consume first frame
            
            # Force disconnect (close with non-standard code or terminate client)
            await ws.close(code=1000)
            await asyncio.sleep(0.05)
            
            self.assertEqual(len(server.clients), 0)
        finally:
            await server.stop()

    async def test_abrupt_disconnect_during_routing(self):
        server = WebSocketServer(host="127.0.0.1", port=8157, dry_run=True)
        server.emulator = MagicMock()
        
        # Mock emulator's SetCursorPos or mouse move handler to simulate a network error
        # during processing if we had direct socket access, or just verify handler runs safely.
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8157") as ws:
                await ws.recv()
                # Send mouse move command
                cmd = {"type": "mouse_move", "x": 0.5, "y": 0.5}
                await ws.send(json.dumps(cmd))
                # Close the websocket right after sending command, before server might finish routing
                await ws.close()
                await asyncio.sleep(0.05)
                
            self.assertEqual(len(server.clients), 0)
        finally:
            await server.stop()

    async def test_connection_timeout_handling(self):
        # Verify that discover_server handle timeouts cleanly
        from tests.tier1.test_connection import discover_server
        
        # Mock socket to raise timeout immediately
        with patch("socket.socket") as mock_sock_class:
            mock_inst = MagicMock()
            mock_inst.connect.side_effect = socket.timeout("timeout")
            mock_sock_class.return_value.__enter__.return_value = mock_inst
            
            found_ip = discover_server("192.168.1.10", target_port=8082, timeout=0.01)
            self.assertIsNone(found_ip)

    async def test_out_of_order_messages(self):
        server = WebSocketServer(host="127.0.0.1", port=8158, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8158") as ws:
                await ws.recv()
                
                # Rapidly fire many commands to test message handling stability
                commands = []
                for i in range(50):
                    commands.append({"type": "mouse_move", "x": 0.01 * i, "y": 0.01 * i})
                    commands.append({"type": "key_press", "key": "A"})
                
                for cmd in commands:
                    await ws.send(json.dumps(cmd))
                
                await asyncio.sleep(0.1)
                self.assertEqual(server.emulator.handle_mouse_move.call_count, 50)
                self.assertEqual(server.emulator.handle_key_press.call_count, 50)
        finally:
            await server.stop()

    # --- 4. Malicious Commands and Inputs ---
    
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move_malicious_floats(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # NaN coordinates
        emulator.handle_mouse_move(float("nan"), 0.5)
        self.assertFalse(mock_set_pos.called)
        
        emulator.handle_mouse_move(0.5, float("nan"))
        self.assertFalse(mock_set_pos.called)
        
        # Infinite coordinates
        emulator.handle_mouse_move(float("inf"), 0.5)
        self.assertFalse(mock_set_pos.called)
        
        emulator.handle_mouse_move(0.5, float("-inf"))
        self.assertFalse(mock_set_pos.called)
        
        # Giant floats (close to max float)
        emulator.handle_mouse_move(1e300, 0.5)
        mock_set_pos.assert_called_with(1919, 540) # should clamp x to 1.0 -> 1919
        
        emulator.handle_mouse_move(0.5, -1e300)
        mock_set_pos.assert_called_with(960, 0) # should clamp y to 0.0 -> 0

    @patch("server.input_emulation.SendInput")
    def test_key_press_malicious_chars(self, mock_send_input):
        emulator = InputEmulator()
        
        # Emojis (unicode > 0xFFFF)
        emulator.handle_key_press("😊")
        # Should filter out emojis, thus not calling SendInput
        self.assertFalse(mock_send_input.called)
        
        # Control characters
        emulator.handle_key_press("\x00\x01\x1b\x7f")
        # Should try to execute valid key presses for unicode chars
        self.assertTrue(mock_send_input.called)
        
        # Extremely long string key press
        mock_send_input.reset_mock()
        emulator.handle_key_press("A" * 10000)
        # Should send 10000 key events without crashing
        self.assertEqual(mock_send_input.call_count, 10000)

    # --- 5. Permission Errors and Failures in Power Commands ---
    
    @patch("subprocess.run")
    def test_power_commands_permission_denied(self, mock_run):
        # Simulate running without admin rights / privilege elevation failure
        mock_run.side_effect = PermissionError("[WinError 5] Access is denied")
        
        pm = PowerManager(dry_run=False)
        
        # Power commands should handle the exception gracefully and return False
        self.assertFalse(pm.execute_command("shutdown"))
        self.assertFalse(pm.execute_command("reboot"))
        self.assertFalse(pm.execute_command("sleep"))
        self.assertFalse(pm.execute_command("lock"))

    @patch("subprocess.run")
    def test_power_commands_failed_exit_code(self, mock_run):
        # Simulate command failing with non-zero exit code
        mock_run.side_effect = subprocess.CalledProcessError(returncode=1, cmd="shutdown")
        
        pm = PowerManager(dry_run=False)
        self.assertFalse(pm.execute_command("shutdown"))

if __name__ == "__main__":
    unittest.main()
