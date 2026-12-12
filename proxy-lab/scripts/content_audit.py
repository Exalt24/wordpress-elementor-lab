#!/usr/bin/env python3
# LIFESPAN: permanent
"""Crawls every post in the public WordPress sitemap through the public host and checks what each page points at.

    python proxy-lab/scripts/content_audit.py https://localhost:8787 --sitemap /blog/wp-sitemap.xml --origins 127.0.0.1:8090 --insecure

Per page: the answer is 200, the canonical and the references pass the same rules as proxy_check.page_problems (origin address, plain http on an https page,
canonical on another host), and every image and every same host link it carries answers 200. A target is fetched once however many pages use it.
Standard library only.
"""
import argparse
import re
import sys
import urllib.parse

import proxy_check as pc

IMG = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.I)
HREF = re.compile(r'<a[^>]+href=["\']([^"\']+)["\']', re.I)
LOC = re.compile(r"<loc>([^<]+)</loc>")
MAX_PAGES = 5000


def sitemap_pages(base, sitemap_path, getter):
    """Page addresses from a sitemap index and the post and page sitemaps it lists. Users and taxonomy sitemaps are skipped."""
    status, _, body = getter(base.rstrip("/") + sitemap_path)
    if status != 200:
        raise SystemExit("sitemap answered %s" % status)
    locs = LOC.findall(body)
    pages = []
    for loc in locs:
        if loc.endswith(".xml"):
            if "-posts-" not in loc:
                continue
            s, _, b = getter(urllib.parse.urljoin(base, urllib.parse.urlparse(loc).path))
            if s == 200:
                pages += LOC.findall(b)
        else:
            pages.append(loc)
    return pages[:MAX_PAGES]


def targets_of(page_url, html, host):
    """(kind, absolute address) for each image and each link on a page that is on the public host. Other hosts (an avatar service, a CDN) are not ours to fix."""
    out = []
    for kind, rx in (("image", IMG), ("link", HREF)):
        for ref in rx.findall(html):
            if ref.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            absolute = urllib.parse.urljoin(page_url, ref)
            if urllib.parse.urlparse(absolute).netloc == host:
                out.append((kind, absolute))
    return out


def audit(base, pages, getter, origins):
    """Returns (problems, number of unique targets fetched). Each problem is a string that names the page."""
    host = urllib.parse.urlparse(base).netloc
    problems = []
    cache = {}

    def status_of(url):
        if url not in cache:
            try:
                cache[url] = pc.follow(url, getter)[1:5:3]  # (final status, problem)
            except Exception as e:  # noqa: BLE001 - a crawl must name the target and go on
                cache[url] = (None, str(e))
        return cache[url]

    for page in pages:
        chain, status, _, html, problem = pc.follow(page, getter)
        if problem or status != 200:
            problems.append("%s: %s" % (page, problem or "status %s" % status))
            continue
        for p in pc.page_problems(base, html, origins):
            problems.append("%s: %s" % (page, p))
        for kind, target in targets_of(page, html, host):
            st, prob = status_of(target)
            if prob or st != 200:
                problems.append("%s: broken %s %s (%s)" % (page, kind, target, prob or "status %s" % st))
    return problems, len(cache)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--sitemap", default="/blog/wp-sitemap.xml")
    ap.add_argument("--origins", default="")
    ap.add_argument("--insecure", action="store_true")
    ap.add_argument("--connect-ip", default=None)
    ap.add_argument("--show", type=int, default=12, help="how many problems to print")
    a = ap.parse_args(argv)
    origins = [o for o in a.origins.split(",") if o]
    getter = lambda u: pc.fetch(u, insecure=a.insecure, connect_ip=a.connect_ip)  # noqa: E731
    pages = sitemap_pages(a.base, a.sitemap, getter)
    problems, targets = audit(a.base, pages, getter, origins)
    for p in problems[: a.show]:
        print("FAIL " + p)
    if len(problems) > a.show:
        print("... and %d more" % (len(problems) - a.show))
    print("%d pages crawled, %d unique targets fetched, %d problem(s)" % (len(pages), targets, len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
