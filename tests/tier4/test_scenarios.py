import unittest
import asyncio
import json
import os
from unittest.mock import patch, MagicMock, AsyncMock
import websockets
from server.ws_server import WebSocketServer
from tests.tier1.test_wol import build_magic_packet, send_wol
from tests.tier1.test_connection import discover_server, ClientSettingsManager
from tests.mocks import power_controller

class TestTier4Scenarios(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        if os.path.exists(power_controller.LOG_PATH):
            try:
                os.remove(power_controller.LOG_PATH)
            except Exception:
                pass

    def tearDown(self):
        if os.path.exists(power_controller.LOG_PATH):
            try:
                os.remove(power_controller.LOG_PATH)
            except Exception:
                pass

    async def test_scenario_wake_connect_and_lock(self):
        # Scenario 1: Wake-on-LAN, Network Scan, Connect, Lock
        server_ip = "127.0.0.1"
        server_port = 8096
        mac = "AA:BB:CC:DD:EE:FF"
        
        # 1. Send WOL magic packet
        packet = build_magic_packet(mac)
        self.assertEqual(len(packet), 102)
        
        # 2. Network scan (mock socket connection)
        def mock_socket_connect(address):
            ip, port = address
            if ip == "127.0.0.1" and port == server_port:
                return
            raise socket.timeout("timeout")

        with patch("socket.socket") as mock_sock_class:
            mock_inst = MagicMock()
            mock_inst.connect.side_effect = mock_socket_connect
            mock_sock_class.return_value.__enter__.return_value = mock_inst
            found_ip = discover_server("127.0.0.2", target_port=server_port, timeout=0.01)
            self.assertEqual(found_ip, "127.0.0.1")

        # 3. Start Server & Connect
        server = WebSocketServer(host="127.0.0.1", port=server_port, dry_run=True)
        server.emulator = MagicMock()
        server.power_manager = MagicMock()
        server.power_manager.execute_command = MagicMock(return_value=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"jpeg_frame")
        
        await server.start()
        
        try:
            async with websockets.connect(f"ws://127.0.0.1:{server_port}") as ws:
                first_frame = await ws.recv()
                self.assertEqual(first_frame, b"jpeg_frame")
                
                # 4. Send Lock Command
                cmd = {"type": "power", "command": "lock"}
                await ws.send(json.dumps(cmd))
                
                await asyncio.sleep(0.05)
                # Verify lock command execution
                server.power_manager.execute_command.assert_called_with("lock")
        finally:
            await server.stop()

    async def test_scenario_remote_typing_in_notepad(self):
        # Scenario 2: Remote Typing in Notepad
        server_port = 8097
        server = WebSocketServer(host="127.0.0.1", port=server_port, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        
        try:
            async with websockets.connect(f"ws://127.0.0.1:{server_port}") as ws:
                # 1. Windows+R
                await ws.send(json.dumps({"type": "key_press", "key": "win+r"}))
                # 2. Type "notepad"
                await ws.send(json.dumps({"type": "key_press", "key": "notepad"}))
                # 3. Press Enter
                await ws.send(json.dumps({"type": "key_press", "key": "enter"}))
                # 4. Type "Hello, world!"
                await ws.send(json.dumps({"type": "key_press", "key": "Hello, world!"}))
                
                await asyncio.sleep(0.05)
                
                # Assert emulator received all key presses
                server.emulator.handle_key_press.assert_any_call("win+r")
                server.emulator.handle_key_press.assert_any_call("notepad")
                server.emulator.handle_key_press.assert_any_call("enter")
                server.emulator.handle_key_press.assert_any_call("Hello, world!")
        finally:
            await server.stop()

    async def test_scenario_drag_and_drop_shortcut(self):
        # Scenario 3: Drag and Drop Shortcut
        server_port = 8098
        server = WebSocketServer(host="127.0.0.1", port=server_port, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        
        try:
            async with websockets.connect(f"ws://127.0.0.1:{server_port}") as ws:
                # Start drag at (0.2, 0.2)
                await ws.send(json.dumps({"type": "mouse_drag", "x": 0.2, "y": 0.2, "action": "start"}))
                # Move to (0.5, 0.5)
                await ws.send(json.dumps({"type": "mouse_drag", "x": 0.5, "y": 0.5, "action": "move"}))
                # End drag at (0.5, 0.5)
                await ws.send(json.dumps({"type": "mouse_drag", "x": 0.5, "y": 0.5, "action": "end"}))
                
                await asyncio.sleep(0.05)
                
                server.emulator.handle_mouse_drag.assert_any_call(0.2, 0.2, "start")
                server.emulator.handle_mouse_drag.assert_any_call(0.5, 0.5, "move")
                server.emulator.handle_mouse_drag.assert_any_call(0.5, 0.5, "end")
        finally:
            await server.stop()

    async def test_scenario_connection_recovery_during_use(self):
        # Scenario 4: Connection Loss and Recovery
        server_port = 8099
        server = WebSocketServer(host="127.0.0.1", port=server_port, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        
        try:
            # 1. Initial Connection
            ws = await websockets.connect(f"ws://127.0.0.1:{server_port}")
            frame = await ws.recv()
            self.assertEqual(frame, b"frame")
            
            # 2. Simulate Network Interruption by closing the client
            await ws.close()
            
            # 3. Connection Recovery - Reconnect to server
            ws_new = await websockets.connect(f"ws://127.0.0.1:{server_port}")
            frame_new = await ws_new.recv()
            self.assertEqual(frame_new, b"frame")
            
            await ws_new.close()
        finally:
            await server.stop()

    async def test_scenario_emergency_shutdown_under_heavy_load(self):
        # Scenario 5: Emergency Shutdown under heavy control input load
        server_port = 8100
        server = WebSocketServer(host="127.0.0.1", port=server_port, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"heavy_stream_frame")
        server.power_manager = MagicMock()
        
        await server.start()
        
        try:
            ws = await websockets.connect(f"ws://127.0.0.1:{server_port}")
            await ws.recv()
            
            # 1. Send intensive control traffic (mouse moves)
            for i in range(20):
                await ws.send(json.dumps({"type": "mouse_move", "x": 0.01 * i, "y": 0.01 * i}))
                
            # 2. Send Priority Shutdown command
            await ws.send(json.dumps({"type": "power", "command": "shutdown"}))
            
            # 3. Connection should be closed by server immediately due to shutdown power command
            try:
                await asyncio.wait_for(ws.recv(), timeout=1.0)
                self.fail("Connection was not abruptly closed on emergency shutdown")
            except websockets.exceptions.ConnectionClosed as e:
                self.assertEqual(e.rcvd.code, 1001)
                
            # Verify power manager shutdown command was executed
            server.power_manager.execute_command.assert_called_with("shutdown")
        finally:
            await server.stop()
