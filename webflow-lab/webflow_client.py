"""Webflow Data API v2 client: keeps a CMS collection and its items in step with a JSON file, reads form submissions
and registers the form webhook. Standard library only.

The token is read from the WEBFLOW_TOKEN environment variable, never from the command line.

    python webflow_client.py sites
    python webflow_client.py sync --site SITE_ID --data sample_data.json [--publish]
    python webflow_client.py submissions --site SITE_ID [--element FORM_ELEMENT_ID]
    python webflow_client.py webhook --site SITE_ID --url https://host/webflow --secret-file PATH

Every command that writes can be run again: collections are matched by slug, fields by slug, items by slug and webhooks
by trigger, address and form name, so a second run changes nothing.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://api.webflow.com/v2"
PAGE = 100          # the documented maximum for limit, and for items in one insert, update or publish call
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class WebflowError(Exception):
    def __init__(self, status, code, message):
        super().__init__("Webflow %s %s: %s" % (status, code, message))
        self.status, self.code = status, code


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the Authorization header on to whatever host a redirect names."""

    def redirect_request(self, *args, **kwargs):
        return None


def field_slug(display_name):
    """The slug Webflow generates for a field: lower case, spaces replaced with hyphens (Create Collection docs)."""
    return display_name.strip().lower().replace(" ", "-")


def _instant(value):
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def same_value(a, b):
    """Equal for sync purposes. Two spellings of one moment (10:00Z and 10:00:00.000Z) are not a change."""
    first, second = _instant(a), _instant(b)
    if first is not None and second is not None:
        return first == second
    return a == b


def unpublished_edits(row):
    """Never published, or edited since. Without this, a publish that failed after its update landed would be lost:
    the next run finds the staged values equal to the file and sees nothing to do."""
    published, updated = _instant(row.get("lastPublished")), _instant(row.get("lastUpdated"))
    return published is None or (updated is not None and updated > published)


def _chunks(rows, size=PAGE):
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


