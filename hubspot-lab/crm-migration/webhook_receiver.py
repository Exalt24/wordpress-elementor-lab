#!/usr/bin/env python3
"""Receive HubSpot webhook batches and refuse anything that is not signed by HubSpot.

HubSpot's v3 signature is a base64 HMAC SHA-256 of method + request URI + body + timestamp, keyed with the app's client secret,
sent in X-HubSpot-Signature-v3 with the time in X-HubSpot-Request-Timestamp (milliseconds). A request older than five minutes is
refused, so a captured request cannot be replayed later. Each event carries an eventId, and one seen before is skipped, because
HubSpot retries a batch that did not answer 200.

Standard library only. Written from HubSpot's webhook documentation and tested here with requests the tests sign themselves;
it has not received a call from HubSpot itself.
"""
import base64
import hashlib
import hmac
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

MAX_AGE_MS = 5 * 60 * 1000


def sign(secret, method, uri, body, timestamp):
    msg = (method + uri + body + str(timestamp)).encode()
    return base64.b64encode(hmac.new(secret.encode(), msg, hashlib.sha256).digest()).decode()


def check(secret, method, uri, body, signature, timestamp, now_ms=None):
    """Return (ok, reason)."""
    if not signature or not timestamp:
        return False, "missing signature headers"
    try:
        age = (now_ms if now_ms is not None else int(time.time() * 1000)) - int(timestamp)
    except ValueError:
        return False, "bad timestamp"
    if age > MAX_AGE_MS or age < -MAX_AGE_MS:
        return False, "timestamp outside five minutes"
    if not hmac.compare_digest(sign(secret, method, uri, body, timestamp), signature):
        return False, "signature does not match"
    return True, ""


class Handler(BaseHTTPRequestHandler):
    secret = ""
    public_base = ""
    seen = set()
    handled = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        # HubSpot signs the URL it called; behind a proxy that is PUBLIC_BASE, not this server's own address.
        uri = (self.public_base or "http://" + self.headers.get("Host", "")) + self.path
        ok, why = check(self.secret, "POST", uri, body,self.headers.get("X-HubSpot-Signature-v3"), self.headers.get("X-HubSpot-Request-Timestamp"))
        if not ok:
            return self._reply(401, {"error": why})
        try:
            events = json.loads(body)
        except ValueError:
            return self._reply(400, {"error": "body is not JSON"})
        new = 0
        for ev in events if isinstance(events, list) else []:
            if ev.get("eventId") in self.seen:
                continue
            self.seen.add(ev.get("eventId"))
            self.handled.append((ev.get("subscriptionType"), ev.get("objectId"), ev.get("propertyName"), ev.get("propertyValue")))
            new += 1
        self._reply(200, {"received": new})

    def _reply(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main():
    Handler.secret = os.environ["HUBSPOT_CLIENT_SECRET"]
    Handler.public_base = os.environ.get("PUBLIC_BASE", "").rstrip("/")
    port = int(os.environ.get("PORT", "8080"))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    sys.exit(main())
