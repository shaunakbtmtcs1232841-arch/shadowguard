"""Standard-library integration checks for the prompt API."""
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import db
from api import server


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.temp_dir.name) / "events.db"
        handler = server.make_handler(
            decide_func=lambda _text: self.ml_result,
            classify_func=lambda _text: (self.llm_result, 0.01),
            model="fake-model",
        )
        # Bind only to loopback so tests never contact the LAN gateway.
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:{}".format(self.httpd.server_address[1])

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        db.DB_PATH = self.old_db_path
        self.temp_dir.cleanup()

    def post(self, text):
        body = json.dumps({"text": text, "site": "chatgpt.com"}).encode("utf-8")
        request = Request(self.base + "/check", data=body,
                          headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_allow_from_ml(self):
        self.ml_result, self.llm_result = "ALLOW", "SAFE"
        result = self.post("Explain how encryption works")
        self.assertEqual((result["decision"], result["layer"]), ("ALLOW", "ml"))

    def test_warn_when_judge_is_unknown(self):
        self.ml_result, self.llm_result = "WARN", "UNKNOWN"
        result = self.post("Discuss internal planning")
        self.assertEqual((result["decision"], result["layer"]), ("WARN", "llm"))

    def test_block_regex_and_do_not_store_prompt(self):
        self.ml_result, self.llm_result = "ALLOW", "SAFE"
        prompt = "password is NeverStoreThisSecret123!"
        result = self.post(prompt)
        self.assertEqual((result["decision"], result["layer"]), ("BLOCK", "regex"))
        with sqlite3.connect(db.DB_PATH) as connection:
            row = connection.execute("SELECT details FROM events").fetchone()
        self.assertIsNotNone(row)
        self.assertNotIn(prompt, row[0])
        self.assertIn("sha256=", row[0])

    def test_warn_sensitive_judge_becomes_block(self):
        self.ml_result, self.llm_result = "WARN", "SENSITIVE"
        result = self.post("Internal business context")
        self.assertEqual((result["decision"], result["layer"]), ("BLOCK", "llm"))

    def test_body_limit(self):
        body = b'{"text":"' + b"a" * (20 * 1024) + b'"}'
        request = Request(self.base + "/check", data=body,
                          headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 413)


if __name__ == "__main__":
    unittest.main()
