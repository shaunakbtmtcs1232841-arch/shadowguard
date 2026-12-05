"""Small standard-library HTTP API for the ShadowGuard prompt pipeline."""
import hashlib
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "ml") not in sys.path:
    sys.path.insert(0, str(ROOT / "ml"))

import config
import db
from dashboard import stats
import decide
import llm_judge

MAX_BODY = 20 * 1024
DASHBOARD_PAGE = ROOT / "dashboard" / "index.html"


def matched_categories(text):
    """Name the exposed-value rule groups that matched, without retaining values."""
    found = []
    for pattern in decide.VALUE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        value = match.group(0).lower()
        if any(word in value for word in ("password", "passwd", "pwd", "token", "secret", "credential", "bearer", "private key", "api key", "sk-", "akia")):
            category = "credential"
        elif "@" in value or "emp" in value or "session" in value or "jwt" in value:
            category = "personal_data"
        elif "://" in value or any(word in value for word in ("mysql", "mariadb", "postgres", "mongodb", "redis")):
            category = "database_credential"
        else:
            category = "personal_identifier"
        if category not in found:
            found.append(category)
    return found or ["sensitive_value"]


def make_handler(decide_func=None, classify_func=None, model=None):
    """Create a handler with injectable pipeline functions for stdlib tests."""
    decide_func = decide_func or decide.decide
    classify_func = classify_func or llm_judge.classify
    # Counters since the server started. ALLOW decisions are not written to the
    # database (nothing to investigate), so the dashboard reads them from here.
    session = {"started": time.strftime("%Y-%m-%d %H:%M:%S"),
               "decisions": {"ALLOW": 0, "WARN": 0, "BLOCK": 0},
               "ms": {}}

    class Handler(BaseHTTPRequestHandler):
        server_version = "ShadowGuardAPI/1.0"

        def _send(self, status, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            # 204 must not carry a body; answer CORS preflight with headers only.
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/health":
                self._send(200, {"status": "ok", "model": model or llm_judge.MODEL})
            elif path in ("/dashboard", "/api/summary"):
                # The dashboard shows monitoring data, so only listed admin IPs may see it.
                if self.client_address[0] not in config.DASHBOARD_CLIENTS:
                    self._send(403, {"error": "dashboard is only available on the gateway"})
                elif path == "/api/summary":
                    data = stats.summary()
                    data["session"] = {
                        "started": session["started"],
                        "decisions": dict(session["decisions"]),
                        "avg_ms": {layer: round(sum(v) / len(v), 1) for layer, v in session["ms"].items() if v},
                    }
                    data["model"] = model or llm_judge.MODEL
                    self._send(200, data)
                else:
                    self._send_html(DASHBOARD_PAGE.read_bytes())
            else:
                self._send(404, {"error": "not found"})

        def _send_html(self, body):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/check":
                self._send(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = MAX_BODY + 1
            if length > MAX_BODY:
                self._send(413, {"error": "request body exceeds 20 KB"})
                return
            try:
                request = json.loads(self.rfile.read(length).decode("utf-8"))
                text = request.get("text", "")
                site = str(request.get("site", ""))[:255]
                if not isinstance(text, str):
                    raise ValueError("text must be a string")
            except (UnicodeDecodeError, json.JSONDecodeError, AttributeError, ValueError):
                self._send(400, {"error": "invalid JSON request"})
                return

            started = time.monotonic()
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            categories = []
            if decide.regex_value_hit(text):
                decision, layer, reason = "BLOCK", "regex", "Sensitive value matched a local rule"
                categories = matched_categories(text)
            else:
                decision = decide_func(text)
                layer = "ml"
                reason = "Local model decision"
                if decision == "WARN":
                    label, _elapsed = classify_func(text)
                    layer = "llm"
                    if label == "SENSITIVE":
                        decision, reason = "BLOCK", "Judge found sensitive information"
                    elif label == "SAFE":
                        decision, reason = "ALLOW", "Judge found no sensitive information"
                    else:
                        decision, reason = "WARN", "Judge could not determine safety"
            elapsed_ms = round((time.monotonic() - started) * 1000, 2)
            session["decisions"][decision] = session["decisions"].get(decision, 0) + 1
            session["ms"].setdefault(layer, []).append(elapsed_ms)
            if decision in ("WARN", "BLOCK"):
                details = "layer={}; reason={}; categories={}; sha256={}".format(
                    layer, reason, ",".join(categories) or "none", digest)
                db.log_event(self.client_address[0], site, "prompt_guard", decision, details)
            print("{} {} {} -> {} ({}, {} ms)".format(
                time.strftime("%H:%M:%S"), self.client_address[0], site or "-",
                decision, layer, elapsed_ms), flush=True)
            self._send(200, {"decision": decision, "layer": layer, "reason": reason, "ms": elapsed_ms})

        def log_message(self, _format, *_args):
            pass

    return Handler


def create_server(host=None, port=None, **handler_options):
    """Build the API server; host and port can be overridden for tests."""
    return ThreadingHTTPServer((host or config.API_HOST, port if port is not None else config.API_PORT),
                               make_handler(**handler_options))


if __name__ == "__main__":
    started = time.monotonic()
    llm_judge.classify("hello")
    print("LLM warm-up completed in {:.2f}s".format(time.monotonic() - started), flush=True)
    server = create_server()
    print("ShadowGuard API listening on {}:{}".format(*server.server_address), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
