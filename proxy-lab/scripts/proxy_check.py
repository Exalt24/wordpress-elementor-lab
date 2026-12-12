#!/usr/bin/env python3
# LIFESPAN: permanent
"""Checks one public host that fronts two origins: status codes, redirect chains, canonical URLs, mixed content and origin leaks.

    python proxy-lab/scripts/proxy_check.py https://localhost:8787 --origins 127.0.0.1:8090,127.0.0.1:8091 --insecure

It follows every redirect itself, one hop at a time, so a loop or a hop onto an origin address is named rather than hidden. Standard library only.
--insecure turns off certificate checking: the lab Worker serves a self signed certificate on localhost and nothing else is ever checked this way.
"""
import argparse
import http.client
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse

MAX_HOPS = 6


_POOL = {}  # one open connection per (scheme, host, port), reused across requests


def _connect(scheme, host, port, insecure, timeout, connect_ip):
    """A connection that names `host` in the handshake but dials `connect_ip` when one is given.

    On Windows "localhost" tries ::1 first and a refused connection takes about two seconds, so the lab dials 127.0.0.1 directly."""
    if scheme == "https":
        ctx = ssl.create_default_context()
        if insecure:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    if connect_ip:
        def connect():
            sock = socket.create_connection((connect_ip, port), timeout)
            conn.sock = conn._context.wrap_socket(sock, server_hostname=host) if scheme == "https" else sock
        conn.connect = connect
    return conn


def fetch(url, insecure=False, timeout=20, connect_ip=None):
    """One request, no redirect following. Returns (status, headers dict lower cased, body text)."""
    u = urllib.parse.urlparse(url)
    port = u.port or (443 if u.scheme == "https" else 80)
    key = (u.scheme, u.hostname, port, insecure, connect_ip)
    path = (u.path or "/") + ("?" + u.query if u.query else "")
    for attempt in (0, 1):
        conn = _POOL.get(key)
        if conn is None:
            conn = _POOL[key] = _connect(u.scheme, u.hostname, port, insecure, timeout, connect_ip)
        try:
            conn.request("GET", path, headers={"User-Agent": "proxy-lab-check", "Host": u.netloc})
            r = conn.getresponse()
            body = r.read().decode("utf-8", "replace")
            return r.status, {k.lower(): v for k, v in r.getheaders()}, body
        except (http.client.HTTPException, ConnectionError):  # the server closed the idle connection: dial again once
            conn.close()
            _POOL.pop(key, None)
            if attempt:
                raise


def follow(url, getter, max_hops=MAX_HOPS):
    """Follow redirects with `getter(url)`. Returns (chain of (url, status), final status, final headers, final body, problem or None)."""
    chain = []
    seen = set()
    for _ in range(max_hops + 1):
        if url in seen:
            return chain, None, {}, "", "redirect loop at " + url
        seen.add(url)
        try:
            status, headers, body = getter(url)
        except (OSError, urllib.error.URLError) as e:  # a hop onto an address that does not answer or speaks the wrong scheme
            chain.append((url, None))
            return chain, None, {}, "", "no usable answer from %s (%s)" % (url, getattr(e, "reason", e))
        chain.append((url, status))
        if status in (301, 302, 303, 307, 308):
            loc = headers.get("location", "")
            if not loc:
                return chain, status, headers, body, "redirect with no Location at " + url
            url = urllib.parse.urljoin(url, loc)
            continue
        return chain, status, headers, body, None
    return chain, None, {}, "", "more than %d redirects from %s" % (max_hops, chain[0][0])


def canonical_of(html):
    m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*>', html, re.I)
    if not m:
        return None
    h = re.search(r'href=["\']([^"\']+)["\']', m.group(0), re.I)
    return h.group(1) if h else None


def references(html):
    """Every absolute or relative target in href, src and srcset attributes and in a url() of an inline style."""
    out = re.findall(r'(?:href|src|action)=["\']([^"\']+)["\']', html, re.I)
    for srcset in re.findall(r'srcset=["\']([^"\']+)["\']', html, re.I):
        out += [part.strip().split(" ")[0] for part in srcset.split(",") if part.strip()]
    out += re.findall(r'url\(([^)]+)\)', html, re.I)
    return [o.strip("\"' ") for o in out]


