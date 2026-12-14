"""Drives the news lab: five WordPress sites, one stand-in publisher, two scenarios.

  python scripts/newslab.py setup       sites installed, plugins on, the feed imported and the promotion placed
  python scripts/newslab.py feed-fix    the off topic items out of the news feed and only team stories in from now on
  python scripts/newslab.py promo       one promotion on all five sites, then the artwork changed once
  python scripts/newslab.py traffic     visitors click the banners and send inquiries (what the report ranks)
  python scripts/newslab.py report      which site and placement brought the inquiries
  python scripts/newslab.py down        containers and volumes removed

Everything here runs against local containers only. The pure functions at the top are what the offline tests cover.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
SITES = {n: 8190 + n for n in range(1, 6)}
STUB = "http://localhost:8200"
STUB_FROM_SITES = "http://host.docker.internal:8200"
CAMPAIGN = "winter-promo"
PLACEMENTS = {"post_top": "top-of-post", "post_bottom": "end-of-post"}
TEAM_KEYWORDS = "aviation team"


# ---- pure functions (offline tests) -------------------------------------------------------------

def tag_url(base: str, site: int, content: str, campaign: str = CAMPAIGN) -> str:
    """The brand's quote page with the site and the placement carried in standard tracking fields."""
    query = urllib.parse.urlencode(
        {"utm_source": f"site-{site}", "utm_medium": "banner", "utm_campaign": campaign, "utm_content": content}
    )
    return f"{base}?{query}"


def rank_inquiries(rows: list[dict]) -> list[tuple[str, str, int]]:
    """(site, placement, inquiries) with the most inquiries first; ties keep a stable site order."""
    counts = Counter((r.get("utm_source", ""), r.get("utm_content", "")) for r in rows if r.get("utm_source"))
    return sorted(((s, c, n) for (s, c), n in counts.items()), key=lambda t: (-t[2], t[0], t[1]))


def untagged(rows: list[dict]) -> int:
    """Inquiries that arrived with no site field, which a report cannot place anywhere."""
    return sum(1 for r in rows if not r.get("utm_source"))


def render_report(rows: list[dict]) -> str:
    ranked = rank_inquiries(rows)
    lines = [f"Inquiries by site and placement ({len(rows)} in total)", ""]
    for i, (site, placement, n) in enumerate(ranked, 1):
        lines.append(f"{i}. {site}, {placement}: {n}")
    if untagged(rows):
        lines.append(f"{untagged(rows)} arrived with no tracking and are not in the ranking")
    return "\n".join(lines)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def split_by_topic(titles: list[str], keywords: list[str]) -> tuple[list[str], list[str]]:
    """What a stored feed should keep and what should go, by the same rule the importer filter uses."""
    keep = [t for t in titles if any(k in t.lower() for k in keywords)]
    drop = [t for t in titles if t not in keep]
    return keep, drop


# ---- docker and HTTP helpers --------------------------------------------------------------------

def run(cmd: list[str], check: bool = True) -> str:
    p = subprocess.run(cmd, cwd=LAB, capture_output=True, text=True, encoding="utf-8", timeout=420)
    if check and p.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(cmd)}\n{p.stdout}\n{p.stderr}")
    return "\n".join(l for l in p.stdout.splitlines() if not l.startswith(" Container"))


def wp(site: int, *args: str, check: bool = True) -> str:
    return run(["docker", "compose", "--profile", "tools", "run", "--rm", "-T", f"cli-{site}", "wp", "--path=/var/www/html", *args], check)


def wp_eval(site: int, code: str) -> str:
    return wp(site, "eval", code)


