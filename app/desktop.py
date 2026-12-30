"""Launch Skill Finder in the default browser on a private loopback port."""

import argparse
import json
import os
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError

from manager import Manager
from indexed import catalog_payload, entries
from online import inspect_repo, refresh, repositories, latest_picks

BUILD = Path(__file__).resolve().parent / "build"


def serve(home, launch=True):
    page = (BUILD / "Skill-Finder.html").read_bytes()
    command_skills = [row["name"] for row in catalog_payload(page)["rows"] if row.get("commands")]
    library = Manager(home, BUILD, entries(page), command_skills)
    token = secrets.token_urlsafe(32)
    last = [time.monotonic()]
    stop = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, data, status=200):
            html = isinstance(data, bytes)
            body = data if html else json.dumps(data).encode()
            self.send_response(status)
            self.send_header(
                "Content-Type",
                ("text/html" if html else "application/json") + "; charset=utf-8",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") == host and self.path == "/" + token + "/":
                last[0] = time.monotonic()
                self.send(page)
            else:
                self.send({}, 404)

        def do_POST(self):
            if (
                self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.path != "/" + token + "/api"
                or self.headers.get("X-Finder") != token
                or self.headers.get("Content-Type") != "application/json"
            ):
                return self.send({}, 403)
            last[0] = time.monotonic()
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2_000_000:
                    raise ValueError("Invalid request size.")
                d = json.loads(self.rfile.read(length))
                op = d["op"]
                if op == "discover":
                    value = inspect_repo(d["repo"], d.get("query", ""))
                elif op == "repositories":
                    value = repositories(d["query"])
                elif op == "picks":
                    value = latest_picks()
                elif op == "refresh":
                    value = refresh()
                else:
                    with library.lock:
                        if op == "load":
                            value = library.get("profile")
                        elif op == "save":
                            library.save("profile", d["profile"])
                            value = True
                        elif op == "scan":
                            value = library.inventory(d["agent"])
                        elif op == "review-index":
                            value = library.review_index(d["agent"], d["id"])
                        elif op == "install-index":
                            value = library.install_index(
                                d["agent"], d["token"], d.get("confirmed"), d.get("commandsConfirmed"),
                                d.get("licenseConfirmed"),
                            )
                        elif op == "clear-missing":
                            value = library.clear_missing(d["agent"], d["name"], d["receipt"])
                        elif op == "undo-index":
                            value = library.undo_index(d["agent"], d["name"], d["source"])
                        elif op in ("install", "undo"):
                            value = library.change(d["agent"], d["names"], op == "undo", d.get("commandsConfirmed"))
                        elif op in ("quit", "ping"):
                            value = True
                        else:
                            raise ValueError("Unknown operation.")
                self.send({"value": value})
                # The request thread is a daemon. Acknowledge quit before the main thread can exit.
                if op == "quit":
                    stop.set()
            except HTTPError as e:
                self.send(
                    {
                        "error": f"GitHub returned {e.code}. Check the repository or try again after the public API limit resets."
                    },
                    400,
                )
            except Exception as e:
                self.send({"error": str(e)[:400]}, 400)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + host + "/" + token + "/"
        server.timeout = 0.4
        if sys.stdout:
            print(url, flush=True)
        if not launch and os.environ.get("FINDER_TEST_SESSION"):
            with Path(os.environ["FINDER_TEST_SESSION"]).open(
                "x", encoding="utf-8"
            ) as handle:
                handle.write(url)
        if launch:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        while not stop.is_set() and time.monotonic() - last[0] < 300:
            server.handle_request()
    library.conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    if args.smoke_test:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            m = Manager(tmp, BUILD)
            assert (BUILD / "Skill-Finder.html").stat().st_size > 10000 and m.hashes
            assert (
                m.change("Codex", ["skill-finder"])["items"][0]["status"] == "Current"
            )
            assert not m.change("Codex", ["skill-finder"], True)["items"]
            m.conn.close()
            if sys.stdout:
                print(f"OK: {len(m.hashes)} skills, isolated install and rollback")
    else:
        serve(Path.home(), not args.no_browser)
