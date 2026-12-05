# LIFESPAN: permanent
"""Checks a domain's DNS zone: hygiene rules on one name server, and an answer by answer comparison of an old and a new name server.

    python hosting-lab/scripts/dns_check.py rules   example.test 127.0.0.1:5300
    python hosting-lab/scripts/dns_check.py compare example.test 127.0.0.1:5300 127.0.0.1:5301

`rules` asks one server for the records a working site and mailbox need and refuses: a missing or doubled SPF record, an SPF that does not end in
-all or ~all, a missing DMARC policy, a DKIM key record without a key, an MX target that has no address, a www or shop name that does not lead to an
address, and a CNAME at the apex of the domain. `compare` asks both servers the same questions and names every record that differs, which is the
check to run before moving a domain's name servers: the switch is safe when the new server already answers exactly like the old one.

`dnspython` is needed to talk to a server; the rule functions take a `query(name, rtype) -> list of strings` and are what the tests call.
"""
import sys

DKIM_SELECTOR = "sel1"
COMPARED = [("", "A"), ("", "NS"), ("", "MX"), ("", "TXT"), ("www", "CNAME"), ("shop", "CNAME"), ("mail", "A"), (DKIM_SELECTOR + "._domainkey", "TXT"), ("_dmarc", "TXT")]


def fqdn(domain, label):
    return domain if not label else label + "." + domain


def txt_values(query, name):
    return [v.replace('" "', "").strip('"') for v in query(name, "TXT")]


def leads_to_address(query, name, depth=0):
    """True when the name has an address, following a CNAME up to five steps."""
    if query(name, "A") or query(name, "AAAA"):
        return True
    if depth >= 5:
        return False
    return any(leads_to_address(query, target.rstrip("."), depth + 1) for target in query(name, "CNAME"))


def rule_problems(domain, query):
    found = []
    spf = [v for v in txt_values(query, domain) if v.startswith("v=spf1")]
    if not spf:
        found.append("no SPF record at %s" % domain)
    elif len(spf) > 1:
        found.append("%d SPF records at %s, a receiver reads none of them" % (len(spf), domain))
    elif not spf[0].endswith(("-all", "~all")):
        found.append("the SPF record %r does not end in -all or ~all" % spf[0])
    dmarc = [v for v in txt_values(query, fqdn(domain, "_dmarc")) if v.startswith("v=DMARC1")]
    if not dmarc:
        found.append("no DMARC record at _dmarc.%s" % domain)
    elif "p=" not in dmarc[0].replace(" ", ""):
        found.append("the DMARC record has no p= policy")
    dkim = [v for v in txt_values(query, fqdn(domain, DKIM_SELECTOR + "._domainkey")) if v.startswith("v=DKIM1")]
    if not dkim:
        found.append("no DKIM record at %s._domainkey.%s" % (DKIM_SELECTOR, domain))
    elif "p=" not in dkim[0] or dkim[0].rstrip().endswith("p="):
        found.append("the DKIM record has no key")
    mx = query(domain, "MX")
    if not mx:
        found.append("no MX record at %s" % domain)
    for rec in mx:
        target = rec.split()[-1].rstrip(".")
        if not leads_to_address(query, target):
            found.append("the MX target %s has no address" % target)
    for label in ("www", "shop"):
        name = fqdn(domain, label)
        if not leads_to_address(query, name):
            found.append("%s does not lead to an address" % name)
    if query(domain, "CNAME"):
        found.append("%s has a CNAME at the apex, which cannot sit beside its NS and MX records" % domain)
    return found


def compare_problems(domain, old_query, new_query):
    found = []
    for label, rtype in COMPARED:
        name = fqdn(domain, label)
        old, new = sorted(old_query(name, rtype)), sorted(new_query(name, rtype))
        if old != new:
            found.append("%s %s: old answers %s, new answers %s" % (name, rtype, old or "nothing", new or "nothing"))
    return found


def server_query(address):
    import dns.exception
    import dns.resolver
    host, _, port = address.rpartition(":")
    resolver = dns.resolver.Resolver(configure=False)
    resolver.nameservers = [host]
    resolver.port = int(port)
    resolver.lifetime = 4

    def query(name, rtype):
        try:
            answer = resolver.resolve(name, rtype, raise_on_no_answer=False)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoNameservers, dns.exception.Timeout):
            return []
        return sorted(r.to_text() for r in answer) if answer.rrset else []

    return query


def main(argv):
    if len(argv) < 3 or argv[0] not in ("rules", "compare") or (argv[0] == "compare" and len(argv) < 4):
        print(__doc__)
        return 2
    domain = argv[1]
    if argv[0] == "rules":
        found = rule_problems(domain, server_query(argv[2]))
        checked = "rules"
    else:
        found = compare_problems(domain, server_query(argv[2]), server_query(argv[3]))
        checked = "%d record sets compared" % len(COMPARED)
    for p in found:
        print("FAIL  " + p)
    print("%s: %d problems" % (checked, len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
