"""Receiver for Webflow's form_submission webhook: checks the signature, then stores each submission once.

Signature (Webflow "Working with webhooks", read 2026-12-25):
  x-webflow-timestamp  milliseconds since the epoch
  x-webflow-signature  hex HMAC-SHA256 of "<timestamp>:<request body>"
  key                  the webhook's own secret for a site token, the app's client secret for an OAuth app
  age                  a request more than 5 minutes old is refused
Webhooks added in the Webflow dashboard carry no signature headers, so this receiver refuses them.

Any answer other than 200 is retried up to three more times, so a duplicate is answered 200 and a failed write 500.

    WEBFLOW_WEBHOOK_SECRET=... python webhook_receiver.py --port 8766 --db leads.db
"""
import argparse
import contextlib
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOLERANCE_MS = 5 * 60 * 1000
MAX_BODY = 256 * 1024


def sign(secret, timestamp, body):
    """The documented signature over the exact bytes of the body. Parsing and re-serialising them could change them."""
    return hmac.new(secret.encode("utf-8"), str(timestamp).encode("ascii") + b":" + body, hashlib.sha256).hexdigest()


def verify(secret, timestamp, signature, body, now_ms):
    """Return None when the request is genuine and recent, otherwise the reason it is not."""
    if not secret:
        return "no signing secret is configured"
    if not timestamp or not signature:
        return "signature headers are missing"
    if not (timestamp.isascii() and timestamp.isdigit()):
        return "timestamp is not a number"
    if not hmac.compare_digest(sign(secret, timestamp, body).encode("ascii"), signature.encode("utf-8")):
        return "signature does not match"
    if abs(now_ms - int(timestamp)) > TOLERANCE_MS:
        return "timestamp is outside the 5 minute window"
    return None


class Store:
    """One row per submission. The primary key is the duplicate check, so two deliveries at once cannot both insert."""

    def __init__(self, path):
        self.path = path
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS leads (key TEXT PRIMARY KEY, site_id TEXT, form TEXT,"
                       " submitted_at TEXT, data TEXT, received_ms INTEGER)")

    @contextlib.contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def add(self, key, payload, now_ms):
        """True when the submission is new."""
        with self._connect() as db:
            cur = db.execute("INSERT OR IGNORE INTO leads VALUES (?,?,?,?,?,?)",
                             (key, payload.get("siteId"), payload.get("name"), payload.get("submittedAt"),
                              json.dumps(payload["data"], ensure_ascii=False), now_ms))
            return cur.rowcount == 1

    def rows(self):
        with self._connect() as db:
            return [{"key": k, "form": f, "data": json.loads(d)} for k, f, d in db.execute("SELECT key, form, data FROM leads ORDER BY rowid")]


def handle(headers, body, secret, store, now_ms):
    """Return (status, result). Nothing in the body is read before the signature has been checked."""
    reason = verify(secret, headers.get("x-webflow-timestamp"), headers.get("x-webflow-signature"), body, now_ms)
    if reason:
        return 401, reason
    try:
        event = json.loads(body)
    except ValueError:
        return 400, "body is not JSON"
    if not isinstance(event, dict):
        return 400, "body is not an object"
    if event.get("triggerType") != "form_submission":
        return 200, "ignored"
    payload = event.get("payload")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return 400, "no form data in the payload"
    # A retry carries the same submission, so its id identifies it; without an id the bytes themselves do.
    key = str(payload.get("id") or "sha256:" + hashlib.sha256(body).hexdigest())
    return 200, "stored" if store.add(key, payload, now_ms) else "duplicate"


def make_server(secret, store, port=8766, host="127.0.0.1", path="/webflow", clock=lambda: int(time.time() * 1000)):
    if not secret:
        raise ValueError("set WEBFLOW_WEBHOOK_SECRET: without it every request would have to be trusted or refused")

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def do_POST(self):
            length = self.headers.get("Content-Length", "")
            if self.path != path:
                return self._reply(404, "not found")
            if not length.isdigit():
                return self._reply(411, "Content-Length is required")
            if int(length) > MAX_BODY:
                return self._reply(413, "body is too large")
            body = self.rfile.read(int(length))
            try:
                status, result = handle(self.headers, body, secret, store, clock())
            except sqlite3.Error as e:
                print("store failed: %s" % e, file=sys.stderr)
                status, result = 500, "could not store"
            self._reply(status, result)

        def _reply(self, status, result):
            out = json.dumps({"result": result}).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, fmt, *args):
            print("%s %s" % (self.address_string(), fmt % args), file=sys.stderr)          # request line and status, no form data

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Webflow form webhook receiver")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--db", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "leads.db"),
                        help="default: leads.db beside this file, which .gitignore covers")
    args = parser.parse_args(argv)
    try:
        server = make_server(os.environ.get("WEBFLOW_WEBHOOK_SECRET"), Store(args.db), port=args.port)
    except ValueError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    print("listening on http://127.0.0.1:%d/webflow" % server.server_address[1])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
