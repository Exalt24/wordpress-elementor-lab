# LIFESPAN: permanent
"""Deliberate breakage check for the backlink audit.

    python tests/mutation_backlink_audit.py

Copies the script and its test to a temporary folder, breaks one guard at a time and runs the test. A break counts as caught only when the
test goes red. The unbroken copy must pass first, and each break must match exactly one place in the script.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPT, TEST = "scripts/backlink_audit.py", "tests/test_backlink_audit.py"

MUTANTS = [
    ("export read with a plain utf-8 codec", 'encoding="utf-8-sig"', 'encoding="utf-8"'),
    ("a blank source address is kept", "if not source or not target:", "if False:"),
    ("a file without address columns is accepted", 'if not col["source"] or not col["target"]:', "if False:"),
    ("every link counts as followed", 'return not any(word in v for word in ("nofollow", "sponsored", "ugc"))', "return True"),
    ("a true under a nofollow column counts as followed", 'if v in ("true", "1", "yes"):', "if False:"),
    ("two part suffixes not handled", 'if len(parts) >= 3 and ".".join(parts[-2:]) in TWO_PART_SUFFIXES:', "if False:"),
    ("brand anchors not recognised", "if any(b and b in a for b in brand_terms):", "if False:"),
    ("bare addresses not recognised", 're.match(r"^(https?://|www\\.)", anchor.strip().lower()) or ', ""),
    ("short lists run the share checks", "enough = total >= MIN_LINKS", "enough = True"),
    ("a sitewide domain is not flagged", "if top_count / total > DOMAIN_SHARE_LIMIT:", "if False:"),
    ("a concentrated page is not flagged", 'if page_count / total > PAGE_SHARE_LIMIT and len(targets) > 1:', "if False:"),
    ("a mostly nofollow profile is not flagged", "if followed / total < FOLLOWED_FLOOR:", "if False:"),
    ("keyword anchors are not flagged", "if keyword_share > KEYWORD_SHARE_LIMIT:", "if False:"),
    ("a missing brand anchor is not flagged", 'if not anchors.get("brand") and brand_terms:', "if False:"),
    ("missing directories are not listed", "missing = [d for d in directories if d not in present]", "missing = []"),
    ("a fragment hides a page's links", 'p.split("#")[0].rstrip("/") not in linked', "p not in linked"),
    ("lost domains are not found", 'out["lost_domains"] = sorted(before - present)', 'out["lost_domains"] = []'),
    ("new domains are not found", 'out["new_domains"] = sorted(present - before)', 'out["new_domains"] = []'),
    ("the exit code ignores a review line", 'return 1 if any(level == "REVIEW" for level, _ in res["findings"]) else 0', "return 0"),
]


def passes(folder):
    r = subprocess.run([sys.executable, "-I", os.path.join(folder, TEST)], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode == 0


def main():
    base = tempfile.mkdtemp(prefix="mutbl_")
    try:
        clean = os.path.join(base, "clean")
        os.makedirs(os.path.join(clean, "scripts"))
        os.makedirs(os.path.join(clean, "tests"))
        for rel in (SCRIPT, TEST):
            shutil.copy(os.path.join(ROOT, rel), os.path.join(clean, rel))
        if not passes(clean):
            print("FAIL  the unbroken copy does not pass its own test")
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
            red = not passes(folder)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
