#!/usr/bin/env python
"""The weekly A/B report in numbers, read from the D1 database: visitors, leads and conversion rate per landing page version.

Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID. Run from anywhere:
    python funnel-lab/scripts/report.py [--days 7] [--source NAME] [--exclude NAME]
A winner is named only when a two-proportion z test gives p below 0.05 with at least 100 visitors on each version."""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
MIN_VISITORS = 100


def verdict(visits, leads):
    """visits and leads are {'a': n, 'b': n}. Returns (rates, p value or None, sentence)."""
    rates = {v: (leads[v] / visits[v] if visits[v] else 0.0) for v in "ab"}
    if min(visits.values()) < MIN_VISITORS:
        return rates, None, f"No winner yet: each version needs at least {MIN_VISITORS} visitors."
    if any(leads[v] > visits[v] for v in "ab"):
        return rates, None, "No winner: a version has more leads than visitors, so check the data."
    pooled = (leads["a"] + leads["b"]) / (visits["a"] + visits["b"])
    error = math.sqrt(pooled * (1 - pooled) * (1 / visits["a"] + 1 / visits["b"]))
    if not error:
        return rates, None, "No winner: both versions converted the same."
    p = math.erfc(abs(rates["a"] - rates["b"]) / error / math.sqrt(2))
    if p >= 0.05:
        return rates, p, f"No winner yet: the difference could be chance (p = {p:.3f})."
    return rates, p, f"Version {'A' if rates['a'] > rates['b'] else 'B'} won (p = {p:.3f})."


def query(sql):
    npx = shutil.which("npx") or "npx"
    run = subprocess.run([npx, "--yes", "wrangler@4", "d1", "execute", "tidewell-funnel", "--remote", "--json", "--command", sql],
                         cwd=LAB, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if run.returncode:
        sys.exit(f"wrangler failed:\n{(run.stderr or run.stdout)[-800:]}")
    return json.loads(run.stdout[run.stdout.index("["):])[0]["results"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--source", help="only this utm_source")
    parser.add_argument("--exclude", help="leave this utm_source out")
    args = parser.parse_args()
    where = f"created_at >= datetime('now', '-{args.days} days')"
    for value, operator in ((args.source, "="), (args.exclude, "!=")):
        if value:
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", value):
                sys.exit("a source name holds letters, digits, dot, dash and underscore only")
            where += f" AND utm_source {operator} '{value}'"
    counts = {}
    for table in ("visits", "leads"):
        rows = {row["variant"]: row["n"] for row in query(f"SELECT variant, COUNT(*) AS n FROM {table} WHERE {where} GROUP BY variant")}
        counts[table] = {v: rows.get(v, 0) for v in "ab"}
    rates, _, sentence = verdict(counts["visits"], counts["leads"])
    print(f"Last {args.days} days")
    for v in "ab":
        print(f"  Version {v.upper()}: {counts['visits'][v]} visitors, {counts['leads'][v]} leads, {rates[v]:.1%}")
    print(sentence)


if __name__ == "__main__":
    main()
