from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import sys
import threading
from pathlib import Path


def bind_loopback(port: int = 0) -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", port))
    listener.listen(2048)
    return listener


def readiness_message(port: int, version: str) -> str:
    return "BROSNAP_READY " + json.dumps({"port": port, "version": version})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="BroSnap packaged backend sidecar")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--bundled-model-dir", type=Path)
    parser.add_argument("--port", type=int, default=0)
    return parser.parse_args()


async def run() -> int:
    args = parse_args()
    os.environ["BROSNAP_PACKAGED"] = "true"
    os.environ["BROSNAP_DATA_DIR"] = str(args.data_dir)
    os.environ["BROSNAP_MODEL_DIR"] = str(args.data_dir / "models")
    if args.bundled_model_dir:
        os.environ["BROSNAP_BUNDLED_MODEL_DIR"] = str(args.bundled_model_dir)

    import uvicorn
    from brosnap.api import app
    from brosnap.version import APP_VERSION

    listener = bind_loopback(args.port)
    selected_port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=selected_port, access_log=False, log_level="info"))

    def watch_parent() -> None:
        while True:
            line = sys.stdin.readline()
            if not line or line.strip().lower() == "shutdown":
                server.should_exit = True
                return

    threading.Thread(target=watch_parent, name="brosnap-parent-watch", daemon=True).start()
    task = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started and not task.done():
        await asyncio.sleep(0.025)
    if task.done():
        return 1
    print(readiness_message(selected_port, APP_VERSION), flush=True)
    await task
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(run()))


if __name__ == "__main__":
    main()