def page_problems(public, html, origins):
    """Problems inside one page body: origin addresses leaking out, plain http subresources on an https page, a canonical on another host."""
    problems = []
    pub = urllib.parse.urlparse(public)
    refs = references(html)
    for o in origins:
        if any(o in r for r in refs):
            problems.append("a link or asset names the origin address " + o)
    if pub.scheme == "https":
        mixed = [r for r in refs if r.startswith("http://")]
        if mixed:
            problems.append("mixed content: %d plain http reference(s), first %s" % (len(mixed), mixed[0]))
    can = canonical_of(html)
    if can:
        cp = urllib.parse.urlparse(can)
        if cp.netloc and cp.netloc != pub.netloc:
            problems.append("canonical points at another host: " + can)
        if cp.scheme and cp.scheme != pub.scheme:
            problems.append("canonical uses " + cp.scheme + " on an " + pub.scheme + " site: " + can)
    return problems


def check_path(base, case, getter, origins):
    """case: dict with path, status (final), served_by (header), optional redirects_to (the first hop's target path) and page (bool, check the body)."""
    url = base.rstrip("/") + case["path"]
    chain, status, headers, body, problem = follow(url, getter)
    problems = []
    if problem:
        problems.append(problem)
    pub = urllib.parse.urlparse(base)
    for hop_url, _ in chain:
        if urllib.parse.urlparse(hop_url).netloc != pub.netloc:
            problems.append("redirect left the public host: " + hop_url)
            break
    if not problem:
        if status != case["status"]:
            problems.append("final status %s, expected %s" % (status, case["status"]))
        if case.get("served_by") and headers.get("x-served-by") != case["served_by"]:
            problems.append("served by %s, expected %s" % (headers.get("x-served-by"), case["served_by"]))
        if "redirects_to" in case:
            if len(chain) < 2 or urllib.parse.urlparse(chain[1][0]).path != case["redirects_to"]:
                problems.append("expected a redirect to %s, chain was %s" % (case["redirects_to"], [u for u, _ in chain]))
        if case.get("page") and status == 200:
            problems += page_problems(base, body, origins)
    return problems


CASES = [
    {"path": "/", "status": 200, "served_by": "site-origin", "page": True},
    {"path": "/about", "status": 200, "served_by": "site-origin", "page": True},
    {"path": "/blogger", "status": 200, "served_by": "site-origin", "page": True},
    {"path": "/blog", "status": 200, "served_by": "wordpress-origin", "redirects_to": "/blog/", "page": True},
    {"path": "/blog/", "status": 200, "served_by": "wordpress-origin", "page": True},
    {"path": "/blog/hello-world/", "status": 200, "served_by": "wordpress-origin", "page": True},
    {"path": "/blog/?p=1", "status": 200, "served_by": "wordpress-origin", "redirects_to": "/blog/hello-world/"},
    {"path": "/blog/wp-login.php", "status": 200, "served_by": "wordpress-origin", "page": True},
    {"path": "/blog/wp-admin/", "status": 200, "served_by": "wordpress-origin", "redirects_to": "/blog/wp-login.php"},
    {"path": "/blog/wp-sitemap.xml", "status": 200, "served_by": "wordpress-origin"},
    {"path": "/blog/this-page-does-not-exist/", "status": 404, "served_by": "wordpress-origin"},
    {"path": "/not-a-page", "status": 404, "served_by": "site-origin"},
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--origins", default="", help="comma separated origin host:port values that must never appear in the public pages")
    ap.add_argument("--insecure", action="store_true")
    ap.add_argument("--connect-ip", default=None, help="dial this address whatever the host name says (the lab uses 127.0.0.1)")
    a = ap.parse_args(argv)
    origins = [o for o in a.origins.split(",") if o]
    getter = lambda u: fetch(u, insecure=a.insecure, connect_ip=a.connect_ip)
    total = 0
    for case in CASES:
        found = check_path(a.base, case, getter, origins)
        total += len(found)
        print(("FAIL " if found else "ok   ") + case["path"])
        for f in found:
            print("       " + f)
    print("%d problem(s) across %d paths" % (total, len(CASES)))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
