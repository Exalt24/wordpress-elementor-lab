"""A backlink audit for one site, read from a links export (Search Console, Ahrefs, Semrush or Moz export saved as CSV).

    python scripts/backlink_audit.py links.csv --brand "Seabreeze Painting" --keywords "house painter,exterior painting" [--previous last_month.csv] [--pages pages.txt] [--json]

It reads the file it is given and does not call any service. It reports the number of referring domains, how many links are followed,
how the anchor texts split (brand, bare address, generic, keyword match, other), whether one domain or one page holds too much of the profile,
which common home service directories are missing, and, given the previous export, which domains are new and which were lost.
The thresholds are rules of thumb that a person reviews, not Google rules, so the report says "review" and never "penalty".
Standard library only.
"""
import argparse
import csv
import json
import re
import sys
import urllib.parse

# A few two part public suffixes, enough to tell shop.example.co.uk from example.co.uk without a suffix database.
TWO_PART_SUFFIXES = {"co.uk", "org.uk", "com.au", "net.au", "co.nz", "com.ph", "co.za", "com.sg", "co.in", "com.br"}
GENERIC_ANCHORS = {"click here", "here", "this", "this site", "website", "visit", "visit website", "read more", "more", "link", "source", "learn more", "homepage", "home"}
# Directories a home service business is usually listed in (a starting list to compare against, not a ranking factor list).
HOME_SERVICE_DIRECTORIES = ["yelp.com", "bbb.org", "angi.com", "homeadvisor.com", "thumbtack.com", "nextdoor.com", "facebook.com", "yellowpages.com", "mapquest.com", "houzz.com"]
KEYWORD_SHARE_LIMIT = 0.15   # exact or partial keyword anchors above this share of all anchors: review
DOMAIN_SHARE_LIMIT = 0.20    # one domain holding more than this share of all links: review
PAGE_SHARE_LIMIT = 0.60      # one target page holding more than this share of all links: review
FOLLOWED_FLOOR = 0.40        # followed links under this share of all links: review
MIN_LINKS = 10               # under this many links the shares mean little, so the share checks are skipped and the report says so

HEADER_ALIASES = {
    "source": ["source_url", "source url", "referring page url", "referring page", "from url", "source", "url from", "linking page"],
    "target": ["target_url", "target url", "link url", "to url", "target", "url to", "linked page"],
    "anchor": ["anchor", "anchor text", "anchor_text", "link anchor"],
    "rel": ["rel", "nofollow", "type", "link type", "follow"],
}


def host_of(url):
    host = urllib.parse.urlsplit(url if "//" in url else "//" + url).hostname or ""
    return host.lower().rstrip(".")


def registrable(host):
    """example.com for www.example.com, example.co.uk for a.b.example.co.uk."""
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in TWO_PART_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def is_followed(value):
    """Exports differ: 'nofollow', 'dofollow', 'follow', 'true'/'false' under a nofollow column, or rel='ugc sponsored'."""
    v = (value or "").strip().lower()
    if v in ("true", "1", "yes"):          # a column named nofollow holding true
        return False
    return not any(word in v for word in ("nofollow", "sponsored", "ugc"))


def read_links(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"{path} has no header row")
        names = {h.strip().lower(): h for h in reader.fieldnames}
        col = {}
        for key, options in HEADER_ALIASES.items():
            col[key] = next((names[o] for o in options if o in names), None)
        if not col["source"] or not col["target"]:
            raise ValueError(f"{path} needs a source address and a target address column; found {list(names)}")
        rows = []
        for r in reader:
            source = (r.get(col["source"]) or "").strip()
            target = (r.get(col["target"]) or "").strip()
            if not source or not target:
                continue
            rows.append({
                "source": source, "target": target,
                "domain": registrable(host_of(source)),
                "anchor": (r.get(col["anchor"]) or "").strip() if col["anchor"] else "",
                "followed": is_followed(r.get(col["rel"]) if col["rel"] else ""),
            })
        return rows


def norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())).strip()


def classify_anchor(anchor, brand_terms, keyword_terms):
    a = norm(anchor)
    if not a:
        return "empty"
    if re.match(r"^(https?://|www\.)", anchor.strip().lower()) or re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}(/\S*)?", anchor.strip().lower()):
        return "bare address"
    if any(b and b in a for b in brand_terms):
        return "brand"
    if a in GENERIC_ANCHORS:
        return "generic"
    if any(k and k in a for k in keyword_terms):
        return "keyword"
    return "other"


