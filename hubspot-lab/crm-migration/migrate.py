#!/usr/bin/env python3
"""Clean a messy legacy contact export and load it into HubSpot through the CRM API.

Steps: read the CSV, clean every row (names, email, phone), drop rows that cannot be loaded and say why,
collapse duplicate emails into one record, make sure the custom properties exist, upsert in batches of 100
keyed on email, then read the records back and compare. It is a dry run unless --apply is given.

Standard library only. The base URL is a parameter so the tests can point it at a stand-in server.
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.hubapi.com"
BATCH = 100
CUSTOM_PROPERTIES = [
    {"name": "legacy_id", "label": "Legacy ID", "type": "string", "fieldType": "text"},
    {"name": "migration_batch", "label": "Migration batch", "type": "string", "fieldType": "text"},
]
LIFECYCLE = {"lead": "lead", "customer": "customer", "prospect": "salesqualifiedlead", "mql": "marketingqualifiedlead", "sql": "salesqualifiedlead", "": "lead"}
EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}$")


def clean_name(value):
    value = re.sub(r"\s+", " ", (value or "").strip())
    return " ".join("-".join(p.capitalize() for p in w.split("-")) if w.isupper() or w.islower() else w for w in value.split(" "))


def clean_email(value):
    value = (value or "").strip().lower().replace("mailto:", "")
    return value if EMAIL_RE.match(value) else None


def clean_phone(value, default_country="63"):
    """Digits only; a leading 0 is a national number (Philippines by default); 10 digits starting with 9 are a mobile without its 0."""
    raw = (value or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if raw.startswith("+"):
        out = digits
    elif digits.startswith("00"):
        out = digits[2:]
    elif digits.startswith("0"):
        out = default_country + digits[1:]
    elif len(digits) == 10 and digits.startswith("9"):
        out = default_country + digits
    else:
        out = digits
    return "+" + out if 8 <= len(out) <= 15 else ""


def clean_row(row, batch):
    """Return (record, None) or (None, reason)."""
    email = clean_email(row.get("email"))
    if not email:
        return None, "no valid email"
    first, last = clean_name(row.get("first_name")), clean_name(row.get("last_name"))
    if not first and not last and row.get("full_name"):
        parts = clean_name(row["full_name"]).split(" ", 1)
        first, last = parts[0], (parts[1] if len(parts) > 1 else "")
    stage = LIFECYCLE.get((row.get("status") or "").strip().lower(), "lead")
    props = {
        "email": email,
        "firstname": first,
        "lastname": last,
        "phone": clean_phone(row.get("phone")),
        "company": re.sub(r"\s+", " ", (row.get("company") or "").strip()),
        "lifecyclestage": stage,
        "legacy_id": (row.get("legacy_id") or "").strip(),
        "migration_batch": batch,
    }
    return {"email": email, "properties": {k: v for k, v in props.items() if v != ""}}, None


def completeness(record):
    return sum(1 for k, v in record["properties"].items() if k not in ("email", "migration_batch", "lifecyclestage") and v)


def merge_duplicates(records):
    """One record per email. The fuller record wins, a tie goes to the later row; blanks are filled from the other; the dropped legacy ids are kept in order."""
    by_email, dropped = {}, []
    for rec in records:
        cur = by_email.get(rec["email"])
        if cur is None:
            by_email[rec["email"]] = rec
            continue
        winner, loser = (rec, cur) if completeness(rec) >= completeness(cur) else (cur, rec)
        for k, v in loser["properties"].items():
            winner["properties"].setdefault(k, v)
        if loser["properties"].get("legacy_id"):
            dropped.append(loser["properties"]["legacy_id"])
        by_email[rec["email"]] = winner
    return list(by_email.values()), dropped


def load_rows(path, batch):
    cleaned, rejected = [], []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for n, row in enumerate(csv.DictReader(fh), start=2):
            rec, why = clean_row(row, batch)
            if rec:
                cleaned.append(rec)
            else:
                rejected.append({"line": n, "legacy_id": (row.get("legacy_id") or "").strip(), "reason": why})
    return cleaned, rejected


class Hub:
    def __init__(self, token, base=API):
        self.token, self.base = token, base.rstrip("/")

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as err:
            raw = err.read().decode()
            try:
                return err.code, json.loads(raw)
            except ValueError:
                return err.code, {"message": raw}

    def ensure_properties(self):
        made = []
        for prop in CUSTOM_PROPERTIES:
            status, _ = self.call("GET", "/crm/v3/properties/contacts/" + prop["name"])
            if status == 200:
                continue
            status, body = self.call("POST", "/crm/v3/properties/contacts", dict(prop, groupName="contactinformation"))
            if status not in (200, 201):
                raise RuntimeError("could not create property %s: %s %s" % (prop["name"], status, body))
            made.append(prop["name"])
        return made

    def upsert(self, records):
        inputs = [{"id": r["email"], "idProperty": "email", "properties": r["properties"]} for r in records]
        created = updated = 0
        failures = []
        for i in range(0, len(inputs), BATCH):
            chunk = inputs[i:i + BATCH]
            status, body = self.call("POST", "/crm/v3/objects/contacts/batch/upsert", {"inputs": chunk})
            if status not in (200, 201, 207):
                failures.append({"batch_start": i, "status": status, "message": str(body)[:200]})
                continue
            for item in body.get("results", []):
                if item.get("new"):
                    created += 1
                else:
                    updated += 1
            for err in body.get("errors", []):
                failures.append({"batch_start": i, "status": err.get("status"), "message": str(err.get("message"))[:200]})
        return {"created": created, "updated": updated, "failures": failures}

    def read_back(self, emails):
        """Look every email up again and return the properties HubSpot holds."""
        found = {}
        for i in range(0, len(emails), BATCH):
            chunk = emails[i:i + BATCH]
            status, body = self.call("POST", "/crm/v3/objects/contacts/batch/read", {
                "idProperty": "email", "inputs": [{"id": e} for e in chunk],
                "properties": ["email", "firstname", "lastname", "phone", "company", "lifecyclestage", "legacy_id", "migration_batch"]})
            if status not in (200, 207):
                raise RuntimeError("read back failed: %s %s" % (status, body))
            for item in body.get("results", []):
                props = item.get("properties", {})
                found[(props.get("email") or "").lower()] = props
        return found


def verify(records, found):
    missing = [r["email"] for r in records if r["email"] not in found]
    wrong = []
    for r in records:
        held = found.get(r["email"])
        if not held:
            continue
        for key in ("firstname", "lastname", "phone", "company", "lifecyclestage", "legacy_id", "migration_batch"):
            want = r["properties"].get(key)
            if want and (held.get(key) or "") != want:
                wrong.append({"email": r["email"], "property": key, "sent": want, "held": held.get(key)})
    return {"missing": missing, "wrong_values": wrong}


def token_from_key(key, base=API):
    """A HubSpot personal access key is exchanged for a short lived access token (the same call the HubSpot CLI makes)."""
    req = urllib.request.Request(base + "/localdevauth/v1/auth/refresh", method="POST",
                                 data=json.dumps({"encodedOAuthRefreshToken": key}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())["oauthAccessToken"]


def run(csv_path, token, batch, apply, base=API):
    cleaned, rejected = load_rows(csv_path, batch)
    records, merged_away = merge_duplicates(cleaned)
    report = {"rows_in_file": len(cleaned) + len(rejected), "rejected": rejected, "valid_rows": len(cleaned),
              "duplicates_merged": len(cleaned) - len(records), "merged_away_legacy_ids": merged_away,
              "records_to_load": len(records), "applied": False}
    if not apply:
        return report
    hub = Hub(token, base)
    report["properties_created"] = hub.ensure_properties()
    report["upsert"] = hub.upsert(records)
    report["check"] = verify(records, hub.read_back([r["email"] for r in records]))
    report["applied"] = True
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv")
    ap.add_argument("--batch", default="legacy-2026-12", help="value written to migration_batch")
    ap.add_argument("--apply", action="store_true", help="write to HubSpot (default is a dry run)")
    ap.add_argument("--out", help="write the report as JSON here")
    args = ap.parse_args(argv)
    token = ""
    if args.apply:
        token = os.environ.get("HUBSPOT_ACCESS_TOKEN") or os.environ.get("HUBSPOT_SERVICE_KEY") or token_from_key(os.environ["HUBSPOT_PERSONAL_ACCESS_KEY"])
    report = run(args.csv, token, args.batch, args.apply)
    text = json.dumps(report, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print(text)
    if report["applied"] and (report["upsert"]["failures"] or report["check"]["missing"] or report["check"]["wrong_values"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
