from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from playground_startup import ensure_frontend, ensure_runtime

PORT = 8000
ROOT = Path(__file__).resolve().parent


def clear_stale_server(port: int) -> None:
    import psutil

    stale = []

    for connection in psutil.net_connections(kind="inet"):
        if (connection.status != psutil.CONN_LISTEN or not connection.laddr
                or connection.laddr.port != port or not connection.pid
                or connection.pid == os.getpid()):
            continue

        try:
            process = psutil.Process(connection.pid)
            command = process.cmdline()
            is_playground = any(
                Path(arg).name.lower() == "main.py" and (Path(process.cwd()) / arg).resolve() == ROOT / "main.py"
                for arg in command[1:]
            )
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied:
            is_playground = False

        if not is_playground:
            raise RuntimeError(f"Port {port} is in use by another process "
                               f"(PID {connection.pid}). Try --port {port+1}.")

        if process not in stale:
            stale.append(process)

    for process in stale:
        print(f"Stopping stale playground process {process.pid}...")
        process.terminate()

    _, alive = psutil.wait_procs(stale, timeout=3)

    for process in alive:
        process.kill()

    psutil.wait_procs(alive, timeout=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local GGUF playground with Fieldwork.")
    interface = parser.add_mutually_exclusive_group()
    interface.add_argument("--classic", action="store_true", help="open the original playground")
    interface.add_argument("--frontend2", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--no-browser", action="store_true", help="print the URL without opening a browser")
    parser.add_argument("--port", type=int, default=PORT, help="local port (default 8000)")
    args = parser.parse_args()
    if not 0 < args.port < 65536:
        parser.error("Use a port between 1 and 65535.")

    ensure_runtime(ROOT)
    import uvicorn

    path = "/classic/" if args.classic else "/frontend2/" if ensure_frontend(ROOT) else "/"
    url = f"http://127.0.0.1:{args.port}{path}"
    if os.name == "nt":
        clear_stale_server(args.port)
    server = uvicorn.Server(uvicorn.Config("backend:app", host="127.0.0.1", port=args.port, log_level="warning"))
    stopped = threading.Event()

    def announce():
        # First-run imports and history initialization can take several seconds.
        while not server.started:
            if stopped.wait(0.1):
                return
        print(f"Local LLM Playground at {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)

    threading.Thread(target=announce, daemon=True).start()
    try:
        server.run()
    finally:
        stopped.set()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Playground startup failed. {error}")
