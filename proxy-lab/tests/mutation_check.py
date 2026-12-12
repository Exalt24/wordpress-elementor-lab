# LIFESPAN: permanent
"""Breaks the proxy rules and the checker one at a time and needs a test to turn red each time.

    python proxy-lab/tests/mutation_check.py
"""
import pathlib
import subprocess
import sys

LAB = pathlib.Path(__file__).resolve().parent.parent
ROUTE = LAB / "worker" / "src" / "route.js"
CHECK = LAB / "scripts" / "proxy_check.py"
AUDIT = LAB / "scripts" / "content_audit.py"

# (file, original text, broken text, what the break is)
MUTANTS = [
    (ROUTE, 'pathname === "/blog" || pathname.startsWith("/blog/")', 'pathname.startsWith("/blog")', "route /blogger to WordPress"),
    (ROUTE, 'pathname === "/blog" || pathname.startsWith("/blog/")', 'pathname.startsWith("/blog/")', "send /blog without the slash to the main site"),
    (ROUTE, 'pathname === "/blog" || pathname.startsWith("/blog/")', 'true', "send everything to WordPress"),
    (ROUTE, 'h.delete("host");', '', "forward the client Host header"),
    (ROUTE, 'h.set("x-forwarded-proto", publicUrl.protocol.replace(":", ""));', 'h.set("x-forwarded-proto", "http");', "always say http"),
    (ROUTE, 'h.set("x-forwarded-host", publicUrl.host);', '', "drop the forwarded host"),
    (ROUTE, 'h.set("x-forwarded-for", clientIp);', '', "drop the client address"),
    (ROUTE, 'if (location.startsWith(originBaseUrl))', 'if (false)', "never rewrite Location"),
    (ROUTE, 'publicUrl.origin + location.slice(originBaseUrl.length)', 'publicUrl.origin + location', "rewrite Location wrongly"),
    (ROUTE, 'redirect: "manual"', 'redirect: "follow"', "follow redirects inside the Worker"),
    (ROUTE, 'init.body = request.body', 'init.body = undefined', "drop the request body"),
    (ROUTE, 'const target = base + publicUrl.pathname + publicUrl.search;', 'const target = base + publicUrl.pathname;', "drop the query string"),
    (ROUTE, 'replace(/\\/+$/, "")', 'replace(/x$/, "")', "keep the trailing slash of an origin"),
    (CHECK, 'if url in seen:', 'if False:', "no loop detection"),
    (CHECK, 'MAX_HOPS = 6', 'MAX_HOPS = 600', "allow endless redirect chains"),
    (CHECK, 'if any(o in r for r in refs):', 'if False:', "ignore origin leaks"),
    (CHECK, 'if r.startswith("http://")', 'if False', "ignore mixed content"),
    (CHECK, 'if cp.netloc and cp.netloc != pub.netloc:', 'if False:', "ignore a canonical on another host"),
    (CHECK, 'if urllib.parse.urlparse(hop_url).netloc != pub.netloc:', 'if False:', "ignore a hop off the public host"),
    (CHECK, 'if case.get("served_by") and', 'if False and', "ignore which origin answered"),
    (CHECK, 'if len(chain) < 2 or urllib.parse.urlparse(chain[1][0]).path != case["redirects_to"]:', 'if False:', "ignore the expected redirect"),
    (AUDIT, 'if urllib.parse.urlparse(absolute).netloc == host:', 'if True:', "check links to other hosts too"),
    (AUDIT, 'if "-posts-" not in loc:', 'if False:', "crawl the user and taxonomy sitemaps"),
    (AUDIT, 'if prob or st != 200:', 'if False:', "ignore a broken image or link"),
    (AUDIT, 'if problem or status != 200:', 'if False:', "accept a page that is not 200"),
    (AUDIT, 'if url not in cache:', 'if True:', "fetch a shared target again"),
]


def run_tests():
    py = [subprocess.run([sys.executable, str(LAB / "tests" / name)], capture_output=True, text=True, encoding="utf-8", timeout=120)
          for name in ("test_proxy_check.py", "test_content_audit.py")]
    js = subprocess.run(["node", "--test", "test/route.test.js"], cwd=LAB / "worker", capture_output=True, text=True, encoding="utf-8", timeout=120)
    return all(p.returncode == 0 for p in py) and js.returncode == 0


def main():
    if not run_tests():
        print("the tests fail before any break: fix that first")
        return 2
    survived = []
    for path, old, new, what in MUTANTS:
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            print("SKIPPED (pattern found %d times): %s" % (text.count(old), what))
            survived.append(what)
            continue
        path.write_text(text.replace(old, new), encoding="utf-8")
        try:
            caught = not run_tests()
        finally:
            path.write_text(text, encoding="utf-8")
        print(("caught   " if caught else "SURVIVED ") + what)
        if not caught:
            survived.append(what)
    print("%d of %d breaks caught" % (len(MUTANTS) - len(survived), len(MUTANTS)))
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
