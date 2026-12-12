# LIFESPAN: permanent
"""Offline tests for content_audit.py with a table standing in for the public host. Run: python proxy-lab/tests/test_content_audit.py"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import content_audit as ca  # noqa: E402

BASE = "https://pub.test"
ORIGINS = ["127.0.0.1:8090"]
SITEMAP = "/blog/wp-sitemap.xml"


def html(body, canonical=None):
    c = '<link rel="canonical" href="%s">' % canonical if canonical else ""
    return "<html><head>%s</head><body>%s</body></html>" % (c, body)


def getter_from(table):
    def get(url):
        return table.get(url, (404, {}, "missing"))
    return get


class SitemapTests(unittest.TestCase):
    def test_index_follows_post_sitemaps_only(self):
        t = {BASE + SITEMAP: (200, {}, "<sitemapindex><sitemap><loc>https://pub.test/blog/wp-sitemap-posts-post-1.xml</loc></sitemap>"
                                       "<sitemap><loc>https://pub.test/blog/wp-sitemap-users-1.xml</loc></sitemap></sitemapindex>"),
             BASE + "/blog/wp-sitemap-posts-post-1.xml": (200, {}, "<urlset><url><loc>https://pub.test/blog/a/</loc></url><url><loc>https://pub.test/blog/b/</loc></url></urlset>"),
             BASE + "/blog/wp-sitemap-users-1.xml": (200, {}, "<urlset><url><loc>https://pub.test/blog/author/x/</loc></url></urlset>")}
        self.assertEqual(ca.sitemap_pages(BASE, SITEMAP, getter_from(t)), ["https://pub.test/blog/a/", "https://pub.test/blog/b/"])

    def test_a_sitemap_that_does_not_answer_stops_the_run(self):
        with self.assertRaises(SystemExit):
            ca.sitemap_pages(BASE, SITEMAP, getter_from({BASE + SITEMAP: (500, {}, "")}))


class TargetTests(unittest.TestCase):
    def test_images_and_links_on_the_public_host_only(self):
        body = ('<img src="/i.png"><a href="/blog/x/">x</a><a href="https://other.test/y">y</a>'
                '<a href="#top">t</a><a href="mailto:a@b.c">m</a><img src="https://cdn.test/z.png">')
        found = ca.targets_of(BASE + "/blog/p/", body, "pub.test")
        self.assertEqual(found, [("image", BASE + "/i.png"), ("link", BASE + "/blog/x/")])


class AuditTests(unittest.TestCase):
    def table(self, post_body):
        return {BASE + "/blog/p/": (200, {}, html(post_body, BASE + "/blog/p/")),
                BASE + "/i.png": (200, {}, ""), BASE + "/blog/q/": (200, {}, html("", BASE + "/blog/q/"))}

    def run_audit(self, post_body):
        return ca.audit(BASE, [BASE + "/blog/p/"], getter_from(self.table(post_body)), ORIGINS)

    def test_clean_page(self):
        problems, targets = self.run_audit('<img src="/i.png"><a href="/blog/q/">q</a>')
        self.assertEqual(problems, [])
        self.assertEqual(targets, 2)

    def test_broken_image_and_broken_link_are_named_with_the_page(self):
        problems, _ = self.run_audit('<img src="/gone.png"><a href="/blog/nothing/">n</a>')
        self.assertEqual(len(problems), 2)
        self.assertTrue(all(p.startswith(BASE + "/blog/p/") for p in problems))
        self.assertTrue(any("broken image" in p for p in problems))
        self.assertTrue(any("broken link" in p for p in problems))

    def test_origin_address_is_one_problem_per_cause_not_a_broken_image_too(self):
        problems, _ = self.run_audit('<img src="http://127.0.0.1:8090/blog/wp-content/uploads/a.png">')
        self.assertTrue(any("origin address" in p for p in problems))
        self.assertFalse(any("broken image" in p for p in problems))

    def test_a_page_that_does_not_answer_200_is_a_problem(self):
        problems, _ = ca.audit(BASE, [BASE + "/blog/zz/"], getter_from({}), ORIGINS)
        self.assertEqual(len(problems), 1)
        self.assertIn("status 404", problems[0])

    def test_one_target_used_by_many_pages_is_fetched_once(self):
        calls = []
        table = self.table('<img src="/i.png">')
        table[BASE + "/blog/p2/"] = (200, {}, html('<img src="/i.png">', BASE + "/blog/p2/"))

        def get(url):
            calls.append(url)
            return table.get(url, (404, {}, ""))
        ca.audit(BASE, [BASE + "/blog/p/", BASE + "/blog/p2/"], get, ORIGINS)
        self.assertEqual(calls.count(BASE + "/i.png"), 1)

    def test_a_target_that_raises_is_named_and_the_crawl_goes_on(self):
        table = self.table('<img src="/boom.png"><img src="/i.png">')

        def get(url):
            if url.endswith("boom.png"):
                raise OSError("reset")
            return table.get(url, (404, {}, ""))
        problems, _ = ca.audit(BASE, [BASE + "/blog/p/"], get, ORIGINS)
        self.assertEqual(len(problems), 1)
        self.assertIn("boom.png", problems[0])


if __name__ == "__main__":
    unittest.main()
