# LIFESPAN: permanent
"""Offline tests for the DNS rules, the old and new name server comparison, and the certificate and redirect rules.   python hosting-lab/tests/test_hosting_lab.py"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import dns_check as dc  # noqa: E402
import tls_check as tc  # noqa: E402

FAILS = []
D = "example.test"


def check(name, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   got %r, want %r" % (got, want)))
    if not ok:
        FAILS.append(name)


ZONE = {
    (D, "A"): ["127.0.0.1"], (D, "NS"): ["ns1.example.test."], (D, "MX"): ["10 mail.example.test."],
    (D, "TXT"): ['"v=spf1 mx -all"'], ("www." + D, "CNAME"): ["example.test."], ("shop." + D, "CNAME"): ["www.example.test."],
    ("mail." + D, "A"): ["127.0.0.1"], ("sel1._domainkey." + D, "TXT"): ['"v=DKIM1; k=rsa; p=MIGfMA0GCSqGSIb3DQEBAQUA"'],
    ("_dmarc." + D, "TXT"): ['"v=DMARC1; p=quarantine; rua=mailto:dmarc@example.test"'],
}


def fake(zone, follow=True):
    """A resolver that follows a CNAME when an A record is asked, as a real name server does for names in its own zone (follow=False: it does not)."""
    def query(name, rtype, hops=0):
        name = name.rstrip(".")
        if (name, rtype) in zone:
            return list(zone[(name, rtype)])
        if follow and rtype in ("A", "AAAA") and (name, "CNAME") in zone and hops < 8:   # a real server gives up on a long chain
            return query(zone[(name, "CNAME")][0], rtype, hops + 1)
        return []
    return query


def with_zone(**changes):
    z = {k: list(v) for k, v in ZONE.items()}
    for key, value in changes.items():
        label, rtype = key.rsplit("__", 1)
        name = D if label == "apex" else label.replace("_dot_", ".") + "." + D
        if value is None:
            z.pop((name, rtype), None)
        else:
            z[(name, rtype)] = value
    return z


def problems(zone):
    return dc.rule_problems(D, fake(zone))


def has(zone, needle):
    return sum(1 for p in problems(zone) if needle in p)


check("a healthy zone has no problem", problems(ZONE), [])
check("no SPF record", has(with_zone(apex__TXT=['"hello"']), "no SPF"), 1)
check("two SPF records", has(with_zone(apex__TXT=['"v=spf1 mx -all"', '"v=spf1 a -all"']), "2 SPF"), 1)
check("an SPF that ends open", has(with_zone(apex__TXT=['"v=spf1 mx"']), "-all or ~all"), 1)
check("a soft fail SPF is accepted", has(with_zone(apex__TXT=['"v=spf1 mx ~all"']), "SPF"), 0)
check("a split TXT string is joined before it is read", has(with_zone(apex__TXT=['"v=spf1 mx -a" "ll"']), "SPF"), 0)
check("no DMARC record", has(with_zone(_dmarc__TXT=None), "no DMARC"), 1)
check("a DMARC record without a policy", has(with_zone(_dmarc__TXT=['"v=DMARC1; rua=mailto:a@example.test"']), "no p= policy"), 1)
check("no DKIM record", has(with_zone(sel1__domainkey__TXT=None), "no DKIM"), 0)
check("no DKIM record at the selector name", has({k: v for k, v in ZONE.items() if k[0] != "sel1._domainkey." + D}, "no DKIM"), 1)
check("a DKIM record with an empty key", has({**ZONE, ("sel1._domainkey." + D, "TXT"): ['"v=DKIM1; k=rsa; p="']}, "no key"), 1)
check("no MX record", has(with_zone(apex__MX=None), "no MX"), 1)
check("an MX target with no address", has(with_zone(mail__A=None), "has no address"), 1)
check("an MX target that is a CNAME to an address is followed", has({**{k: v for k, v in ZONE.items() if k != ("mail." + D, "A")}, ("mail." + D, "CNAME"): ["example.test."]}, "has no address"), 0)
check("www that leads nowhere", has(with_zone(www__CNAME=["gone.example.test."]), "www.example.test does not lead"), 1)
check("shop that leads nowhere", has(with_zone(shop__CNAME=None), "shop.example.test does not lead"), 1)
check("a CNAME chain is followed when the server does not follow it", dc.rule_problems(D, fake(ZONE, follow=False)), [])
check("a chain of CNAMEs that ends nowhere is refused when the server does not follow it", sum(1 for p in dc.rule_problems(D, fake(with_zone(www__CNAME=["gone.example.test."]), follow=False)) if "www.example.test does not lead" in p), 1)
check("a CNAME loop does not hang and is refused", has(with_zone(www__CNAME=["shop.example.test."], shop__CNAME=["www.example.test."]), "does not lead"), 2)
check("a CNAME at the apex", has(with_zone(apex__CNAME=["elsewhere.example.test."]), "CNAME at the apex"), 1)

# the old and new server comparison
check("two servers that answer alike", dc.compare_problems(D, fake(ZONE), fake(ZONE)), [])
check("answer order does not matter", dc.compare_problems(D, fake(with_zone(apex__TXT=['"a"', '"b"'])), fake(with_zone(apex__TXT=['"b"', '"a"']))), [])
check("a missing MX on the new server is named", [p.split(":")[0] for p in dc.compare_problems(D, fake(ZONE), fake(with_zone(apex__MX=None)))], ["example.test MX"])
check("a changed address is named", [p.split(":")[0] for p in dc.compare_problems(D, fake(ZONE), fake(with_zone(mail__A=["10.0.0.9"])))], ["mail.example.test A"])
check("a changed DMARC policy is named", [p.split(":")[0] for p in dc.compare_problems(D, fake(ZONE), fake(with_zone(_dmarc__TXT=['"v=DMARC1; p=none"'])))], ["_dmarc.example.test TXT"])
check("a record only the new server has is named", [p.split(":")[0] for p in dc.compare_problems(D, fake(with_zone(shop__CNAME=None)), fake(ZONE))], ["shop.example.test CNAME"])
check("every compared record is asked for", len(dc.COMPARED), 9)

# the certificate rules
NOW = 1_800_000_000
cert = {"subjectAltName": (("DNS", "www.example.test"), ("DNS", "shop.example.test")), "notAfter": time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(NOW + 30 * 86400))}
check("a valid certificate", tc.cert_problems(cert, "www.example.test", now=NOW), [])
check("a name that is not on the certificate", len(tc.cert_problems(cert, "blog.example.test", now=NOW)), 1)
check("a wildcard covers one label", tc.cert_problems(dict(cert, subjectAltName=(("DNS", "*.example.test"),)), "blog.example.test", now=NOW), [])
check("a wildcard does not cover two labels", len(tc.cert_problems(dict(cert, subjectAltName=(("DNS", "*.example.test"),)), "a.b.example.test", now=NOW)), 1)
check("a wildcard does not cover the bare domain", len(tc.cert_problems(dict(cert, subjectAltName=(("DNS", "*.example.test"),)), "example.test", now=NOW)), 1)
check("a wildcard against a one label host", len(tc.cert_problems(dict(cert, subjectAltName=(("DNS", "*.example.test"),)), "localhost", now=NOW)), 1)
check("an expired certificate", len(tc.cert_problems(dict(cert, notAfter=time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(NOW - 86400))), "www.example.test", now=NOW)), 1)
check("a certificate with 6 days left is under the 7 day floor", len(tc.cert_problems(dict(cert, notAfter=time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(NOW + 6 * 86400))), "www.example.test", now=NOW)), 1)
check("a certificate with exactly 7 days left meets the 7 day floor", tc.cert_problems(dict(cert, notAfter=time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(NOW + 7 * 86400))), "www.example.test", now=NOW), [])
check("a certificate with 8 days left passes the 7 day floor", tc.cert_problems(dict(cert, notAfter=time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(NOW + 8 * 86400))), "www.example.test", now=NOW), [])
check("a short floor can be set for a short lived authority", tc.cert_problems(dict(cert, notAfter=time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(NOW + 43200))), "www.example.test", now=NOW, min_days=0.1), [])

# the redirect rule
check("a permanent redirect to the same host over HTTPS", tc.redirect_problems(308, "https://www.example.test/", "www.example.test"), [])
check("a temporary redirect is accepted too", tc.redirect_problems(302, "https://www.example.test/x", "www.example.test"), [])
check("plain HTTP that answers 200 is refused", len(tc.redirect_problems(200, "", "www.example.test")), 1)
check("plain HTTP that answers 200 is refused even with a Location header", len(tc.redirect_problems(200, "https://www.example.test/", "www.example.test")), 1)
check("a redirect to another host is refused", len(tc.redirect_problems(308, "https://elsewhere.test/", "www.example.test")), 1)
check("a redirect to plain HTTP is refused", len(tc.redirect_problems(301, "http://www.example.test/", "www.example.test")), 1)

print("%d failed" % len(FAILS) if FAILS else "all pass")
sys.exit(1 if FAILS else 0)
