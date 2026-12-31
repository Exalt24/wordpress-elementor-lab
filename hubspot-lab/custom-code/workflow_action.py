"""The code pasted into a HubSpot "Custom code" workflow action (Python): tidy a contact's phone and name.

HubSpot runs the action as a function named main. Its input fields arrive in event["inputFields"] under the keys set in the action
(email, phone, firstname, lastname) and it returns {"outputFields": {...}}, which later workflow steps can read as data tokens.

The action editor holds one file, so the cleaning rules from crm-migration/migrate.py are copied in here instead of imported.
crm-migration/tests/test_custom_code.py runs both versions over the same inputs, so the copy cannot drift.
"""
import re

EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}$")


def clean_name(value):
    value = re.sub(r"\s+", " ", (value or "").strip())
    return " ".join("-".join(p.capitalize() for p in w.split("-")) if w.isupper() or w.islower() else w for w in value.split(" "))


def clean_email(value):
    value = (value or "").strip().lower().replace("mailto:", "")
    return value if EMAIL_RE.match(value) else None


def clean_phone(value, default_country="63"):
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


def main(event):
    fields = event.get("inputFields", {})
    email = clean_email(fields.get("email"))
    phone = clean_phone(fields.get("phone"))
    needs_review = []
    if not email:
        needs_review.append("email")
    if fields.get("phone") and not phone:
        needs_review.append("phone")
    return {"outputFields": {
        "clean_phone": phone,
        "clean_firstname": clean_name(fields.get("firstname")),
        "clean_lastname": clean_name(fields.get("lastname")),
        "needs_review": ",".join(needs_review),
    }}
