#!/usr/bin/env python3
# LIFESPAN: permanent
"""Offline tests for scripts/redesign_check.py: a clean page passes every check, and each defective page fails exactly the check it is built to fail.

    python recipe-lab/tests/test_redesign_check.py
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import redesign_check as rc  # noqa: E402

RECIPE = {"@context": "https://schema.org", "@type": "Recipe", "name": "Easy Skillet Chicken", "recipeIngredient": ["1 onion"],
          "recipeInstructions": [{"@type": "HowToStep", "text": "Cook."}]}


def head(extra_head="", ad=True, canonical="http://x.test/easy-skillet-chicken/", css=2, viewport=True):
    parts = ["<!DOCTYPE html><html><head><title>t</title>"]
    if viewport:
        parts.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    for i in range(css):
        parts.append('<link rel="stylesheet" href="/s%d.css">' % i)
    if ad:
        parts.append('<script async src="/ad.js" data-ad-network="stand-in"></script>')
    if canonical:
        parts.append('<link rel="canonical" href="%s" />' % canonical)
    parts.append(extra_head + "</head><body>")
    return "".join(parts)


def post_page(**kw):
    ld = kw.pop("ld", json.dumps(RECIPE))
    card = kw.pop("card", True)
    slot = kw.pop("slot", True)
    html = head(extra_head='<script type="application/ld+json">%s</script>' % ld if ld else "", **kw)
    html += "<p>a</p><p>b</p>" + ('<div class="ad-slot"></div>' if slot else "") + ('<div class="recipe-card">card</div>' if card else "") + "</body></html>"
    return rc.parse_page(html)


def tile(n, href=None):
    return '<article class="recipe-tile"><a href="%s"><img width="300" height="200" loading="lazy" src="/i.jpg"><h3>t</h3></a></article>' % (href or "/r%d/" % n)


def home_page(sections=6, tiles=4, toggle=True, slot=True, **kw):
    html = head(canonical="http://x.test/", **kw)
    if toggle:
        html += '<button class="menu-toggle" aria-controls="primary-menu" aria-expanded="false">Menu</button>'
    for s in range(sections):
        html += '<section class="recipe-category-section" data-category="c%d"><h2><a href="/category/c%d/">C</a></h2>' % (s, s)
        html += "".join(tile(s * 10 + t) for t in range(tiles)) + "</section>"
        if slot and s % 2:
            html += '<div class="ad-slot"></div>'
    return rc.parse_page(html + "</body></html>")


def text_has(problems, needle):
    return any(needle in p for p in problems)


class HomeTests(unittest.TestCase):
    def test_clean_category_home(self):
        self.assertEqual(rc.home_problems(home_page(), "by_category"), [])

    def test_too_few_sections(self):
        self.assertTrue(text_has(rc.home_problems(home_page(sections=3), "by_category"), "category sections"))

    def test_thin_section(self):
        self.assertTrue(text_has(rc.home_problems(home_page(tiles=2), "by_category"), "links 2 recipes"))

    def test_heading_link_is_not_a_recipe(self):
        f = home_page(sections=6, tiles=0)
        self.assertTrue(text_has(rc.home_problems(f, "by_category"), "links 0 recipes"))

    def test_kadence_style_menu_button_counts(self):
        self.assertTrue(rc.parse_page('<button class="menu-toggle-open drawer-toggle" aria-expanded="false">m</button>').menu_toggle)
        self.assertFalse(rc.parse_page('<button class="menu-toggle">m</button>').menu_toggle)
        self.assertFalse(rc.parse_page('<button class="other" aria-expanded="false">m</button>').menu_toggle)

    def test_no_mobile_menu_button(self):
        self.assertTrue(text_has(rc.home_problems(home_page(toggle=False), "by_category"), "mobile menu"))

    def test_no_ad_slot_between_sections(self):
        self.assertTrue(text_has(rc.home_problems(home_page(slot=False), "by_category"), "ad slot"))

    def test_no_ad_script(self):
        self.assertTrue(text_has(rc.home_problems(home_page(ad=False), "by_category"), "ad script"))

    def test_no_viewport(self):
        self.assertTrue(text_has(rc.home_problems(home_page(viewport=False), "by_category"), "viewport"))

    def test_latest_layout_needs_no_sections(self):
        self.assertEqual(rc.home_problems(home_page(sections=0, slot=False), "latest"), [])


class ParserTests(unittest.TestCase):
    def test_a_link_after_the_tiles_is_not_a_recipe(self):
        html = head(canonical=None) + '<section class="recipe-category-section" data-category="c"><h2>C</h2>' + tile(1) + tile(2) + '<a href="/category/c/">See all</a></section></body></html>'
        self.assertEqual(rc.parse_page(html).sections[0]["links"], ["/r1/", "/r2/"])

    def test_pictures_and_meta_tags_do_not_confuse_nesting(self):
        html = head(canonical=None) + '<section class="recipe-category-section" data-category="c"><article class="recipe-tile"><img src="/a"><br/><div><span>s</span></div><a href="/r1/">x</a></article><a href="/more/">more</a></section></body></html>'
        self.assertEqual(rc.parse_page(html).sections[0]["links"], ["/r1/"])

    def test_a_script_in_the_body_does_not_block_rendering(self):
        html = head(canonical=None) + '<script src="/late.js"></script></body></html>'
        self.assertEqual(rc.parse_page(html).blocking_js, [])


class PostTests(unittest.TestCase):
    URL = "http://x.test/easy-skillet-chicken/"

    def test_clean_post(self):
        self.assertEqual(rc.post_problems(post_page(), self.URL), [])

    def test_missing_pieces_each_named(self):
        cases = [(dict(ad=False), "ad script"), (dict(slot=False), "ad slot"), (dict(card=False), "recipe card"),
                 (dict(ld=""), "no Recipe structured data"), (dict(canonical=None), "no canonical"),
                 (dict(canonical="http://x.test/other/"), "canonical address points at /other/")]
        for kw, needle in cases:
            with self.subTest(needle=needle):
                self.assertTrue(text_has(rc.post_problems(post_page(**kw), self.URL), needle))

    def test_recipe_without_steps(self):
        bad = dict(RECIPE, recipeInstructions=[])
        self.assertTrue(text_has(rc.post_problems(post_page(ld=json.dumps(bad)), self.URL), "no name, ingredients or steps"))

    def test_broken_json(self):
        self.assertTrue(text_has(rc.post_problems(post_page(ld="{not json"), self.URL), "not valid JSON"))


class SpeedTests(unittest.TestCase):
    def page(self, imgs, css=2, js=""):
        html = head(css=css, extra_head=js) + imgs + "</body></html>"
        return rc.parse_page(html)

    GOOD = ('<img width="1" height="1" loading="eager" fetchpriority="high" src="/a">'
            '<img width="1" height="1" loading="lazy" src="/b"><img width="1" height="1" loading="lazy" src="/c">'
            '<img width="1" height="1" loading="lazy" src="/d"><img width="1" height="1" loading="lazy" src="/e">')

    def test_clean(self):
        self.assertEqual(rc.speed_problems(self.page(self.GOOD), 90000, 0.4), [])

    def test_each_signal(self):
        cases = [
            ("size", self.page(self.GOOD), 200000, 0.4, "bytes, over"),
            ("css", self.page(self.GOOD, css=5), 90000, 0.4, "render blocking stylesheets"),
            ("js", self.page(self.GOOD, js='<script src="/x.js"></script>'), 90000, 0.4, "render blocking scripts"),
            ("unsized", self.page(self.GOOD.replace('width="1" height="1" loading="lazy" src="/b"', 'loading="lazy" src="/b"')), 90000, 0.4, "without width and height"),
            ("lazy first", self.page(self.GOOD.replace('loading="eager"', 'loading="lazy"')), 90000, 0.4, "first picture is lazy"),
            ("no priority", self.page(self.GOOD.replace(' fetchpriority="high"', "")), 90000, 0.4, "no fetchpriority"),
            ("eager below", self.page(self.GOOD.replace('loading="lazy" src="/e"', 'src="/e"')), 90000, 0.4, "not lazy loaded"),
            ("slow", self.page(self.GOOD), 90000, 9.0, "took 9.00 s"),
        ]
        for name, f, size, ttfb, needle in cases:
            with self.subTest(name):
                self.assertTrue(text_has(rc.speed_problems(f, size, ttfb), needle))

    def test_async_script_does_not_block(self):
        f = self.page(self.GOOD, js='<script async src="/x.js"></script><script defer src="/y.js"></script>')
        self.assertEqual(rc.speed_problems(f, 90000, 0.4), [])


class AddressTests(unittest.TestCase):
    def test_same_addresses(self):
        self.assertEqual(rc.url_problems({"/a/", "/b/"}, {"/a/", "/b/"}), [])

    def test_lost_and_added(self):
        out = rc.url_problems({"/a/", "/b/"}, {"/a/", "/c/"})
        self.assertTrue(text_has(out, "lost: /b/"))
        self.assertTrue(text_has(out, "added: /c/"))

    def test_path_of_ignores_host(self):
        self.assertEqual(rc.path_of("http://localhost:8110/x/"), rc.path_of("http://localhost:8111/x/"))


class FeatureTests(unittest.TestCase):
    def test_same_features(self):
        self.assertEqual(rc.feature_problems("/p/", post_page(), post_page()), [])

    def test_a_lost_feature_is_named(self):
        for kw, needle in [(dict(ad=False), "ad script"), (dict(slot=False), "ad slot count"), (dict(card=False), "recipe card"),
                           (dict(ld=""), "Recipe structured data")]:
            with self.subTest(needle):
                self.assertTrue(text_has(rc.feature_problems("/p/", post_page(), post_page(**kw)), needle))


class RestoreTests(unittest.TestCase):
    def test_same_count(self):
        self.assertEqual(rc.restore_problems(408, 408), [])

    def test_short_restore(self):
        self.assertTrue(text_has(rc.restore_problems(408, 300), "restored 300"))


class SampleTests(unittest.TestCase):
    def test_sample_is_spread_and_bounded(self):
        paths = {"/p%03d/" % i for i in range(400)}
        s = rc.sample_of(paths, 30)
        self.assertLessEqual(len(s), 30)
        self.assertEqual(s[0], "/p000/")
        self.assertGreater(s[-1], "/p300/")

    def test_small_set_is_whole(self):
        self.assertEqual(rc.sample_of({"/a/", "/b/"}, 30), ["/a/", "/b/"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
