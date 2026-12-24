"""Offline tests: the client and the receiver run over real HTTP on loopback against fake_webflow.py.

    python webflow-lab/tests/test_webflow.py
"""
import contextlib
import http.client
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))

import webhook_receiver as receiver          # noqa: E402
from fake_webflow import SITE_ID, ApiError, FakeWebflow, deliver          # noqa: E402
from webflow_client import Client, WebflowError, main, same_value          # noqa: E402

with open(os.path.join(HERE, "..", "sample_data.json"), encoding="utf-8") as _fh:
    DATA = json.load(_fh)

SECRET = "test-signing-key"
NOW = 1_800_000_000_000


def start(test, server):
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return "http://127.0.0.1:%d" % server.server_address[1]


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeWebflow()
        self.base = start(self, self.fake.serve()) + "/v2"
        self.waits = []
        self.client = Client(self.fake.token, base=self.base, sleep=self.waits.append)

    def sync(self, items=None, publish=False):
        cid, changes = self.client.ensure_collection(SITE_ID, DATA["collection"])
        return cid, changes, self.client.upsert_items(cid, items or DATA["items"], publish=publish)

    def writes(self):
        return [entry for entry in self.fake.log if entry[0] != "GET"]

    def test_first_run_creates_and_second_run_changes_nothing(self):
        cid, changes, first = self.sync()
        self.assertEqual((first["created"], first["updated"], changes), (3, 0, ["created collection workshops"]))
        before = len(self.writes())
        again, changes, second = self.sync()
        self.assertEqual((again, changes, second["created"], second["updated"], second["unchanged"]), (cid, [], 0, 0, 3))
        self.assertEqual(len(self.writes()), before)
        self.assertEqual(len(self.fake.items[cid]), 3)

    def test_an_edit_updates_that_item_only(self):
        cid, _, _ = self.sync()
        items = [dict(i) for i in DATA["items"]]
        items[1]["price"] = 40
        _, _, out = self.sync(items)
        self.assertEqual((out["created"], out["updated"], out["unchanged"]), (0, 1, 2))
        self.assertEqual([r["fieldData"]["price"] for r in self.fake.items[cid]], [48, 40, 22])

    def test_a_reformatted_date_is_not_a_change(self):
        self.sync()
        items = [dict(i, **{"starts-on": i["starts-on"].replace(":00.000Z", ":00+00:00")}) for i in DATA["items"]]
        self.assertEqual(self.sync(items)[2]["updated"], 0)
        self.assertFalse(same_value("2027-01-16T10:00:00.000Z", "2027-01-16T11:00:00.000Z"))

    def test_items_are_found_on_later_pages(self):
        self.fake.max_page = 2
        self.sync()
        self.assertEqual(self.sync()[2]["created"], 0)

    def test_more_than_a_hundred_items_go_in_batches(self):
        many = [{"name": "Class %d" % n, "slug": "class-%d" % n} for n in range(230)]
        self.assertEqual(self.sync(many, publish=True)[2]["published"], 230)
        self.assertEqual(sum(1 for m, p in self.fake.log if p.endswith("/items/insert")), 3)
        self.assertEqual(self.sync(many)[2]["unchanged"], 230)

    def test_publish_covers_new_changed_and_never_published_items(self):
        cid, _, out = self.sync()
        self.assertEqual(out["published"], 0)
        self.assertEqual(self.sync(publish=True)[2]["published"], 3)          # left as drafts by the first run
        self.assertEqual(self.sync(publish=True)[2]["published"], 0)
        items = [dict(i) for i in DATA["items"]]
        items[0]["summary"] = "New text."
        self.assertEqual(self.sync(items, publish=True)[2]["published"], 1)
        self.assertTrue(all(r["lastPublished"] for r in self.fake.items[cid]))

    def test_a_repeated_slug_in_the_data_is_refused_before_any_write(self):
        cid, _ = self.client.ensure_collection(SITE_ID, DATA["collection"])
        before = len(self.writes())
        with self.assertRaises(ValueError):
            self.client.upsert_items(cid, [DATA["items"][0], DATA["items"][0]])
        self.assertEqual(len(self.writes()), before)

    def test_a_missing_field_is_added_and_a_changed_type_is_refused(self):
        smaller = dict(DATA["collection"], fields=DATA["collection"]["fields"][:1])
        self.client.ensure_collection(SITE_ID, smaller)
        _, changes = self.client.ensure_collection(SITE_ID, DATA["collection"])
        self.assertEqual(changes, ["added field price", "added field starts-on"])
        retyped = dict(DATA["collection"], fields=[{"displayName": "Price", "type": "PlainText"}])
        with self.assertRaises(ValueError):
            self.client.ensure_collection(SITE_ID, retyped)

    def test_a_collection_created_between_list_and_create_is_reused(self):
        cid, _ = self.client.ensure_collection(SITE_ID, DATA["collection"])
        real, first = self.client.request, []

        def racing(method, path, **kw):
            if method == "GET" and path.endswith("/collections") and not first:
                first.append(1)
                return {"collections": []}
            return real(method, path, **kw)

        self.client.request = racing
        self.assertEqual(self.client.ensure_collection(SITE_ID, DATA["collection"]), (cid, []))

    def test_429_waits_for_retry_after_and_tries_again(self):
        self.fake.fail_next = [ApiError(429, "too_many_requests", "slow down", {"Retry-After": "7"})]
        self.assertEqual(len(self.client.sites()), 1)
        self.assertEqual(self.waits, [7])

    def test_a_write_is_not_repeated_after_a_server_error(self):
        self.fake.fail_next = [ApiError(500, "internal_error", "boom")]
        with self.assertRaises(WebflowError):
            self.client.request("POST", "/sites/%s/webhooks" % SITE_ID, body={"triggerType": "form_submission", "url": "u"})
        self.assertEqual((len(self.fake.log), self.waits), (1, []))
        self.fake.fail_next = [ApiError(500, "internal_error", "boom")]
        self.assertEqual(len(self.client.sites()), 1)          # a read is repeated

    def test_a_bad_token_is_reported_without_printing_it(self):
        with self.assertRaises(WebflowError) as caught:
            Client("wrong-token-value", base=self.base).sites()
        self.assertEqual(caught.exception.status, 401)
        self.assertNotIn("wrong-token-value", str(caught.exception))

    def test_the_token_is_not_sent_over_plain_http_or_after_a_redirect(self):
        with self.assertRaises(ValueError):
            Client("t", base="http://api.example.com/v2")
        self.fake.fail_next = [ApiError(302, "moved", "moved", {"Location": self.base + "/sites"})]
        with self.assertRaises(WebflowError):
            self.client.sites()
        self.assertEqual(len(self.fake.log), 1)

    def test_the_command_line_runs_a_sync(self):
        os.environ["WEBFLOW_TOKEN"] = self.fake.token
        self.addCleanup(os.environ.pop, "WEBFLOW_TOKEN", None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--base", self.base, "sync", "--site", SITE_ID, "--data", os.path.join(HERE, "..", "sample_data.json")])
        self.assertEqual((code, json.loads(out.getvalue())["created"]), (0, 3))

    def test_the_command_line_saves_the_signing_key_without_printing_it(self):
        os.environ["WEBFLOW_TOKEN"] = self.fake.token
        self.addCleanup(os.environ.pop, "WEBFLOW_TOKEN", None)
        tmp = tempfile.mkdtemp(prefix="wf-key-")
        self.addCleanup(shutil.rmtree, tmp, True)
        key_file, out = os.path.join(tmp, "key"), io.StringIO()
        args = ["--base", self.base, "webhook", "--site", SITE_ID, "--url", "https://hooks.example.com/webflow", "--secret-file", key_file]
        with contextlib.redirect_stdout(out):
            self.assertEqual((main(args), main(args)), (0, 0))
        key = self.fake.webhooks[0]["secretKey"]
        with open(key_file, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), key)
        self.assertNotIn(key, out.getvalue())
        self.assertEqual(len(self.fake.webhooks), 1)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--base", self.base, "submissions", "--site", SITE_ID]), 0)
        self.assertEqual(json.loads(out.getvalue()), [])


