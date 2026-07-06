import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .config import settings


def main() -> None:
    frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    threading.Timer(1.2, lambda: webbrowser.open(f"http://{settings.host}:{settings.port}")).start()
    if not frontend.exists():
        print("Frontend build not found. Run `cd frontend && npm install && npm run build`.", file=sys.stderr)
    uvicorn.run("brosnap.api:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__": main()
