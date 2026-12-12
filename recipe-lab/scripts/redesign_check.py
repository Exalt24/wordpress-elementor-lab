#!/usr/bin/env python3
# LIFESPAN: permanent
"""Checks a recipe blog redesign: nothing the owner said must not change did change, and what a redesign usually breaks still works.

    python recipe-lab/scripts/redesign_check.py http://localhost:8111 --expect by_category --against http://localhost:8110
    python recipe-lab/scripts/redesign_check.py http://localhost:8110 --expect latest

Per site: the post addresses from the public sitemap, the homepage (category sections, tiles, links to real posts, the ad slots between sections, the mobile menu button),
a sample of posts (ad script and ad slot, the recipe card, valid Recipe structured data, the canonical address), and speed signals read from the HTML
(page size, render blocking files, pictures without a size, the first picture's loading hints). With --against, the post addresses and the per page features
must equal those of the other site. These are static signals read from the served HTML, not a Lighthouse run. Standard library only.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

MAX_HOME_BYTES = 150_000
MAX_BLOCKING_CSS = 3
MAX_TTFB_SECONDS = 3.0
LOC = re.compile(r"<loc>([^<]+)</loc>")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Facts(HTMLParser):
    """What the checks need from one page, in one pass over the HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_head = False
        self.canonical = None
        self.viewport = False
        self.blocking_css = []
        self.blocking_js = []
        self.ad_script = False
        self.ad_slots = 0
        self.menu_toggle = False
        self.recipe_card = False
        self.imgs = []
        self.jsonld = []
        self._ld = None
        self.sections = []  # {"category": slug, "links": [href, ...]}
        self._tile_depth = None
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag not in VOID:
            self._depth += 1
        if tag == "head":
            self.in_head = True
        elif tag == "meta" and a.get("name") == "viewport":
            self.viewport = True
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if rel == "canonical":
                self.canonical = a.get("href")
            elif rel == "stylesheet" and self.in_head and (a.get("media") or "all") not in ("print",):
                self.blocking_css.append(a.get("href"))
        elif tag == "script":
            if a.get("type") == "application/ld+json":
                self._ld = []
            elif a.get("src") and self.in_head:
                if "data-ad-network" in a:
                    self.ad_script = True
                if "async" not in a and "defer" not in a and a.get("type") != "module":
                    self.blocking_js.append(a.get("src"))
        elif tag == "button" and any(c.startswith("menu-toggle") for c in cls) and "aria-expanded" in a:
            self.menu_toggle = True
        elif tag == "img":
            self.imgs.append({"src": a.get("src"), "width": a.get("width"), "height": a.get("height"),
                              "loading": a.get("loading"), "fetchpriority": a.get("fetchpriority")})
        if "ad-slot" in cls:
            self.ad_slots += 1
        if "recipe-card" in cls:
            self.recipe_card = True
        if tag == "section" and "recipe-category-section" in cls:
            self.sections.append({"category": a.get("data-category"), "links": []})
        if "recipe-tile" in cls and self.sections:
            self._tile_depth = self._depth
        if tag == "a" and self._tile_depth is not None and a.get("href"):
            self.sections[-1]["links"].append(a["href"])

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        self._depth -= 1
        if self._tile_depth is not None and self._depth < self._tile_depth:
            self._tile_depth = None
        if tag == "head":
            self.in_head = False
        elif tag == "script" and self._ld is not None:
            raw = "".join(self._ld)
            try:
                self.jsonld.append(json.loads(raw))
            except ValueError:
                self.jsonld.append({"_invalid": raw[:80]})
            self._ld = None

    def handle_data(self, data):
        if self._ld is not None:
            self._ld.append(data)


def parse_page(html):
    f = Facts()
    f.feed(html)
    f.close()
    return f


def path_of(url):
    return urllib.parse.urlparse(url).path


