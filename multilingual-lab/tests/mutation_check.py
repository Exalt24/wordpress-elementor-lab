# LIFESPAN: permanent
"""Deliberate breakage check for the hreflang audit.

    python multilingual-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one check of scripts/hreflang_audit.py at a time and runs the offline tests. A break counts as caught
only when a test goes red. The unbroken copy must pass first, and each break must match exactly one place in the file.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = "scripts/hreflang_audit.py"
MUTANTS = [
    ("two language alternates no longer required", "len(langs) >= 2", "len(langs) >= 0"),
    ("language tag shape no longer checked", '"every code is a well formed language tag", not bad', '"every code is a well formed language tag", True'),
    ("a repeated code no longer fails", '"no code declared twice", not dup', '"no code declared twice", True'),
    ("a relative address no longer fails", '"every alternate address is absolute", not rel', '"every alternate address is absolute", True'),
    ("the self reference no longer required", '"the page lists itself", bool(selfs)', '"the page lists itself", True'),
    ("x-default no longer required", '"an x-default alternate exists", "x-default" in codes', '"an x-default alternate exists", True'),
    ("html lang no longer compared", "lang_matches(head.lang, selfs[0])", "True"),
    ("canonical no longer compared", '"canonical is the self reference address", canon == me', '"canonical is the self reference address", True'),
    ("a dead alternate no longer fails", '"every alternate answers 200", not dead', '"every alternate answers 200", True'),
    ("a missing return link no longer fails", "if me not in back:", "if False:"),
    ("the html lang comparison always passes", 'html_lang.lower().replace("_", "-") == code.lower() or html_lang.lower().split("-")[0] == code.lower().split("-")[0]', "True"),
]


def run_tests(folder):
    r = subprocess.run([sys.executable, os.path.join(folder, "tests", "test_hreflang_audit.py")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode == 0


def main():
    base = tempfile.mkdtemp(prefix="hrefmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs"))
        if not run_tests(clean):
            print("FAIL  the unbroken copy does not pass its own tests")
            return 1
        caught = 0
        for i, (name, old, new) in enumerate(MUTANTS):
            folder = os.path.join(base, "m%d" % i)
            shutil.copytree(clean, folder)
            path = os.path.join(folder, SCRIPT)
            src = open(path, encoding="utf-8", newline="").read()
            if src.count(old) != 1:
                print("FAIL  %s: the text to break matches %d places, not 1" % (name, src.count(old)))
                return 1
            open(path, "w", encoding="utf-8", newline="").write(src.replace(old, new))
            red = not run_tests(folder)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
