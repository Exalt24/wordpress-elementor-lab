#!/usr/bin/env python
"""Breaks the funnel rules one at a time and needs a test to go red each time. Works on a copy in a temporary folder."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
BREAKS = [
    ("lib/funnel.js", "if (VARIANTS.includes(held))", "if (false)"),
    ("lib/funnel.js", "random() < 0.5", "random() < 0.9"),
    ("lib/funnel.js", "return { trap: true };", ";"),
    ("lib/funnel.js", "errors.push('email')", "0"),
    ("lib/funnel.js", "sent.utm_source ? sent :", "true ? sent :"),
    ("scripts/report.py", "if p >= 0.05:", "if p >= 0.99:"),
    ("scripts/report.py", "min(visits.values()) < MIN_VISITORS", "False"),
]


def passes(root):
    runs = (["node", "--test", "tests/funnel.test.js"], [sys.executable, "-B", "tests/test_report.py"])
    return all(subprocess.run(cmd, cwd=root, capture_output=True, timeout=120).returncode == 0 for cmd in runs)


def main():
    survived = []
    with tempfile.TemporaryDirectory() as tmp:
        for number, (name, old, new) in enumerate(BREAKS):
            root = Path(tmp) / str(number)
            for part in ("lib", "scripts", "tests"):
                shutil.copytree(LAB / part, root / part)
            shutil.copy(LAB / "package.json", root)
            if not number and not passes(root):
                sys.exit("the unbroken copy does not pass")
            text = (root / name).read_text(encoding="utf-8")
            if text.count(old) != 1:
                sys.exit(f"break {number} no longer matches {name}")
            (root / name).write_text(text.replace(old, new), encoding="utf-8")
            if passes(root):
                survived.append(f"{name}: {old}")
    print(f"{len(BREAKS) - len(survived)} of {len(BREAKS)} breaks caught")
    if survived:
        sys.exit("survived: " + "; ".join(survived))


if __name__ == "__main__":
    main()
