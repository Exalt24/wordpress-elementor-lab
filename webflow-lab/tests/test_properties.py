"""Seeded random runs over the two parts that remember things: the sync across runs and the duplicate check.

    python webflow-lab/tests/test_properties.py

The sync worlds vary together: items added, edited, dropped from the file and added back, look-alike slugs with equal
names, dates written two ways, publish on and off, small pages, and a request that fails before or after it took effect.
"""
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))

import webhook_receiver as receiver          # noqa: E402
from fake_webflow import SITE_ID, ApiError, FakeWebflow          # noqa: E402
from webflow_client import Client, WebflowError, same_value          # noqa: E402

SPEC = {"displayName": "Workshops", "singularName": "Workshop", "slug": "workshops",
        "fields": [{"displayName": "Price", "type": "Number"}, {"displayName": "Starts On", "type": "DateTime"}]}
SLUGS = ["class-1", "class-10", "class-11", "glaze", "glaze-2", "wheel", "wheel-b"]
DATES = [("2027-01-16T10:00:00.000Z", "2027-01-16T10:00:00+00:00"), ("2027-02-04T18:30:00.000Z", "2027-02-04T18:30:00+00:00")]


class SyncWorlds(unittest.TestCase):
    def test_random_worlds(self):
        fake = FakeWebflow()
        server = fake.serve()
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = Client(fake.token, base="http://127.0.0.1:%d/v2" % server.server_address[1], sleep=lambda s: None)
        for seed in range(30):
            with self.subTest(seed=seed):
                self.world(random.Random(seed), fake, client)

    def world(self, rng, fake, client):
        fake.collections.clear()
        fake.items.clear()
        fake.live.clear()
        fake.max_page = rng.choice([1, 2, 3, 100])
        wanted = {}
        for step in range(10):
            for _ in range(rng.randint(1, 3)):
                self.change_file(rng, wanted)
            items = list(wanted.values())
            rng.shuffle(items)
            publish = rng.random() < 0.5
            fake.fail_next = []
            if rng.random() < 0.6:
                status = rng.choice([500, 429])
                fault = ApiError(status, "injected", "injected", {"Retry-After": "0"}, after=status == 500 and rng.random() < 0.6)
                fake.fail_next = [None] * rng.randint(0, 9) + [fault]
            before = {r["fieldData"]["slug"]: dict(r["fieldData"]) for rows in fake.items.values() for r in rows}
            try:
                self.run_sync(client, items, publish)
            except WebflowError:
                fake.fail_next = []
                self.run_sync(client, items, publish)          # running it again is the whole recovery
            fake.fail_next = []
            self.check(fake, wanted, before, publish, step)
            writes = sum(1 for method, _ in fake.log if method != "GET")
            self.run_sync(client, items, publish)
            self.assertEqual(sum(1 for method, _ in fake.log if method != "GET"), writes, "a repeat run wrote something")

    def change_file(self, rng, wanted):
        action = rng.choice(["add", "add", "edit", "edit", "drop", "respell"])
        if action == "add" or not wanted:
            slug = rng.choice(SLUGS)
            wanted.setdefault(slug, {"name": rng.choice(["Evening class", "Weekend class"]), "slug": slug,
                                     "price": rng.randint(20, 25), "starts-on": rng.choice(DATES)[0]})
            return
        slug = rng.choice(sorted(wanted))
        if action == "drop":
            del wanted[slug]
        elif action == "edit":
            wanted[slug] = dict(wanted[slug], price=rng.randint(20, 40))
        else:
            current = wanted[slug]["starts-on"]
            pair = next(p for p in DATES if current in p)
            wanted[slug] = dict(wanted[slug], **{"starts-on": pair[1] if current == pair[0] else pair[0]})

    def run_sync(self, client, items, publish):
        cid, _ = client.ensure_collection(SITE_ID, SPEC)
        client.upsert_items(cid, items, publish=publish)

    def check(self, fake, wanted, before, publish, step):
        rows = [r for rows_ in fake.items.values() for r in rows_]
        slugs = [r["fieldData"]["slug"] for r in rows]
        self.assertEqual(len(slugs), len(set(slugs)), "duplicate item at step %d" % step)
        self.assertLessEqual(set(before), set(slugs), "an item disappeared")
        by_slug = {r["fieldData"]["slug"]: r for r in rows}
        for slug, item in wanted.items():
            row = by_slug[slug]
            for key, value in item.items():
                self.assertTrue(same_value(row["fieldData"][key], value), "%s.%s differs at step %d" % (slug, key, step))
            if publish:
                live = fake.live.get(row["id"])
                self.assertIsNotNone(live, "%s was not published at step %d" % (slug, step))
                for key, value in item.items():
                    self.assertTrue(same_value(live[key], value), "live %s.%s is stale at step %d" % (slug, key, step))
        for slug, data in before.items():
            if slug not in wanted:
                self.assertEqual(by_slug[slug]["fieldData"], data, "an item outside the file was changed")


class DeliveryWorlds(unittest.TestCase):
    def test_random_deliveries(self):
        tmp = tempfile.mkdtemp(prefix="wf-prop-")
        self.addCleanup(shutil.rmtree, tmp, True)
        for seed in range(40):
            with self.subTest(seed=seed):
                self.world(random.Random(seed), receiver.Store(os.path.join(tmp, "%d.db" % seed)))

    def world(self, rng, store):
        now, secret, should_hold, stored = 1_800_000_000_000, "k", set(), 0
        for _ in range(40):
            sid = rng.choice(["s1", "s10", "s11", "s2", None])
            data = {"Email": rng.choice(["sam@example.com", "kim@example.com"])}          # equal content, different people
            payload = {"data": data}
            if sid:
                payload["id"] = sid
            body = json.dumps({"triggerType": "form_submission", "payload": payload}).encode()
            kind = rng.choice(["good", "good", "good", "forged", "tampered", "stale", "future"])
            stamp = now + {"stale": -rng.randint(300_001, 900_000), "future": rng.randint(300_001, 900_000)}.get(kind, rng.randint(-300_000, 300_000))
            signature = receiver.sign("not-the-key" if kind == "forged" else secret, stamp, body)
            if kind == "tampered":
                body = body.replace(b"example.com", b"example.net")
            status, result = receiver.handle({"x-webflow-timestamp": str(stamp), "x-webflow-signature": signature}, body, secret, store, now)
            if kind == "good":
                key = sid or body
                self.assertEqual((status, result), (200, "duplicate" if key in should_hold else "stored"))
                should_hold.add(key)
                stored += result == "stored"
            else:
                self.assertEqual(status, 401, kind)
            now += rng.randint(0, 60_000)
        self.assertEqual((len(store.rows()), stored), (len(should_hold), len(should_hold)))


if __name__ == "__main__":
    unittest.main(verbosity=1)
