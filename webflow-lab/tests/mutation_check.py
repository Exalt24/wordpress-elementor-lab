"""Deliberate breakage check: each guard is broken one at a time in a temp copy, and a test must go red.

    python webflow-lab/tests/mutation_check.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, ".."))

CLIENT, RECEIVER = "webflow_client.py", "webhook_receiver.py"
MUTATIONS = [
    # (name, file, line to break, broken line)
    ("collection always created", CLIENT, "if found is None:\n            try:", "if True:\n            try:"),
    ("409 race not recovered", CLIENT, "if e.status != 409:", "if True:"),
    ("missing field not added", CLIENT, "if slug not in have:", "if False:"),
    ("field type change ignored", CLIENT, 'elif have[slug].get("type") != field["type"]:', "elif False:"),
    ("repeated slug allowed", CLIENT, "if repeated:", "if False:"),
    ("existing items not looked up", CLIENT, "row = existing.get(item[\"slug\"])", "row = None"),
    ("edits never sent", CLIENT, "if changed:\n                patch", "if False:\n                patch"),
    ("everything counts as changed", CLIENT, "return a == b", "return False"),
    ("date spelling counts as a change", CLIENT, "return first == second", "return a == b"),
    ("only the first page read", CLIENT, "if not rows or offset >= reply", "if True or reply"),
    ("one batch for everything", CLIENT, "yield rows[start:start + size]", "yield rows"),
    ("lost publish never repeated", CLIENT, "or (updated is not None and updated > published)", ""),
    ("429 not retried", CLIENT, "e.code == 429 or ", ""),
    ("writes repeated after 500", CLIENT, ' and method == "GET")', ")"),
    ("plain HTTP allowed", CLIENT, 'if parts.scheme != "https" and', "if False and"),
    ("redirects followed", CLIENT, "build_opener(_NoRedirect)", "build_opener()"),
    ("webhook registered twice", CLIENT, "return hook, False", "break"),
    ("signature not compared", RECEIVER, "if not hmac.compare_digest(", "if False and hmac.compare_digest("),
    ("timestamp not signed", RECEIVER, 'str(timestamp).encode("ascii") + b":" + body', "body"),
    ("old requests accepted", RECEIVER, "if abs(now_ms - int(timestamp)) > TOLERANCE_MS:", "if False:"),
    ("future requests accepted", RECEIVER, "abs(now_ms - int(timestamp))", "(now_ms - int(timestamp))"),
    ("duplicates stored", RECEIVER, "INSERT OR IGNORE", "INSERT OR REPLACE"),
    ("key ignores the submission id", RECEIVER, 'payload.get("id") or ', ""),
    ("content is the only key", RECEIVER, 'key = str(payload.get("id") or "sha256:" + hashlib.sha256(body).hexdigest())',
     'key = json.dumps(payload["data"], sort_keys=True)'),
    ("other events stored", RECEIVER, 'if event.get("triggerType") != "form_submission":', "if False:"),
    ("size limit removed", RECEIVER, "if int(length) > MAX_BODY:", "if False:"),
    ("failed write answered 200", RECEIVER, 'status, result = 500, "could not store"', 'status, result = 200, "could not store"'),
    ("starts without a secret", RECEIVER, "if not secret:\n        raise", "if False:\n        raise"),
]


def run_tests(root):
    for name in ("test_webflow.py", "test_properties.py"):
        try:
            r = subprocess.run([sys.executable, os.path.join(root, "tests", name)], capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            return False
        if r.returncode != 0:
            return False
    return True


def main():
    survived = []
    for name, file, old, new in [("unbroken copy", CLIENT, "", "")] + MUTATIONS:
        tmp = tempfile.mkdtemp(prefix="mut-wf-")
        try:
            root = os.path.join(tmp, "webflow-lab")
            shutil.copytree(SRC, root, ignore=shutil.ignore_patterns("__pycache__", "*.db"))
            path = os.path.join(root, file)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if old not in text:
                print("FAIL  %s: the line to break is not in %s" % (name, file))
                survived.append(name)
                continue
            if old:
                with open(path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text.replace(old, new, 1))
            green = run_tests(root)
            ok = green if not old else not green
            print("%s  %s%s" % ("PASS" if ok else "FAIL", "deliberate break caught: " if old else "", name), flush=True)
            if not ok:
                survived.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("%d of %d deliberate breaks caught" % (len(MUTATIONS) - len(survived), len(MUTATIONS)))
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
