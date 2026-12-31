#!/usr/bin/env python
"""Fail when a heading, a picture's alt text, the meta tags or the schema is broken on any page. Standard library only.

    python local-service-lab/scripts/check_site.py                  # the exported files in live/site/
    python local-service-lab/scripts/check_site.py --url https://quillstone-refinishing.pages.dev

Each page in wp/mu-plugins/site.json must have: exactly one h1 and no skipped or empty heading; alt text on every picture and every
picture in WebP with its size; a title of 30 to 65 characters and a description of 50 to 160; a canonical address for that page; a
language and a viewport; and JSON-LD that parses, with a LocalBusiness that has a name, phone, address and service areas, plus a
Service on each service page; and one <main>, with every #jump link pointing at something. Exit 1 with one line per fault."""
import argparse
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SITE = json.loads((LAB / "wp" / "mu-plugins" / "site.json").read_text(encoding="utf-8"))
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = self.title = ""
        self.meta, self.links, self.headings, self.images, self.schemas = {}, {}, [], [], []
        self.mains, self.ids, self.jumps = 0, set(), []
        self._open = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self.mains += tag == "main"
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("href", "").startswith("#"):
            self.jumps.append(a["href"][1:])
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "meta":
            self.meta[a.get("name") or a.get("property", "")] = a.get("content", "")
        elif tag == "link" and a.get("rel") == "canonical":
            self.links.setdefault("canonical", []).append(a.get("href", ""))
        elif tag == "img":
            self.images.append(a)
            if self._open and self._open[0] in HEADINGS:
                self._open[1].append(a.get("alt", ""))
        elif tag == "title" and not self.title:
            self._open = (tag, [])
        elif tag in HEADINGS:
            self._open = (tag, [])
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._open = ("ld", [])

    def handle_data(self, data):
        if self._open:
            self._open[1].append(data)

    def handle_endtag(self, tag):
        if not self._open:
            return
        kind, parts = self._open
        text = "".join(parts).strip()
        if kind == "ld" and tag == "script":
            self.schemas.append(text)
        elif kind == tag == "title":
            self.title = text
        elif kind == tag and kind in HEADINGS:
            self.headings.append((int(kind[1]), text))
        else:
            return
        self._open = None


def heading_faults(headings):
    faults = []
    ones = sum(1 for level, _ in headings if level == 1)
    if ones != 1:
        faults.append(f"{ones} h1 headings, expected 1")
    previous = 0
    for level, text in headings:
        if not text:
            faults.append(f"an empty h{level}")
        if level > previous + 1:
            faults.append(f"h{level} '{text[:40]}' follows h{previous}, a level is skipped")
        previous = level
    return faults


def image_faults(images):
    faults = []
    if not images:
        return faults
    for image in images:
        name = image.get("src", "").rsplit("/", 1)[-1]
        if not image.get("alt", "").strip():
            faults.append(f"picture {name} has no alt text")
        if not re.search(r"\.webp(\?|$)", image.get("src", "")):
            faults.append(f"picture {name} is not WebP")
        if not (image.get("width") and image.get("height")):
            faults.append(f"picture {name} has no width and height")
    return faults


def schema_faults(schemas, page):
    nodes = []
    for text in schemas:
        try:
            data = json.loads(text)
        except ValueError as error:
            return [f"JSON-LD does not parse: {error}"]
        nodes += data.get("@graph", [data]) if isinstance(data, dict) else data
    business = [n for n in nodes if n.get("@type") == "LocalBusiness"]
    if len(business) != 1:
        return [f"{len(business)} LocalBusiness blocks, expected 1"]
    faults = [f"LocalBusiness has no {key}" for key in ("name", "telephone", "url", "address", "areaServed") if not business[0].get(key)]
    address = business[0].get("address") or {}
    faults += [f"LocalBusiness address has no {key}" for key in ("streetAddress", "addressLocality", "addressCountry") if not address.get(key)]
    if page.get("service") and not any(n.get("@type") == "Service" and n.get("name") == page["service"] for n in nodes):
        faults.append(f"no Service block for {page['service']}")
    return faults


def check(html, page):
    doc = Page()
    doc.feed(html)
    faults = heading_faults(doc.headings) + image_faults(doc.images) + schema_faults(doc.schemas, page)
    if not 30 <= len(doc.title) <= 65:
        faults.append(f"title is {len(doc.title)} characters")
    description = doc.meta.get("description", "")
    if not 50 <= len(description) <= 160:
        faults.append(f"meta description is {len(description)} characters")
    wanted = SITE["public_url"] + page["path"]
    if doc.links.get("canonical") != [wanted]:
        faults.append(f"canonical is {doc.links.get('canonical')}, expected {wanted}")
    if doc.mains != 1:
        faults.append(f"{doc.mains} <main> landmarks, expected 1")
    faults += [f"a link jumps to #{name}, which is not on the page" for name in doc.jumps if name not in doc.ids]
    if not doc.lang:
        faults.append("no language on <html>")
    if "width=device-width" not in doc.meta.get("viewport", ""):
        faults.append("no mobile viewport")
    if not doc.meta.get("og:image"):
        faults.append("no og:image")
    return faults


def read(page, url, root):
    if url:
        request = urllib.request.Request(url.rstrip("/") + page["path"], headers={"User-Agent": "lab-site-check/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read().decode("utf-8")
    return (root / page["path"].strip("/") / "index.html").read_text(encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", help="check the deployed site instead of the files")
    parser.add_argument("--root", type=Path, default=LAB / "live" / "site")
    args = parser.parse_args(argv)
    total = 0
    for slug, page in SITE["pages"].items():
        try:
            faults = check(read(page, args.url, args.root), page)
        except OSError as error:
            faults = [f"page could not be read: {error}"]
        total += len(faults)
        for fault in faults:
            print(f"FAIL  {slug}: {fault}")
    print(f"{len(SITE['pages'])} pages checked, {total} fault(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
