import sys
import os

# Add package directory to sys.path to allow running as script directly
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

is_stdout_valid = False
if sys.stdout is not None:
    try:
        sys.stdout.write("")
        sys.stdout.flush()
        is_stdout_valid = True
    except Exception:
        pass

if not is_stdout_valid:
    log_dir = os.path.dirname(os.path.abspath(__file__))
    try:
        sys.stdout = open(os.path.join(log_dir, "server_stdout.log"), "w", encoding="utf-8")
        sys.stderr = open(os.path.join(log_dir, "server_stderr.log"), "w", encoding="utf-8")
    except Exception:
        class DummyStream:
            def write(self, data): pass
            def flush(self): pass
        sys.stdout = DummyStream()
        sys.stderr = DummyStream()

import argparse
import asyncio
import logging

from ws_server import WebSocketServer

def parse_arguments():
    parser = argparse.ArgumentParser(description="RemotePC Windows Server")
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host address to bind the WebSocket server to, default is 0.0.0.0"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8082,
        help="Port to run the WebSocket server on, default is 8082"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Mock power operations including shutdown, reboot, sleep, lock without executing them"
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=20,
        help="Target frame rate for screen streaming, default is 20"
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=70,
        help="JPEG quality for screen compression from 1 to 100, default is 70"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Enable detailed debug logging"
    )
    return parser.parse_args()

async def run_server(server):
    await server.start()
    try:
        await asyncio.Future()
    finally:
        await server.stop()

def main():
    args = parse_arguments()

    log_handlers = []
    is_stdout_valid = False
    if sys.stdout is not None:
        try:
            sys.stdout.write("")
            sys.stdout.flush()
            is_stdout_valid = True
        except Exception:
            pass

    if is_stdout_valid:
        log_handlers.append(logging.StreamHandler(sys.stdout))
    else:
        import os
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.log")
        log_handlers.append(logging.FileHandler(log_path, encoding="utf-8"))

    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=log_handlers
    )

    logging.info("Starting RemotePC Windows Server Application")
    logging.info(f"Arguments parsed: host={args.host}, port={args.port}, dry_run={args.dry_run}, fps={args.fps}, quality={args.quality}")

    server = WebSocketServer(
        host=args.host,
        port=args.port,
        dry_run=args.dry_run,
        fps=args.fps,
        quality=args.quality
    )

    import time

    while True:
        try:
            asyncio.run(run_server(server))
            break
        except KeyboardInterrupt:
            logging.info("Server shutdown initiated via KeyboardInterrupt")
            break
        except Exception as e:
            logging.error(f"Server encountered an error: {e}. Restarting in 5 seconds...", exc_info=True)
            try:
                time.sleep(5)
            except KeyboardInterrupt:
                logging.info("Server shutdown initiated via KeyboardInterrupt during sleep")
                break

    logging.info("RemotePC Windows Server terminated gracefully")

if __name__ == "__main__":
    main()
