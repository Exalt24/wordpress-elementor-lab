"""Checks the published Breakdance page against breakdance-lab/page.json: each section holds its elements, in order, as Breakdance rendered them.

    python breakdance-lab/scripts/check_page.py http://localhost:8087/care-plans/     (or a saved HTML file)

Standard library only. It reads the server's HTML, so it judges structure, text, heading level and the button's link, not how the page looks.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SPEC = Path(__file__).resolve().parents[1] / "page.json"
CLASSES = {"bde-heading": "Heading", "bde-text": "Text", "bde-button": "Button"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Outline(HTMLParser):
    """The Breakdance elements of a page, grouped by the section that holds them."""

    def __init__(self) -> None:
        super().__init__()
        self.sections: list[list[dict]] = []
        self.stack: list[tuple[str, str]] = []  # (tag, role)
        self.current: dict | None = None

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        role = ""
        if "bde-section" in classes:
            self.sections.append([])
            role = "section"
        elif any(r == "section" for _, r in self.stack) and self.current is None:
            for name, element in CLASSES.items():
                if name in classes:
                    self.current = {"element": element, "text": ""}
                    if element == "Heading":
                        self.current["tag"] = tag
                    self.sections[-1].append(self.current)
                    role = "element"
        if self.current is not None and self.current["element"] == "Button" and tag == "a":
            self.current["link"] = attrs.get("href")
        self.stack.append((tag, role))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if any(role == "element" for _, role in self.stack[i:]):
                    self.current = None
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.current is not None:
            self.current["text"] = " ".join((self.current["text"] + " " + data).split())


def problems(html: str, spec: dict) -> list[str]:
    outline = Outline()
    outline.feed(html)
    found, wanted = outline.sections, spec["sections"]
    out = []
    if len(found) != len(wanted):
        out.append("%d sections on the page, %d in page.json" % (len(found), len(wanted)))
    for number, (have, want) in enumerate(zip(found, wanted), 1):
        if len(have) != len(want):
            out.append("section %d holds %d elements, not %d" % (number, len(have), len(want)))
        for got, item in zip(have, want):
            for key, value in item.items():
                if got.get(key) != value:
                    out.append("section %d %s: %s is %r, not %r" % (number, item["element"], key, got.get(key), value))
    if html.count("<h1") != 1:
        out.append("the page has %d h1 headings" % html.count("<h1"))
    return out


def main() -> int:
    source = sys.argv[1]
    if source.startswith("http"):
        with urllib.request.urlopen(source, timeout=30) as response:
            html = response.read().decode("utf-8")
    else:
        html = Path(source).read_text(encoding="utf-8")
    found = problems(html, json.loads(SPEC.read_text(encoding="utf-8")))
    for line in found:
        print("FAIL", line)
    print("page matches page.json" if not found else "%d problem(s)" % len(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())