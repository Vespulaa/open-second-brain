#!/usr/bin/env python3
"""Run with python3 app.py, then visit http://127.0.0.1:8765."""

import argparse
import json
import os
import socket
import sqlite3
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import ai
from workspace import Problem, Store, local_analysis, note_fields

ROOT = Path(__file__).resolve().parent
MAX_BODY = 10 * 1024 * 1024
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/favicon.svg": ("favicon.svg", "image/svg+xml")}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, store):
        super().__init__(address, Handler)
        self.store = store
        self.analysis_lock = threading.Lock()
        self.allowed_hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, fmt, *args):
        # Request bodies, note titles and API keys are never logged.
        pass

    def send(self, value, status=200, mime="application/json; charset=utf-8", extra=None):
        data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, val in (extra or {}).items():
            self.send_header(key, val)
        self.end_headers()
        self.wfile.write(data)

    def check_origin(self, mutation=False):
        host = self.headers.get("Host", "")
        if host not in self.server.allowed_hosts:
            raise Problem("Nur lokale Zugriffe sind erlaubt.", 403)
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + host:
            raise Problem("Zugriff von einer fremden Website abgelehnt.", 403)
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise Problem("Zugriff von einer fremden Website abgelehnt.", 403)
        if mutation and self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise Problem("Content-Type application/json erforderlich.", 415)

    def body(self):
        if self.headers.get("Transfer-Encoding"):
            raise Problem("Transfer-Encoding wird nicht unterstützt.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise Problem("Ungültige Inhaltslänge.") from None
        if not 0 < length <= MAX_BODY:
            raise Problem("Anfragen müssen zwischen 1 Byte und 10 MB groß sein.", 413)
        try:
            data = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError):
            raise Problem("Ungültiges JSON.") from None
        if not isinstance(data, dict):
            raise Problem("Ein JSON-Objekt wird erwartet.")
        return data

    def run_request(self, mutation=False):
        try:
            self.check_origin(mutation)
            path = urlsplit(self.path).path
            if not mutation:
                return self.read(path)
            data = self.body()
            return self.write(path, data)
        except Problem as error:
            self.send({"error": str(error)}, error.status)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            return
        except sqlite3.Error:
            self.send({"error": "Datenbankfehler. Bitte freien Speicher und Schreibrechte prüfen."}, 503)
        except Exception:
            self.send({"error": "Unerwarteter Serverfehler. Bitte den lokalen Server neu starten."}, 500)

    def do_GET(self):
        self.run_request()

    def do_POST(self):
        self.run_request(True)

    def do_PUT(self):
        self.run_request(True)

    def read(self, path):
        if path in ASSETS:
            filename, mime = ASSETS[path]
            return self.send((ROOT / "static" / filename).read_bytes(), mime=mime)
        if path == "/api/state":
            return self.send(dict(self.server.store.state(), ai=ai.config()))
        if path == "/api/export":
            return self.send(self.server.store.export(), extra={
                "Content-Disposition": 'attachment; filename="open-second-brain-backup.json"'})
        raise Problem("Nicht gefunden.", 404)

    def write(self, path, data):
        store = self.server.store
        parts = path.strip("/").split("/")
        if self.command == "POST":
            if path == "/api/notes":
                return self.send(store.save(data), 201)
            if path == "/api/paths":
                return self.send(store.save(data, table="paths"), 201)
            if path == "/api/import":
                return self.send(store.import_data(data))
            if path == "/api/demo":
                return self.send(store.import_data(json.loads((ROOT / "examples" / "starter.json").read_text())))
            if len(parts) == 4 and parts[:2] == ["api", "notes"]:
                identifier, action = unquote(parts[2]), parts[3]
                if action == "archive":
                    return self.send(store.archive(identifier, data.get("archived"), data.get("version")))
                if action == "analyze":
                    note = store.get(identifier)
                    if note["archived"] or type(data.get("version")) is not int or data["version"] != note["version"]:
                        raise Problem("Die Notiz wurde geändert oder archiviert. Bitte neu laden.", 409)
                    if data.get("mode") == "local":
                        result = local_analysis(note)
                    elif data.get("mode") == "openai":
                        if data.get("consent") is not True:
                            raise Problem("Bitte das Senden dieser Notiz an OpenAI bestätigen.")
                        # The editable preview is the complete outbound payload. Never
                        # silently re-add original text that the user has redacted.
                        outbound = note_fields(data.get("input"))
                        if not self.server.analysis_lock.acquire(blocking=False):
                            raise Problem("Eine KI-Analyse läuft bereits. Bitte kurz warten.", 409)
                        try:
                            result = ai.analyze(outbound)
                            if any(outbound[k] != note[k] for k in ("title", "content", "source")):
                                result["caveats"].append("Diese Analyse basiert auf einer für die KI bearbeiteten Fassung der Notiz.")
                        finally:
                            self.server.analysis_lock.release()
                    else:
                        raise Problem("Unbekannte Analysemethode.")
                    return self.send(store.save_analysis(identifier, note["version"], result))
        if self.command == "PUT" and len(parts) == 3 and parts[0] == "api" and parts[1] in ("notes", "paths"):
            return self.send(store.save(data, unquote(parts[2]), parts[1]))
        raise Problem("Nicht gefunden.", 404)


def main():
    parser = argparse.ArgumentParser(description="Open Second Brain — local knowledge workspace")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=Path(os.environ.get("BRAIN_DATA_DIR", str(ROOT / "data"))))
    parser.add_argument("--open", action="store_true", help="Open the app in your default browser")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        server = Server(("127.0.0.1", args.port), Store(args.data_dir / "brain.sqlite3"))
    except OSError as error:
        parser.exit(1, f"Start nicht möglich: {error}. Versuche --port 8766.\n")
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Open Second Brain: {url}\nDaten: {args.data_dir.resolve()}\nBeenden: Strg+C", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
