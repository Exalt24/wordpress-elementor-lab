"""Offline tests for webhook_receiver.py. Requests are signed by the test with the same recipe HubSpot documents."""
import http.client
import json
import os
import sys
import threading
import time
import unittest
from http.server import HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import webhook_receiver as wr  # noqa: E402

SECRET = "test-client-secret"
EVENTS = [{"eventId": 1, "subscriptionType": "contact.propertyChange", "objectId": 11, "propertyName": "lifecyclestage", "propertyValue": "customer"},
          {"eventId": 2, "subscriptionType": "contact.creation", "objectId": 12}]


class FakeHub:
    """One contact as HubSpot holds it, plus the writes made to it."""

    def __init__(self, properties, status=200):
        self.properties, self.status, self.writes, self.reads = properties, status, [], []

    def call(self, method, path, body=None):
        if method == "GET":
            self.reads.append(path)
            return self.status, {"properties": dict(self.properties)}
        self.writes.append((path, body["properties"]))
        self.properties.update(body["properties"])
        return 200, {}


class Server:
    def __init__(self, hub=None):
        self.hub = hub

    def __enter__(self):
        wr.Handler.secret, wr.Handler.public_base, wr.Handler.seen, wr.Handler.handled = SECRET, "", set(), []
        wr.Handler.hub = self.hub
        self.httpd = HTTPServer(("127.0.0.1", 0), wr.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_port
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()

    def post(self, events, secret=SECRET, ts=None, body=None):
        body = body if body is not None else json.dumps(events)
        ts = str(int(time.time() * 1000)) if ts is None else str(ts)
        uri = "http://127.0.0.1:%d/hooks" % self.port
        headers = {"Content-Type": "application/json", "X-HubSpot-Request-Timestamp": ts,
                   "X-HubSpot-Signature-v3": wr.sign(secret, "POST", uri, body, ts)}
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request("POST", "/hooks", body, headers)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode())


class Receiver(unittest.TestCase):
    def test_a_signed_batch_is_accepted_and_read(self):
        with Server() as s:
            code, out = s.post(EVENTS)
            self.assertEqual((code, out["received"]), (200, 2))
            self.assertEqual(wr.Handler.handled[0], ("contact.propertyChange", 11, "lifecyclestage", "customer"))

    def test_a_wrong_secret_is_refused_and_nothing_is_handled(self):
        with Server() as s:
            code, _ = s.post(EVENTS, secret="someone else")
            self.assertEqual(code, 401)
            self.assertEqual(wr.Handler.handled, [])

    def test_an_old_request_is_refused_even_with_a_valid_signature(self):
        with Server() as s:
            code, out = s.post(EVENTS, ts=int(time.time() * 1000) - 6 * 60 * 1000)
            self.assertEqual(code, 401)
            self.assertIn("five minutes", out["error"])

    def test_a_retried_batch_is_not_handled_twice(self):
        with Server() as s:
            s.post(EVENTS)
            code, out = s.post(EVENTS)
            self.assertEqual((code, out["received"]), (200, 0))
            self.assertEqual(len(wr.Handler.handled), 2)

    def test_a_new_contact_is_tidied_once_and_only_the_changed_fields_are_written(self):
        hub = FakeHub({"email": "maria@example.com", "firstname": "  MARIA  ", "lastname": "Santos", "phone": "0917 555 0147"})
        with Server(hub) as s:
            s.post(EVENTS)
            s.post(EVENTS)
        self.assertEqual(hub.writes, [("/crm/v3/objects/contacts/12", {"phone": "+639175550147", "firstname": "Maria"})])
        self.assertEqual(len(hub.reads), 1)  # the property change event and the retry do not tidy

    def test_the_generic_creation_event_for_a_contact_is_tidied_and_one_for_a_company_is_not(self):
        self.assertTrue(wr.is_new_contact({"subscriptionType": "object.creation", "objectTypeId": "0-1"}))
        self.assertFalse(wr.is_new_contact({"subscriptionType": "object.creation", "objectTypeId": "0-2"}))

    def test_a_phone_that_cannot_be_cleaned_is_left_as_typed(self):
        hub = FakeHub({"firstname": "Ana", "lastname": "Cruz", "phone": "12345"})
        self.assertEqual(wr.tidy(hub, 5), {})
        self.assertEqual(hub.writes, [])

    def test_a_failed_read_answers_500_and_the_retry_is_tidied(self):
        hub = FakeHub({"firstname": "ANA"}, status=429)
        with Server(hub) as s:
            code, _ = s.post(EVENTS[1:])
            self.assertEqual(code, 500)
            hub.status = 200
            code, out = s.post(EVENTS[1:])
        self.assertEqual((code, out["received"]), (200, 1))
        self.assertEqual(hub.writes, [("/crm/v3/objects/contacts/12", {"firstname": "Ana"})])

    def test_a_body_changed_after_signing_is_refused(self):
        ok, why = wr.check(SECRET, "POST", "http://x/hooks", "[1]", wr.sign(SECRET, "POST", "http://x/hooks", "[2]", "5"), "5", now_ms=5)
        self.assertFalse(ok)
        self.assertEqual(why, "signature does not match")

    def test_a_secret_that_is_not_a_uuid_is_warned_about_without_being_shown(self):
        why = wr.secret_warning("placeholder")
        self.assertIn("got 11 characters", why)
        self.assertNotIn("placeholder", why)
        self.assertEqual(wr.secret_warning("0f8fad5b-d9cb-469f-a165-70867728950e"), "")

    def test_missing_headers_are_refused(self):
        self.assertEqual(wr.check(SECRET, "POST", "u", "b", None, None), (False, "missing signature headers"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
