"""Offline tests for the backlink audit: a clean profile gives no review line, and each defect added to it gives exactly its own line.
Nothing here touches a network.   python tests/test_backlink_audit.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import backlink_audit as B  # noqa: E402

SITE = "https://harbourlane-painting.example"
BRAND = "Harbour Lane Painting"
KEYWORDS = ["house painter", "exterior painting"]


def row(domain, target="/", anchor="Harbour Lane Painting", followed=True, path="/a"):
    return {"source": f"https://{domain}{path}", "domain": B.registrable(domain), "target": SITE + target, "anchor": anchor, "followed": followed}


def clean():
    """Forty links from forty domains: the ten directories plus thirty local sites, brand, bare and generic anchors, three target pages, all followed."""
    rows = []
    for i, d in enumerate(B.HOME_SERVICE_DIRECTORIES):
        rows.append(row(d, target=["/", "/services/", "/areas/"][i % 3], anchor=BRAND))
    for i in range(30):
        anchors = [BRAND, "harbourlane-painting.example", "click here", "Harbour Lane", "a good crew in town"]
        rows.append(row(f"local{i}-crew.org", target=["/", "/services/", "/areas/"][i % 3], anchor=anchors[i % 5]))
    return rows


def run(rows, **kw):
    kw.setdefault("brand", BRAND)
    kw.setdefault("keywords", KEYWORDS)
    return B.audit(rows, **kw)


def texts(res):
    return [t for _, t in res["findings"]]


def check(name, good, detail=""):
    print(("PASS  " if good else "FAIL  ") + name + ("" if good else "   <- " + detail))
    return good


def only(name, fragment, res):
    t = texts(res)
    return check(name, len(t) == 1 and fragment in t[0], str(t))


def main():
    ok = True
    # host and domain reading
    cases = {"www.example.com": "example.com", "blog.shop.example.co.uk": "example.co.uk", "a.b.example.com.ph": "example.com.ph", "example.com": "example.com", "localhost": "localhost"}
    ok &= check("registrable domains", all(B.registrable(h) == d for h, d in cases.items()), str({h: B.registrable(h) for h in cases}))
    ok &= check("host of a bare address", B.host_of("example.com/page") == "example.com" and B.host_of("HTTPS://WWW.Example.com./x") == "www.example.com")
    follow = {"": True, "dofollow": True, "follow": True, "nofollow": False, "ugc sponsored": False, "sponsored": False, "TRUE": False, "false": True, "text": True}
    ok &= check("followed or not, every export spelling", all(B.is_followed(k) == v for k, v in follow.items()), str({k: B.is_followed(k) for k in follow}))
    # anchor classes
    c = lambda a: B.classify_anchor(a, ["harbour lane painting"], ["house painter", "exterior painting"])  # noqa: E731
    kinds = {"Harbour Lane Painting - Toronto": "brand", "https://harbourlane-painting.example/": "bare address", "harbourlane.example": "bare address", "Click here": "generic",
             "best house painter in toronto": "keyword", "": "empty", "a good crew": "other"}
    ok &= check("anchor classes", all(c(k) == v for k, v in kinds.items()), str({k: c(k) for k in kinds}))
    # the clean profile
    res = run(clean())
    ok &= check("a clean profile has no line to review", not [f for f in res["findings"] if f[0] == "REVIEW"] and res["referring_domains"] == 40 and res["links"] == 40, str(res["findings"]))
    ok &= check("the clean profile has no missing directory", res["directories_missing"] == [] and res["findings"] == [], str(res["findings"]))
    # one defect each
    rows = clean() + [row("sitewide-crew.net", path=f"/p{i}") for i in range(14)]
    only_domain = [f for f in run(rows)["findings"] if "holds" in f[1]]
    ok &= check("one domain with a quarter of the links is flagged", len(only_domain) == 1 and "sitewide-crew.net" in only_domain[0][1], str(only_domain))
    rows = [row(f"x{i}-crew.org", target="/", anchor=BRAND) for i in range(38)] + [row("y-crew.org", "/services/"), row("z-crew.org", "/areas/")]
    res = run(rows, directories=[])
    ok &= only("most links to the home page is flagged", "point at", res)
    rows = clean()
    for r in rows[:30]:
        r["followed"] = False
    ok &= only("a mostly nofollow profile is flagged", "are followed", run(rows))
    rows = clean()
    for r in rows[10:22]:
        r["anchor"] = "best house painter"
    ok &= only("keyword anchors over the share are flagged", "match a target keyword", run(rows))
    rows = clean()
    for r in rows:
        if r["anchor"] in (BRAND, "Harbour Lane"):
            r["anchor"] = "a good crew in town"
    ok &= only("no brand anchor is flagged", "brand name", run(rows))
    rows = [r for r in clean() if r["domain"] not in ("yelp.com", "bbb.org")]
    ok &= only("missing directories are listed", "no link from yelp.com, bbb.org", run(rows))
    ok &= only("a page with no backlink is found", "have no backlink", run(clean(), pages=[SITE + "/", SITE + "/areas/", SITE + "/blog/old-post/"]))
    res = run(clean(), pages=[SITE + "/", SITE + "/areas/#top"])
    ok &= check("a trailing slash or fragment does not hide a link", res["pages_without_links"] == [], str(res.get("pages_without_links")))
    prev = clean() + [row("gone-crew.org")]
    res = run(clean(), previous=prev)
    ok &= only("a lost domain is reported", "no longer do: gone-crew.org", res)
    ok &= check("new and lost domains are listed", res["lost_domains"] == ["gone-crew.org"] and res["new_domains"] == [], str(res))
    res = run(clean() + [row("fresh-crew.org")], previous=clean())
    ok &= check("a new domain is reported and nothing is lost", res["new_domains"] == ["fresh-crew.org"] and res["lost_domains"] == [], str(res))
    res = run(clean()[:6], directories=[])
    ok &= only("a short list skips the share checks and says so", "share checks are skipped", res)
    # reading files
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "a.csv")
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write("Referring page URL,Target URL,Anchor,Type\nhttps://www.yelp.com/biz/x,https://s.example/,Harbour Lane,dofollow\n,https://s.example/,none,\nhttps://a.example.org/p,https://s.example/about,click here,nofollow\n")
        rows = B.read_links(p)
        ok &= check("an Ahrefs style export is read and a blank source skipped", len(rows) == 2 and rows[0]["domain"] == "yelp.com" and rows[1]["followed"] is False and rows[1]["anchor"] == "click here", str(rows))
        q = os.path.join(d, "b.csv")
        with open(q, "w", encoding="utf-8") as f:
            f.write("page,anchor\nx,y\n")
        try:
            B.read_links(q)
            ok &= check("a file without address columns is refused", False, "no error")
        except ValueError as e:
            ok &= check("a file without address columns is refused", "source address" in str(e), str(e))
        code = B.main([p, "--brand", BRAND, "--keywords", "house painter"])
        ok &= check("the command exits 0 with nothing to review and 1 with a review line", code == 0, str(code))
        with open(os.path.join(d, "c.csv"), "w", encoding="utf-8") as f:
            f.write("source_url,target_url,anchor\n" + "".join(f"https://same.example.org/p{i},https://s.example/,{BRAND}\n" for i in range(12)))
        ok &= check("a sitewide profile makes the command exit 1", B.main([os.path.join(d, "c.csv"), "--brand", BRAND]) == 1)
    print("ALL PASS" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