class SignatureTests(unittest.TestCase):
    def setUp(self):
        self.body = b'{"triggerType":"form_submission","payload":{"data":{"Email":"sam@example.com"},"id":"abc"}}'
        self.good = receiver.sign(SECRET, NOW, self.body)

    def check(self, **changes):
        args = {"secret": SECRET, "timestamp": str(NOW), "signature": self.good, "body": self.body, "now_ms": NOW}
        args.update(changes)
        return receiver.verify(**args)

    def test_the_signature_is_hmac_sha256_of_timestamp_colon_body(self):
        # worked out separately with: openssl dgst -sha256 -hmac key, over the text 1700000000000:{}
        self.assertEqual(receiver.sign("key", 1700000000000, b"{}"), OPENSSL_VECTOR)

    def test_genuine_is_accepted_and_each_tampering_is_not(self):
        self.assertIsNone(self.check())
        self.assertEqual(self.check(body=self.body.replace(b"sam@", b"eve@")), "signature does not match")
        self.assertEqual(self.check(secret="another-key"), "signature does not match")
        self.assertEqual(self.check(timestamp=str(NOW + 1)), "signature does not match")
        self.assertEqual(self.check(signature="é" * 64), "signature does not match")
        self.assertEqual(self.check(signature=None), "signature headers are missing")
        self.assertEqual(self.check(timestamp="soon"), "timestamp is not a number")
        self.assertEqual(self.check(secret=""), "no signing secret is configured")

    def test_only_a_five_minute_window_is_accepted(self):
        self.assertIsNone(self.check(now_ms=NOW + 300_000))
        self.assertIsNone(self.check(now_ms=NOW - 300_000))
        self.assertIn("window", self.check(now_ms=NOW + 300_001))
        self.assertIn("window", self.check(now_ms=NOW - 300_001))


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wf-leads-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = receiver.Store(os.path.join(self.tmp, "leads.db"))
        server = receiver.make_server(SECRET, self.store, port=0)
        server.RequestHandlerClass.log_message = lambda *a: None
        self.url = start(self, server) + "/webflow"
        self.event = {"triggerType": "form_submission", "payload": {"name": "Workshop enquiry", "id": "sub-1",
                      "data": {"Name": "Sam Example", "Email": "sam@example.com", "Message": "Is there a Saturday class?"}}}

    def post(self, body, headers=None):
        stamp = int(time.time() * 1000)
        headers = headers if headers is not None else {"x-webflow-timestamp": str(stamp), "x-webflow-signature": receiver.sign(SECRET, stamp, body)}
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url, data=body, headers=headers, method="POST"), timeout=10) as r:
                return r.status, json.loads(r.read())["result"]
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())["result"]

    def test_stored_once_however_often_it_arrives(self):
        body = json.dumps(self.event).encode()
        self.assertEqual([self.post(body) for _ in range(3)], [(200, "stored"), (200, "duplicate"), (200, "duplicate")])
        self.assertEqual(len(self.store.rows()), 1)

    def test_deliveries_at_the_same_moment_store_one_row(self):
        body = json.dumps(self.event).encode()
        with ThreadPoolExecutor(8) as pool:
            results = [r for _, r in pool.map(lambda _: self.post(body), range(16))]
        self.assertEqual((results.count("stored"), len(self.store.rows())), (1, 1))

    def test_duplicates_are_still_known_after_a_restart(self):
        self.post(json.dumps(self.event).encode())
        self.assertFalse(receiver.Store(self.store.path).add("sub-1", self.event["payload"], NOW))

    def test_without_an_id_the_bytes_identify_the_submission(self):
        del self.event["payload"]["id"]
        body = json.dumps(self.event).encode()
        other = json.dumps(dict(self.event, payload=dict(self.event["payload"], data={"Email": "kim@example.com"}))).encode()
        self.assertEqual([self.post(body)[1], self.post(body)[1], self.post(other)[1]], ["stored", "duplicate", "stored"])

    def test_unsigned_and_forged_requests_store_nothing(self):
        body = json.dumps(self.event).encode()
        self.assertEqual(self.post(body, headers={})[0], 401)          # what a dashboard-made webhook would send
        stamp = str(int(time.time() * 1000))
        self.assertEqual(self.post(body, headers={"x-webflow-timestamp": stamp, "x-webflow-signature": "0" * 64})[0], 401)
        self.assertEqual(self.store.rows(), [])

    def test_signed_but_unusable_bodies(self):
        self.assertEqual(self.post(b"not json")[0], 400)
        self.assertEqual(self.post(b"[1]")[0], 400)
        self.assertEqual(self.post(b'{"triggerType":"form_submission","payload":{}}')[0], 400)
        self.assertEqual(self.post(b'{"triggerType":"site_publish","payload":{}}'), (200, "ignored"))
        self.assertEqual(self.store.rows(), [])

    def test_an_oversized_body_is_refused_from_its_length_alone(self):
        conn = http.client.HTTPConnection(self.url.split("/")[2], timeout=10)
        self.addCleanup(conn.close)
        conn.putrequest("POST", "/webflow")
        conn.putheader("Content-Length", str(receiver.MAX_BODY + 1))
        conn.endheaders()          # no body follows: a receiver that waits for it would time out here
        self.assertEqual(conn.getresponse().status, 413)

    def test_a_failed_write_answers_500_so_it_is_sent_again(self):
        real = self.store.add

        def broken(*args):
            raise receiver.sqlite3.OperationalError("disk is full")

        self.store.add = broken
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.post(json.dumps(self.event).encode())[0], 500)
        self.store.add = real
        self.assertEqual(self.post(json.dumps(self.event).encode()), (200, "stored"))

    def test_the_server_will_not_start_without_a_secret(self):
        with self.assertRaises(ValueError):
            receiver.make_server("", self.store, port=0)

    def test_register_submit_receive_and_read_back(self):
        fake = FakeWebflow()
        client = Client(fake.token, base=start(self, fake.serve()) + "/v2")
        hook, created = client.ensure_webhook(SITE_ID, self.url)
        self.assertEqual((created, client.ensure_webhook(SITE_ID, self.url)[1], len(fake.webhooks)), (True, False, 1))
        server = receiver.make_server(hook["secretKey"], self.store, port=0)
        server.RequestHandlerClass.log_message = lambda *a: None
        fake.webhooks[0]["url"] = start(self, server) + "/webflow"
        fake.max_page = 1
        sent = [fake.submit_form("Workshop enquiry", {"Email": "lead%d@example.com" % n}) for n in range(3)]
        self.assertEqual([codes for _, codes in sent], [[200]] * 3)
        read = client.submissions(SITE_ID)
        self.assertEqual([s["id"] for s in read], [sid for sid, _ in sent])
        self.assertEqual([r["data"] for r in self.store.rows()], [s["formResponse"] for s in read])
        old = int(time.time() * 1000) - 600_000
        self.assertEqual(deliver(fake.webhooks[0]["url"], hook["secretKey"], self.event, old), 401)


OPENSSL_VECTOR = "0dfa117a7f9b5b85bf38c66c3ec0954ee97b06cd056c5debb8d016740e6d419e"

if __name__ == "__main__":
    unittest.main(verbosity=1)
