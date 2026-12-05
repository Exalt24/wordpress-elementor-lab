# LIFESPAN: permanent
"""Checks a set of ad, email and banner copy against channel limits and against the shop's own facts.

    python marketing-lab/scripts/copy_check.py [copy.json] [facts.json]

Every field has a character limit (Google Search ads: headline 30, description 90; Meta feed: headline 40, description 30, primary text 125 as
the length shown before the "See more" cut; email: subject 50, preheader 90; banner lines for the 1200 by 628 graphic). Every peso amount in the
copy must be a price, the flat rate or the free shipping line in facts.json, every percentage must belong to a coupon that exists, every code must
be a known code, and a Google headline carries no exclamation mark (an editorial rule of Google Ads). Each ad set needs its call to action.

Standard library only; `problems(copy, facts)` returns a list of strings and is what the tests call.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))

LIMITS = {
    ("google_search_ad", "headlines"): 30,
    ("google_search_ad", "descriptions"): 90,
    ("meta_feed", "primary_text"): 125,
    ("meta_feed", "headline"): 40,
    ("meta_feed", "description"): 30,
    ("email", "subject"): 50,
    ("email", "preheader"): 90,
    ("banner", "headline"): 28,
    ("banner", "sub"): 52,
    ("banner", "price_line"): 40,
    ("banner", "offer"): 30,
    ("banner", "cta"): 14,
}
COUNTS = {("google_search_ad", "headlines"): (3, 15), ("google_search_ad", "descriptions"): (2, 4)}
CTA_FIELDS = [("meta_feed", "cta"), ("email", "cta"), ("banner", "cta")]
CTA_VERBS = ("shop", "order", "buy", "get", "try")


def texts(copy):
    """Yield (channel, field, index, text) for every string in the copy."""
    for channel, fields in copy.items():
        for field, value in fields.items():
            items = value if isinstance(value, list) else [value]
            for i, t in enumerate(items):
                yield channel, field, i, t


def known_amounts(facts):
    out = set(facts["prices"].values())
    out.add(facts["flat_rate"])
    out.add(facts["free_shipping_from"])
    return out


def problems(copy, facts):
    found = []
    amounts = known_amounts(facts)
    percents = set(facts["coupons"].values())
    codes = set(facts["coupons"])
    for channel, field, i, t in texts(copy):
        where = "%s.%s[%d]" % (channel, field, i)
        limit = LIMITS.get((channel, field))
        if limit and len(t) > limit:
            found.append("%s is %d characters, the limit is %d" % (where, len(t), limit))
        t = t[:2000]
        for m in re.finditer(r"PHP\s?(\d[\d,]{0,11})", t):
            n = int(m.group(1).replace(",", ""))
            if n not in amounts:
                found.append("%s names PHP %d, which is not a price or a shipping figure of the shop" % (where, n))
        for m in re.finditer(r"(\d{1,3})\s?(?:%|percent)", t):
            if int(m.group(1)) not in percents:
                found.append("%s promises %s percent, and no coupon gives that" % (where, m.group(1)))
        for m in re.finditer(r"\b[A-Z]{4,20}\d{1,4}\b", t):
            if m.group(0) not in codes:
                found.append("%s names the code %s, which the shop does not have" % (where, m.group(0)))
        if channel == "google_search_ad" and "!" in t:
            found.append("%s has an exclamation mark, which Google Ads refuses in a headline or description" % where)
    for (channel, field), (low, high) in COUNTS.items():
        n = len(copy.get(channel, {}).get(field, []))
        if not low <= n <= high:
            found.append("%s.%s has %d entries, Google takes %d to %d" % (channel, field, n, low, high))
    heads = [h.lower() for h in copy.get("google_search_ad", {}).get("headlines", [])]
    if len(set(heads)) != len(heads):
        found.append("google_search_ad.headlines repeats a headline")
    for channel, field in CTA_FIELDS:
        cta = copy.get(channel, {}).get(field, "")
        if not cta.lower().startswith(CTA_VERBS):
            found.append("%s.%s %r does not open with an action word (%s)" % (channel, field, cta, ", ".join(CTA_VERBS)))
    return found


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    copy = load(argv[0] if argv else os.path.join(ROOT, "copy.json"))
    facts = load(argv[1] if len(argv) > 1 else os.path.join(ROOT, "facts.json"))
    found = problems(copy, facts)
    total = sum(1 for _ in texts(copy))
    for p in found:
        print("FAIL  " + p)
    print("%d fields checked, %d problems" % (total, len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
