#!/usr/bin/env python
"""The check passes the exported pages and goes red when a heading, an alt text or the schema is broken on purpose."""
import json
import re
import sys
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB / "scripts"))
import check_site  # noqa: E402

PAGE = check_site.SITE["pages"]["bathtub-refinishing"]
HTML = (LAB / "live" / "site" / "bathtub-refinishing" / "index.html").read_text(encoding="utf-8")


def schema_without(key):
    """The page with one field removed from its LocalBusiness block."""
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', HTML, re.S)
    data = json.loads(block.group(1))
    data["@graph"][0].pop(key)
    return HTML[:block.start(1)] + json.dumps(data) + HTML[block.end(1):]


BREAKS = {
    "a second h1": lambda: HTML.replace("<h2 ", "<h1 ", 1).replace("</h2>", "</h1>", 1),
    "no h1": lambda: re.sub(r"<(/?)h1\b", r"<\1h2", HTML),
    "a skipped level": lambda: HTML.replace("<h2 ", "<h4 ", 1).replace("</h2>", "</h4>", 1),
    "an empty heading": lambda: re.sub(r"(<h2[^>]*>)[^<]+(</h2>)", r"\1\2", HTML, count=1),
    "no alt text": lambda: re.sub(r'(<img[^>]*?)alt="[^"]*"', r'\1alt=""', HTML, count=1),
    "a missing alt attribute": lambda: re.sub(r'(<img[^>]*?)\salt="[^"]*"', r"\1", HTML, count=1),
    "a JPEG picture": lambda: re.sub(r'(<img[^>]*?src="[^"]*?)\.webp"', r'\1.jpg"', HTML, count=1),
    "schema that does not parse": lambda: HTML.replace('"@context"', '"@context', 1),
    "no schema": lambda: HTML.replace("application/ld+json", "application/json"),
    "no phone in the schema": lambda: schema_without("telephone"),
    "no address in the schema": lambda: schema_without("address"),
    "no Service block": lambda: HTML.replace('"@type":"Service"', '"@type":"Thing"'),
    "no description": lambda: HTML.replace('name="description"', 'name="summary"'),
    "another page's canonical": lambda: HTML.replace('/bathtub-refinishing/">', '/shower-refinishing/">'),
    "no main landmark": lambda: HTML.replace("<main ", "<div ").replace("</main>", "</div>"),
    "a skip link to nowhere": lambda: HTML.replace('id="content"', 'id="body"'),
    "no viewport": lambda: HTML.replace('name="viewport"', 'name="view"'),
}


class CheckSite(unittest.TestCase):
    def test_every_exported_page_passes(self):
        self.assertEqual(check_site.main([]), 0)

    def test_each_deliberate_break_is_caught(self):
        for name, broken in BREAKS.items():
            with self.subTest(name):
                html = broken()
                self.assertNotEqual(html, HTML, "the break changed nothing")
                self.assertTrue(check_site.check(html, PAGE), "the check still passed")


if __name__ == "__main__":
    unittest.main()
