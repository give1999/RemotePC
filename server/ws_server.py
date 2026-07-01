import asyncio
import json
import logging
import websockets
from typing import Set

from .screen import ScreenCapturer
from .input_emulation import InputEmulator
from .power import PowerManager

class WebSocketServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 8082, dry_run: bool = False, fps: int = 20, quality: int = 70):
        self.host = host
        self.port = port
        self.dry_run = dry_run
        self.fps = fps
        self.quality = quality
        
        self.capturer = ScreenCapturer(quality=self.quality)
        self.emulator = InputEmulator()
        self.power_manager = PowerManager(dry_run=self.dry_run)
        
        self.clients: Set[websockets.WebSocketServerProtocol] = set()
        self.server = None

    async def process_request(self, *args, **kwargs):
        if len(self.clients) >= 1:
            logging.warning("Rejecting concurrent connection attempt during handshake")
            from websockets.datastructures import Headers
            from websockets.http11 import Response
            headers = Headers()
            headers["Content-Type"] = "text/plain"
            return Response(503, "Service Unavailable", headers, b"Try Again Later")
        return None

    async def start(self):
        logging.info(f"Starting WebSocket server on ws://{self.host}:{self.port} with dry_run={self.dry_run}")
        self.server = await websockets.serve(
            self.handler, 
            self.host, 
            self.port,
            process_request=self.process_request
        )

    async def stop(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            logging.info("WebSocket server stopped")
        self.capturer.close()

    async def handler(self, websocket):
        self.clients.add(websocket)
        logging.info(f"Client connected from {websocket.remote_address}. Active connections: {len(self.clients)}")
        
        self.emulator.update_screen_size()

        stream_task = asyncio.create_task(self.stream_screen_loop(websocket))
        
        try:
            async for message in websocket:
                try:
                    if isinstance(message, str):
                        payload = json.loads(message)
                        await self.route_command(payload)
                    else:
                        logging.warning("Received unexpected binary packet on control channel")
                except json.JSONDecodeError:
                    logging.error(f"Malformed JSON command: {message}")
                except Exception as e:
                    logging.error(f"Error executing command: {e}")
        except websockets.exceptions.ConnectionClosed as e:
            logging.info(f"Connection closed by {websocket.remote_address}: {e}")
        finally:
            if websocket in self.clients:
                self.clients.remove(websocket)
            stream_task.cancel()
            try:
                await stream_task
            except asyncio.CancelledError:
                pass
            logging.info(f"Client disconnected {websocket.remote_address}. Active connections: {len(self.clients)}")

    async def stream_screen_loop(self, websocket):
        interval = 1.0 / self.fps
        try:
            while websocket in self.clients:
                start_time = asyncio.get_event_loop().time()
                
                frame_bytes = await asyncio.to_thread(self.capturer.capture)
                
                await websocket.send(frame_bytes)
                
                elapsed = asyncio.get_event_loop().time() - start_time
                sleep_time = max(0.001, interval - elapsed)
                await asyncio.sleep(sleep_time)
        except websockets.exceptions.ConnectionClosed:
            pass
        except Exception as e:
            logging.error(f"Exception in screen stream: {e}")

    async def route_command(self, payload: dict):
        cmd_type = payload.get("type")
        if not cmd_type:
            logging.warning("Packet lacks required type field")
            return

        logging.debug(f"Routing packet type: {cmd_type}")

        try:
            if cmd_type == "mouse_move":
                x = float(payload["x"])
                y = float(payload["y"])
                self.emulator.handle_mouse_move(x, y)
                
            elif cmd_type == "mouse_click":
                button = payload.get("button", "left")
                action = payload.get("action", "click")
                self.emulator.handle_mouse_click(button, action)
                
            elif cmd_type == "mouse_drag":
                x = float(payload["x"])
                y = float(payload["y"])
                action = payload.get("action", "move")
                self.emulator.handle_mouse_drag(x, y, action)
                
            elif cmd_type == "key_press":
                key = payload["key"]
                self.emulator.handle_key_press(key)
                
            elif cmd_type == "power":
                command = payload["command"]
                self.power_manager.execute_command(command)
                if command in ("shutdown", "reboot", "sleep"):
                    for ws in list(self.clients):
                        await ws.close(1001, "Server power command closing")
                
            else:
                logging.warning(f"Unrecognized command: {cmd_type}")
        except KeyError as e:
            logging.error(f"Missing required parameter for {cmd_type}: {e}")
        except ValueError as e:
            logging.error(f"Invalid parameter format in {cmd_type}: {e}")
