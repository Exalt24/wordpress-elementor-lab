# LIFESPAN: permanent
"""Offline tests for the copy check and the graphic renderer's colour and markup rules.   python marketing-lab/tests/test_marketing_lab.py"""
import copy as _copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import copy_check as cc  # noqa: E402
import render_assets as ra  # noqa: E402

FAILS = []


def check(name, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   got %r, want %r" % (got, want)))
    if not ok:
        FAILS.append(name)


GOOD = cc.load(os.path.join(LAB, "copy.json"))
FACTS = cc.load(os.path.join(LAB, "facts.json"))


def with_change(path, value):
    c = _copy.deepcopy(GOOD)
    node = c
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return c


def one(c, needle):
    return sum(1 for p in cc.problems(c, FACTS) if needle in p)


check("the shipped copy has no problem", cc.problems(GOOD, FACTS), [])
check("a 31 character headline is refused", one(with_change(("google_search_ad", "headlines", 0), "Barako Coffee 250 g, PHP 420 now"), "limit is 30"), 1)
check("a 30 character headline is allowed", cc.problems(with_change(("google_search_ad", "headlines", 1), "Calamansi Honey, PHP 380 today"), FACTS), [])
check("the flat rate is a known figure", one(with_change(("meta_feed", "primary_text"), "Flat rate shipping is PHP 150."), "PHP 150"), 0)
check("a 91 character description is refused", one(with_change(("google_search_ad", "descriptions", 0), "x" * 91), "limit is 90"), 1)
check("a 126 character Meta primary text is refused", one(with_change(("meta_feed", "primary_text"), "x" * 126), "limit is 125"), 1)
check("an email subject of 51 characters is refused", one(with_change(("email", "subject"), "x" * 51), "limit is 50"), 1)
check("a banner headline of 29 characters is refused", one(with_change(("banner", "headline"), "x" * 29), "limit is 28"), 1)
check("a price the shop does not have is refused", one(with_change(("meta_feed", "primary_text"), "Barako coffee is PHP 399 today."), "PHP 399"), 1)
check("a price with a thousands comma is read", one(with_change(("meta_feed", "primary_text"), "Free shipping from PHP 1,500."), "PHP"), 0)
check("a wrong comma price is refused", one(with_change(("meta_feed", "primary_text"), "Free shipping from PHP 2,500."), "PHP 2500"), 1)
check("a discount nobody gives is refused", one(with_change(("email", "subject"), "20% off your first order"), "20 percent"), 1)
check("the word percent is read too", one(with_change(("email", "subject"), "15 percent off your first order"), "15 percent"), 1)
check("an unknown code is refused", one(with_change(("email", "subject"), "10% off with SPRING10"), "SPRING10"), 1)
check("an exclamation mark in a Google headline is refused", one(with_change(("google_search_ad", "headlines", 2), "Tea Sampler Sale!"), "exclamation"), 1)
check("an exclamation mark in a Meta headline is allowed", one(with_change(("meta_feed", "headline"), "Coffee and honey!"), "exclamation"), 0)
check("two headlines is too few", one(with_change(("google_search_ad", "headlines"), ["A one", "A two"]), "has 2 entries"), 1)
check("a repeated headline is refused", one(with_change(("google_search_ad", "headlines", 5), "free shipping from php 1500"), "repeats"), 1)
check("a call to action that does not start with a verb is refused", one(with_change(("banner", "cta"), "Maybe"), "action word"), 1)
check("a call to action in capitals still counts", one(with_change(("email", "cta"), "ORDER NOW"), "action word"), 0)

# colours: the WCAG 2.1 formula, black on white is 21
check("black on white", round(ra.contrast("#000000", "#ffffff"), 2), 21.0)
check("a colour against itself", round(ra.contrast("#336699", "#336699"), 2), 1.0)
check("order of the two colours does not matter", ra.contrast("#1f3d2b", "#fdf6e3"), ra.contrast("#fdf6e3", "#1f3d2b"))
check("the shipped palette passes", ra.palette_problems(), [])
check("a pale text on a pale background is named", any(p.startswith("text on background") for p in ra.palette_problems(dict(ra.PALETTE, text="#cccccc", background="#dddddd"))), True)
check("grey text on white (contrast about 3.5) is refused", any(p.startswith("text on background") for p in ra.palette_problems(dict(ra.PALETTE, text="#8a8a8a", background="#ffffff"))), True)
check("a button label that fades into the button is refused", len(ra.palette_problems(dict(ra.PALETTE, button_label="#f0b000"))), 1)

# the markup carries exactly the banner words, escaped
banner = GOOD["banner"]
for size in ra.SIZES:
    page = ra.html_for(size, banner)
    check("%s carries every banner line" % size, all(ra.html.escape(v) in page for v in banner.values()), True)
    w, h = ra.SIZES[size]
    check("%s is sized %dx%d" % (size, w, h), ("width:%dpx;height:%dpx" % (w, h)) in page, True)
hostile = dict(banner, headline="<script>x</script> & more")
check("markup in a line is escaped", "<script>" in ra.html_for("feed_1080x1080", hostile), False)

print("%d failed" % len(FAILS) if FAILS else "all pass")
sys.exit(1 if FAILS else 0)
