#!/usr/bin/env python3
"""Set up a deal pipeline and a ticket pipeline in HubSpot, then put sample deals and tickets in them, linked to the migrated contacts.

Idempotent: a pipeline found by its label is left alone, and a deal or ticket found by its name is not made twice.
Standard library only. It reuses the small HTTP client in migrate.py, so the tests can point both at a stand-in server.
"""
import argparse
import json
import os
import sys

import migrate

DEAL_PIPELINE = {
    "label": "Physio referrals",
    "displayOrder": 0,
    "stages": [
        {"label": "Referral received", "displayOrder": 0, "metadata": {"probability": "0.1"}},
        {"label": "Assessment booked", "displayOrder": 1, "metadata": {"probability": "0.4"}},
        {"label": "Plan agreed", "displayOrder": 2, "metadata": {"probability": "0.8"}},
        {"label": "Treatment started", "displayOrder": 3, "metadata": {"probability": "1.0", "isClosed": "true"}},
        {"label": "Declined", "displayOrder": 4, "metadata": {"probability": "0.0", "isClosed": "true"}},
    ],
}
TICKET_PIPELINE = {
    "label": "Clinic support",
    "displayOrder": 0,
    "stages": [
        {"label": "New", "displayOrder": 0, "metadata": {"ticketState": "OPEN"}},
        {"label": "Waiting on patient", "displayOrder": 1, "metadata": {"ticketState": "OPEN"}},
        {"label": "Waiting on clinic", "displayOrder": 2, "metadata": {"ticketState": "OPEN"}},
        {"label": "Resolved", "displayOrder": 3, "metadata": {"ticketState": "CLOSED"}},
    ],
}
DEAL_TO_CONTACT = 3
TICKET_TO_CONTACT = 16
SAMPLE_DEALS = [("Ana Reyes, knee rehab", "ana.reyes@example.com", "Plan agreed"),
                ("Ben Santos, shoulder assessment", "ben.santos@example.com", "Assessment booked"),
                ("Carla Dela Cruz, back pain referral", "carla.delacruz@example.com", "Referral received")]
SAMPLE_TICKETS = [("Rebook missed assessment", "ana.reyes@example.com", "Waiting on patient"),
                  ("Invoice copy requested", "ian.cruz@example.com", "Waiting on clinic")]


def ensure_pipeline(hub, object_type, spec):
    """Return (pipeline_id, {stage label: stage id}, created)."""
    status, body = hub.call("GET", "/crm/v3/pipelines/" + object_type)
    if status != 200:
        raise RuntimeError("could not list %s pipelines: %s %s" % (object_type, status, body))
    for pipe in body.get("results", []):
        if pipe["label"] == spec["label"]:
            return pipe["id"], {s["label"]: s["id"] for s in pipe["stages"]}, False
    status, body = hub.call("POST", "/crm/v3/pipelines/" + object_type, spec)
    if status not in (200, 201):
        raise RuntimeError("could not create the %s pipeline: %s %s" % (object_type, status, body))
    return body["id"], {s["label"]: s["id"] for s in body["stages"]}, True


def contact_id(hub, email):
    status, body = hub.call("GET", "/crm/v3/objects/contacts/%s?idProperty=email" % email)
    return body["id"] if status == 200 else None


def exists(hub, object_type, prop, value):
    status, body = hub.call("POST", "/crm/v3/objects/%s/search" % object_type,
                            {"filterGroups": [{"filters": [{"propertyName": prop, "operator": "EQ", "value": value}]}], "limit": 1})
    return status == 200 and body.get("total", 0) > 0


PIPELINE_PROP = {"deals": "pipeline", "tickets": "hs_pipeline"}  # the two objects name the same field differently


def make_records(hub, object_type, name_prop, rows, pipeline_id, stages, stage_prop, assoc_type, extra=None):
    made, skipped, unlinked = [], [], []
    for name, email, stage in rows:
        if exists(hub, object_type, name_prop, name):
            skipped.append(name)
            continue
        cid = contact_id(hub, email)
        body = {"properties": dict({name_prop: name, PIPELINE_PROP[object_type]: pipeline_id, stage_prop: stages[stage]}, **(extra or {}))}
        if cid:
            body["associations"] = [{"to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": assoc_type}]}]
        else:
            unlinked.append(name)
        status, resp = hub.call("POST", "/crm/v3/objects/" + object_type, body)
        if status not in (200, 201):
            raise RuntimeError("could not create %s %r: %s %s" % (object_type, name, status, resp))
        made.append(name)
    return {"created": made, "already_there": skipped, "no_contact_found": unlinked}


def run(token, base=migrate.API):
    hub = migrate.Hub(token, base)
    deal_id, deal_stages, deal_new = ensure_pipeline(hub, "deals", DEAL_PIPELINE)
    ticket_id, ticket_stages, ticket_new = ensure_pipeline(hub, "tickets", TICKET_PIPELINE)
    deals = make_records(hub, "deals", "dealname", SAMPLE_DEALS, deal_id, deal_stages, "dealstage", DEAL_TO_CONTACT, {"amount": "4500"})
    tickets = make_records(hub, "tickets", "subject", SAMPLE_TICKETS, ticket_id, ticket_stages, "hs_pipeline_stage", TICKET_TO_CONTACT, {"hs_ticket_priority": "MEDIUM"})
    return {"deal_pipeline": {"id": deal_id, "created": deal_new, "stages": list(deal_stages)},
            "ticket_pipeline": {"id": ticket_id, "created": ticket_new, "stages": list(ticket_stages)},
            "deals": deals, "tickets": tickets}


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
