# LIFESPAN: permanent
"""Counts what each tool reported, from the saved outputs in security-lab/docs/outputs.

   python security-lab/scripts/summarise_scan.py before after

One line per tool and run, so the report's numbers are read from the files and never typed. Standard library only.
"""
import json
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "outputs")


def wpscan(text):
    """From WPScan's JSON: findings it lists, outdated plugins, users, and whether any vulnerability data came back."""
    d = json.loads(text)
    plugins = {k: v for k, v in d.get("plugins", {}).items() if k != "*"}
    return {
        "interesting": len(d.get("interesting_findings", [])),
        "plugins": len(plugins),
        "outdated_plugins": sorted(k for k, v in plugins.items() if v.get("outdated")),
        "users": sorted(d.get("users", {})),
        "vulnerabilities_listed": sum(len(v.get("vulnerabilities", [])) for v in plugins.values()),
        "no_api_token": "error" in (d.get("vuln_api") or {}),
    }


def wpscan_passwords(text):
    out = []
    for line in text.splitlines():
        line = line[:300]
        if line.startswith(" | Username: ") and ", Password: " in line:
            out.append(line[len(" | Username: "):].split(", Password: ")[0])
    return {"valid_logins": out}


def sqlmap(text):
    lines = [l[:300] for l in text.splitlines()]
    return {
        "injectable_parameters": sum(1 for l in lines if l.startswith("Parameter: ")),
        "techniques": sum(1 for l in lines if l.strip().startswith("Type: ")),
        "rows_dumped": sum(int(l.split("[")[1].split(" ")[0]) for l in lines if l.startswith("[") and l.rstrip().endswith(" entries]") and l.split("[")[1].split(" ")[0].isdigit()),
    }


def nikto(text):
    for line in text.splitlines():
        line = line[:300]
        if " items reported" in line or " item reported" in line:
            head = line.split(" item")[0].split()[-1]
            if head.isdigit():
                return {"items": int(head)}
    return {"items": 0}


def wapiti(text):
    found = {}
    for line in text.splitlines():
        line = line[:300].rstrip()
        name, sep, n = line.rpartition(" :")
        if sep and n.strip().isdigit() and int(n) and name.strip() not in ("Internal Server Error", "Resource consumption", "Crawled pages"):
            found[name.strip()] = int(n)
    return {"vulnerabilities": found, "total": sum(found.values())}


def zap(text):
    d = json.loads(text)
    by_risk = {"High": 0, "Medium": 0, "Low": 0, "Informational": 0}
    names = []
    for site in d.get("site", []):
        for a in site.get("alerts", []):
            risk = a.get("riskdesc", "").split(" ")[0]
            if risk in by_risk:
                by_risk[risk] += 1
            names.append(a.get("name", ""))
    return {"alerts": sum(by_risk.values()), "by_risk": by_risk, "names": sorted(set(names))}


RUNS = (("WPScan", "%s_wpscan.json", wpscan), ("WPScan passwords", "%s_wpscan_passwords.txt", wpscan_passwords), ("sqlmap", "%s_sqlmap.txt", sqlmap),
        ("nikto", "%s_nikto.txt", nikto), ("wapiti", "%s_wapiti.txt", wapiti), ("ZAP baseline", "zap_baseline_%s.json", zap),
        ("ZAP search page", "zap_search_%s.json", zap), ("ZAP item route", "zap_item_%s.json", zap))


def summarise(tag, out=OUT):
    rows = []
    for label, pattern, parser in RUNS:
        path = os.path.join(out, pattern % tag)
        rows.append((label, parser(open(path, encoding="utf-8", errors="replace").read()) if os.path.exists(path) else None))
    return rows


def main(tags):
    for tag in tags:
        print("== " + tag)
        for label, result in summarise(tag):
            print("%-17s %s" % (label, json.dumps(result, sort_keys=True) if result is not None else "(no output saved)"))


if __name__ == "__main__":
    main(sys.argv[1:] or ["before", "after"])
