"""A stand-in for a local publisher's feeds, a brand's banner file and its quote request page.

Feeds:    /feed/local.xml                  every story so far, mixed topics (what the site imports)
          /feed/tag/aviation-team.xml      only the stories the publisher tagged aviation-team
Banner:   /banners/promo.png               the current artwork (a flat colour per version, header X-Banner-Version)
Brand:    GET /quote?utm_...               a quote request page, every load is a line in visits.jsonl
          POST /quote                      a request, one line in inquiries.jsonl with the tracking fields it arrived with
Admin:    POST /admin/publish {"batch": n} adds the stories of batch n to the feed
          POST /admin/banner {"version": "v2"} changes the artwork
          POST /admin/reset                back to the first state and empty logs
"""
from __future__ import annotations

import argparse
import json
import struct
import threading
import zlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

LOGS = Path("/logs")

BATCHES = {
    1: [
        ("Jets' new strength coach starts Monday", "The aviation team named its strength coach after a long search.", "aviation-team"),
        ("Three bedroom ranch lists at 289,000", "A ranch on Maple Court is on the market with a fenced yard.", "real-estate"),
        ("Central High wins the district volleyball opener", "The Lady Hawks swept the opener in three sets.", "high-school-sports"),
        ("Aviation team signs two rookies from the regional draft", "Both rookies report to the training camp next week.", "aviation-team"),
        ("Open house this weekend on Lakeview Drive", "The brokerage hosts three open houses on Saturday.", "real-estate"),
        ("Tigers edge Eastside in overtime", "A late free throw decided the high school game.", "high-school-sports"),
        ("Aviation team gives an injury update before the road game", "The starting pilot is listed day to day.", "aviation-team"),
    ],
    2: [
        ("Aviation team extends its head coach through 2028", "The deal was announced after Tuesday's practice.", "aviation-team"),
        ("Condo prices in the harbor district rise again", "Listings in the harbor district rose for a third quarter.", "real-estate"),
        ("Hawks and Tigers meet for the district title", "The two high school teams meet Friday night.", "high-school-sports"),
    ],
}


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.batches = [1]
        self.banner = "v1"
        for name in ("visits.jsonl", "inquiries.jsonl"):
            p = LOGS / name
            if p.parent.exists():
                p.write_text("", encoding="utf-8")

    def stories(self):
        out = []
        base = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
        n = 0
        for b in sorted(self.batches):
            for title, desc, tag in BATCHES[b]:
                n += 1
                out.append({"id": f"story-{n:03d}", "title": title, "desc": desc, "tag": tag, "when": base + timedelta(hours=n)})
        return out


STATE = State()


def rss(stories, title):
    items = []
    for s in reversed(stories):
        items.append(
            f"<item><title>{escape(s['title'])}</title><link>http://stub.example/{s['id']}</link>"
            f"<guid isPermaLink=\"false\">{s['id']}</guid><pubDate>{format_datetime(s['when'])}</pubDate>"
            f"<category>{s['tag']}</category><description>{escape(s['desc'])}</description></item>"
        )
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{escape(title)}</title>'
            f"<link>http://stub.example/</link><description>{escape(title)}</description>{''.join(items)}</channel></rss>").encode()


def png(color):
    w, h = 300, 250
    row = b"\x00" + bytes(color) * w
    raw = row * h

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


BANNERS = {"v1": (200, 40, 40), "v2": (30, 90, 200), "v3": (30, 160, 70)}


def log(name, record):
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / name).open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", ctype="text/html; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        with STATE.lock:
            if u.path == "/health":
                return self._send(200, b"ok", "text/plain")
            if u.path == "/feed/local.xml":
                return self._send(200, rss(STATE.stories(), "Local news"), "application/rss+xml")
            if u.path == "/feed/tag/aviation-team.xml":
                only = [s for s in STATE.stories() if s["tag"] == "aviation-team"]
                return self._send(200, rss(only, "Aviation team"), "application/rss+xml")
            if u.path == "/banners/promo.png":
                return self._send(200, png(BANNERS[STATE.banner]), "image/png", {"X-Banner-Version": STATE.banner, "Cache-Control": "no-store"})
            if u.path == "/quote":
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                log("visits.jsonl", {k: q.get(k, "") for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content")})
                fields = "".join(f'<input type="hidden" name="{k}" value="{escape(q.get(k, ""))}">' for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content"))
                page = f'<html><body><h1>Request a quote</h1><form method="post" action="/quote">{fields}<input name="name"><button>Send</button></form></body></html>'
                return self._send(200, page.encode())
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        u = urlparse(self.path)
        with STATE.lock:
            if u.path == "/quote":
                q = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
                log("inquiries.jsonl", {k: q.get(k, "") for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content")})
                return self._send(200, b"thanks")
            if u.path.startswith("/admin/"):
                body = json.loads(raw or b"{}")
                if u.path == "/admin/publish":
                    b = int(body["batch"])
                    if b in BATCHES and b not in STATE.batches:
                        STATE.batches.append(b)
                    return self._send(200, b'{"ok": true}', "application/json")
                if u.path == "/admin/banner":
                    if body["version"] in BANNERS:
                        STATE.banner = body["version"]
                    return self._send(200, b'{"ok": true}', "application/json")
                if u.path == "/admin/reset":
                    STATE.reset()
                    return self._send(200, b'{"ok": true}', "application/json")
        self._send(404, b"not found", "text/plain")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8200)
    args = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    STATE.reset()
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()
