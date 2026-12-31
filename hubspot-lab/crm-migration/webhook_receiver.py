#!/usr/bin/env python3
"""Receive HubSpot webhook batches and refuse anything that is not signed by HubSpot.

HubSpot's v3 signature is a base64 HMAC SHA-256 of method + request URI + body + timestamp, keyed with the app's client secret,
sent in X-HubSpot-Signature-v3 with the time in X-HubSpot-Request-Timestamp (milliseconds). A request older than five minutes is
refused, so a captured request cannot be replayed later. Each event carries an eventId, and one seen before is skipped, because
HubSpot retries a batch that did not answer 200.

With HUBSPOT_ACCESS_TOKEN (or HUBSPOT_SERVICE_KEY) set, a new contact is also tidied: its phone and name are cleaned with
custom-code/normalise_contact.py and written back. That is the job of the workflow's Custom code action, done from outside
HubSpot, so it also works on a plan that has no custom code.

Standard library only. Written from HubSpot's webhook documentation.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "custom-code"))
import migrate  # noqa: E402
import normalise_contact  # noqa: E402

MAX_AGE_MS = 5 * 60 * 1000
TIDIED = (("phone", "clean_phone"), ("firstname", "clean_firstname"), ("lastname", "clean_lastname"))


def is_new_contact(event):
    """Both shapes HubSpot sends: the contact.creation subscription and the generic object.creation one."""
    kind = event.get("subscriptionType")
    return kind == "contact.creation" or (kind == "object.creation" and event.get("objectTypeId") == "0-1")


def tidy(hub, contact_id):
    """Clean one contact's phone and name in HubSpot and return what changed. An empty cleaned value never overwrites."""
    path = "/crm/v3/objects/contacts/%d" % int(contact_id)
    status, body = hub.call("GET", path + "?properties=email,phone,firstname,lastname")
    if status == 404:
        return {}  # deleted since the event was sent
    if status != 200:
        raise RuntimeError("read of contact %s answered %s" % (contact_id, status))
    before = body.get("properties", {})
    cleaned = normalise_contact.main({"inputFields": before})["outputFields"]
    change = {name: cleaned[key] for name, key in TIDIED if cleaned[key] and cleaned[key] != before.get(name)}
    if change:
        status, body = hub.call("PATCH", path, {"properties": change})
        if status != 200:
            raise RuntimeError("write of contact %s answered %s" % (contact_id, status))
    return change


def sign(secret, method, uri, body, timestamp):
    msg = (method + uri + body + str(timestamp)).encode()
    return base64.b64encode(hmac.new(secret.encode(), msg, hashlib.sha256).digest()).decode()


def secret_warning(secret):
    """HubSpot's client secret is a UUID. Anything else (a placeholder, the app id, a cut-off paste) refuses every real call."""
    if re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", secret):
        return ""
    return "HUBSPOT_CLIENT_SECRET is not shaped like a HubSpot client secret (36-character UUID, got %d characters), so every HubSpot call will be refused" % len(secret)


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
    hub = None  # a migrate.Hub when a token is set, so new contacts are tidied

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._reply(200, {"ok": True, "tidies_new_contacts": self.hub is not None})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        # HubSpot signs the URL it called; behind a proxy that is PUBLIC_BASE, not this server's own address.
        uri = (self.public_base or "http://" + self.headers.get("Host", "")) + self.path
        ok, why = check(self.secret, "POST", uri, body,self.headers.get("X-HubSpot-Signature-v3"), self.headers.get("X-HubSpot-Request-Timestamp"))
        if not ok:
            # said in the host's log: a wrong secret looks the same as no calls at all without it
            print("refused a call: %s" % why, flush=True)
            return self._reply(401, {"error": why})
        try:
            events = json.loads(body)
        except ValueError:
            return self._reply(400, {"error": "body is not JSON"})
        new = 0
        for ev in events if isinstance(events, list) else []:
            if ev.get("eventId") in self.seen:
                continue
            if self.hub is not None and is_new_contact(ev):
                try:
                    changed = tidy(self.hub, ev.get("objectId"))
                except (RuntimeError, OSError, ValueError, TypeError) as error:
                    # not marked as seen: HubSpot retries a batch that did not get a 200
                    print("tidy failed: %s" % error, flush=True)
                    return self._reply(500, {"error": "could not tidy the contact"})
                print("contact %s tidied: %s" % (ev.get("objectId"), ", ".join(sorted(changed)) or "nothing to change"), flush=True)
            self.seen.add(ev.get("eventId"))
            self.handled.append((ev.get("subscriptionType"), ev.get("objectId"), ev.get("propertyName"), ev.get("propertyValue")))
            new += 1
        print("received %d new event(s)" % new, flush=True)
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
    Handler.public_base = (os.environ.get("PUBLIC_BASE") or os.environ.get("RENDER_EXTERNAL_URL", "")).rstrip("/")
    token = os.environ.get("HUBSPOT_ACCESS_TOKEN") or os.environ.get("HUBSPOT_SERVICE_KEY")
    Handler.hub = migrate.Hub(token) if token else None
    port = int(os.environ.get("PORT", "8080"))
    if secret_warning(Handler.secret):
        print(secret_warning(Handler.secret), flush=True)
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    sys.exit(main())
