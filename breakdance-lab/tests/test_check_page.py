"""Offline tests of check_page.py on the HTML Breakdance served for the built page: it passes as saved, and each single defect fails it."""
import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB / "scripts"))

from check_page import SPEC, problems  # noqa: E402

spec = json.loads(SPEC.read_text(encoding="utf-8"))
page = (LAB / "docs" / "published.html").read_text(encoding="utf-8")

# (defect, old text, new text)
DEFECTS = [
    ("the heading is an h2, not an h1", "</h1>", "</h2>"),
    ("a second h1", "</main>", "<h1>again</h1></main>"),
    ("the headline changed", "busy small businesses", "busy businesses"),
    ("the text lost a sentence part", "with one person who answers", "with"),
    ("the button label changed", ">Ask about a care plan<", ">Ask<"),
    ("the button links nowhere", 'href="mailto:hello@example.com"', 'href="#"'),
    ("the button element is gone", "bde-button-11-103 bde-button", "plain"),
    ("a section is gone", "bde-section-11-104 bde-section", "plain"),
    ("an element of an unexpected kind", "bde-heading-11-105 bde-heading", "bde-text"),
    ("an extra element", "</div></div>\n</section></main>", '</div><div class="bde-text">more</div></div>\n</section></main>'),
]

failed = 0
if problems(page, spec):
    print("FAIL the saved page:", problems(page, spec))
    failed += 1
for name, old, new in DEFECTS:
    head, marker, body = page.partition("<main")  # the meta tags repeat the text, so break the visible page
    if old not in body:
        print("FAIL the text to break is not on the page:", name)
        failed += 1
    elif not problems(head + marker + body.replace(old, new, 1), spec):
        print("FAIL not noticed:", name)
        failed += 1
print("%d checks, %d failed" % (len(DEFECTS) + 1, failed))
sys.exit(1 if failed else 0)