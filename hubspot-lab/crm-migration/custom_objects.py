#!/usr/bin/env python3
"""Set up a custom object, "Treatment plan", in HubSpot and put sample plans in it, each linked to a migrated contact.

Idempotent: a schema found by its name is kept, a missing property is added, and a plan found by its name is not made twice.
Standard library only. It reuses the small HTTP client in migrate.py, so the tests can point it at a stand-in server.
"""
import argparse
import json
import os
import sys

import migrate

SCHEMA = {
    "name": "treatment_plan",
    "labels": {"singular": "Treatment plan", "plural": "Treatment plans"},
    "primaryDisplayProperty": "plan_name",
    "requiredProperties": ["plan_name"],
    "searchableProperties": ["plan_name"],
    "associatedObjects": ["CONTACT"],
    "properties": [
        {"name": "plan_name", "label": "Plan name", "type": "string", "fieldType": "text"},
        {"name": "sessions_planned", "label": "Sessions planned", "type": "number", "fieldType": "number"},
    ],
}
# Added to the schema after it exists, so a schema made by an earlier run is brought up to date and not remade.
EXTRA_PROPERTIES = [
    {"name": "plan_status", "label": "Plan status", "type": "enumeration", "fieldType": "select", "groupName": "treatment_plan_information",
     "options": [{"label": "Draft", "value": "draft", "displayOrder": 0}, {"label": "Active", "value": "active", "displayOrder": 1},
                 {"label": "Paused", "value": "paused", "displayOrder": 2}, {"label": "Completed", "value": "completed", "displayOrder": 3}]},
    {"name": "start_date", "label": "Start date", "type": "date", "fieldType": "date", "groupName": "treatment_plan_information"},
]
SAMPLE_PLANS = [
    ("Ana Reyes, knee rehab, 8 sessions", "ana.reyes@example.com", {"sessions_planned": "8", "plan_status": "active", "start_date": "2026-12-14"}),
    ("Ben Santos, shoulder, 6 sessions", "ben.santos@example.com", {"sessions_planned": "6", "plan_status": "draft", "start_date": "2026-12-21"}),
    ("Carla Dela Cruz, lower back, 10 sessions", "carla.delacruz@example.com", {"sessions_planned": "10", "plan_status": "paused", "start_date": "2026-11-30"}),
    ("Ian Cruz, ankle, 4 sessions", "ian.cruz@example.com", {"sessions_planned": "4", "plan_status": "completed", "start_date": "2026-11-02"}),
]


def ensure_schema(hub):
    """Return (objectTypeId, created, properties_added)."""
    status, body = hub.call("GET", "/crm/v3/schemas")
    if status != 200:
        raise RuntimeError("could not list schemas: %s %s" % (status, body))
    schema = next((s for s in body.get("results", []) if s["name"] == SCHEMA["name"]), None)
    created = schema is None
    if created:
        status, schema = hub.call("POST", "/crm/v3/schemas", SCHEMA)
        if status not in (200, 201):
            raise RuntimeError("could not create the schema: %s %s" % (status, schema))
    type_id = schema["objectTypeId"]
    have = {p["name"] for p in schema.get("properties", [])}
    added = []
    for prop in EXTRA_PROPERTIES:
        if prop["name"] in have:
            continue
        status, resp = hub.call("POST", "/crm/v3/properties/" + type_id, prop)
        if status not in (200, 201):
            raise RuntimeError("could not add property %s: %s %s" % (prop["name"], status, resp))
        added.append(prop["name"])
    return type_id, created, added


def contact_id(hub, email):
    status, body = hub.call("GET", "/crm/v3/objects/contacts/%s?idProperty=email" % email)
    return body["id"] if status == 200 else None


def make_plans(hub, type_id):
    made, skipped, unlinked = [], [], []
    for name, email, props in SAMPLE_PLANS:
        status, found = hub.call("POST", "/crm/v3/objects/%s/search" % type_id,
                                 {"filterGroups": [{"filters": [{"propertyName": "plan_name", "operator": "EQ", "value": name}]}], "limit": 1})
        if status == 200 and found.get("total", 0) > 0:
            skipped.append(name)
            continue
        status, rec = hub.call("POST", "/crm/v3/objects/" + type_id, {"properties": dict(props, plan_name=name)})
        if status not in (200, 201):
            raise RuntimeError("could not create plan %r: %s %s" % (name, status, rec))
        cid = contact_id(hub, email)
        if cid:
            status, resp = hub.call("PUT", "/crm/v4/objects/%s/%s/associations/default/contacts/%s" % (type_id, rec["id"], cid))
            if status not in (200, 201):
                raise RuntimeError("could not link plan %r to %s: %s %s" % (name, email, status, resp))
        else:
            unlinked.append(name)
        made.append(name)
    return {"created": made, "already_there": skipped, "no_contact_found": unlinked}


def run(token, base=migrate.API):
    hub = migrate.Hub(token, base)
    type_id, created, added = ensure_schema(hub)
    return {"object_type_id": type_id, "schema_created": created, "properties_added": added, "plans": make_plans(hub, type_id)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    token = os.environ.get("HUBSPOT_ACCESS_TOKEN") or os.environ["HUBSPOT_SERVICE_KEY"]
    report = run(token)
    text = json.dumps(report, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
