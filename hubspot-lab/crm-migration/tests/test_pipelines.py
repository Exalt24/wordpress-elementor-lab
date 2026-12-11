"""Offline tests for pipelines.py. A stand-in server plays the HubSpot pipelines, search and objects endpoints.

The stand-in refuses a deal that names its pipeline with the ticket field (hs_pipeline), the way the real API did on the first live run.
"""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import pipelines  # noqa: E402


class StandIn(BaseHTTPRequestHandler):
    pipes = {"deals": [], "tickets": []}
    objects = {"deals": [], "tickets": []}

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
        parts = self.path.split("?")[0].strip("/").split("/")
        if parts[:3] == ["crm", "v3", "pipelines"]:
            return self._send(200, {"results": self.pipes[parts[3]]})
        if parts[:4] == ["crm", "v3", "objects", "contacts"]:
            return self._send(200, {"id": "c-" + parts[4]})
        self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode())
        parts = self.path.split("/")
        if parts[3] == "pipelines":
            kind = parts[4]
            made = dict(body, id="p-" + kind, stages=[dict(s, id="s-%d" % i) for i, s in enumerate(body["stages"])])
            self.pipes[kind].append(made)
            return self._send(201, made)
        kind = parts[4]
        if len(parts) > 5 and parts[5] == "search":
            value = body["filterGroups"][0]["filters"][0]["value"]
            hits = [o for o in self.objects[kind] if value in o["properties"].values()]
            return self._send(200, {"total": len(hits)})
        props = body["properties"]
        wrong = "hs_pipeline" if kind == "deals" else "pipeline"
        if wrong in props:
            return self._send(400, {"message": 'Property "%s" does not exist' % wrong})
        self.objects[kind].append(body)
        self._send(201, {"id": "o-%d" % len(self.objects[kind])})


class Server:
    def __enter__(self):
        StandIn.pipes, StandIn.objects = {"deals": [], "tickets": []}, {"deals": [], "tickets": []}
        self.httpd = HTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return "http://127.0.0.1:%d" % self.httpd.server_port

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()


class Pipelines(unittest.TestCase):
    def test_first_run_makes_both_pipelines_and_the_linked_records(self):
        with Server() as base:
            report = pipelines.run("test-token", base)
            self.assertTrue(report["deal_pipeline"]["created"] and report["ticket_pipeline"]["created"])
            self.assertEqual(len(report["deals"]["created"]), 3)
            self.assertEqual(len(report["tickets"]["created"]), 2)
            self.assertEqual(report["deals"]["no_contact_found"], [])
            for deal in StandIn.objects["deals"]:
                self.assertIn("pipeline", deal["properties"])
                self.assertEqual(len(deal["associations"]), 1)

    def test_a_second_run_changes_nothing(self):
        with Server() as base:
            pipelines.run("test-token", base)
            report = pipelines.run("test-token", base)
            self.assertFalse(report["deal_pipeline"]["created"] or report["ticket_pipeline"]["created"])
            self.assertEqual((report["deals"]["created"], report["tickets"]["created"]), ([], []))
            self.assertEqual((len(StandIn.objects["deals"]), len(StandIn.objects["tickets"])), (3, 2))

    def test_deals_and_tickets_name_their_pipeline_field_differently(self):
        self.assertEqual(pipelines.PIPELINE_PROP, {"deals": "pipeline", "tickets": "hs_pipeline"})


if __name__ == "__main__":
    unittest.main(verbosity=1)
