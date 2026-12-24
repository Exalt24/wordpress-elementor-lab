"""A stand-in for the parts of Webflow this folder talks to, written from Webflow's OpenAPI file and webhook guide.

It serves the Data API v2 routes webflow_client.py calls and, when a form is "submitted", stores the submission and
posts a signed webhook to every registered address. State is in memory.

    python fake_webflow.py --port 8765          # token: stand-in-token, site: the id printed at start
"""
import argparse
import json
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from webhook_receiver import sign

SITE_ID = "600000000000000000000001"
FIELD_TYPES = {"PlainText": str, "Number": (int, float), "DateTime": str, "Email": str, "Switch": bool}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class ApiError(Exception):
    """after=True, used for injected faults: the request is carried out and the reply is then lost."""

    def __init__(self, status, code, message, headers=None, after=False):
        super().__init__(message)
        self.status, self.code, self.headers, self.after = status, code, headers or {}, after


def deliver(url, secret, event, timestamp_ms=None):
    """Post one webhook signed the way the guide describes. Returns the status the receiver answered."""
    body = json.dumps(event, separators=(",", ":")).encode("utf-8")
    stamp = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "x-webflow-timestamp": str(stamp), "x-webflow-signature": sign(secret, stamp, body)})
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


class FakeWebflow:
    def __init__(self, token="stand-in-token", max_page=100):
        self.token, self.max_page = token, max_page
        self.collections, self.items, self.submissions, self.webhooks = {}, {}, [], []
        self.log, self.fail_next, self._n, self._ticks = [], [], 0, 0
        self.live = {}          # item id -> the field data a visitor sees, set by publishing
        self.lock = threading.Lock()

    def new_id(self):
        self._n += 1
        return "%024x" % self._n

    def tick(self):
        """A clock that never gives the same time twice, so "updated after published" can be told apart."""
        self._ticks += 1
        return "2027-01-01T%02d:%02d:%02d.%03dZ" % (self._ticks // 3600000 % 24, self._ticks // 60000 % 60,
                                                    self._ticks // 1000 % 60, self._ticks % 1000)

    def page(self, rows, key, query):
        limit = int(query.get("limit", 100))
        if limit > 100:
            raise ApiError(400, "bad_request", "limit is above 100")
        offset, limit = int(query.get("offset", 0)), min(limit, self.max_page)
        return 200, {key: rows[offset:offset + limit], "pagination": {"limit": limit, "offset": offset, "total": len(rows)}}

    def check_fields(self, collection, data, others):
        if not data.get("name") or not data.get("slug"):
            raise ApiError(400, "validation_error", "name and slug are required")
        if data["slug"] in others:
            raise ApiError(400, "validation_error", "slug is already in use: " + data["slug"])
        types = {f["slug"]: f["type"] for f in collection["fields"]}
        for key, value in data.items():
            if key not in types:
                raise ApiError(400, "validation_error", "no such field: " + key)
            if not isinstance(value, FIELD_TYPES[types[key]]):
                raise ApiError(400, "validation_error", "wrong value for %s" % key)

    def field(self, spec):
        return {"id": self.new_id(), "slug": spec["displayName"].strip().lower().replace(" ", "-"), "displayName": spec["displayName"],
                "type": spec["type"], "isRequired": spec.get("isRequired", False)}

    def route(self, method, parts, query, body):
        if method == "GET" and parts == ["sites"]:
            return 200, {"sites": [{"id": SITE_ID, "displayName": "Stand-in Site", "shortName": "stand-in-site"}]}
        if parts[:2] == ["sites", SITE_ID]:
            return self.site_route(method, parts[2:], query, body)
        if parts[:1] == ["collections"] and len(parts) > 1 and parts[1] in self.collections:
            return self.collection_route(method, self.collections[parts[1]], parts[2:], query, body)
        raise ApiError(404, "resource_not_found", "Requested resource not found")

    def site_route(self, method, rest, query, body):
        if rest == ["collections"] and method == "GET":
            return 200, {"collections": [{k: c[k] for k in ("id", "displayName", "singularName", "slug")} for c in self.collections.values()]}
        if rest == ["collections"] and method == "POST":
            for c in self.collections.values():
                if c["slug"] == body.get("slug") or c["displayName"] == body["displayName"]:
                    raise ApiError(409, "duplicate_collection", "Collection already exists")
            made = {"id": self.new_id(), "displayName": body["displayName"], "singularName": body["singularName"], "slug": body.get("slug")}
            made["fields"] = [self.field({"displayName": n, "type": "PlainText", "isRequired": True}) for n in ("Name", "Slug")]
            made["fields"] += [self.field(f) for f in body.get("fields", [])]
            self.collections[made["id"]], self.items[made["id"]] = made, []
            return 200, made
        if rest == ["forms"] and method == "GET":
            return self.page([], "forms", query)
        if rest == ["form_submissions"] and method == "GET":
            rows = [s for s in self.submissions if query.get("elementId") in (None, s["formElementId"])]
            return self.page(rows, "formSubmissions", query)
        if rest == ["webhooks"] and method == "GET":
            return self.page([{k: v for k, v in h.items() if k != "secretKey"} for h in self.webhooks], "webhooks", query)
        if rest == ["webhooks"] and method == "POST":
            made = {"id": self.new_id(), "triggerType": body["triggerType"], "url": body["url"], "filter": body.get("filter"),
                    "siteId": SITE_ID, "secretKey": secrets.token_hex(32)}
            self.webhooks.append(made)
            return 201, made
        raise ApiError(404, "resource_not_found", "Requested resource not found")

    def collection_route(self, method, collection, rest, query, body):
        rows = self.items[collection["id"]]
        if not rest and method == "GET":
            return 200, collection
        if rest == ["fields"] and method == "POST":
            made = self.field(body)
            if any(f["slug"] == made["slug"] for f in collection["fields"]):
                raise ApiError(409, "conflict", "field already exists")
            collection["fields"].append(made)
            return 200, made
        if rest == ["items"] and method == "GET":
            return self.page(rows, "items", query)
        if rest == ["items", "insert"] and method == "POST":
            if len(body["items"]) > 100:
                raise ApiError(400, "batch_too_large", "more than 100 items")
            slugs, made = {r["fieldData"]["slug"] for r in rows}, []
            for entry in body["items"]:          # check everything first: one bad item fails the whole request
                self.check_fields(collection, entry["fieldData"], slugs)
                slugs.add(entry["fieldData"]["slug"])
            for entry in body["items"]:
                made.append({"id": self.new_id(), "fieldData": dict(entry["fieldData"]), "isDraft": entry.get("isDraft", True),
                             "isArchived": False, "createdOn": self.tick(), "lastUpdated": self.tick(), "lastPublished": None})
            rows.extend(made)
            return 202, {"items": made}
        if rest == ["items"] and method == "PATCH":
            if len(body["items"]) > 100:
                raise ApiError(400, "batch_too_large", "more than 100 items")
            changed = []
            for entry in body["items"]:
                row = next((r for r in rows if r["id"] == entry["id"]), None)
                if row is None:
                    raise ApiError(404, "item_not_found", "no such item")
                data = dict(row["fieldData"], **entry.get("fieldData", {}))
                self.check_fields(collection, data, {r["fieldData"]["slug"] for r in rows if r is not row})
                row.update(fieldData=data, lastUpdated=self.tick(), isDraft=entry.get("isDraft", row["isDraft"]))
                changed.append(row)
            return 200, {"items": changed}
        if rest == ["items", "publish"] and method == "POST":
            wanted, done = body["itemIds"], []
            for row in rows:
                if row["id"] in wanted:
                    row.update(lastPublished=self.tick(), isDraft=False)
                    self.live[row["id"]] = dict(row["fieldData"])
                    done.append(row["id"])
            return 202, {"publishedItemIds": done, "errors": ["no such item: " + i for i in wanted if i not in done]}
        raise ApiError(404, "resource_not_found", "Requested resource not found")

    def submit_form(self, form, data, element_id="stand-in-element", timestamp_ms=None):
        """Record a submission and deliver it. Returns (submission id, the receiver's status codes)."""
        with self.lock:
            sid, when = self.new_id(), now_iso()
            self.submissions.append({"id": sid, "displayName": form, "siteId": SITE_ID, "dateSubmitted": when,
                                     "formResponse": data, "formElementId": element_id})
            hooks = [h for h in self.webhooks if h["triggerType"] == "form_submission"
                     and (h.get("filter") or {}).get("name") in (None, form)]
        event = {"triggerType": "form_submission", "payload": {"name": form, "siteId": SITE_ID, "data": data,
                 "submittedAt": when, "id": sid, "formId": "600000000000000000000099", "formElementId": element_id}}
        return sid, [deliver(h["url"], h["secretKey"], event, timestamp_ms) for h in hooks]

    def serve(self, port=0):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def handle_one(self):
                url = urllib.parse.urlsplit(self.path)
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                extra = {}
                with fake.lock:
                    fake.log.append((self.command, url.path))
                    try:
                        if self.headers.get("Authorization") != "Bearer " + fake.token:
                            raise ApiError(401, "not_authorized", "invalid access token")
                        fault = fake.fail_next.pop(0) if fake.fail_next else None
                        if fault and not fault.after:
                            raise fault
                        if not url.path.startswith("/v2/"):
                            raise ApiError(404, "resource_not_found", "Requested resource not found")
                        status, reply = fake.route(self.command, url.path[4:].split("/"), dict(urllib.parse.parse_qsl(url.query)),
                                                   json.loads(raw) if raw else None)
                        if fault:
                            raise fault
                    except ApiError as e:
                        status, reply, extra = e.status, {"code": e.code, "message": str(e)}, e.headers
                    out = json.dumps(reply).encode("utf-8")
                self.send_response(status)
                for name, value in dict({"Content-Type": "application/json", "Content-Length": str(len(out))}, **extra).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_PATCH = handle_one

            def log_message(self, *args):
                pass

        return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="stand-in Webflow Data API")
    parser.add_argument("--port", type=int, default=8765)
    server = FakeWebflow().serve(parser.parse_args().port)
    print("http://127.0.0.1:%d/v2  token stand-in-token  site %s" % (server.server_address[1], SITE_ID), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
