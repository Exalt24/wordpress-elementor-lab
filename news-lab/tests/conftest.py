import importlib.util
import json
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))


def load_stub(logs: Path):
    spec = importlib.util.spec_from_file_location("stub_server", LAB / "stub" / "stub_server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.LOGS = logs
    mod.STATE.reset()
    return mod


class Stub:
    def __init__(self, tmp_path):
        self.logs = tmp_path / "logs"
        self.logs.mkdir()
        self.mod = load_stub(self.logs)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.mod.Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def post(self, path, body=None, form=None):
        data = json.dumps(body or {}).encode() if form is None else urllib.parse.urlencode(form).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def lines(self, name):
        p = self.logs / name
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


@pytest.fixture
def stub(tmp_path):
    s = Stub(tmp_path)
    yield s
    s.server.shutdown()
    s.server.server_close()