def audit(rows, brand="", keywords=(), previous=None, pages=None, directories=HOME_SERVICE_DIRECTORIES):
    brand_terms = [norm(b) for b in re.split(r"[,|]", brand) if norm(b)]
    keyword_terms = [norm(k) for k in keywords if norm(k)]
    total = len(rows)
    domains = {}
    for r in rows:
        domains[r["domain"]] = domains.get(r["domain"], 0) + 1
    anchors = {}
    for r in rows:
        kind = classify_anchor(r["anchor"], brand_terms, keyword_terms)
        anchors[kind] = anchors.get(kind, 0) + 1
    targets = {}
    for r in rows:
        key = r["target"].split("#")[0].rstrip("/")
        targets[key] = targets.get(key, 0) + 1
    followed = sum(1 for r in rows if r["followed"])
    findings = []
    enough = total >= MIN_LINKS
    if not enough:
        findings.append(("INFO", f"only {total} links, so the share checks are skipped (they need {MIN_LINKS} or more)"))
    if enough:
        top_domain, top_count = max(domains.items(), key=lambda kv: (kv[1], kv[0]))
        if top_count / total > DOMAIN_SHARE_LIMIT:
            findings.append(("REVIEW", f"{top_domain} holds {top_count} of {total} links ({top_count * 100 // total}%), a sitewide or footer link is likely"))
        top_page, page_count = max(targets.items(), key=lambda kv: (kv[1], kv[0]))
        if page_count / total > PAGE_SHARE_LIMIT and len(targets) > 1:
            findings.append(("REVIEW", f"{page_count} of {total} links point at {top_page}, the inner pages earn almost nothing"))
        if followed / total < FOLLOWED_FLOOR:
            findings.append(("REVIEW", f"only {followed} of {total} links are followed"))
        keyword_share = anchors.get("keyword", 0) / total
        if keyword_share > KEYWORD_SHARE_LIMIT:
            findings.append(("REVIEW", f"{anchors['keyword']} of {total} anchors match a target keyword ({int(keyword_share * 100)}%), read them for an unnatural pattern"))
        if not anchors.get("brand") and brand_terms:
            findings.append(("REVIEW", "no anchor carries the brand name"))
    present = {d for d in domains}
    missing = [d for d in directories if d not in present]
    if missing:
        findings.append(("TODO", "no link from " + ", ".join(missing)))
    out = {
        "links": total, "referring_domains": len(domains), "followed": followed,
        "anchors": dict(sorted(anchors.items())),
        "top_domains": sorted(domains.items(), key=lambda kv: (-kv[1], kv[0]))[:5],
        "directories_missing": missing, "findings": findings,
    }
    if pages is not None:
        linked = {t.rstrip("/") for t in targets}
        out["pages_without_links"] = [p for p in pages if p.split("#")[0].rstrip("/") not in linked]
        if out["pages_without_links"]:
            findings.append(("TODO", f"{len(out['pages_without_links'])} listed page(s) have no backlink at all, for example {out['pages_without_links'][0]}"))
    if previous is not None:
        before = {r["domain"] for r in previous}
        out["new_domains"] = sorted(present - before)
        out["lost_domains"] = sorted(before - present)
        if out["lost_domains"]:
            findings.append(("REVIEW", f"{len(out['lost_domains'])} domain(s) linked before and no longer do: " + ", ".join(out["lost_domains"][:5])))
    return out


def report(res):
    lines = [f"links: {res['links']}   referring domains: {res['referring_domains']}   followed: {res['followed']}",
             "anchors: " + ", ".join(f"{k} {v}" for k, v in res["anchors"].items()),
             "top domains: " + ", ".join(f"{d} ({n})" for d, n in res["top_domains"])]
    if "new_domains" in res:
        lines.append(f"since the previous export: {len(res['new_domains'])} new domains, {len(res['lost_domains'])} lost")
    lines.append("")
    lines.append("fix first:" if res["findings"] else "nothing to review")
    for level, text in res["findings"]:
        lines.append(f"  [{level}] {text}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("links")
    ap.add_argument("--brand", default="")
    ap.add_argument("--keywords", default="")
    ap.add_argument("--previous")
    ap.add_argument("--pages", help="text file, one page address per line, to find pages with no backlink")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = read_links(a.links)
    previous = read_links(a.previous) if a.previous else None
    pages = None
    if a.pages:
        with open(a.pages, encoding="utf-8") as f:
            pages = [x.strip() for x in f if x.strip()]
    res = audit(rows, a.brand, [k for k in a.keywords.split(",")], previous, pages)
    print(json.dumps(res, indent=2) if a.json else report(res))
    return 1 if any(level == "REVIEW" for level, _ in res["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