def home_problems(f, expect, min_sections=6, min_tiles=4):
    """Problems on the homepage for the layout it should have ("by_category" or "latest")."""
    out = []
    if not f.viewport:
        out.append("home: no viewport meta tag, the page is not mobile friendly")
    if not f.menu_toggle:
        out.append("home: no mobile menu button (a button whose class starts with menu-toggle and that carries aria-expanded)")
    if not f.ad_script:
        out.append("home: the ad script is missing from the head")
    if expect == "by_category":
        if len(f.sections) < min_sections:
            out.append("home: %d category sections, expected at least %d" % (len(f.sections), min_sections))
        for s in f.sections:
            if len(s["links"]) < min_tiles:
                out.append("home: section %s links %d recipes, expected at least %d" % (s["category"], len(s["links"]), min_tiles))
        if f.ad_slots < 1:
            out.append("home: no ad slot between the category sections")
    return out


def post_problems(f, url):
    """Problems on one recipe post."""
    out = []
    if not f.ad_script:
        out.append("%s: the ad script is missing from the head" % url)
    if f.ad_slots < 1:
        out.append("%s: no ad slot in the recipe" % url)
    if not f.recipe_card:
        out.append("%s: the recipe card is missing" % url)
    recipes = [j for j in f.jsonld if isinstance(j, dict) and j.get("@type") == "Recipe"]
    if not recipes:
        out.append("%s: no Recipe structured data" % url)
    else:
        r = recipes[0]
        if not r.get("recipeIngredient") or not r.get("recipeInstructions") or not r.get("name"):
            out.append("%s: the Recipe structured data has no name, ingredients or steps" % url)
    if any(isinstance(j, dict) and "_invalid" in j for j in f.jsonld):
        out.append("%s: a structured data block is not valid JSON" % url)
    if not f.canonical:
        out.append("%s: no canonical address" % url)
    elif path_of(f.canonical) != path_of(url):
        out.append("%s: the canonical address points at %s" % (url, path_of(f.canonical)))
    return out


def speed_problems(f, size, ttfb, label="home"):
    """Signals that move Largest Contentful Paint, Cumulative Layout Shift and blocking time, read from the served HTML."""
    out = []
    if size > MAX_HOME_BYTES:
        out.append("%s: the HTML is %d bytes, over %d" % (label, size, MAX_HOME_BYTES))
    if len(f.blocking_css) > MAX_BLOCKING_CSS:
        out.append("%s: %d render blocking stylesheets, over %d" % (label, len(f.blocking_css), MAX_BLOCKING_CSS))
    if f.blocking_js:
        out.append("%s: %d render blocking scripts in the head" % (label, len(f.blocking_js)))
    unsized = [i["src"] for i in f.imgs if not (i["width"] and i["height"])]
    if unsized:
        out.append("%s: %d pictures without width and height (layout shift)" % (label, len(unsized)))
    if f.imgs:
        first = f.imgs[0]
        if first["loading"] == "lazy":
            out.append("%s: the first picture is lazy loaded, so the largest picture waits" % label)
        elif first["fetchpriority"] != "high":
            out.append("%s: the first picture has no fetchpriority=high" % label)
        eager_after = [i for i in f.imgs[3:] if i["loading"] != "lazy"]
        if len(f.imgs) > 3 and eager_after:
            out.append("%s: %d pictures below the first screen are not lazy loaded" % (label, len(eager_after)))
    if ttfb > MAX_TTFB_SECONDS:
        out.append("%s: the server took %.2f s to answer, over %.1f" % (label, ttfb, MAX_TTFB_SECONDS))
    return out


def url_problems(before, after):
    """before and after are sets of post paths. A path that is missing, or new, or different is a problem."""
    out = []
    for p in sorted(before - after):
        out.append("post address lost: %s" % p)
    for p in sorted(after - before):
        out.append("post address added: %s" % p)
    return out


def feature_signature(f):
    recipes = [j for j in f.jsonld if isinstance(j, dict) and j.get("@type") == "Recipe"]
    return (f.ad_script, f.ad_slots, f.recipe_card, len(recipes), path_of(f.canonical or ""))