def post(path: str, body: dict | None = None) -> None:
    req = urllib.request.Request(STUB + path, data=json.dumps(body or {}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def get(url: str, headers: bool = False):
    with urllib.request.urlopen(url, timeout=15) as r:
        return (r.read(), dict(r.headers)) if headers else r.read()


def wait_for(port: int) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/", timeout=5)
            return
        except urllib.error.HTTPError:
            return
        except Exception:
            time.sleep(1)
    raise SystemExit(f"port {port} never answered")


def stored_items() -> list[str]:
    """Title and text of every stored feed item, as one string each (the filter reads both)."""
    out = wp(1, "post", "list", "--post_type=wprss_feed_item", "--post_status=any", "--fields=post_title,post_content,post_excerpt", "--format=json")
    rows = json.loads(out[out.index("["):]) if "[" in out else []
    return [" ".join((r["post_title"], r["post_content"], r["post_excerpt"])) for r in rows]


# ---- steps --------------------------------------------------------------------------------------

def setup() -> None:
    (LAB / "logs").mkdir(exist_ok=True)
    run(["docker", "compose", "up", "-d", "db", "stub"])
    run(["docker", "compose", "up", "-d", "site-1", "site-2", "site-3", "site-4", "site-5"])
    for n, port in SITES.items():
        wait_for(port)
    post("/admin/reset")
    for n, port in SITES.items():
        installed = subprocess.run(
            ["docker", "compose", "--profile", "tools", "run", "--rm", "-T", f"cli-{n}", "wp", "--path=/var/www/html", "core", "is-installed"],
            cwd=LAB, capture_output=True, text=True, encoding="utf-8", timeout=120).returncode == 0
        if not installed:
            wp(n, "core", "install", f"--url=http://host.docker.internal:{port}", f"--title=Local Site {n}",
               "--admin_user=admin", "--admin_password=admin-local-only", "--admin_email=lab@example.com", "--skip-email")
        wp(n, "plugin", "install", "advanced-ads", "--activate")
    wp(1, "plugin", "install", "wp-rss-aggregator", "--activate")
    if "Local news" not in wp(1, "rss", "source", "list"):
        wp(1, "rss", "source", "new", "Local news", f"{STUB_FROM_SITES}/feed/local.xml")
    if "team-news" not in wp(1, "post", "list", "--post_type=page", "--field=post_name"):
        wp(1, "post", "create", "--post_type=page", "--post_status=publish", "--post_title=Team news", "--post_name=team-news",
           "--post_content=[wp-rss-aggregator display=\"1\"]")
    wp(1, "option", "update", "lab_team_keywords", "")
    wp(1, "rss", "import", "1")
    print("lab is up:", ", ".join(f"site {n} http://localhost:{p}" for n, p in SITES.items()))


def stage_problem() -> None:
    """The state the owner complained about: no filter, the whole mixed feed stored. Safe to run again."""
    post("/admin/reset")
    wp(1, "option", "update", "lab_team_keywords", "")
    ids = wp(1, "post", "list", "--post_type=wprss_feed_item", "--post_status=any", "--field=ID").split()
    if ids:
        wp(1, "post", "delete", *ids, "--force")
    wp(1, "rss", "import", "1")


def feed_fix() -> dict:
    """The owner's complaint: the team news page fills up with real estate and school sports. Fix it, then prove the next import."""
    stage_problem()
    before = stored_items()
    keywords = [k.strip() for k in TEAM_KEYWORDS.split(",")]
    keep, drop = split_by_topic(before, keywords)
    wp(1, "option", "update", "lab_team_keywords", TEAM_KEYWORDS)
    removed = int(wp_eval(1, "echo lab_prune_off_topic();").strip().splitlines()[-1])
    post("/admin/publish", {"batch": 2})
    wp(1, "rss", "import", "1")
    after = stored_items()
    page = get(f"http://localhost:{SITES[1]}/team-news/").decode("utf-8", "replace")
    result = {
        "before": len(before), "off_topic_before": len(drop), "removed": removed, "after": len(after),
        "after_off_topic": len(split_by_topic(after, keywords)[1]),
        "new_team_story_present": any("extends its head coach" in t for t in after),
        "page_shows_new_team_story": "extends its head coach" in page,
        "page_shows_off_topic": any(t in page for t in ("Condo prices", "Tigers edge", "Hawks and Tigers")),
    }
    print(json.dumps(result, indent=2))
    return result


def promo() -> dict:
    """One banner file, one link per site and placement, then the artwork changed once for all five."""
    banner = f"{STUB_FROM_SITES}/banners/promo.png"
    quote = f"{STUB_FROM_SITES}/quote"
    for n in SITES:
        for ptype, content in PLACEMENTS.items():
            title = f"{CAMPAIGN} {content}"
            link = tag_url(quote, n, content)
            wp(n, "eval", f"lab_set_promo('{ptype}', '{title}', '{link}', '{banner}');")
    seen = {}
    for n, port in SITES.items():
        page = get(f"http://localhost:{port}/?p=1").decode("utf-8", "replace")
        seen[n] = {"banner_urls": sorted(set(_banner_urls(page))), "links": sorted(set(_links(page)))}
    post("/admin/banner", {"version": "v2"})
    version = get(STUB + "/banners/promo.png", headers=True)[1].get("X-Banner-Version")
    out = {"sites": seen, "artwork_now": version, "distinct_banner_urls": len({u for s in seen.values() for u in s["banner_urls"]})}
    print(json.dumps(out, indent=2))
    return out


def _banner_urls(page: str) -> list[str]:
    return re.findall(r'<img[^>]*src="([^"]*promo\.png)"', page)


def _links(page: str) -> list[str]:
    return [u.replace("&#038;", "&").replace("&amp;", "&") for u in re.findall(r'href="(' + re.escape(STUB_FROM_SITES) + r'/quote[^"]*)"', page)]


def traffic(plan: dict[tuple[int, str], int] | None = None) -> None:
    """Visitors follow each banner link from the site's own page and some send an inquiry."""
    plan = plan or {(1, "top-of-post"): 4, (2, "top-of-post"): 9, (2, "end-of-post"): 2, (3, "end-of-post"): 6, (4, "top-of-post"): 1, (5, "end-of-post"): 3}
    post("/admin/reset")
    for (site, content), n in plan.items():
        # the link is read from the site's own page, so a placement that is missing or mis-tagged shows up as no inquiries
        page = get(f"http://localhost:{SITES[site]}/?p=1").decode("utf-8", "replace")
        found = [u for u in _links(page) if f"utm_content={content}" in u]
        if len(found) != 1:
            raise SystemExit(f"site {site} shows {len(found)} banner links for {content}, expected 1")
        link = found[0].replace(STUB_FROM_SITES, STUB)
        for _ in range(n):
            html = get(link).decode()
            fields = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(link).query))
            urllib.request.urlopen(urllib.request.Request(STUB + "/quote", data=urllib.parse.urlencode(fields).encode(), method="POST"), timeout=10).read()
    print(f"{sum(plan.values())} inquiries sent")


def report() -> str:
    rows = read_jsonl(LAB / "logs" / "inquiries.jsonl")
    text = render_report(rows)
    print(text)
    return text


def down() -> None:
    run(["docker", "compose", "--profile", "tools", "down", "-v"], check=False)


COMMANDS = {"setup": setup, "feed-fix": feed_fix, "promo": promo, "traffic": traffic, "report": report, "down": down}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=COMMANDS)
    COMMANDS[ap.parse_args().command]()
