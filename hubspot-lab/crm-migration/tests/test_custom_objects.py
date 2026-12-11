"""Offline tests for custom_objects.py. A stand-in server plays the HubSpot schemas, properties, search, objects and associations endpoints."""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import custom_objects  # noqa: E402


class StandIn(BaseHTTPRequestHandler):
    schemas = []
    records = []
    links = []

    def log_message(self, *a):
        pass

    def _send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length).decode()) if length else {}

    def do_GET(self):
        parts = self.path.split("?")[0].strip("/").split("/")
        if parts == ["crm", "v3", "schemas"]:
            return self._send(200, {"results": self.schemas})
        if parts[:4] == ["crm", "v3", "objects", "contacts"]:
            return self._send(200, {"id": "c-" + parts[4]})
        self._send(404, {})

    def do_POST(self):
        body = self._body()
        parts = self.path.strip("/").split("/")
        if parts == ["crm", "v3", "schemas"]:
            made = dict(body, objectTypeId="2-1", properties=[dict(p) for p in body["properties"]])
            self.schemas.append(made)
            return self._send(201, made)
        if parts[:3] == ["crm", "v3", "properties"]:
            self.schemas[0]["properties"].append(body)
            return self._send(201, body)
        if parts[:3] == ["crm", "v3", "objects"] and parts[-1] == "search":
            value = body["filterGroups"][0]["filters"][0]["value"]
            return self._send(200, {"total": len([r for r in self.records if r["properties"]["plan_name"] == value])})
        if parts[:3] == ["crm", "v3", "objects"]:
            if "plan_name" not in body["properties"]:
                return self._send(400, {"message": "plan_name is required"})
            self.records.append(dict(body, id="r-%d" % len(self.records)))
            return self._send(201, {"id": "r-%d" % (len(self.records) - 1)})
        self._send(404, {})

    def do_PUT(self):
        parts = self.path.strip("/").split("/")
        if parts[:3] == ["crm", "v4", "objects"] and parts[5] == "associations" and parts[6] == "default":
            self.links.append((parts[3], parts[7], parts[8]))
            return self._send(200, {})
        self._send(404, {})


class Server:
    def __enter__(self):
        StandIn.schemas, StandIn.records, StandIn.links = [], [], []
        self.httpd = HTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return "http://127.0.0.1:%d" % self.httpd.server_port

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()


class CustomObjects(unittest.TestCase):
    def test_first_run_makes_the_schema_the_extra_properties_and_linked_plans(self):
        with Server() as base:
            report = custom_objects.run("test-token", base)
            self.assertTrue(report["schema_created"])
            self.assertEqual(report["properties_added"], ["plan_status", "start_date"])
            self.assertEqual(len(report["plans"]["created"]), 4)
            self.assertEqual(len(StandIn.links), 4)
            self.assertTrue(all(link[0] == "2-1" and link[1] == "contacts" for link in StandIn.links))

    def test_a_second_run_changes_nothing(self):
        with Server() as base:
            custom_objects.run("test-token", base)
            report = custom_objects.run("test-token", base)
            self.assertFalse(report["schema_created"])
            self.assertEqual(report["properties_added"], [])
            self.assertEqual(report["plans"]["created"], [])
            self.assertEqual(len(StandIn.records), 4)
            self.assertEqual(len(StandIn.links), 4)

    def test_an_older_schema_with_only_the_first_two_properties_is_brought_up_to_date(self):
        with Server() as base:
            StandIn.schemas.append({"name": "treatment_plan", "objectTypeId": "2-1", "properties": [{"name": "plan_name"}, {"name": "sessions_planned"}]})
            report = custom_objects.run("test-token", base)
            self.assertFalse(report["schema_created"])
            self.assertEqual(report["properties_added"], ["plan_status", "start_date"])

    def test_every_sample_plan_has_the_fields_the_record_views_filter_on(self):
        for name, email, props in custom_objects.SAMPLE_PLANS:
            self.assertEqual(set(props), {"sessions_planned", "plan_status", "start_date"}, name)
            self.assertIn(props["plan_status"], [o["value"] for o in custom_objects.EXTRA_PROPERTIES[0]["options"]])


if __name__ == "__main__":
    unittest.main()
