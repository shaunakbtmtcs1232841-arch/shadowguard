"""Dashboard summary and access-control checks (standard library only)."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import config
import db
from api import server
from dashboard import stats


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.temp_dir.name) / "events.db"
        db.log_event("192.168.50.10", "chatgpt.com", "detection", "blocked", "source=dns")
        db.log_event("192.168.50.10", "claude.ai", "detection", "allowed", "source=sni")
        db.log_event("192.168.50.10", "claude.ai", "prompt_guard", "BLOCK",
                     "layer=llm; reason=Judge found sensitive information; categories=none; sha256=ab")

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.temp_dir.cleanup()

    def test_summary_counts(self):
        data = stats.summary(db.DB_PATH)
        self.assertEqual(data["network"], {"blocked": 1, "allowed": 1})
        self.assertEqual(data["prompts"]["BLOCK"], 1)
        self.assertEqual(data["prompt_layers"], {"llm": 1})
        self.assertEqual(data["recent"][0]["details"], "llm – Judge found sensitive information")
        self.assertNotIn("sha256", json.dumps(data["recent"]))

    def test_dashboard_only_for_gateway(self):
        old_clients = config.DASHBOARD_CLIENTS
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(model="m"))
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:{}".format(httpd.server_address[1])
        try:
            config.DASHBOARD_CLIENTS = ["127.0.0.1"]
            with urlopen(base + "/dashboard") as response:
                self.assertIn(b"ShadowGuard", response.read())
            config.DASHBOARD_CLIENTS = ["192.168.50.1"]
            with self.assertRaises(HTTPError) as raised:
                urlopen(base + "/api/summary")
            self.assertEqual(raised.exception.code, 403)
        finally:
            config.DASHBOARD_CLIENTS = old_clients
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
