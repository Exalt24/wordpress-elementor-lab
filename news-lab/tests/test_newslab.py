import shutil
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET

import pytest

import newslab
from conftest import LAB


# ---- the tracking links and the ranking -------------------------------------------------------

def test_tag_url_carries_site_medium_campaign_and_placement():
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(newslab.tag_url("http://x.test/quote", 3, "end-of-post")).query))
    assert q == {"utm_source": "site-3", "utm_medium": "banner", "utm_campaign": newslab.CAMPAIGN, "utm_content": "end-of-post"}


def test_tag_url_differs_per_site_and_per_placement():
    urls = {newslab.tag_url("http://x.test/quote", s, c) for s in range(1, 6) for c in newslab.PLACEMENTS.values()}
    assert len(urls) == 10


def test_tag_url_keeps_the_base_address():
    assert newslab.tag_url("http://x.test/quote", 1, "a").startswith("http://x.test/quote?")


def rows(*pairs):
    return [{"utm_source": s, "utm_content": c} for s, c in pairs]


def test_rank_puts_the_busiest_site_and_placement_first():
    r = rank_of(("site-1", "top"), ("site-2", "top"), ("site-2", "top"), ("site-2", "bottom"))
    assert r[0] == ("site-2", "top", 2)
    assert [t[2] for t in r] == [2, 1, 1]


def rank_of(*pairs):
    return newslab.rank_inquiries(rows(*pairs))


def test_rank_ties_are_in_site_order():
    r = rank_of(("site-3", "top"), ("site-1", "top"))
    assert [t[0] for t in r] == ["site-1", "site-3"]


def test_rank_ignores_inquiries_with_no_site_and_counts_them_apart():
    data = rows(("site-1", "top")) + [{"utm_source": "", "utm_content": ""}, {}]
    assert newslab.rank_inquiries(data) == [("site-1", "top", 1)]
    assert newslab.untagged(data) == 2


def test_rank_of_nothing_is_empty():
    assert newslab.rank_inquiries([]) == []


def test_report_lists_every_row_with_its_position_and_total():
    text = newslab.render_report(rows(("site-2", "top"), ("site-2", "top"), ("site-1", "end")))
    assert "3 in total" in text
    assert "1. site-2, top: 2" in text and "2. site-1, end: 1" in text


def test_report_says_how_many_had_no_tracking():
    assert "1 arrived with no tracking" in newslab.render_report([{"utm_source": "s", "utm_content": "c"}, {}])


def test_report_without_untagged_has_no_such_line():
    assert "no tracking" not in newslab.render_report(rows(("site-1", "top")))


def test_read_jsonl_missing_file_is_empty(tmp_path):
    assert newslab.read_jsonl(tmp_path / "nope.jsonl") == []


def test_read_jsonl_skips_blank_lines(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"a": 1}\n\n{"a": 2}\n', encoding="utf-8")
    assert newslab.read_jsonl(p) == [{"a": 1}, {"a": 2}]


def test_split_by_topic_keeps_matches_and_drops_the_rest_ignoring_case():
    keep, drop = newslab.split_by_topic(["Aviation Team wins", "Condo prices", "Tigers edge"], ["aviation team"])
    assert keep == ["Aviation Team wins"] and drop == ["Condo prices", "Tigers edge"]


def test_split_by_topic_with_two_keywords():
    keep, _ = newslab.split_by_topic(["Jets sign", "Aviation team news", "Condo"], ["jets", "aviation team"])
    assert keep == ["Jets sign", "Aviation team news"]


# ---- the stand-in publisher ----------------------------------------------------------------------

def titles(xml):
    return [i.findtext("title") for i in ET.fromstring(xml).iter("item")]


def test_feed_starts_with_the_first_batch_only(stub):
    _, body, _ = stub.get("/feed/local.xml")
    assert len(titles(body)) == 7


def test_publishing_the_second_batch_adds_its_stories(stub):
    stub.post("/admin/publish", {"batch": 2})
    _, body, _ = stub.get("/feed/local.xml")
    assert len(titles(body)) == 10 and "Aviation team extends its head coach through 2028" in titles(body)


def test_publishing_a_batch_twice_does_not_duplicate_it(stub):
    stub.post("/admin/publish", {"batch": 2})
    stub.post("/admin/publish", {"batch": 2})
    assert len(titles(stub.get("/feed/local.xml")[1])) == 10


