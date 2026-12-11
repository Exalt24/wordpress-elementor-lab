"""A HubSpot custom coded workflow action (Python): tidy a contact's phone and name, and flag a contact that cannot be loaded.

HubSpot runs a custom code action as a function named main that gets the enrolled record's input fields in event["inputFields"]
and returns {"outputFields": {...}}, which later workflow steps can read. This one reuses the cleaning rules from
crm-migration/migrate.py so a contact made by a form is cleaned the same way as one loaded from a file.

Written to HubSpot's documented action contract and tested here with events built by hand. It has not run inside a HubSpot
workflow: custom code actions need Operations Hub Professional, which the developer test portal does not include.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "crm-migration"))
import migrate  # noqa: E402


def main(event):
    fields = event.get("inputFields", {})
    email = migrate.clean_email(fields.get("email"))
    phone = migrate.clean_phone(fields.get("phone"))
    first = migrate.clean_name(fields.get("firstname"))
    last = migrate.clean_name(fields.get("lastname"))
    needs_review = []
    if not email:
        needs_review.append("email")
    if fields.get("phone") and not phone:
        needs_review.append("phone")
    return {"outputFields": {
        "clean_phone": phone,
        "clean_firstname": first,
        "clean_lastname": last,
        "needs_review": ",".join(needs_review),
    }}
