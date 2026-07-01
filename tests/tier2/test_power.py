import unittest
import os
import json
import sys
import subprocess
from unittest.mock import patch, MagicMock
import asyncio
import websockets
from server.power import PowerManager
from server.ws_server import WebSocketServer
from tests.mocks import power_controller

class TestTier2Power(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Clear log file before tests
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

    def test_power_invalid_command(self):
        pm = PowerManager(dry_run=True)
        # Test unknown command
        self.assertFalse(pm.execute_command("invalid_command"))
        self.assertFalse(pm.execute_command(""))
        self.assertFalse(pm.execute_command(None))

    def test_power_dry_run_flag_conflict(self):
        # Test file write failure during dry-run log
        # Mocking the open call to raise PermissionError
        with patch("builtins.open", side_effect=PermissionError("Permission denied")):
            # Should not raise exception, but print warning to stderr and return
            try:
                power_controller.log_power_command("shutdown")
            except Exception as e:
                self.fail(f"log_power_command raised an exception: {e}")

    def test_power_lock_session_already_locked(self):
        # Calling lock twice should succeed both times
        pm = PowerManager(dry_run=True)
        self.assertTrue(pm.execute_command("lock"))
        self.assertTrue(pm.execute_command("lock"))

    def test_power_privilege_elevation_failure(self):
        # If subprocess raises PermissionError (e.g. running shutdown without admin rights),
        # PowerManager should catch it and return False
        pm = PowerManager(dry_run=False)
        with patch("subprocess.run", side_effect=PermissionError("Access Denied")):
            self.assertFalse(pm.execute_command("shutdown"))

    async def test_power_abrupt_websocket_close_on_shutdown(self):
        # Start server
        server = WebSocketServer(host="127.0.0.1", port=8093, dry_run=True)
        server.emulator = MagicMock()
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_frame")
        
        await server.start()
        
        try:
            ws = await websockets.connect("ws://127.0.0.1:8093")
            await ws.recv() # consume first frame
            
            # Send power command: shutdown
            cmd = {"type": "power", "command": "shutdown"}
            await ws.send(json.dumps(cmd))
            
            # The server should close the connection
            try:
                # Wait for socket to be closed
                await asyncio.wait_for(ws.recv(), timeout=1.0)
                self.fail("WebSocket was not closed by the server")
            except websockets.exceptions.ConnectionClosed as e:
                # Expected status code 1001
                self.assertEqual(e.rcvd.code, 1001)
        finally:
            await server.stop()
