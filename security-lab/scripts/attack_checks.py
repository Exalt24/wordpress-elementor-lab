# LIFESPAN: permanent
"""Hand written probes for the lab's own WordPress, one per finding in the report.

   python security-lab/scripts/attack_checks.py [--base http://127.0.0.1:8097] [--expect vulnerable|fixed] [--json out.json]

Each probe sends a few harmless requests and decides from the answers whether the flaw is there. The probes write nothing that matters: one probe option
(lab_probe_marker), one guestbook line and failed logins, which the lab runner clears afterwards. Every request goes through scope_guard.
Standard library only; the tests give the probes a fake site, so no probe needs a running WordPress to be tested.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

import scope_guard

DEFAULT_BASE = "http://127.0.0.1:8097"
# id, title, severity, OWASP Top 10 2021 category
FINDINGS = {
    "SQLI": ("SQL injection in the item route", "High", "A03 Injection"),
    "XSS-REFLECTED": ("Reflected cross site scripting in the search page", "Medium", "A03 Injection"),
    "XSS-STORED": ("Stored cross site scripting in the guestbook", "High", "A03 Injection"),
    "GUESTBOOK-CSRF": ("Guestbook accepts a post with no nonce", "Medium", "A01 Broken Access Control"),
    "OPTION-WRITE": ("Anyone can change any site option through admin-ajax", "Critical", "A01 Broken Access Control"),
    "REST-MEMBERS": ("Member list route answers without a login", "Medium", "A01 Broken Access Control"),
    "USER-ENUM-REST": ("User names listed by the core REST route", "Low", "A07 Identification and Authentication Failures"),
    "USER-ENUM-AUTHOR": ("User names found with ?author=1", "Low", "A07 Identification and Authentication Failures"),
    "XMLRPC": ("XML-RPC answers requests", "Low", "A05 Security Misconfiguration"),
    "WEAK-PASSWORD": ("The administrator password is in a common password list", "Critical", "A07 Identification and Authentication Failures"),
    "NO-LOCKOUT": ("Repeated failed logins are never blocked", "Medium", "A07 Identification and Authentication Failures"),
}
ORDER = list(FINDINGS)

XSS_REFLECTED = "<script>lab_xss_reflected(1)</script>"
XSS_STORED = "<img src=x onerror=lab_xss_stored(1)>"


class Resp:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, {k.lower(): v for k, v in headers.items()}, body

    def json(self):
        try:
            return json.loads(self.body)
        except ValueError:
            return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def real_http(method, url, data=None, headers=None, follow=True):
    """One request through scope_guard. A redirect is returned as it is when follow is False."""
    scope_guard.require(url)
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    try:
        r = opener.open(req, timeout=20)
    except urllib.error.HTTPError as e:
        r = e
    text = r.read().decode("utf-8", "replace")
    hdrs = {}
    for k in r.headers.keys():
        hdrs[k] = ", ".join(r.headers.get_all(k))
    return Resp(r.status if hasattr(r, "status") else r.code, hdrs, text)


def _items(resp):
    data = resp.json()
    return data if isinstance(data, list) else None


def probe_sqli(http, base):
    item = base + "/wp-admin/admin-ajax.php?action=lab_item&id="
    plain = _items(http("GET", item + "1"))
    true_case = _items(http("GET", item + urllib.parse.quote("1 AND 1=1")))
    false_case = _items(http("GET", item + urllib.parse.quote("1 AND 1=2")))
    boolean = bool(plain) and true_case == plain and false_case == []
    union = _items(http("GET", item + urllib.parse.quote("0 UNION SELECT 1,CONCAT('lab:',user_login),3 FROM wp_users")))
    leaked = [r for r in (union or []) if isinstance(r, dict) and str(r.get("name", "")).startswith("lab:")]
    if boolean or leaked:
        why = []
        if boolean:
            why.append("AND 1=1 gave the same row as id=1 and AND 1=2 gave none")
        if leaked:
            why.append("a UNION SELECT returned user names: " + ", ".join(sorted(r["name"][4:] for r in leaked)))
        return True, "; ".join(why)
    return False, "the id is read as a number: injected text returned no extra rows"


def probe_reflected_xss(http, base):
    r = http("GET", base + "/search/?q=" + urllib.parse.quote(XSS_REFLECTED))
    if XSS_REFLECTED in r.body:
        return True, "the script tag came back unescaped in the page"
    if urllib.parse.quote(XSS_REFLECTED) in r.body or "&lt;script&gt;" in r.body:
        return False, "the term came back escaped"
    return False, "the term was not written back as code"


def _nonce(html):
    m = re.search(r'name="_wpnonce"\s+value="([^"]+)"', html) or re.search(r'value="([^"]+)"[^>]*name="_wpnonce"', html)
    return m.group(1) if m else None


def probe_stored_xss(http, base):
    page = http("GET", base + "/guestbook/")
    form = {"action": "lab_sign", "author": "probe", "body": XSS_STORED}
    nonce = _nonce(page.body)
    if nonce:
        form["_wpnonce"] = nonce
    http("POST", base + "/wp-admin/admin-post.php", data=form)
    shown = http("GET", base + "/guestbook/")
    if XSS_STORED in shown.body:
        return True, "the posted tag is on the guestbook page for every visitor"
    return False, "the posted tag does not appear as markup"


def probe_guestbook_csrf(http, base):
    marker = "lab-csrf-probe-line"
    http("POST", base + "/wp-admin/admin-post.php", data={"action": "lab_sign", "author": "probe", "body": marker})
    if marker in http("GET", base + "/guestbook/").body:
        return True, "a post with no nonce and no referrer was stored"
    return False, "a post with no nonce was refused"


def probe_option_write(http, base):
    r = http("POST", base + "/wp-admin/admin-ajax.php", data={"action": "lab_set", "key": "lab_probe_marker", "value": "written-by-a-visitor"})
    data = r.json()
    if r.status == 200 and isinstance(data, dict) and data.get("saved") == "lab_probe_marker":
        return True, "an anonymous request saved the option lab_probe_marker"
    return False, "the route answered HTTP %s and saved nothing" % r.status


def probe_rest_members(http, base):
    r = http("GET", base + "/wp-json/lab/v1/members")
    data = r.json()
    if r.status == 200 and isinstance(data, list) and data and "email" in data[0]:
        return True, "HTTP 200 with %d users and their email addresses" % len(data)
    return False, "HTTP %s without user data" % r.status


def probe_user_enum_rest(http, base):
    r = http("GET", base + "/wp-json/wp/v2/users")
    data = r.json()
    if r.status == 200 and isinstance(data, list) and data and "slug" in data[0]:
        return True, "HTTP 200 listing " + ", ".join(sorted(u["slug"] for u in data))
    return False, "HTTP %s without a user list" % r.status


def probe_user_enum_author(http, base):
    r = http("GET", base + "/?author=1", follow=False)
    loc = r.headers.get("location", "")
    if r.status in (301, 302) and "/author/" in loc:
        return True, "?author=1 redirects to " + loc
    return False, "?author=1 gives HTTP %s and no author address" % r.status


def probe_xmlrpc(http, base):
    xml = "<?xml version='1.0'?><methodCall><methodName>system.listMethods</methodName><params></params></methodCall>"
    r = http("POST", base + "/xmlrpc.php", data=xml.encode(), headers={"Content-Type": "text/xml"})
    if r.status == 200 and "wp.getUsersBlogs" in r.body:
        return True, "system.listMethods answered with the method list"
    return False, "HTTP %s and no method list" % r.status


def _login(http, base, user, password):
    r = http("POST", base + "/wp-login.php", data={"log": user, "pwd": password, "wp-submit": "Log In", "testcookie": "1"},
             headers={"Cookie": "wordpress_test_cookie=WP%20Cookie%20check"}, follow=False)
    return r


def probe_weak_password(http, base, passwords, user="admin"):
    for i, pw in enumerate(passwords, 1):
        r = _login(http, base, user, pw)
        if r.status in (301, 302) and "wordpress_logged_in" in r.headers.get("set-cookie", ""):
            return True, "logged in as %s with word %d of %d in the list" % (user, i, len(passwords))
    return False, "none of %d common passwords worked for %s" % (len(passwords), user)


def probe_no_lockout(http, base, user="lab-probe-nobody", tries=7):
    # The probe user does not exist, so the real administrator is not locked out by the test itself (the lockout counts the address, not the name).
    blocked = False
    for i in range(tries):
        r = _login(http, base, user, "wrong-%d" % i)
        if "too many" in r.body.lower():
            blocked = True
    if blocked:
        return False, "a lockout message appeared within %d failed logins" % tries
    return True, "%d failed logins in a row and none was blocked" % tries


def run_all(http, base, passwords):
    results = {}
    results["SQLI"] = probe_sqli(http, base)
    results["XSS-REFLECTED"] = probe_reflected_xss(http, base)
    results["XSS-STORED"] = probe_stored_xss(http, base)
    results["GUESTBOOK-CSRF"] = probe_guestbook_csrf(http, base)
    results["OPTION-WRITE"] = probe_option_write(http, base)
    results["REST-MEMBERS"] = probe_rest_members(http, base)
    results["USER-ENUM-REST"] = probe_user_enum_rest(http, base)
    results["USER-ENUM-AUTHOR"] = probe_user_enum_author(http, base)
    results["XMLRPC"] = probe_xmlrpc(http, base)
    results["WEAK-PASSWORD"] = probe_weak_password(http, base, passwords)
    results["NO-LOCKOUT"] = probe_no_lockout(http, base)
    return results


def render(results):
    lines = []
    for fid in ORDER:
        vuln, why = results[fid]
        title, sev, owasp = FINDINGS[fid]
        lines.append("%-17s %-10s %-8s %s | %s" % (fid, "VULNERABLE" if vuln else "not found", sev, title, why))
    n = sum(1 for v, _ in results.values() if v)
    lines.append("%d of %d findings present" % (n, len(ORDER)))
    return "\n".join(lines)


def verdict(results, expect):
    """0 when the run matches what was expected: every finding present before the fix, none after it."""
    n = sum(1 for v, _ in results.values() if v)
    if expect == "vulnerable":
        return 0 if n == len(ORDER) else 1
    if expect == "fixed":
        return 0 if n == 0 else 1
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--expect", choices=["vulnerable", "fixed"])
    ap.add_argument("--json")
    ap.add_argument("--passwords", default=None)
    a = ap.parse_args()
    pw_file = a.passwords or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wordlists", "passwords.txt")
    passwords = [w.strip() for w in open(pw_file, encoding="utf-8") if w.strip()]
    scope_guard.require(a.base)
    results = run_all(real_http, a.base.rstrip("/"), passwords)
    print(render(results))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({k: {"vulnerable": v[0], "evidence": v[1]} for k, v in results.items()}, f, indent=2)
    return verdict(results, a.expect)


if __name__ == "__main__":
    sys.exit(main())