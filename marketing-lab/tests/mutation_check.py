# LIFESPAN: permanent
"""Deliberate breakage check for the marketing lab.   python marketing-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one rule in scripts/copy_check.py or scripts/render_assets.py at a time and runs the offline tests.
A break is caught only when a test goes red. The unbroken copy must pass first and each break must match exactly one place in its file.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
CC = "scripts/copy_check.py"
RA = "scripts/render_assets.py"
MUTANTS = [
    ("the length limit is exclusive", CC, "if limit and len(t) > limit:", "if limit and len(t) >= limit:"),
    ("lengths are no longer checked", CC, "if limit and len(t) > limit:", "if False:"),
    ("a price is no longer compared", CC, "if n not in amounts:", "if False:"),
    ("the flat rate stops counting as a known figure", CC, "out.add(facts[\"flat_rate\"])", "pass"),
    ("the free shipping line stops counting as a known figure", CC, "out.add(facts[\"free_shipping_from\"])", "pass"),
    ("a percentage is no longer compared", CC, "if int(m.group(1)) not in percents:", "if False:"),
    ("the word percent is no longer read", CC, "(?:%|percent)", "(?:%)"),
    ("a code is no longer compared", CC, "if m.group(0) not in codes:", "if False:"),
    ("the exclamation rule is dropped", CC, "if channel == \"google_search_ad\" and \"!\" in t:", "if False:"),
    ("the exclamation rule reaches every channel", CC, "if channel == \"google_search_ad\" and \"!\" in t:", "if \"!\" in t:"),
    ("the entry counts are no longer compared", CC, "if not low <= n <= high:", "if False:"),
    ("a repeated headline passes", CC, "if len(set(heads)) != len(heads):", "if False:"),
    ("the call to action is no longer compared", CC, "if not cta.lower().startswith(CTA_VERBS):", "if False:"),
    ("the call to action becomes case sensitive", CC, "if not cta.lower().startswith(CTA_VERBS):", "if not cta.startswith(CTA_VERBS):"),
    ("the contrast threshold drops", RA, "MIN_CONTRAST = 4.5", "MIN_CONTRAST = 1.5"),
    ("the contrast ratio loses its offset", RA, "return (la + 0.05) / (lb + 0.05)", "return la / lb"),
    ("the button label is no longer checked", RA, "(\"button_label\", \"accent\")", "(\"text\", \"background\")"),
    ("text in the markup is no longer escaped", RA, "e = {k: html.escape(v) for k, v in banner.items()}", "e = dict(banner)"),
    ("the markup drops the call to action", RA, "<div class=\"cta\">%s</div>", "<div class=\"cta\"></div>"),
]


def run_tests(folder):
    r = subprocess.run([sys.executable, os.path.join(folder, "tests", "test_marketing_lab.py")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode == 0


def main():
    base = tempfile.mkdtemp(prefix="mktmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs"))
        if not run_tests(clean):
            print("FAIL  the unbroken copy does not pass its own tests")
            return 1
        caught = 0
        for i, (name, rel, old, new) in enumerate(MUTANTS):
            folder = os.path.join(base, "m%d" % i)
            shutil.copytree(clean, folder)
            path = os.path.join(folder, rel)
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
