# LIFESPAN: permanent
"""Offline tests for the security lab's scripts: the scope rule, the attack probes (against a fake vulnerable site and a fake fixed one), the scan
summaries, the compromise investigation, the cleanup plan and the scoring.   python security-lab/tests/test_security_lab.py"""
import json
import os
import random
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import attack_checks as ac  # noqa: E402
import incident as inc  # noqa: E402
import plant_compromise as pc  # noqa: E402
import scope_guard as sg  # noqa: E402
import summarise_scan as ss  # noqa: E402

FAILS = []


def check(name, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   got %r, want %r" % (got, want)))
    if not ok:
        FAILS.append(name)


# ---- scope ---------------------------------------------------------------------------------------------------
for url, want in [("http://127.0.0.1:8097/", True), ("http://localhost:8097/x", True), ("http://wordpress/", True), ("https://wordpress/a?b=1", True),
                  ("http://example.com/", False), ("http://127.0.0.1.evil.test/", False), ("http://wordpress.evil.test/", False),
                  ("http://evil.test/?u=http://127.0.0.1/", False), ("http://user@evil.test@127.0.0.1/", False), ("ftp://127.0.0.1/", False),
                  ("http://10.0.0.5/", False), ("http://[::1]/", False), ("", False), ("127.0.0.1", False), ("http://WORDPRESS/", True)]:
    check("scope %r" % url, sg.in_scope(url), want)
try:
    sg.require("http://example.com/")
    check("require refuses an outside host", "no error", "OutOfScope")
except sg.OutOfScope:
    check("require refuses an outside host", "OutOfScope", "OutOfScope")
try:
    ac.real_http("GET", "http://example.com/")
    check("real_http refuses an outside host before connecting", "no error", "OutOfScope")
except sg.OutOfScope:
    check("real_http refuses an outside host before connecting", "OutOfScope", "OutOfScope")


# ---- a fake WordPress, vulnerable or fixed -------------------------------------------------------------------
class FakeSite:
    def __init__(self, fixed):
        self.fixed = fixed
        self.guestbook = []
        self.options = {}
        self.fails = 0
        self.requests = 0

    def __call__(self, method, url, data=None, headers=None, follow=True):
        self.requests += 1
        sg.require(url)
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        form = dict(urllib.parse.parse_qsl(data.decode())) if isinstance(data, bytes) and b"=" in data and b"<" not in data else (data if isinstance(data, dict) else {})
        path = u.path
        if path == "/wp-admin/admin-ajax.php" and q.get("action") == "lab_item":
            return self.item(q.get("id", "0"))
        if path == "/wp-admin/admin-ajax.php" and method == "POST":
            if self.fixed:
                return ac.Resp(403, {}, json.dumps({"success": False}))
            self.options[form["key"]] = form["value"]
            return ac.Resp(200, {}, json.dumps({"saved": form["key"]}))
        if path == "/search/":
            qv = q.get("q", "")
            shown = qv.replace("<", "&lt;").replace(">", "&gt;") if self.fixed else qv
            return ac.Resp(200, {}, "<h2>Results for: %s</h2>" % shown if qv else "")
        if path == "/guestbook/":
            nonce = '<input type="hidden" name="_wpnonce" value="abc123">' if self.fixed else ""
            rows = "".join("<li>%s</li>" % b for b in self.guestbook)
            return ac.Resp(200, {}, nonce + rows)
        if path == "/wp-admin/admin-post.php":
            if self.fixed and form.get("_wpnonce") != "abc123":
                return ac.Resp(403, {}, "link expired")
            body = form.get("body", "")
            if self.fixed:
                body = re.sub(r"<[^>]*>", "", body)
            self.guestbook.append(body)
            return ac.Resp(302, {"Location": "/guestbook/"}, "")
        if path == "/wp-json/lab/v1/members":
            if self.fixed:
                return ac.Resp(401, {}, json.dumps({"code": "rest_forbidden"}))
            return ac.Resp(200, {}, json.dumps([{"id": 1, "login": "admin", "email": "a@example.test"}]))
        if path == "/wp-json/wp/v2/users":
            if self.fixed:
                return ac.Resp(404, {}, json.dumps({"code": "rest_no_route"}))
            return ac.Resp(200, {}, json.dumps([{"id": 1, "slug": "admin"}, {"id": 2, "slug": "maria-editor"}]))
        if path == "/" and q.get("author") == "1":
            return ac.Resp(301, {"Location": "/" if self.fixed else "/author/admin/"}, "")
        if path == "/xmlrpc.php":
            if self.fixed:
                return ac.Resp(403, {}, "")
            return ac.Resp(200, {}, "<methodResponse>wp.getUsersBlogs</methodResponse>")
        if path == "/wp-login.php":
            if self.fixed and self.fails >= 5:
                return ac.Resp(200, {}, "Too many failed logins.")
            pw = form.get("pwd")
            good = (pw == "welcome123") if not self.fixed else (pw == "a-long-random-password")
            if good:
                return ac.Resp(302, {"Set-Cookie": "wordpress_logged_in_x=1; path=/"}, "")
            self.fails += 1
            return ac.Resp(200, {}, "The password you entered is incorrect.")
        return ac.Resp(404, {}, "")

    def item(self, raw):
        rows = {"1": [{"id": "1", "name": "Canvas tote bag", "price": "12.50"}]}
        if self.fixed:
            m = re.match(r"\d+", raw.strip())
            n = str(int(m.group(0))) if m else "0"
            return ac.Resp(200, {}, json.dumps(rows.get(n, [])))
        up = raw.upper()
        if "UNION" in up:
            return ac.Resp(200, {}, json.dumps([{"id": "1", "name": "lab:admin", "price": "3"}]))
        if raw.strip() == "1 AND 1=1":
            return ac.Resp(200, {}, json.dumps(rows["1"]))
        if raw.strip() == "1 AND 1=2":
            return ac.Resp(200, {}, json.dumps([]))
        return ac.Resp(200, {}, json.dumps(rows.get(raw.strip(), [])))


BASE = "http://127.0.0.1:8097"
PWS = ["123456", "password", "welcome123", "letmein"]
vuln = ac.run_all(FakeSite(False), BASE, PWS)
fixd = ac.run_all(FakeSite(True), BASE, PWS)
for fid in ac.ORDER:
    check("vulnerable site: %s found" % fid, vuln[fid][0], True)
    check("fixed site: %s not found" % fid, fixd[fid][0], False)
check("verdict: all findings present passes an expect-vulnerable run", ac.verdict(vuln, "vulnerable"), 0)
check("verdict: all findings present fails an expect-fixed run", ac.verdict(vuln, "fixed"), 1)
check("verdict: none present passes an expect-fixed run", ac.verdict(fixd, "fixed"), 0)
check("verdict: none present fails an expect-vulnerable run", ac.verdict(fixd, "vulnerable"), 1)
partial = dict(fixd)
partial["SQLI"] = (True, "x")
check("verdict: one finding left fails an expect-fixed run", ac.verdict(partial, "fixed"), 1)
check("verdict: no expectation always passes", ac.verdict(partial, None), 0)
check("render counts the findings present", ac.render(vuln).splitlines()[-1], "11 of 11 findings present")
check("render counts none after the fix", ac.render(fixd).splitlines()[-1], "0 of 11 findings present")
check("every finding has a severity and an OWASP category", all(len(v) == 3 and v[1] and v[2] for v in ac.FINDINGS.values()), True)
# a probe that cannot tell must say not found, never found
empty = lambda *a, **k: ac.Resp(500, {}, "")  # noqa: E731
errored = ac.run_all(empty, BASE, PWS)
# NO-LOCKOUT stays true on an erroring site, because nothing was ever blocked; every other probe must refuse to call a 500 a finding
check("an erroring site shows no finding apart from the missing lockout", sorted(k for k, v in errored.items() if v[0]), ["NO-LOCKOUT"])
s = FakeSite(False)
ac.probe_weak_password(s, BASE, ["a", "b", "c"])
check("the weak password probe sends one login per word", s.requests, 3)
s = FakeSite(False)
ac.probe_weak_password(s, BASE, ["welcome123", "b", "c"])
check("the weak password probe stops at the first hit", s.requests, 1)
check("a redirect without a login cookie is not a login", ac.probe_weak_password(lambda *a, **k: ac.Resp(302, {"Location": "/x"}, ""), BASE, ["a"])[0], False)
check("a lockout message in the sixth try counts as blocked", ac.probe_no_lockout(FakeSite(True), BASE)[0], False)
check("nonce is read from either attribute order", ac._nonce('<input name="_wpnonce" value="n1">'), "n1")
check("nonce is read when value comes first", ac._nonce('<input value="n2" type="hidden" name="_wpnonce">'), "n2")
check("no nonce gives None", ac._nonce("<form></form>"), None)
check("the reflected probe says escaped output is not a finding", ac.probe_reflected_xss(lambda *a, **k: ac.Resp(200, {}, "&lt;script&gt;lab_xss_reflected(1)&lt;/script&gt;"), BASE)[0], False)
check("the sqli probe needs the plain row to exist", ac.probe_sqli(lambda *a, **k: ac.Resp(200, {}, "[]"), BASE)[0], False)
check("the sqli probe sees a union leak alone", ac.probe_sqli(lambda m, u, **k: ac.Resp(200, {}, json.dumps([{"id": "1", "name": "lab:root", "price": "1"}]) if "UNION" in urllib.parse.unquote(u) else "[]"), BASE)[0], True)
check("the author probe needs an author address in the redirect", ac.probe_user_enum_author(lambda *a, **k: ac.Resp(301, {"Location": "/about/"}, ""), BASE)[0], False)
check("the member route probe needs email in the rows", ac.probe_rest_members(lambda *a, **k: ac.Resp(200, {}, json.dumps([{"id": 1}])), BASE)[0], False)
check("the option probe needs the saved key echoed", ac.probe_option_write(lambda *a, **k: ac.Resp(200, {}, json.dumps({"saved": "other"})), BASE)[0], False)

check("a URL that cannot be parsed is out of scope", sg.in_scope("http://[::1/"), False)


def sqli_site(kind):
    rows = [{"id": "1", "name": "Canvas tote bag", "price": "12.50"}]

    def site(method, url, data=None, headers=None, follow=True):
        raw = urllib.parse.unquote(url.split("id=", 1)[1])
        if kind == "boolean-only":   # blind injection: the true test answers like id=1, the false test answers nothing, a union shows nothing extra
            if raw == "1 AND 1=2" or "UNION" in raw:
                return ac.Resp(200, {}, "[]")
            return ac.Resp(200, {}, json.dumps(rows))
        return ac.Resp(200, {}, json.dumps(rows))   # "ignores-id": the same row for every request
    return site


check("the SQL injection probe finds a boolean-only injection", ac.probe_sqli(sqli_site("boolean-only"), BASE)[0], True)
check("the SQL injection probe says nothing for a route that ignores the id", ac.probe_sqli(sqli_site("ignores-id"), BASE)[0], False)
nonce_only = FakeSite(True)
nonce_only.guestbook_raw = True
_orig_call = FakeSite.__call__


def half_fix(self, method, url, data=None, headers=None, follow=True):
    # a guestbook that checks the nonce but still stores and prints the text raw
    if getattr(self, "guestbook_raw", False) and urllib.parse.urlsplit(url).path == "/wp-admin/admin-post.php":
        form = dict(urllib.parse.parse_qsl(data.decode())) if isinstance(data, bytes) else dict(data or {})
        if form.get("_wpnonce") != "abc123":
            return ac.Resp(403, {}, "link expired")
        self.guestbook.append(form.get("body", ""))
        return ac.Resp(302, {}, "")
    return _orig_call(self, method, url, data, headers, follow)


FakeSite.__call__ = half_fix
check("the stored XSS probe uses the nonce, so a nonce-only fix is still found", ac.probe_stored_xss(nonce_only, BASE)[0], True)
check("the CSRF probe finds nothing on a guestbook that checks the nonce", ac.probe_guestbook_csrf(nonce_only, BASE)[0], False)
FakeSite.__call__ = _orig_call
check("a 403 that echoes the key is not an option write", ac.probe_option_write(lambda *a, **k: ac.Resp(403, {}, json.dumps({"saved": "lab_probe_marker"})), BASE)[0], False)
check("a REST user list without slugs is not a finding", ac.probe_user_enum_rest(lambda *a, **k: ac.Resp(200, {}, json.dumps([{"id": 1}])), BASE)[0], False)
check("an XML-RPC answer without the method list is not a finding", ac.probe_xmlrpc(lambda *a, **k: ac.Resp(200, {}, "<methodResponse/>"), BASE)[0], False)
ten = dict(vuln)
ten["SQLI"] = (False, "x")
check("verdict: ten of eleven present fails an expect-vulnerable run", ac.verdict(ten, "vulnerable"), 1)

# ---- scan summaries ------------------------------------------------------------------------------------------
WPS = json.dumps({"interesting_findings": [{}, {}, {}], "plugins": {"*": {}, "contact-form-7": {"outdated": True}, "akismet": {"outdated": False}},
                  "users": {"admin": {}, "bob": {}}, "vuln_api": {"error": "No WPScan API Token given"}})
check("wpscan summary", ss.wpscan(WPS), {"interesting": 3, "plugins": 2, "outdated_plugins": ["contact-form-7"], "users": ["admin", "bob"],
                                         "vulnerabilities_listed": 0, "no_api_token": True})
check("wpscan with a token is not flagged", ss.wpscan(json.dumps({"vuln_api": {"plan": "free"}}))["no_api_token"], False)
check("wpscan passwords found", ss.wpscan_passwords("[!] Valid Combinations Found:\n | Username: admin, Password: x1\n"), {"valid_logins": ["admin"]})
check("wpscan passwords none", ss.wpscan_passwords("[!] No Valid Passwords Found.\n"), {"valid_logins": []})
SQLMAP = "Parameter: id (GET)\n    Type: boolean-based blind\n    Type: UNION query\nTable: wp_lab_items\n[3 entries]\n[2 entries]\n"
check("sqlmap summary", ss.sqlmap(SQLMAP), {"injectable_parameters": 1, "techniques": 2, "rows_dumped": 5})
check("sqlmap summary of a clean run", ss.sqlmap("[WARNING] GET parameter 'id' does not seem to be injectable\n"), {"injectable_parameters": 0, "techniques": 0, "rows_dumped": 0})
check("nikto items", ss.nikto("+ Scan terminated: 0 errors and 13 items reported on the remote host\n"), {"items": 13})
check("nikto one item", ss.nikto("+ 1 item reported\n"), {"items": 1})
check("nikto nothing", ss.nikto("nothing"), {"items": 0})
WAP = "   Crawled pages : 54\n     Reflected Cross Site Scripting :   1\n   SQL Injection :   0\n Internal Server Error :   4\n Stored Cross Site Scripting :   2\n"
check("wapiti summary", ss.wapiti(WAP), {"vulnerabilities": {"Reflected Cross Site Scripting": 1, "Stored Cross Site Scripting": 2}, "total": 3})
ZAP = json.dumps({"site": [{"alerts": [{"riskdesc": "High (Medium)", "name": "Cross Site Scripting (Reflected)"}, {"riskdesc": "Low (Medium)", "name": "X"},
                                       {"riskdesc": "Informational (Low)", "name": "Y"}]}]})
check("zap summary", ss.zap(ZAP), {"alerts": 3, "by_risk": {"High": 1, "Medium": 0, "Low": 1, "Informational": 1}, "names": ["Cross Site Scripting (Reflected)", "X", "Y"]})
check("zap summary of an empty report", ss.zap(json.dumps({"site": []}))["alerts"], 0)

# ---- compromise investigation --------------------------------------------------------------------------------
CORE = ("Warning: File doesn't verify against checksum: wp-includes/functions.php\nWarning: File should not exist: wp-includes/wp-feed-cache.php\n"
        "Warning: File doesn't exist: wp-includes/version.php\nError: WordPress installation doesn't verify against checksums.\n")
check("core verify output", [(f["category"], f["item"]) for f in inc.parse_core_verify(CORE)],
      [(inc.CORE_MODIFIED, "wp-includes/functions.php"), (inc.CORE_EXTRA, "wp-includes/wp-feed-cache.php"), (inc.CORE_MISSING, "wp-includes/version.php")])
check("core verify success output has no findings", inc.parse_core_verify("Success: WordPress installation verifies against checksums.\n"), [])
rows = [{"plugin_name": "contact-form-7", "file": "includes/functions.php", "message": "Checksum does not match"},
        {"plugin_name": "contact-form-7", "file": "x.php", "message": "File was added"},
        {"plugin_name": "akismet", "file": "akismet.php", "message": "File is missing"}, {"plugin_name": "akismet", "file": "y.php", "message": "something else"}]
check("plugin verify rows", [(f["category"], f["item"]) for f in inc.parse_plugin_verify(rows)],
      [(inc.PLUGIN_MODIFIED, "wp-content/plugins/contact-form-7/includes/functions.php"), (inc.PLUGIN_EXTRA, "wp-content/plugins/contact-form-7/x.php"),
       (inc.PLUGIN_MISSING, "wp-content/plugins/akismet/akismet.php")])
check("grep lines", [(f["item"], f["detail"].split(" (")[-1]) for f in inc.parse_grep("./wp-content/mu-plugins/a.php:3:eval(get_option(\nwp-includes/f.php:9:@system($_GET\nwp-includes/f.php:9:@system($_GET\nnoise\n")],
      [("wp-content/mu-plugins/a.php", "eval-of-stored-value)"), ("wp-includes/f.php", "shell-command-from-request)")])
check("uploads PHP outside the baseline", [f["item"] for f in inc.parse_uploads("./wp-content/uploads/a.php\nwp-content/uploads/index.php\n", ["wp-content/uploads/index.php"])],
      ["wp-content/uploads/a.php"])
check("rogue admin", [f["item"] for f in inc.parse_admins([{"user_login": "admin"}, {"user_login": "wp_support", "user_registered": "2026-12-06"}], ["admin"])], ["wp_support"])
check("no rogue admin", inc.parse_admins([{"user_login": "admin"}], ["admin"]), [])
check("rogue cron, once per hook", [f["item"] for f in inc.parse_cron([{"hook": "wp_version_check"}, {"hook": "evil"}, {"hook": "evil"}], ["wp_version_check"])], ["evil"])
check("option names", [f["item"] for f in inc.parse_option_names("lab_cache_blob\n\n")], ["lab_cache_blob"])
check("option names ignore a header row", inc.parse_option_names("option_name\n+---+\n"), [])
check("new mu-plugin", [f["item"] for f in inc.parse_mu_plugins("a.php\nb.php\n", ["a.php"])], ["wp-content/mu-plugins/b.php"])
check("dedupe keeps the first of the same category and item", len(inc.dedupe([inc.finding("a", "x"), inc.finding("a", "x", "later"), inc.finding("b", "x")])), 2)
check("json_rows reads the array between warning lines", inc.json_rows('Warning: x\n[{"a":1}]\nSuccess: y\n'), [{"a": 1}])
check("json_rows gives nothing when there is no array", inc.json_rows("Success: Verified 3 of 4 plugins.\n"), [])
check("json_rows ignores a broken array line", inc.json_rows("[not json]\n"), [])
check("json_rows ignores a line that only starts like an array", inc.json_rows('[{"a":1}\n'), [])


def runners(compromised=False, fail=None):
    """Canned answers for every question detect asks, for a clean site or a compromised one; fail names a question that errors out."""
    bad_core = ("Warning: File doesn't verify against checksum: wp-includes/functions.php\n"
                "Warning: File should not exist: wp-includes/wp-feed-cache.php\n")
    bad_plugin = json.dumps([{"plugin_name": "contact-form-7", "file": "includes/capabilities.php", "message": "Checksum does not match"}])
    users = json.dumps([{"user_login": "admin", "user_registered": "2026-12-01"}] + ([{"user_login": "wp_support", "user_registered": "2026-12-06"}] if compromised else []))
    cron = json.dumps([{"hook": "wp_version_check"}] + ([{"hook": "lab_wp_cache_sync"}] if compromised else []))

    def wpf(*a):
        if fail == a[0]:
            return 1, "", "Error: simulated failure"
        if a[:2] == ("core", "verify-checksums"):
            return (1, "", bad_core + "Error: WordPress installation doesn't verify against checksums.\n") if compromised else (0, "Success: WordPress installation verifies against checksums.\n", "")
        if a[:2] == ("plugin", "verify-checksums"):
            return (1, bad_plugin + "\n", "Error: No plugins verified.") if compromised else (0, "Success: Verified 3 of 4 plugins (1 skipped).\n", "Warning: skipped lab-demo")
        if a[0] == "user":
            return 0, users + "\n", ""
        if a[0] == "cron":
            return 0, cron + "\n", ""
        if a[0] == "db":
            return 0, "lab_cache_blob\n" if compromised else "", ""
        return 0, "", ""

    def shf(cmd):
        if fail == "sh":
            return 2, "", "simulated"
        if cmd.startswith("grep"):
            return 0, ("wp-content/mu-plugins/object-cache-helper.php:3:eval(get_option(\n./wp-includes/functions.php:9999:@system($_GET\n" if compromised else ""), ""
        if cmd.startswith("find"):
            return 0, ("./wp-content/uploads/2026/12/cache-helper.php\n" if compromised else ""), ""
        if cmd.startswith("ls"):
            return 0, ("object-cache-helper.php\n" if compromised else ""), ""
        return 0, "", ""
    return wpf, shf


BASE_LINE = {"admins": ["admin"], "cron_hooks": ["wp_version_check"], "mu_plugins": [], "uploads_php": [], "accepted_extra": []}
w, s = runners(False)
check("detect: a clean site has no findings", inc.detect(BASE_LINE, w, s), [])
w, s = runners(True)
got = inc.detect(BASE_LINE, w, s)
check("detect: a compromised site gives one finding per sign",
      sorted((f["category"], f["item"]) for f in got),
      sorted([(inc.CORE_MODIFIED, "wp-includes/functions.php"), (inc.CORE_EXTRA, "wp-includes/wp-feed-cache.php"),
              (inc.PLUGIN_MODIFIED, "wp-content/plugins/contact-form-7/includes/capabilities.php"),
              (inc.PATTERN, "wp-content/mu-plugins/object-cache-helper.php"), (inc.PATTERN, "wp-includes/functions.php"),
              (inc.UPLOADS_PHP, "wp-content/uploads/2026/12/cache-helper.php"), (inc.ROGUE_ADMIN, "wp_support"), (inc.ROGUE_CRON, "lab_wp_cache_sync"),
              (inc.ROGUE_OPTION, "lab_cache_blob"), (inc.NEW_MU_PLUGIN, "wp-content/mu-plugins/object-cache-helper.php")]))
for step in ("db", "user", "cron", "sh"):
    w, s = runners(True, fail=step)
    try:
        inc.detect(BASE_LINE, w, s)
        check("detect: a failed %s question stops the run" % step, "no error", "DetectError")
    except inc.DetectError:
        check("detect: a failed %s question stops the run" % step, "DetectError", "DetectError")
try:
    inc.detect(BASE_LINE, lambda *a: (0, "", "") if a[:2] == ("core", "verify-checksums") else runners(False)[0](*a), runners(False)[1])
    check("detect: a core check that says nothing stops the run", "no error", "DetectError")
except inc.DetectError:
    check("detect: a core check that says nothing stops the run", "DetectError", "DetectError")
try:
    inc.detect(BASE_LINE, lambda *a: (3, "", "boom") if a[:2] == ("plugin", "verify-checksums") else runners(False)[0](*a), runners(False)[1])
    check("detect: a plugin check that errors out stops the run", "no error", "DetectError")
except inc.DetectError:
    check("detect: a plugin check that errors out stops the run", "DetectError", "DetectError")

AB = {"accepted_extra": ["wp-config-docker.php"]}
check("a file the clean site already had is not a finding", inc.apply_baseline([inc.finding(inc.CORE_EXTRA, "wp-config-docker.php")], AB), [])
check("a new extra file is still a finding", len(inc.apply_baseline([inc.finding(inc.CORE_EXTRA, "wp-includes/x.php")], AB)), 1)
check("an accepted name in another category is still a finding", len(inc.apply_baseline([inc.finding(inc.PATTERN, "wp-config-docker.php")], AB)), 1)
check("an old baseline without the list accepts nothing", len(inc.apply_baseline([inc.finding(inc.CORE_EXTRA, "wp-config-docker.php")], {})), 1)
check("render of nothing", inc.render([]), "CLEAN  no findings")
check("render counts", inc.render([inc.finding("a", "x")]).splitlines()[-1], "1 findings")

BAD = {
    "eval of decoded text": "<?php eval(base64_decode('MTs='));",
    "eval of decoded text with an at sign": "@eval( base64_decode ( $x ));",
    "eval of gzinflate": "eval(gzinflate(base64_decode('abc')));",
    "eval of str_rot13": "eval(str_rot13('riny'));",
    "decode of request data": "$c = base64_decode($_POST['x']);",
    "decode of cookie data": "gzinflate($_COOKIE['d']);",
    "system of request": "@system($_GET['c']);",
    "shell_exec of request": "shell_exec( $_REQUEST['c'] );",
    "passthru of post": "passthru($_POST[0]);",
    "assert of request": "assert($_REQUEST['c']);",
    "eval of an option": "eval(get_option('x'));",
    "eval of a transient": "eval( @get_transient('x') );",
    "preg_replace with e": "preg_replace('/x/e', $_GET['r'], $s);",
}
GOOD = {
    "plain base64 use": "$data = base64_decode($encoded);",
    "a function named evaluate": "function evaluate_cart($cart) { return $cart; }",
    "system fonts": "$fonts = system_fonts($_GET_theme);",
    "an assert with a literal": "assert($x > 0);",
    "preg_replace without e": "preg_replace('/\\s+/', ' ', $s);",
    "eval word in a comment": "// never use eval here",
    "get_option on its own": "$v = get_option('blogname');",
    "exec of a literal": "exec('ls');",
    "a request read, escaped": "echo esc_html($_GET['q']);",
}
for name, text in BAD.items():
    check("signature found: " + name, len(inc.scan_text("a.php", text)), 1)
for name, text in GOOD.items():
    check("no signature: " + name, len(inc.scan_text("a.php", text)), 0)
check("scan reports the line number", inc.scan_text("a.php", "ok\nok\neval(base64_decode('x'));")[0]["detail"].startswith("line 3:"), True)

# every planted item must be seen by the signatures or by its own category: the planted bodies are real inputs for the scan
for it in pc.planted_items():
    if "body" in it:
        hit = len(inc.scan_text("x", it["body"])) >= 1 if any(c == inc.PATTERN for c, _ in it["expect"]) else True
        check("the planted body of %s carries a signature" % it["id"], hit, True)
        check("the planted body of %s is guarded and inert" % it["id"], "if (defined('LAB_PLANTED_ACTIVE'))" in it["body"], True)
check("nine items are planted", len(pc.planted_items()), 9)
check("every planted item names what must be found", all(it["expect"] for it in pc.planted_items()), True)
check("plant ids are unique", len({i["id"] for i in pc.planted_items()}), 9)
check("the quote helper survives a single quote", pc.shell_quote("a'b"), "'a'" + chr(92) + "''b'")

# ---- cleanup plan --------------------------------------------------------------------------------------------
F = [inc.finding(inc.CORE_MODIFIED, "wp-includes/functions.php"), inc.finding(inc.PATTERN, "wp-includes/functions.php"),
     inc.finding(inc.CORE_EXTRA, "wp-includes/wp-feed-cache.php"), inc.finding(inc.PATTERN, "wp-includes/wp-feed-cache.php"),
     inc.finding(inc.PLUGIN_MODIFIED, "wp-content/plugins/contact-form-7/includes/functions.php"),
     inc.finding(inc.PATTERN, "wp-content/plugins/contact-form-7/includes/functions.php"),
     inc.finding(inc.PATTERN, "wp-content/themes/twentytwentyfive/functions.php"),
     inc.finding(inc.UPLOADS_PHP, "wp-content/uploads/2026/12/cache-helper.php"), inc.finding(inc.PATTERN, "wp-content/uploads/2026/12/cache-helper.php"),
     inc.finding(inc.NEW_MU_PLUGIN, "wp-content/mu-plugins/object-cache-helper.php"), inc.finding(inc.PATTERN, "wp-content/mu-plugins/object-cache-helper.php"),
     inc.finding(inc.ROGUE_OPTION, "lab_cache_blob"), inc.finding(inc.ROGUE_ADMIN, "wp_support"), inc.finding(inc.ROGUE_CRON, "lab_wp_cache_sync")]
steps, manual = inc.cleanup_plan(F, "7.1.5", {"contact-form-7": "5.8", "akismet": "5.7.2"}, {"twentytwentyfive": "1.5"})
cmds = [s["cmd"] for s in steps]
check("the plan restores core once", cmds.count("core download --force --skip-content --version=7.1.5"), 1)
check("the plan reinstalls the plugin at its version", "plugin install contact-form-7 --version=5.8 --force" in cmds, True)
check("the plan reinstalls the theme", "theme install twentytwentyfive --force" in cmds, True)
check("the plan deletes the extra core file", "rm -f -- '/var/www/html/wp-includes/wp-feed-cache.php'" in cmds, True)
check("the plan deletes the webshell once", sum(1 for c in cmds if c.endswith("uploads/2026/12/cache-helper.php'")), 1)
check("the plan deletes the mu-plugin", "rm -f -- '/var/www/html/wp-content/mu-plugins/object-cache-helper.php'" in cmds, True)
check("the plan does not delete a modified core file", any("functions.php'" in c and c.startswith("rm") for c in cmds), False)
check("the plan deletes the rogue administrator", "user delete wp_support --yes --reassign=1" in cmds, True)
check("the plan unschedules the rogue task", "cron event delete lab_wp_cache_sync" in cmds, True)
check("the plan deletes the option", "option delete lab_cache_blob" in cmds, True)
check("the plan rotates the salts", "config shuffle-salts" in cmds, True)
check("the plan rotates the administrator password", any(s["kind"] == "password" for s in steps), True)
check("the plan has nothing for manual review here", manual, [])
check("no findings, no steps", inc.cleanup_plan([], "7.1.5", {}, {}), ([], []))
unsafe = [inc.finding(inc.UPLOADS_PHP, "wp-content/uploads/x; rm -rf /"), inc.finding(inc.CORE_EXTRA, "wp-includes/../../etc/passwd"),
          inc.finding(inc.PATTERN, "somewhere/else/shell.php")]
for cat, path in ((inc.UPLOADS_PHP, "wp-content/uploads/a.php"), (inc.NEW_MU_PLUGIN, "wp-content/mu-plugins/a.php"), (inc.PLUGIN_EXTRA, "wp-content/plugins/x/a.php"),
                  (inc.CORE_EXTRA, "wp-includes/a.php")):
    st, man = inc.cleanup_plan([inc.finding(cat, path)], "7.1.5", {}, {})
    check("a lone %s finding is deleted" % cat, ["rm -f -- '/var/www/html/%s'" % path] == [s["cmd"] for s in st if s["kind"] == "sh"], True)
steps, manual = inc.cleanup_plan(unsafe, "7.1.5", {}, {})
check("an unsafe path is never deleted by the script", [s for s in steps if s["kind"] == "sh"], [])
check("an unsafe path goes to manual review", len(manual), 3)
check("safe_path accepts a normal upload", inc.safe_path("wp-content/uploads/2026/12/a b.php"), True)
check("safe_path refuses a quote", inc.safe_path("wp-content/uploads/a'b.php"), False)
check("safe_path refuses a dot dot segment", inc.safe_path("wp-content/../wp-config.php"), False)
check("safe_path refuses wp-config", inc.safe_path("wp-config.php"), False)
steps, manual = inc.cleanup_plan([inc.finding(inc.PATTERN, "wp-content/plugins/unknown-plugin/a.php")], "7.1.5", {"akismet": "1"}, {})
check("a hit in a plugin with no published copy is left for a person", len(manual), 1)

rng = random.Random(7)
cats = [inc.CORE_MODIFIED, inc.CORE_EXTRA, inc.PLUGIN_MODIFIED, inc.PLUGIN_EXTRA, inc.PATTERN, inc.UPLOADS_PHP, inc.ROGUE_ADMIN, inc.ROGUE_CRON, inc.ROGUE_OPTION, inc.NEW_MU_PLUGIN]
paths = ["wp-includes/a.php", "wp-content/plugins/contact-form-7/a.php", "wp-content/themes/twentytwentyfive/a.php", "wp-content/uploads/z.php",
         "wp-content/mu-plugins/m.php", "x'; id", "../a.php", "wp-config.php", "wp-content/plugins/other/a.php"]
bad_world = 0
for _ in range(300):
    fs = []
    for _ in range(rng.randint(0, 8)):
        c = rng.choice(cats)
        item = rng.choice(["wp_support", "hook_x", "opt_y"]) if c in (inc.ROGUE_ADMIN, inc.ROGUE_CRON, inc.ROGUE_OPTION) else rng.choice(paths)
        fs.append(inc.finding(c, item))
    fs = inc.dedupe(fs)
    st, man = inc.cleanup_plan(fs, "7.1.5", {"contact-form-7": "5.8"}, {"twentytwentyfive": "1.5"})
    rm = [s for s in st if s["kind"] == "sh"]
    ok = all(inc.safe_path(re.search(r"'/var/www/html/(.*)'", s["cmd"]).group(1)) for s in rm)
    ok &= sum(1 for s in st if s["cmd"].startswith("core download")) <= 1
    ok &= (len(st) == 0) == (len(fs) == 0)
    for c, prefix in ((inc.ROGUE_ADMIN, "user delete "), (inc.ROGUE_CRON, "cron event delete "), (inc.ROGUE_OPTION, "option delete ")):
        ok &= sum(1 for f in fs if f["category"] == c) == sum(1 for s in st if s["cmd"].startswith(prefix))
    ok &= len({s["cmd"] for s in st}) == len(st)
    bad_world += 0 if ok else 1
check("300 random findings sets give a plan that never deletes an unsafe path, restores core at most once and handles each rogue item once", bad_world, 0)

# ---- scoring -------------------------------------------------------------------------------------------------
M = [{"id": "a", "expect": [["c1", "x.php"], ["c2", "x.php"]]}, {"id": "b", "expect": [["c3", "u"]]}]
hits, misses, unexplained = inc.score([inc.finding("c1", "p/x.php"), inc.finding("c2", "p/x.php"), inc.finding("c3", "u")], M)
check("score: all planted items found", (hits, misses, unexplained), (["a", "b"], [], []))
hits, misses, unexplained = inc.score([inc.finding("c1", "p/x.php"), inc.finding("c3", "u")], M)
check("score: half an item counts as missed", (hits, misses), (["b"], ["a"]))
hits, misses, unexplained = inc.score([inc.finding("c1", "p/x.php"), inc.finding("c2", "p/x.php"), inc.finding("c3", "u"), inc.finding("c9", "stray")], M)
check("score: a finding nothing planted is reported as unexplained", [f["item"] for f in unexplained], ["stray"])
check("score: a category match needs the right category", inc.score([inc.finding("c9", "p/x.php")], [{"id": "a", "expect": [["c1", "x.php"]]}])[1], ["a"])
check("score: nothing found, nothing planted", inc.score([], []), ([], [], []))

print()
print("%d failed" % len(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
