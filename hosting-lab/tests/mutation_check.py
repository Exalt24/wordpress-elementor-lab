# LIFESPAN: permanent
"""Deliberate breakage check for the hosting lab.   python hosting-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one rule in scripts/dns_check.py or scripts/tls_check.py at a time and runs the offline tests. A break
is caught only when a test goes red. The unbroken copy must pass first and each break must match exactly one place in its file.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
DC = "scripts/dns_check.py"
TC = "scripts/tls_check.py"
MUTANTS = [
    ("a missing SPF record is not reported", DC, "if not spf:", "if False:"),
    ("two SPF records are accepted", DC, "elif len(spf) > 1:", "elif False:"),
    ("an open SPF is accepted", DC, "elif not spf[0].endswith((\"-all\", \"~all\")):", "elif False:"),
    ("a soft fail SPF is refused", DC, "endswith((\"-all\", \"~all\"))", "endswith((\"-all\",))"),
    ("a split TXT string is no longer joined", DC, "v.replace('\" \"', \"\").strip('\"')", "v.strip('\"')"),
    ("a missing DMARC record is not reported", DC, "if not dmarc:", "if False:"),
    ("a DMARC record without a policy is accepted", DC, "elif \"p=\" not in dmarc[0].replace(\" \", \"\"):", "elif False:"),
    ("a missing DKIM record is not reported", DC, "if not dkim:", "if False:"),
    ("a DKIM record without a key is accepted", DC, "elif \"p=\" not in dkim[0] or dkim[0].rstrip().endswith(\"p=\"):", "elif False:"),
    ("a missing MX record is not reported", DC, "if not mx:", "if False:"),
    ("an MX target without an address is accepted", DC, "if not leads_to_address(query, target):", "if False:"),
    ("a CNAME is no longer followed", DC, "for target in query(name, \"CNAME\"))", "for target in [])"),
    ("the CNAME chain has no limit", DC, "if depth >= 5:", "if depth >= 5000:"),
    ("a CNAME at the apex is accepted", DC, "if query(domain, \"CNAME\"):", "if False:"),
    ("shop is not checked for an address", DC, "for label in (\"www\", \"shop\"):", "for label in (\"www\",):"),
    ("the comparison no longer sorts the answers", DC, "old, new = sorted(old_query(name, rtype)), sorted(new_query(name, rtype))", "old, new = old_query(name, rtype), new_query(name, rtype)"),
    ("the comparison never reports a difference", DC, "if old != new:", "if False:"),
    ("the MX set is no longer compared", DC, "(\"\", \"MX\"), ", ""),
    ("the DMARC record is no longer compared", DC, ", (\"_dmarc\", \"TXT\")]", "]"),
    ("a name missing from the certificate is accepted", TC, "if not any(n == host or", "if False and not any(n == host or"),
    ("a wildcard covers any depth", TC, "host.split(\".\", 1)[1] == n[2:]", "host.endswith(n[2:])"),
    ("a wildcard covers the bare domain", TC, "n.startswith(\"*.\") and \".\" in host", "n.startswith(\"*.\")"),
    ("the expiry floor is not applied", TC, "if left < min_days:", "if False:"),
    ("the expiry floor is exclusive of its own value", TC, "if left < min_days:", "if left <= min_days:"),
    ("a plain HTTP page that answers is accepted", TC, "if status not in (301, 302, 307, 308):", "if False:"),
    ("a redirect to any host is accepted", TC, "if not (location or \"\").startswith(\"https://\" + host):", "if False:"),
]


def run_tests(folder):
    r = subprocess.run([sys.executable, os.path.join(folder, "tests", "test_hosting_lab.py")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode == 0


def main():
    base = tempfile.mkdtemp(prefix="hostmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs", "out"))
        if not run_tests(clean):
            print("FAIL  the unbroken copy does not pass its own tests")
            return 1
        caught = 0
        for i, (name, rel, old, new) in enumerate(MUTANTS):
            folder = os.path.join(base, "m%d" % i)
            shutil.copytree(clean, folder)
            path = os.path.join(folder, rel)
            src = open(path, encoding="utf-8", newline="").read()
            if src.count(old) != 1:
                print("FAIL  %s: the text to break matches %d places, not 1" % (name, src.count(old)))
                return 1
            open(path, "w", encoding="utf-8", newline="").write(src.replace(old, new))
            red = not run_tests(folder)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
