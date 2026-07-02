import asyncio
import json
import logging
import websockets
from typing import Set

from screen import ScreenCapturer
from input_emulation import InputEmulator
from power import PowerManager

class WebSocketServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 8082, dry_run: bool = False, fps: int = 20, quality: int = 70):
        self.host = host
        self.port = port
        self.dry_run = dry_run
        if fps <= 0:
            fps = 20
        self.fps = fps
        self.quality = quality
        
        self.capturer = ScreenCapturer(quality=self.quality)
        self.emulator = InputEmulator()
        self.power_manager = PowerManager(dry_run=self.dry_run)
        
        self.clients: Set[websockets.WebSocketServerProtocol] = set()
        self.server = None
        self.connection_lock = asyncio.Lock()

    async def process_request(self, *args, **kwargs):
        if self.connection_lock.locked() or len(self.clients) >= 5:
            logging.warning("Rejecting concurrent connection attempt during handshake")
            from websockets.datastructures import Headers
            from websockets.http11 import Response
            headers = Headers()
            headers["Content-Type"] = "text/plain"
            return Response(503, "Service Unavailable", headers, b"Try Again Later")
        
        await self.connection_lock.acquire()
        
        async def auto_release():
            await asyncio.sleep(5.0)
            try:
                if self.connection_lock.locked():
                    logging.warning("Lock auto-released after handshake timeout")
                    self.connection_lock.release()
            except RuntimeError:
                pass
        
        asyncio.create_task(auto_release())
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

        initial_scale = 100
        try:
            import subprocess
            import os
            dpi_tool_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SetDpi.exe")
            res = subprocess.run([dpi_tool_path, "get", "1"], capture_output=True, text=True, check=True)
            output = res.stdout.strip()
            if "Current Resolution:" in output:
                initial_scale = int(output.split(":")[-1].strip())
                logging.info(f"Saved initial DPI scale: {initial_scale}%")
        except Exception as e:
            logging.warning(f"Failed to get initial DPI scale: {e}")
        
        try:
            if self.connection_lock.locked():
                self.connection_lock.release()
        except RuntimeError:
            pass
            
        self.emulator.update_screen_size()

        # Send active interface MAC and broadcast IP for WOL auto-config
        try:
            mac, broadcast = self.get_active_mac_and_broadcast()
            if mac:
                config_packet = json.dumps({
                    "type": "config",
                    "mac": mac,
                    "broadcast": broadcast
                })
                await websocket.send(config_packet)
                logging.info(f"Sent WOL config to client: MAC={mac}, Broadcast={broadcast}")
        except Exception as e:
            logging.warning(f"Failed to send host config to client: {e}")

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
            
            # Revert DPI scale to initial
            try:
                import subprocess
                import os
                dpi_tool_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SetDpi.exe")
                subprocess.run([dpi_tool_path, str(initial_scale), "1"], check=True)
                logging.info(f"Automatically reverted DPI scale back to {initial_scale}%")
            except Exception as e:
                logging.warning(f"Failed to revert DPI scale: {e}")

            try:
                if self.connection_lock.locked():
                    self.connection_lock.release()
            except RuntimeError:
                pass
                
            logging.info(f"Client disconnected {websocket.remote_address}. Active connections: {len(self.clients)}")

    async def stream_screen_loop(self, websocket):
        fps = self.fps if self.fps > 0 else 20
        interval = 1.0 / fps
        while websocket in self.clients:
            start_time = asyncio.get_event_loop().time()
            try:
                frame_bytes = await asyncio.to_thread(self.capturer.capture)
                await websocket.send(frame_bytes)
            except websockets.exceptions.ConnectionClosed:
                break
            except Exception as e:
                logging.error(f"Error during capturing or sending frame: {e}")
            
            elapsed = asyncio.get_event_loop().time() - start_time
            sleep_time = max(0.001, interval - elapsed)
            try:
                await asyncio.sleep(sleep_time)
            except asyncio.CancelledError:
                break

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

            elif cmd_type == "change_scale":
                scale = int(payload["scale"])
                try:
                    import subprocess
                    import os
                    dpi_tool_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SetDpi.exe")
                    subprocess.run([dpi_tool_path, str(scale), "1"], check=True)
                    logging.info(f"Successfully changed DPI scale to {scale}%")
                    self.emulator.update_screen_size()
                except Exception as e:
                    logging.error(f"Failed to change DPI scale to {scale}%: {e}")
                
            else:
                logging.warning(f"Unrecognized command: {cmd_type}")
        except KeyError as e:
            logging.error(f"Missing required parameter for {cmd_type}: {e}")
        except ValueError as e:
            logging.error(f"Invalid parameter format in {cmd_type}: {e}")

    def get_active_mac_and_broadcast(self):
        import psutil
        import socket
        
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
        except Exception:
            local_ip = None

        mac_address = None
        broadcast_ip = "255.255.255.255"

        if local_ip:
            addrs = psutil.net_if_addrs()
            for iface_name, iface_addrs in addrs.items():
                has_ip = False
                temp_mac = None
                temp_broadcast = "255.255.255.255"
                for addr in iface_addrs:
                    if addr.family == socket.AF_INET:
                        if addr.address == local_ip:
                            has_ip = True
                            if addr.broadcast:
                                temp_broadcast = addr.broadcast
                            elif addr.netmask:
                                try:
                                    ip_octets = [int(x) for x in addr.address.split('.')]
                                    mask_octets = [int(x) for x in addr.netmask.split('.')]
                                    temp_broadcast = '.'.join(str(ip_octets[i] | (255 - mask_octets[i])) for i in range(4))
                                except Exception:
                                    pass
                    elif addr.family == -1:
                        temp_mac = addr.address
                if has_ip and temp_mac:
                    mac_address = temp_mac
                    broadcast_ip = temp_broadcast
                    break
                    
        if not mac_address:
            addrs = psutil.net_if_addrs()
            for iface_name, iface_addrs in addrs.items():
                temp_mac = None
                has_ipv4 = False
                for addr in iface_addrs:
                    if addr.family == socket.AF_INET and not addr.address.startswith("127."):
                        has_ipv4 = True
                    elif addr.family == -1:
                        temp_mac = addr.address
                if has_ipv4 and temp_mac:
                    mac_address = temp_mac
                    break
                    
        if mac_address:
            mac_address = mac_address.replace("-", ":").upper()
            
        return mac_address, broadcast_ip
