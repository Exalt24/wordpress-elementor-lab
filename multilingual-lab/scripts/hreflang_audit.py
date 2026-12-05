# LIFESPAN: permanent
"""Hreflang audit for a multilingual site: one page's alternates, then every alternate fetched to prove it links back.

    python multilingual-lab/scripts/hreflang_audit.py http://localhost:8093/ [--json]

Checks (each prints PASS or FAIL with the reason):
  1. the page declares at least two language alternates (x-default does not count)
  2. every code is a well formed language tag (en, pt-PT, x-default)
  3. no code is declared twice
  4. every alternate address is absolute
  5. the page lists itself (self reference)
  6. an x-default alternate exists
  7. the page's own <html lang> matches its self reference
  8. the canonical address is the self reference address
  9. every alternate answers 200
 10. every alternate links back to the page (return links, the check search engines ignore the whole set over)

Standard library only. The network function is `fetch`, replaced in the tests.
"""
import re
import sys
import json
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

CODE = re.compile(r"^(x-default|[a-z]{2,3}(-[A-Za-z]{4})?(-([A-Za-z]{2}|[0-9]{3}))?)$")


class Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.alternates = []  # (code, href)
        self.canonical = None
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "alternate" in rel and a.get("hreflang"):
                self.alternates.append((a["hreflang"], a.get("href") or ""))
            elif "canonical" in rel:
                self.canonical = a.get("href")


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "hreflang-audit/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, "", url
    except Exception:
        return 0, "", url


def parse(html):
    p = Head()
    p.feed(html)
    return p


def norm(url):
    s = urlsplit(url)
    path = s.path or "/"
    return urlunsplit((s.scheme.lower(), s.netloc.lower(), path.rstrip("/") + "/" if not path.endswith("/") and "." not in path.rsplit("/", 1)[-1] else path, s.query, ""))


def lang_matches(html_lang, code):
    if not html_lang or not code:
        return False
    return html_lang.lower().replace("_", "-") == code.lower() or html_lang.lower().split("-")[0] == code.lower().split("-")[0]


def audit(url):
    status, html, final = fetch(url)
    results = []
    if status != 200:
        return [("page answers 200", False, f"{url} answered {status}")]
    head = parse(html)
    alts = head.alternates
    codes = [c for c, _ in alts]
    langs = [c for c in codes if c != "x-default"]
    results.append(("at least two alternates", len(langs) >= 2, f"{len(langs)} language alternates found"))
    bad = [c for c in codes if not CODE.match(c)]
    results.append(("every code is a well formed language tag", not bad, ", ".join(bad) or "all well formed"))
    dup = sorted({c for c in codes if codes.count(c) > 1})
    results.append(("no code declared twice", not dup, ", ".join(dup) or "none repeated"))
    rel = [h for _, h in alts if not re.match(r"^https?://", h)]
    results.append(("every alternate address is absolute", not rel, ", ".join(rel) or "all absolute"))
    me = norm(final)
    selfs = [c for c, h in alts if norm(urljoin(final, h)) == me and c != "x-default"]
    results.append(("the page lists itself", bool(selfs), selfs[0] if selfs else "no alternate points at this page"))
    results.append(("an x-default alternate exists", "x-default" in codes, "present" if "x-default" in codes else "missing"))
    if selfs:
        results.append(("html lang matches the self reference", lang_matches(head.lang, selfs[0]), f"html lang={head.lang!r}, self={selfs[0]!r}"))
    else:
        results.append(("html lang matches the self reference", False, "no self reference to compare"))
    canon = norm(urljoin(final, head.canonical)) if head.canonical else None
    results.append(("canonical is the self reference address", canon == me, f"canonical={head.canonical!r}"))
    dead, noreturn = [], []
    for c, h in alts:
        target = urljoin(final, h)
        if norm(target) == me:
            continue
        st, body, tfinal = fetch(target)
        if st != 200:
            dead.append(f"{c} ({st})")
            continue
        back = [norm(urljoin(tfinal, hh)) for _, hh in parse(body).alternates]
        if me not in back:
            noreturn.append(c)
    results.append(("every alternate answers 200", not dead, ", ".join(dead) or "all 200"))
    results.append(("every alternate links back", not noreturn, ", ".join(noreturn) or "all return links present"))
    return results


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    results = audit(argv[0])
    if "--json" in argv:
        print(json.dumps([{"check": n, "ok": ok, "detail": d} for n, ok, d in results], indent=1))
    else:
        for n, ok, d in results:
            print(("PASS  " if ok else "FAIL  ") + n + "   " + d)
        print(f"{sum(1 for _, ok, _ in results if ok)} of {len(results)} checks pass")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
