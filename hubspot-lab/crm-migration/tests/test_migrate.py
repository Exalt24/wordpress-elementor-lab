"""Offline tests for migrate.py. A stand-in server plays the part of the HubSpot CRM API, so nothing here touches the network."""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import migrate  # noqa: E402

CSV = os.path.join(HERE, "..", "data", "legacy_contacts.csv")


class StandIn(BaseHTTPRequestHandler):
    store = {}
    props = set()
    calls = []
    drop_phone = False

    def log_message(self, *a):
        pass

    def _send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        name = self.path.rsplit("/", 1)[-1]
        self.calls.append(("GET", self.path))
        self._send(200 if name in self.props else 404, {"name": name})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode())
        self.calls.append(("POST", self.path))
        if self.headers.get("Authorization") != "Bearer test-token":
            return self._send(401, {"message": "bad token"})
        if self.path == "/crm/v3/properties/contacts":
            self.props.add(body["name"])
            return self._send(201, body)
        if self.path == "/crm/v3/objects/contacts/batch/upsert":
            assert len(body["inputs"]) <= migrate.BATCH
            out = []
            for item in body["inputs"]:
                new = item["id"] not in self.store
                props = dict(item["properties"])
                if self.drop_phone:
                    props.pop("phone", None)
                self.store[item["id"]] = dict(self.store.get(item["id"], {}), **props)
                out.append({"id": item["id"], "new": new})
            return self._send(201, {"results": out})
        if self.path == "/crm/v3/objects/contacts/batch/read":
            res = [{"properties": self.store[i["id"]]} for i in body["inputs"] if i["id"] in self.store]
            return self._send(200, {"results": res})
        self._send(404, {})


class Server:
    def __enter__(self):
        StandIn.store, StandIn.props, StandIn.calls, StandIn.drop_phone = {}, set(), [], False
        self.httpd = HTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return "http://127.0.0.1:%d" % self.httpd.server_port

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()


class Cleaning(unittest.TestCase):
    def test_email(self):
        self.assertEqual(migrate.clean_email(" Ana.Reyes@Example.com "), "ana.reyes@example.com")
        self.assertEqual(migrate.clean_email("mailto:fay.uy@example.com"), "fay.uy@example.com")
        self.assertIsNone(migrate.clean_email("dan.lim@example"))
        self.assertIsNone(migrate.clean_email("a@b.com;c@d.com"))
        self.assertIsNone(migrate.clean_email(""))

    def test_phone(self):
        self.assertEqual(migrate.clean_phone("0917 555 0101"), "+639175550101")
        self.assertEqual(migrate.clean_phone("+63 918 555 0102"), "+639185550102")
        self.assertEqual(migrate.clean_phone("9175550105"), "+639175550105")
        self.assertEqual(migrate.clean_phone("00639175550109"), "+639175550109")
        self.assertEqual(migrate.clean_phone("12"), "")
        self.assertEqual(migrate.clean_phone(""), "")

    def test_name(self):
        self.assertEqual(migrate.clean_name("ANA"), "Ana")
        self.assertEqual(migrate.clean_name("Carla  dela Cruz"), "Carla Dela Cruz")
        self.assertEqual(migrate.clean_name("SANTOS-CHECK"), "Santos-Check")
        self.assertEqual(migrate.clean_name("Jean-luc"), "Jean-luc")

    def test_full_name_is_split_when_first_and_last_are_empty(self):
        rec, _ = migrate.clean_row({"full_name": "Carla  dela Cruz", "email": "c@example.com"}, "b")
        self.assertEqual((rec["properties"]["firstname"], rec["properties"]["lastname"]), ("Carla", "Dela Cruz"))

    def test_lifecycle_defaults_to_lead(self):
        rec, _ = migrate.clean_row({"email": "c@example.com", "status": ""}, "b")
        self.assertEqual(rec["properties"]["lifecyclestage"], "lead")
        rec, _ = migrate.clean_row({"email": "c@example.com", "status": "prospect"}, "b")
        self.assertEqual(rec["properties"]["lifecyclestage"], "salesqualifiedlead")


class Dedupe(unittest.TestCase):
    def test_fuller_record_wins_and_blanks_are_filled(self):
        a = {"email": "x@example.com", "properties": {"email": "x@example.com", "firstname": "X", "legacy_id": "1"}}
        b = {"email": "x@example.com", "properties": {"email": "x@example.com", "firstname": "X", "company": "Co", "phone": "+639175550101", "legacy_id": "2"}}
        merged, dropped = migrate.merge_duplicates([a, b])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["properties"]["legacy_id"], "2")
        self.assertEqual(dropped, ["1"])

    def test_the_sample_file(self):
        cleaned, rejected = migrate.load_rows(CSV, "t")
        records, dropped = migrate.merge_duplicates(cleaned)
        self.assertEqual(len(cleaned) + len(rejected), 14)
        self.assertEqual({r["legacy_id"] for r in rejected}, {"L-1004", "L-1008", "L-1013"})
        self.assertEqual(len(records), 9)
        self.assertEqual(sorted(dropped), ["L-1005", "L-1010"])
        self.assertEqual(len({r["email"] for r in records}), len(records))


class Loading(unittest.TestCase):
    def test_dry_run_makes_no_call(self):
        with Server() as base:
            report = migrate.run(CSV, "test-token", "t", apply=False, base=base)
            self.assertEqual(StandIn.calls, [])
        self.assertFalse(report["applied"])
        self.assertEqual(report["records_to_load"], 9)

    def test_apply_creates_properties_loads_and_reads_back(self):
        with Server() as base:
            report = migrate.run(CSV, "test-token", "t", apply=True, base=base)
        self.assertEqual(sorted(report["properties_created"]), ["legacy_id", "migration_batch"])
        self.assertEqual(report["upsert"]["created"], 9)
        self.assertEqual(report["check"], {"missing": [], "wrong_values": []})

    def test_a_second_run_updates_and_creates_nothing_new(self):
        with Server() as base:
            migrate.run(CSV, "test-token", "t", apply=True, base=base)
            report = migrate.run(CSV, "test-token", "t", apply=True, base=base)
        self.assertEqual((report["upsert"]["created"], report["upsert"]["updated"]), (0, 9))
        self.assertEqual(report["properties_created"], [])

    def test_the_read_back_catches_a_value_that_did_not_land(self):
        with Server() as base:
            StandIn.drop_phone = True
            report = migrate.run(CSV, "test-token", "t", apply=True, base=base)
        self.assertTrue(report["check"]["wrong_values"])

    def test_a_bad_token_is_reported_not_swallowed(self):
        with Server() as base:
            with self.assertRaises(RuntimeError):
                migrate.run(CSV, "wrong", "t", apply=True, base=base)

    def test_batches_stay_under_the_limit(self):
        recs = [{"email": "u%d@example.com" % i, "properties": {"email": "u%d@example.com" % i}} for i in range(250)]
        with Server() as base:
            hub = migrate.Hub("test-token", base)
            out = hub.upsert(recs)
            self.assertEqual(out["created"], 250)
            self.assertEqual(sum(1 for c in StandIn.calls if c[1].endswith("batch/upsert")), 3)


if __name__ == "__main__":
    unittest.main(verbosity=1)
