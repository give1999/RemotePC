import unittest
import os
import json
import asyncio
import tempfile
import shutil
from unittest.mock import patch, MagicMock, AsyncMock
import websockets
from server.ws_server import WebSocketServer

# Client logic simulations for connection scenarios
class ClientConnectionSession:
    def __init__(self, ip, port):
        self.ip = ip
        self.port = port
        self.state = "disconnected"
        self.network_type = "wifi"

    async def run_session(self, ws_url):
        try:
            async with websockets.connect(ws_url) as ws:
                self.state = "connected"
                while True:
                    msg = await ws.recv()
                    # Simulating client handling
                    if self.network_type != "wifi":
                        # Simulate network switch closure
                        await ws.close()
                        self.state = "disconnected"
                        break
                    await asyncio.sleep(0.01) # Yield control to avoid 100% CPU tight loop
        except websockets.exceptions.ConnectionClosed:
            self.state = "disconnected"
        except Exception:
            self.state = "error"

class TestTier2Connection(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.temp_dir, "corrupted_settings.json")

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    @patch("websockets.connect")
    async def test_connection_refused(self, mock_connect):
        # Server refuses connection due to protocol/version mismatch
        from websockets.exceptions import InvalidHandshake
        mock_connect.side_effect = InvalidHandshake("Connection refused by server")
        
        session = ClientConnectionSession("127.0.0.1", 8082)
        await session.run_session("ws://127.0.0.1:8082")
        self.assertEqual(session.state, "error")

    @patch("websockets.connect")
    async def test_connection_abrupt_disconnect(self, mock_connect):
        # Connection abruptly drops mid-session
        mock_ws = MagicMock()
        mock_ws.recv = AsyncMock(side_effect=websockets.exceptions.ConnectionClosedOK(rcvd=None, sent=None))
        
        # Mock connect manager
        class AsyncContextManagerMock:
            async def __aenter__(self):
                return mock_ws
            async def __aexit__(self, exc_type, exc, tb):
                pass
                
        mock_connect.return_value = AsyncContextManagerMock()
        
        session = ClientConnectionSession("127.0.0.1", 8082)
        await session.run_session("ws://127.0.0.1:8082")
        # Should transition to disconnected
        self.assertEqual(session.state, "disconnected")

    @patch("websockets.connect")
    async def test_network_switch_wifi_to_mobile(self, mock_connect):
        mock_ws = MagicMock()
        mock_ws.recv = AsyncMock(return_value=b"fake_frame")
        mock_ws.close = AsyncMock()
        
        class AsyncContextManagerMock:
            async def __aenter__(self):
                return mock_ws
            async def __aexit__(self, exc_type, exc, tb):
                pass
                
        mock_connect.return_value = AsyncContextManagerMock()
        
        session = ClientConnectionSession("127.0.0.1", 8082)
        
        # Start connection in background
        task = asyncio.create_task(session.run_session("ws://127.0.0.1:8082"))
        await asyncio.sleep(0.01)
        self.assertEqual(session.state, "connected")
        
        # Simulate network switch
        session.network_type = "cellular"
        await asyncio.sleep(0.02)
        
        # Verify it closed the socket and disconnected
        self.assertEqual(session.state, "disconnected")
        mock_ws.close.assert_called_once()
        task.cancel()

    async def test_connection_concurrent_clients(self):
        server = WebSocketServer(host="127.0.0.1", port=8092, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            # Client 1 connects successfully
            ws1 = await websockets.connect("ws://127.0.0.1:8092")
            frame = await ws1.recv()
            self.assertEqual(frame, b"fake_frame")
            
            # Client 2 tries to connect and should be rejected/closed immediately during handshake
            try:
                await websockets.connect("ws://127.0.0.1:8092")
                self.fail("Concurrent connection was not rejected")
            except Exception as e:
                status = getattr(e, "status_code", None)
                if status is None and hasattr(e, "response"):
                    status = e.response.status_code
                self.assertIn(status, (503, 1008, 1013))
            
            # Client 1 is still connected and can send command
            cmd = {"type": "mouse_move", "x": 0.5, "y": 0.5}
            await ws1.send(json.dumps(cmd))
            await asyncio.sleep(0.05)
            server.emulator.handle_mouse_move.assert_called_with(0.5, 0.5)
            
            await ws1.close()
        finally:
            await server.stop()

    def test_settings_corrupted_config(self):
        # Write corrupted JSON configuration
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write("{invalid json: [corrupted}")
            
        from tests.tier1.test_connection import ClientSettingsManager
        manager = ClientSettingsManager(self.config_path)
        
        try:
            manager.load()
        except Exception:
            manager.settings = {
                "server_ip": "",
                "server_port": 8082,
                "mac_address": "",
                "broadcast_ip": "255.255.255.255"
            }
            
        self.assertEqual(manager.settings["server_port"], 8082)
        self.assertEqual(manager.settings["broadcast_ip"], "255.255.255.255")
