# LIFESPAN: permanent
"""Offline tests for proxy_check.py: a fake server table stands in for the public host. Run: python proxy-lab/tests/test_proxy_check.py"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import proxy_check as pc  # noqa: E402

BASE = "https://pub.test"
ORIGINS = ["127.0.0.1:8090"]


def getter_from(table):
    def get(url):
        return table[url]
    return get


def page(body="", canonical=None):
    c = '<link rel="canonical" href="%s">' % canonical if canonical else ""
    return "<html><head>%s</head><body>%s</body></html>" % (c, body)


class FollowTests(unittest.TestCase):
    def test_straight_answer(self):
        chain, status, _, _, problem = pc.follow(BASE + "/", getter_from({BASE + "/": (200, {}, "x")}))
        self.assertEqual((status, problem, len(chain)), (200, None, 1))

    def test_redirect_then_answer(self):
        t = {BASE + "/a": (301, {"location": "/b/"}, ""), BASE + "/b/": (200, {}, "x")}
        chain, status, _, _, problem = pc.follow(BASE + "/a", getter_from(t))
        self.assertEqual((status, problem), (200, None))
        self.assertEqual(chain[1][0], BASE + "/b/")

    def test_loop_is_named(self):
        t = {BASE + "/a": (301, {"location": "/b"}, ""), BASE + "/b": (301, {"location": "/a"}, "")}
        _, status, _, _, problem = pc.follow(BASE + "/a", getter_from(t))
        self.assertIsNone(status)
        self.assertIn("redirect loop", problem)

    def test_too_many_hops_is_named(self):
        t = {BASE + "/%d" % i: (302, {"location": "/%d" % (i + 1)}, "") for i in range(20)}
        _, _, _, _, problem = pc.follow(BASE + "/0", getter_from(t))
        self.assertIn("more than", problem)

    def test_a_hop_that_cannot_be_reached_is_named(self):
        def get(url):
            if url.endswith("/a"):
                return 301, {"location": "http://127.0.0.1:1/x"}, ""
            raise ConnectionRefusedError("refused")
        chain, status, _, _, problem = pc.follow(BASE + "/a", get)
        self.assertIsNone(status)
        self.assertIn("no usable answer from http://127.0.0.1:1/x", problem)
        self.assertEqual(chain[-1][0], "http://127.0.0.1:1/x")

    def test_redirect_without_location_is_named(self):
        _, _, _, _, problem = pc.follow(BASE + "/a", getter_from({BASE + "/a": (301, {}, "")}))
        self.assertIn("no Location", problem)


class PageTests(unittest.TestCase):
    def test_clean_page(self):
        self.assertEqual(pc.page_problems(BASE, page('<a href="/x">x</a><img src="https://pub.test/i.png">', BASE + "/"), ORIGINS), [])

    def test_origin_leak_in_href_src_and_srcset_and_css(self):
        for body in ('<a href="http://127.0.0.1:8090/x">x</a>', '<img src="http://127.0.0.1:8090/i.png">',
                     '<img srcset="http://127.0.0.1:8090/i.png 2x">', '<div style="background:url(http://127.0.0.1:8090/i.png)">'):
            found = pc.page_problems(BASE, page(body), ORIGINS)
            self.assertTrue(any("origin address" in f for f in found), body)

    def test_mixed_content_only_on_https(self):
        body = '<script src="http://cdn.test/a.js"></script>'
        self.assertTrue(any("mixed content" in f for f in pc.page_problems(BASE, page(body), ORIGINS)))
        self.assertEqual(pc.page_problems("http://pub.test", page(body), ORIGINS), [])

    def test_canonical_on_another_host_or_scheme(self):
        self.assertTrue(any("another host" in f for f in pc.page_problems(BASE, page(canonical="https://other.test/"), ORIGINS)))
        self.assertTrue(any("canonical uses http" in f for f in pc.page_problems(BASE, page(canonical="http://pub.test/"), ORIGINS)))

    def test_canonical_reader_handles_attribute_order_and_missing(self):
        self.assertEqual(pc.canonical_of('<link href="https://pub.test/a" rel="canonical">'), "https://pub.test/a")
        self.assertIsNone(pc.canonical_of("<html></html>"))


class CaseTests(unittest.TestCase):
    def table(self, **over):
        t = {BASE + "/blog": (301, {"location": "/blog/", "x-served-by": "wordpress-origin"}, ""),
             BASE + "/blog/": (200, {"x-served-by": "wordpress-origin"}, page(canonical=BASE + "/blog/"))}
        t.update(over)
        return t

    CASE = {"path": "/blog", "status": 200, "served_by": "wordpress-origin", "redirects_to": "/blog/", "page": True}

    def test_good_case_has_no_problem(self):
        self.assertEqual(pc.check_path(BASE, self.CASE, getter_from(self.table()), ORIGINS), [])

    def test_wrong_origin_is_named(self):
        t = self.table(**{BASE + "/blog/": (200, {"x-served-by": "site-origin"}, page())})
        self.assertTrue(any("served by" in f for f in pc.check_path(BASE, self.CASE, getter_from(t), ORIGINS)))

    def test_wrong_status_is_named(self):
        t = self.table(**{BASE + "/blog/": (500, {"x-served-by": "wordpress-origin"}, "")})
        self.assertTrue(any("final status 500" in f for f in pc.check_path(BASE, self.CASE, getter_from(t), ORIGINS)))

    def test_hop_onto_the_origin_address_is_named(self):
        t = self.table(**{BASE + "/blog": (301, {"location": "http://127.0.0.1:8090/blog/"}, ""),
                          "http://127.0.0.1:8090/blog/": (200, {"x-served-by": "wordpress-origin"}, page())})
        self.assertTrue(any("left the public host" in f for f in pc.check_path(BASE, self.CASE, getter_from(t), ORIGINS)))

    def test_missing_expected_redirect_is_named(self):
        t = self.table(**{BASE + "/blog": (200, {"x-served-by": "wordpress-origin"}, page())})
        self.assertTrue(any("expected a redirect" in f for f in pc.check_path(BASE, self.CASE, getter_from(t), ORIGINS)))

    def test_loop_is_a_problem_not_a_crash(self):
        t = {BASE + "/blog": (301, {"location": "/blog"}, "")}
        self.assertTrue(any("redirect loop" in f for f in pc.check_path(BASE, self.CASE, getter_from(t), ORIGINS)))


if __name__ == "__main__":
    unittest.main()
