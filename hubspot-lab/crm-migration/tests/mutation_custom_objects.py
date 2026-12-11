"""Deliberate breakage check for custom_objects.py: each mutation of the code must turn the offline tests red.

Run from the repo root:  python hubspot-lab/crm-migration/tests/mutation_custom_objects.py
It copies crm-migration to a temp folder, breaks one thing at a time there and runs test_custom_objects.py against the copy,
so the real file is never touched.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, ".."))

MUTATIONS = {
    "no-association": ("if cid:", "if False:"),
    "schema-always-created": ("created = schema is None", "created = True\n    schema = None"),
    "duplicate-plans-allowed": ('if status == 200 and found.get("total", 0) > 0:', "if False:"),
    "extra-properties-skipped": ("if prop[\"name\"] in have:", "if True:"),
}


def run_tests(root):
    r = subprocess.run([sys.executable, "-m", "unittest", "test_custom_objects"], cwd=os.path.join(root, "tests"),
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode


def main():
    bad = []
    for name, (old, new) in MUTATIONS.items():
        tmp = tempfile.mkdtemp(prefix="mut-co-")
        try:
            root = os.path.join(tmp, "crm-migration")
            shutil.copytree(SRC, root, ignore=shutil.ignore_patterns("__pycache__"))
            path = os.path.join(root, "custom_objects.py")
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if old not in text:
                print("FAIL  mutation %s: the line to break is not in the file" % name)
                bad.append(name)
                continue
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new, 1))
            red = run_tests(root) != 0
            print("%s  deliberate break %s" % ("PASS" if red else "FAIL", name))
            if not red:
                bad.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
