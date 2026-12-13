# LIFESPAN: permanent
"""Deliberate breakage check for the directory lab rules.

    python directory-lab/tests/mutation_check.py

Copies the lab's rules and tests to a temporary folder, breaks one guard at a time and runs tests/test_logic.php. A break counts as caught only
when the test run goes red. The unbroken copy must pass first, and each break must match exactly one place in the file.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
LOGIC = "mu-plugins/directory-lab/logic.php"
TEST = "tests/test_logic.php"

MUTANTS = [
    ("whole number check removed", "if (is_int($id) || (is_string($id) && ctype_digit($id))) {", "if (true) {"),
    ("zero and negative ids kept", "if ($n > 0 && !in_array($n, $out, true)) {", "if (!in_array($n, $out, true)) {"),
    ("repeated ids kept", "if ($n > 0 && !in_array($n, $out, true)) {", "if ($n > 0) {"),
    ("pin ignores an empty list", "if (!$ids || !preg_match('/^[A-Za-z0-9_]+$/', $table)) {", "if (!preg_match('/^[A-Za-z0-9_]+$/', $table)) {"),
    ("table name not checked", "if (!$ids || !preg_match('/^[A-Za-z0-9_]+$/', $table)) {", "if (!$ids) {"),
    ("pinned sorts last", "THEN 0 ELSE 1 END ASC';", "THEN 1 ELSE 0 END ASC';"),
    ("old order dropped", "return trim($orderby) === '' ? $lead : $lead . ', ' . $orderby;", "return $lead;"),
    ("ids not cleaned before the SQL", "$ids = clean_ids($pinned);", "$ids = (array) $pinned;"),
    ("days not capped", "return max(1, min(MAX_DAYS, (int) $days));", "return max(1, (int) $days);"),
    ("days may be zero", "return max(1, min(MAX_DAYS, (int) $days));", "return min(MAX_DAYS, (int) $days);"),
    ("unreadable days not defaulted", "if (!is_numeric($days)) {\n        return 30;", "if (false) {\n        return 30;"),
    ("end time ignores the start", "return $start > 0 ? $start + clamp_days($days) * 86400 : 0;", "return $start + clamp_days($days) * 86400;"),
    ("end time counts hours not days", "clamp_days($days) * 86400", "clamp_days($days) * 3600"),
    ("end second still live", "return $until > 0 && $until > $now;", "return $until > 0 && $until >= $now;"),
    ("missing end time live", "return $until > 0 && $until > $now;", "return $until > $now || $until === 0;"),
    ("another user may feature", "&& (int) ($listing['author'] ?? 0) === $user_id;", ";"),
    ("logged out may feature", "return $user_id > 0\n        && ", "return true\n        && "),
    ("draft may be featured", "&& ($listing['status'] ?? '') === 'publish'", ""),
    ("any post type may be featured", "&& ($listing['type'] ?? '') === 'at_biz_dir'", ""),
    ("other products count", "if ((int) ($line['product_id'] ?? 0) === $product_id && $product_id > 0) {", "if (true) {"),
    ("no product still matches", "=== $product_id && $product_id > 0) {", "=== $product_id) {"),
    ("paid is not a paid status", "const FEATURE_STATUSES   = ['processing', 'completed'];", "const FEATURE_STATUSES   = ['completed'];"),
    ("slot given twice", "if ($is_paid && !$was_paid) {", "if ($is_paid) {"),
    ("refund keeps the slot", "const UNFEATURE_STATUSES = ['cancelled', 'refunded', 'failed'];", "const UNFEATURE_STATUSES = ['cancelled', 'failed'];"),
    ("unpaid cancel takes a slot", "if ($was_paid && in_array($to, UNFEATURE_STATUSES, true)) {", "if (in_array($to, UNFEATURE_STATUSES, true)) {"),
]


def run_tests(folder):
    out = subprocess.run(["php", os.path.join(folder, TEST)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    return out.returncode, out.stdout


def main():
    if not shutil.which("php"):
        print("php is not installed")
        return 2
    tmp = tempfile.mkdtemp(prefix="dlmut_")
    try:
        work = os.path.join(tmp, "lab")
        shutil.copytree(LAB, work, ignore=shutil.ignore_patterns("__pycache__", "docs", "scripts"))
        code, _ = run_tests(work)
        if code != 0:
            print("the unbroken copy does not pass")
            return 2
        path = os.path.join(work, LOGIC)
        original = open(path, encoding="utf-8").read()
        caught = 0
        for name, old, new in MUTANTS:
            if original.count(old) != 1:
                print("NOT UNIQUE  %s  (matches %d)" % (name, original.count(old)))
                return 2
            open(path, "w", encoding="utf-8", newline="").write(original.replace(old, new))
            code, _ = run_tests(work)
            ok = code != 0
            caught += ok
            print("%s  %s" % ("caught" if ok else "MISSED", name))
        open(path, "w", encoding="utf-8", newline="").write(original)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
