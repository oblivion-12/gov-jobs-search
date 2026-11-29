"""Run the tracker on your own computer (Windows / Mac / Linux).

    python run_local.py              # update now, then every 30 minutes, and open the website
    python run_local.py --every 60   # update every 60 minutes
    python run_local.py --no-update  # just open the website with existing data
"""
import argparse
import functools
import http.server
import threading
import time
import webbrowser
from pathlib import Path

from scraper import notify, scrape

SITE = Path(__file__).resolve().parent / "site"


def updater(every: int):
    while True:
        try:
            scrape.run()
            notify.main()
        except Exception as e:  # keep running even if one round fails
            print("update failed:", e)
        time.sleep(every * 60)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--every", type=int, default=30, help="minutes between updates")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-update", action="store_true")
    a = p.parse_args()
    import logging
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not a.no_update:
        threading.Thread(target=updater, args=(a.every,), daemon=True).start()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Open {url}  (Ctrl+C to stop)")
    webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
