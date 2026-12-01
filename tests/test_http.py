import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app import Server, MAX_BODY
from workspace import Store


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = Server(("127.0.0.1", 0), Store(Path(cls.tmp.name) / "brain.sqlite3"))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.tmp.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        request_headers = {"Content-Type": "application/json"} if body is not None else {}
        request_headers.update(headers or {})
        connection.request(method, path, json.dumps(body) if body is not None else None, request_headers)
        response = connection.getresponse()
        status, response_headers, content = response.status, dict(response.getheaders()), response.read()
        connection.close()
        if "application/json" in response_headers.get("Content-Type", ""):
            content = json.loads(content)
        return status, response_headers, content

    def test_assets_and_api_have_security_headers(self):
        for route in ["/", "/app.js", "/style.css", "/favicon.svg", "/api/state"]:
            with self.subTest(route=route):
                status, headers, _ = self.request("GET", route)
                self.assertEqual(status, 200)
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
                self.assertEqual(headers["Cache-Control"], "no-store")

    def test_static_allowlist_blocks_database_and_traversal(self):
        for route in ["/data/brain.sqlite3", "/../app.py", "/%2e%2e/app.py", "/.env", "/.git/config"]:
            with self.subTest(route=route):
                self.assertEqual(self.request("GET", route)[0], 404)

    def test_dns_rebinding_and_cross_origin_requests_rejected(self):
        self.assertEqual(self.request("GET", "/api/state", headers={"Host": "evil.example"})[0], 403)
        for headers in [{"Origin": "https://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}]:
            self.assertEqual(self.request("POST", "/api/demo", {}, headers)[0], 403)
        self.assertEqual(self.request("POST", "/api/demo", {}, {"Content-Type": "text/plain"})[0], 415)

    def test_oversize_and_malformed_requests_rejected(self):
        self.assertEqual(self.request("POST", "/api/notes", {}, {"Content-Length": str(MAX_BODY + 1)})[0], 413)
        self.assertEqual(self.request("POST", "/api/notes", ["not", "object"])[0], 400)

    def test_create_analyze_archive_and_restore_over_http(self):
        status, _, note = self.request("POST", "/api/notes", {"title": "HTTP", "content": "Text", "tags": ["web"]})
        self.assertEqual(status, 201)
        root = "/api/notes/" + note["id"]
        status, _, analyzed = self.request("POST", root + "/analyze", {"mode": "local", "version": 1})
        self.assertEqual(status, 200)
        self.assertEqual(analyzed["analysis"]["mode"], "local")
        status, _, archived = self.request("POST", root + "/archive", {"archived": True, "version": 2})
        self.assertEqual(status, 200)
        self.assertTrue(archived["archived"])
        self.assertEqual(self.request("POST", root + "/archive", {"archived": False, "version": 3})[0], 200)
        self.assertEqual(self.request("PUT", root, dict(note, title="Stale"))[0], 409)

    def test_ai_requires_consent_and_no_key_fails_without_modifying_note(self):
        _, _, note = self.request("POST", "/api/notes", {"title": "Private", "content": "No external calls"})
        route = "/api/notes/" + note["id"] + "/analyze"
        with patch("app.ai.analyze") as mocked:
            self.assertEqual(self.request("POST", route, {"mode": "openai", "version": 1})[0], 400)
            mocked.assert_not_called()
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(self.request("POST", route, {"mode": "openai", "version": 1, "consent": True, "input": note})[0], 503)
        self.assertEqual(self.server.store.get(note["id"])["version"], 1)

    def test_only_redacted_preview_reaches_the_provider(self):
        _, _, note = self.request("POST", "/api/notes", {"title": "Private name", "content": "Private text", "source": "https://example.com/private"})
        preview = {"title": "Redacted", "content": "Public text", "source": ""}
        response = {"mode": "openai", "summary": "Summary", "concepts": [], "questions": [], "caveats": [], "next_steps": []}
        with patch("app.ai.analyze", return_value=response) as mocked:
            status, _, saved = self.request("POST", "/api/notes/" + note["id"] + "/analyze", {
                "mode": "openai", "version": 1, "consent": True, "input": preview})
        self.assertEqual(status, 200)
        self.assertEqual(mocked.call_args.args[0], dict(preview, tags=[]))
        self.assertEqual(saved["content"], "Private text")
        self.assertIn("bearbeiteten Fassung", saved["analysis"]["caveats"][0])

    def test_imported_identifiers_are_url_decoded(self):
        payload = {"format": "open-second-brain", "version": 1, "notes": [
            {"id": "special/id space", "title": "Imported", "content": "Preserve me"}]}
        self.assertEqual(self.request("POST", "/api/import", payload)[0], 200)
        self.assertEqual(self.request("POST", "/api/notes/special%2Fid%20space/archive", {"version": 1, "archived": True})[0], 200)

    def test_export_is_downloadable_json(self):
        status, headers, data = self.request("GET", "/api/export")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertEqual(data["format"], "open-second-brain")


if __name__ == "__main__":
    unittest.main()