class Client:
    def __init__(self, token, base=API, sleep=time.sleep, max_retries=4):
        if not token:
            raise ValueError("no API token: set WEBFLOW_TOKEN")
        parts = urllib.parse.urlsplit(base)
        if parts.scheme != "https" and parts.hostname not in LOOPBACK:
            raise ValueError("refusing to send the token over plain HTTP to %s" % parts.hostname)
        self.base, self._token, self._sleep, self.max_retries = base.rstrip("/"), token, sleep, max_retries
        self._open = urllib.request.build_opener(_NoRedirect).open

    def request(self, method, path, params=None, body=None):
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": "Bearer " + self._token, "Accept": "application/json", "User-Agent": "webflow-lab"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(self.max_retries + 1):
            try:
                with self._open(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=30) as r:
                    raw = r.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                raw = e.read()
                # 429 was refused before it did anything, so any method may be sent again. After a 5xx a write may
                # have landed, so only a read is repeated; running the sync again finds what landed by its slug.
                retry = e.code == 429 or (e.code >= 500 and method == "GET")
                if retry and attempt < self.max_retries:
                    wait = e.headers.get("Retry-After")
                    self._sleep(int(wait) if wait and wait.isdigit() else (60 if e.code == 429 else 2 ** attempt))
                    continue
                try:
                    info = json.loads(raw)
                except ValueError:
                    info = {}
                raise WebflowError(e.code, info.get("code", "http_error"), info.get("message", e.reason)) from None

    def pages(self, path, key, params=None):
        """Every row of a paginated list. A row that moves onto the next page between two calls is returned once."""
        offset, seen = 0, set()
        while True:
            reply = self.request("GET", path, params=dict(params or {}, offset=offset, limit=PAGE))
            rows = reply.get(key, [])
            for row in rows:
                if row.get("id") not in seen:
                    seen.add(row.get("id"))
                    yield row
            offset += len(rows)
            if not rows or offset >= reply.get("pagination", {}).get("total", 0):
                return

    def sites(self):
        return self.request("GET", "/sites").get("sites", [])

    # CMS

    def ensure_collection(self, site_id, spec):
        """Return (collection_id, list of changes made). Never deletes or retypes anything that exists."""
        path = "/sites/%s/collections" % site_id

        def find():
            rows = self.request("GET", path).get("collections", [])
            return next((c for c in rows if c.get("slug") == spec["slug"]), None)

        found, changes = find(), []
        if found is None:
            try:
                made = self.request("POST", path, body=spec)
                return made["id"], ["created collection " + spec["slug"]]
            except WebflowError as e:
                if e.status != 409:
                    raise
                found = find()          # another run created it between the list and the create
                if found is None:
                    raise               # the name is taken by a collection with a different slug: a person decides
        detail = self.request("GET", "/collections/" + found["id"])
        have = {f.get("slug"): f for f in detail.get("fields", [])}
        missing = []
        for field in spec.get("fields", []):
            slug = field_slug(field["displayName"])
            if slug not in have:
                missing.append(field)
            elif have[slug].get("type") != field["type"]:
                raise ValueError("field %s is %s in Webflow and %s in the file" % (slug, have[slug].get("type"), field["type"]))
        for field in missing:
            self.request("POST", "/collections/%s/fields" % found["id"], body=field)
            changes.append("added field " + field_slug(field["displayName"]))
        return found["id"], changes

    def upsert_items(self, collection_id, wanted, publish=False):
        slugs = [item["slug"] for item in wanted]
        repeated = sorted({s for s in slugs if slugs.count(s) > 1})
        if repeated:
            raise ValueError("the same slug appears twice in the data: " + ", ".join(repeated))
        path = "/collections/%s/items" % collection_id
        existing = {row["fieldData"].get("slug"): row for row in self.pages(path, "items")}
        create, update, ids, to_publish = [], [], {}, []
        for item in wanted:
            row = existing.get(item["slug"])
            if row is None:
                create.append({"fieldData": item, "isDraft": not publish})
                continue
            ids[item["slug"]] = row["id"]
            changed = any(not same_value(row["fieldData"].get(k), v) for k, v in item.items())
            if changed:
                patch = {"id": row["id"], "fieldData": item}
                if publish:
                    patch["isDraft"] = False
                update.append(patch)
            if publish and (changed or unpublished_edits(row)):
                to_publish.append(row["id"])
        for batch in _chunks(create):
            for row in self.request("POST", path + "/insert", body={"items": batch}).get("items", []):
                ids[row["fieldData"]["slug"]] = row["id"]
                if publish:
                    to_publish.append(row["id"])
        for batch in _chunks(update):
            self.request("PATCH", path, body={"items": batch})
        for batch in _chunks(to_publish):
            reply = self.request("POST", path + "/publish", body={"itemIds": batch})
            if reply.get("errors"):
                raise WebflowError(202, "publish_errors", "; ".join(map(str, reply["errors"])))
        return {"created": len(create), "updated": len(update), "unchanged": len(wanted) - len(create) - len(update),
                "published": len(to_publish), "ids": ids}

    # forms and webhooks

    def forms(self, site_id):
        return list(self.pages("/sites/%s/forms" % site_id, "forms"))

    def submissions(self, site_id, element_id=None):
        return list(self.pages("/sites/%s/form_submissions" % site_id, "formSubmissions", {"elementId": element_id}))

    def ensure_webhook(self, site_id, url, form_name=None):
        """Return (webhook, created). A second registration of the same address would deliver every lead twice."""
        path = "/sites/%s/webhooks" % site_id
        for hook in self.pages(path, "webhooks"):
            if (hook.get("triggerType"), hook.get("url"), (hook.get("filter") or {}).get("name")) == ("form_submission", url, form_name):
                return hook, False
        body = {"triggerType": "form_submission", "url": url}
        if form_name:
            body["filter"] = {"name": form_name}
        return self.request("POST", path, body=body), True


def main(argv=None):
    parser = argparse.ArgumentParser(description="Webflow Data API v2 client")
    parser.add_argument("--base", default=API, help="API address (point it at fake_webflow.py to try it offline)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sites")
    sync = sub.add_parser("sync")
    sync.add_argument("--site", required=True)
    sync.add_argument("--data", required=True)
    sync.add_argument("--publish", action="store_true")
    subs = sub.add_parser("submissions")
    subs.add_argument("--site", required=True)
    subs.add_argument("--element")
    hook = sub.add_parser("webhook")
    hook.add_argument("--site", required=True)
    hook.add_argument("--url", required=True)
    hook.add_argument("--form")
    hook.add_argument("--secret-file", required=True, help="where a new webhook's signing key is written")
    args = parser.parse_args(argv)

    try:
        client = Client(os.environ.get("WEBFLOW_TOKEN"), base=args.base)
        if args.command == "sites":
            out = [{"id": s.get("id"), "displayName": s.get("displayName"), "shortName": s.get("shortName")} for s in client.sites()]
        elif args.command == "sync":
            with open(args.data, encoding="utf-8") as fh:
                data = json.load(fh)
            collection_id, changes = client.ensure_collection(args.site, data["collection"])
            out = dict(client.upsert_items(collection_id, data["items"], publish=args.publish), collection=collection_id, changes=changes)
        elif args.command == "submissions":
            out = client.submissions(args.site, args.element)
        else:
            made, created = client.ensure_webhook(args.site, args.url, args.form)
            secret = made.get("secretKey")
            if created and secret:
                with open(args.secret_file, "w", encoding="utf-8") as fh:
                    fh.write(secret)
            out = {"id": made.get("id"), "created": created, "secretWritten": bool(created and secret)}
    except (ValueError, OSError, WebflowError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