def test_an_unknown_batch_changes_nothing(stub):
    stub.post("/admin/publish", {"batch": 9})
    assert len(titles(stub.get("/feed/local.xml")[1])) == 7


def test_the_mixed_feed_really_mixes_topics(stub):
    t = titles(stub.get("/feed/local.xml")[1])
    assert any("Aviation team" in x for x in t) and any("Condo" in x or "ranch" in x for x in t) and any("Tigers" in x or "volleyball" in x for x in t)


def test_every_item_has_a_stable_unique_guid(stub):
    root = ET.fromstring(stub.get("/feed/local.xml")[1])
    guids = [i.findtext("guid") for i in root.iter("item")]
    assert len(set(guids)) == len(guids) == 7
    stub.post("/admin/publish", {"batch": 2})
    after = [i.findtext("guid") for i in ET.fromstring(stub.get("/feed/local.xml")[1]).iter("item")]
    assert set(guids) <= set(after)


def test_the_team_feed_has_only_team_stories(stub):
    stub.post("/admin/publish", {"batch": 2})
    t = titles(stub.get("/feed/tag/aviation-team.xml")[1])
    assert t and all("viation team" in x or "Jets" in x for x in t)


def test_the_banner_changes_for_every_reader_when_the_artwork_changes(stub):
    s1, b1, h1 = stub.get("/banners/promo.png")
    stub.post("/admin/banner", {"version": "v2"})
    s2, b2, h2 = stub.get("/banners/promo.png")
    assert (s1, s2) == (200, 200) and b1 != b2
    assert h1["X-Banner-Version"] == "v1" and h2["X-Banner-Version"] == "v2"
    assert b1[:8] == b"\x89PNG\r\n\x1a\n"


def test_an_unknown_banner_version_is_ignored(stub):
    stub.post("/admin/banner", {"version": "v99"})
    assert stub.get("/banners/promo.png")[2]["X-Banner-Version"] == "v1"


def test_a_banner_is_never_cached(stub):
    assert "no-store" in stub.get("/banners/promo.png")[2]["Cache-Control"]


def test_a_quote_page_load_is_a_visit_with_its_tracking_fields(stub):
    q = urllib.parse.urlencode({"utm_source": "site-2", "utm_medium": "banner", "utm_campaign": "c", "utm_content": "top"})
    status, body, _ = stub.get("/quote?" + q)
    assert status == 200 and b'name="utm_source" value="site-2"' in body
    assert stub.lines("visits.jsonl") == [{"utm_source": "site-2", "utm_medium": "banner", "utm_campaign": "c", "utm_content": "top"}]


def test_an_inquiry_is_logged_with_the_tracking_it_arrived_with(stub):
    stub.post("/quote", form={"utm_source": "site-4", "utm_content": "end", "name": "x"})
    assert stub.lines("inquiries.jsonl") == [{"utm_source": "site-4", "utm_medium": "", "utm_campaign": "", "utm_content": "end"}]


def test_an_inquiry_with_no_tracking_is_still_logged_blank(stub):
    stub.post("/quote", form={"name": "x"})
    assert stub.lines("inquiries.jsonl")[0]["utm_source"] == ""


def test_reset_puts_back_the_first_state_and_empties_the_logs(stub):
    stub.post("/admin/publish", {"batch": 2})
    stub.post("/admin/banner", {"version": "v3"})
    stub.post("/quote", form={"utm_source": "s"})
    stub.post("/admin/reset")
    assert len(titles(stub.get("/feed/local.xml")[1])) == 7
    assert stub.get("/banners/promo.png")[2]["X-Banner-Version"] == "v1"
    assert stub.lines("inquiries.jsonl") == []


def test_unknown_paths_are_404(stub):
    assert stub.get("/nope")[0] == 404 and stub.post("/nope")[0] == 404


def test_the_feed_is_valid_rss_with_dates(stub):
    root = ET.fromstring(stub.get("/feed/local.xml")[1])
    assert root.tag == "rss" and all(i.findtext("pubDate") for i in root.iter("item"))


# ---- the importer filter, run in the same PHP the sites use -----------------------------------

@pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker for the PHP runtime")
def test_team_filter_php():
    p = subprocess.run(
        ["docker", "run", "--rm", "-v", f"{LAB}:/lab:ro", "wordpress:cli", "php", "/lab/tests/php_filter_test.php"],
        capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert p.returncode == 0 and p.stdout.strip() == "ok", p.stdout + p.stderr
