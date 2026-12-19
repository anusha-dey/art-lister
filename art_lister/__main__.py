"""Start Art Lister: `python -m art_lister` (or the art-lister command)."""

from __future__ import annotations

import os
import socket
import threading
import time
import webbrowser


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> None:
    import uvicorn

    from .app import create_app
    from .config import load_settings, settings_file

    settings = load_settings()
    url = f"http://localhost:{settings.port}/"

    if _port_in_use(settings.port):
        # Already running (e.g. she double-clicked twice): just open the page.
        webbrowser.open(url)
        return

    print(f"Art Lister is starting at {url}")
    print(f"Settings: {settings_file()}")
    print(f"Art folder: {settings.art_folder or '(not chosen yet)'}")
    print("Keep this window open while you use Art Lister. Close it to stop.")

    if not os.environ.get("ART_LISTER_NO_BROWSER"):  # set in automated checks
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()
    # Bound to 127.0.0.1 only: nothing else on the network can reach it.
    uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
