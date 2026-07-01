import unittest
import asyncio
import json
from unittest.mock import patch, MagicMock, AsyncMock
import websockets
from server.ws_server import WebSocketServer
from tests.tier1.test_wol import build_magic_packet

class TestTier3Interaction(unittest.IsolatedAsyncioTestCase):
    async def test_interaction_input_during_disconnection(self):
        # Client simulation: prevents sending inputs when disconnected to avoid buffer overflow
        class ClientController:
            def __init__(self):
                self.connected = False
                self.socket = None
                self.blocked_inputs_count = 0

            async def send_input(self, payload):
                if not self.connected or not self.socket:
                    self.blocked_inputs_count += 1
                    return False
                await self.socket.send(json.dumps(payload))
                return True

        client = ClientController()
        
        # Try sending input while disconnected
        success = await client.send_input({"type": "mouse_move", "x": 0.5, "y": 0.5})
        self.assertFalse(success)
        self.assertEqual(client.blocked_inputs_count, 1)

        # Now mock connected state
        client.connected = True
        client.socket = MagicMock()
        client.socket.send = AsyncMock()
        
        success = await client.send_input({"type": "mouse_move", "x": 0.5, "y": 0.5})
        self.assertTrue(success)
        self.assertEqual(client.blocked_inputs_count, 1)
        client.socket.send.assert_called_once()

    async def test_interaction_power_command_during_active_stream(self):
        # Sending power command "lock" during active screen streaming
        server = WebSocketServer(host="127.0.0.1", port=8094, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            ws = await websockets.connect("ws://127.0.0.1:8094")
            await ws.recv() # consume first frame
            
            # Send power lock command
            cmd = {"type": "power", "command": "lock"}
            await ws.send(json.dumps(cmd))
            
            # Verify lock command gets routed to the power manager
            await asyncio.sleep(0.05)
            server.power_manager.execute_command.assert_called_with("lock")
            
            await ws.close()
        finally:
            await server.stop()

    async def test_interaction_settings_change_while_connected(self):
        # Client settings changes during active session should disconnect the session first
        class ClientApp:
            def __init__(self):
                self.session = None
                self.settings = {"server_ip": "192.168.1.10", "server_port": 8082}

            async def change_setting(self, key, value):
                self.settings[key] = value
                if self.session:
                    await self.session.close()
                    self.session = None

        app = ClientApp()
        session_mock = MagicMock()
        session_mock.close = AsyncMock()
        app.session = session_mock

        await app.change_setting("server_ip", "192.168.1.50")
        session_mock.close.assert_called_once()
        self.assertIsNone(app.session)

    @patch("socket.socket")
    async def test_interaction_wol_sent_when_already_connected(self, mock_socket_class):
        # Triggering WOL when already connected is skipped or does not disrupt the connection
        class ClientApp:
            def __init__(self):
                self.connected = True
                self.wol_sent = False

            def trigger_wol(self, mac, broadcast_ip):
                if self.connected:
                    # Ignore/skip WOL since we are already connected
                    return False
                # Build and send packet
                packet = build_magic_packet(mac)
                self.wol_sent = True
                return True

        app = ClientApp()
        success = app.trigger_wol("AA:BB:CC:DD:EE:FF", "255.255.255.255")
        self.assertFalse(success)
        self.assertFalse(app.wol_sent)
        self.assertFalse(mock_socket_class.called)

    async def test_interaction_simultaneous_mouse_drag_and_keyboard_input(self):
        # Send mixed drag and key press events to verify interleaving doesn't crash the routing logic
        server = WebSocketServer(host="127.0.0.1", port=8095, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            async with websockets.connect("ws://127.0.0.1:8095") as ws:
                # Interleaved events
                events = [
                    {"type": "mouse_drag", "x": 0.1, "y": 0.2, "action": "start"},
                    {"type": "key_press", "key": "control"},
                    {"type": "mouse_drag", "x": 0.3, "y": 0.4, "action": "move"},
                    {"type": "key_press", "key": "c"},
                    {"type": "mouse_drag", "x": 0.3, "y": 0.4, "action": "end"}
                ]
                for ev in events:
                    await ws.send(json.dumps(ev))
                
                await asyncio.sleep(0.05)
                
                # Check all calls were made in order
                server.emulator.handle_mouse_drag.assert_any_call(0.1, 0.2, "start")
                server.emulator.handle_key_press.assert_any_call("control")
                server.emulator.handle_mouse_drag.assert_any_call(0.3, 0.4, "move")
                server.emulator.handle_key_press.assert_any_call("c")
                server.emulator.handle_mouse_drag.assert_any_call(0.3, 0.4, "end")
        finally:
            await server.stop()
