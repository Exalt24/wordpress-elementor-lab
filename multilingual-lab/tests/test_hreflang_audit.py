# LIFESPAN: permanent
"""Offline tests for the hreflang audit: a clean pair of pages passes all ten checks, and each defective pair fails the checks it should and no others.
The network function is replaced by a dictionary of pages, so nothing here touches a server.   python multilingual-lab/tests/test_hreflang_audit.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import hreflang_audit as ha  # noqa: E402

EN, PT = "http://t/", "http://t/pt/"
GOOD_ALTS = [("en-US", EN), ("pt-PT", PT), ("x-default", EN)]


def page(lang, canonical, alternates):
    links = "".join(f'<link rel="alternate" hreflang="{c}" href="{h}">' for c, h in alternates)
    return f'<!doctype html><html lang="{lang}"><head><title>t</title><link rel="canonical" href="{canonical}">{links}</head><body></body></html>'


PT_PAGE = page("pt-PT", PT, GOOD_ALTS)


def failed(pages):
    ha.fetch = lambda u, timeout=20: (200, pages[u], u) if u in pages else (404, "", u)
    return sorted(n for n, ok, _ in ha.audit(EN) if not ok)


CASES = [
    ("clean pair", {EN: page("en-US", EN, GOOD_ALTS), PT: PT_PAGE}, []),
    ("one alternate only", {EN: page("en-US", EN, [("en-US", EN), ("x-default", EN)]), PT: PT_PAGE}, ["at least two alternates"]),
    ("underscore in a code", {EN: page("en-US", EN, [("en-US", EN), ("pt_PT", PT), ("x-default", EN)]), PT: PT_PAGE}, ["every code is a well formed language tag"]),
    ("a code declared twice", {EN: page("en-US", EN, GOOD_ALTS + [("pt-PT", PT)]), PT: PT_PAGE}, ["no code declared twice"]),
    ("a relative address", {EN: page("en-US", EN, [("en-US", EN), ("pt-PT", "/pt/"), ("x-default", EN)]), PT: PT_PAGE}, ["every alternate address is absolute"]),
    ("not in its own set", {EN: page("en-US", EN, [("pt-PT", PT), ("x-default", PT)]), PT: PT_PAGE}, ["at least two alternates", "html lang matches the self reference", "the page lists itself"]),
    ("no x-default", {EN: page("en-US", EN, [("en-US", EN), ("pt-PT", PT)]), PT: PT_PAGE}, ["an x-default alternate exists"]),
    ("html lang disagrees", {EN: page("fr", EN, GOOD_ALTS), PT: PT_PAGE}, ["html lang matches the self reference"]),
    ("canonical points elsewhere", {EN: page("en-US", PT, GOOD_ALTS), PT: PT_PAGE}, ["canonical is the self reference address"]),
    ("a dead alternate", {EN: page("en-US", EN, GOOD_ALTS + [("es-ES", "http://t/es/")]), PT: PT_PAGE}, ["every alternate answers 200"]),
    ("no return link", {EN: page("en-US", EN, GOOD_ALTS), PT: page("pt-PT", PT, [("pt-PT", PT)])}, ["every alternate links back"]),
]


def main():
    bad = 0
    for name, pages, expected in CASES:
        got = failed(pages)
        good = got == sorted(expected)
        bad += not good
        print(("PASS  " if good else "FAIL  ") + name + ("" if good else f"   expected {sorted(expected)}, got {got}"))
    print(f"{len(CASES) - bad} of {len(CASES)} cases pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