def feature_problems(url, before_f, after_f):
    out = []
    b, a = feature_signature(before_f), feature_signature(after_f)
    names = ("ad script", "ad slot count", "recipe card", "Recipe structured data", "canonical path")
    for name, x, y in zip(names, b, a):
        if x != y:
            out.append("%s: %s changed from %r to %r" % (url, name, x, y))
    return out


def restore_problems(live_posts, restored_posts):
    """The backup is only a backup when it restores to the same number of published posts."""
    if restored_posts != live_posts:
        return ["backup restored %s published posts, live has %s" % (restored_posts, live_posts)]
    return []


def get(url, timeout=15):
    start = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "recipe-lab-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            first = time.time() - start
            body = r.read()
            return r.status, body, first
    except urllib.error.HTTPError as e:
        return e.code, b"", time.time() - start


def sitemap_post_paths(base):
    status, body, _ = get(base.rstrip("/") + "/wp-sitemap.xml")
    if status != 200:
        raise SystemExit("sitemap answered %s" % status)
    paths = set()
    for loc in LOC.findall(body.decode("utf-8", "replace")):
        if "-posts-post-" in loc:
            s, b, _ = get(base.rstrip("/") + path_of(loc))
            if s == 200:
                paths |= {path_of(u) for u in LOC.findall(b.decode("utf-8", "replace"))}
    return paths


def sample_of(paths, n):
    ordered = sorted(paths)
    step = max(1, len(ordered) // n)
    return ordered[::step][:n]


def run(base, expect, against=None, sample=30, out=print):
    problems = []
    paths = sitemap_post_paths(base)
    out("%s: %d post addresses in the sitemap" % (base, len(paths)))
    if against:
        other = sitemap_post_paths(against)
        out("%s: %d post addresses in the sitemap" % (against, len(other)))
        problems += url_problems(other, paths)
    status, body, first = get(base.rstrip("/") + "/")
    if status != 200:
        return ["home answered %s" % status]
    ttfb = sorted([first] + [get(base.rstrip("/") + "/")[2] for _ in range(2)])[1]  # the median of three, the first one warms the cache
    f = parse_page(body.decode("utf-8", "replace"))
    problems += home_problems(f, expect)
    problems += speed_problems(f, len(body), ttfb)
    home_links = {path_of(h) for s in f.sections for h in s["links"]}
    for p in sorted(home_links - paths):
        problems.append("home links to %s, which is not a published post" % p)
    out("home (%s): %d sections, %d recipe links, %d pictures, %d ad slots, %d bytes, first byte in %.2f s, %d blocking stylesheets, %d blocking scripts"
        % (expect, len(f.sections), len(home_links), len(f.imgs), f.ad_slots, len(body), ttfb, len(f.blocking_css), len(f.blocking_js)))
    checked = 0
    for p in sample_of(paths, sample):
        s, b, t = get(base.rstrip("/") + p)
        url = base.rstrip("/") + p
        if s != 200:
            problems.append("%s answered %s" % (p, s))
            continue
        pf = parse_page(b.decode("utf-8", "replace"))
        problems += post_problems(pf, url)
        if against:
            s2, b2, _ = get(against.rstrip("/") + p)
            if s2 != 200:
                problems.append("%s answered %s on the other site" % (p, s2))
            else:
                problems += feature_problems(p, parse_page(b2.decode("utf-8", "replace")), pf)
        checked += 1
    out("posts: %d sampled, features checked%s" % (checked, " against " + against if against else ""))
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("--expect", choices=["latest", "by_category"], required=True)
    ap.add_argument("--against", help="the other site: post addresses and per page features must equal its")
    ap.add_argument("--sample", type=int, default=30)
    a = ap.parse_args(argv)
    problems = run(a.base, a.expect, a.against, a.sample)
    for p in problems:
        print("PROBLEM:", p)
    print("%d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
