# LIFESPAN: permanent
"""Deliberate breakage check for the maintenance lab's decisions.

    python maintenance-lab/tests/mutation_check.py

Copies scripts/ and tests/ to a temporary folder, breaks one guard in maintlib.py or maint.py at a time and runs tests/test_maint.py.
A break counts as caught only when a test goes red. The unbroken copy must pass first, and each anchor must match exactly one place.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ML, MT = "scripts/maintlib.py", "scripts/maint.py"
MUTANTS = [
    # health: a page that should fail is let through
    (ML, "a 500 is no longer a failure", 'if status != 200:\n        return False, "HTTP %s" % status', 'if status >= 600:\n        return False, "HTTP %s" % status'),
    (ML, "a missing status is healthy", 'if not status:\n        return False, "no response"', 'if False:\n        return False, "no response"'),
    (ML, "an empty page is healthy", "if not text.strip():", "if False:"),
    (ML, "the critical error screen is healthy", "    for bad in CRITICAL_TEXT:\n        if bad in low:", "    for bad in ():\n        if bad in low:"),
    (ML, "the marker is not looked for", "if marker and marker.lower() not in low:", "if False:"),
    (ML, "the marker match is case sensitive", "marker.lower() not in low", "marker not in low"),
    (ML, "a slow page is healthy", "if elapsed_ms is not None and elapsed_ms > SLOW_MS:", "if False:"),
    (ML, "the slow limit is off by one", "elapsed_ms > SLOW_MS", "elapsed_ms >= SLOW_MS"),
    (ML, "fatal error text is not recognised", '    "fatal error",\n', ""),
    (ML, "database down text is not recognised", '    "error establishing a database connection",\n', ""),
    (ML, "one good page is enough for the site", 'return {"ok": all(c["ok"] for c in checks), "checks": checks}', 'return {"ok": any(c["ok"] for c in checks), "checks": checks}'),
    (ML, "the login page is not checked for its form", 'classify_health(status, body, "user_login", ms)', "classify_health(status, body, None, ms)"),
    (ML, "the summary hides a failure", 'if not bad:\n        return "ok"', 'if True:\n        return "ok"'),
    # backup: a worthless backup is trusted
    (ML, "an empty database dump is accepted", "MIN_DB_BYTES = 20000", "MIN_DB_BYTES = 0"),
    (ML, "an empty file archive is accepted", "MIN_FILES_BYTES = 5000000", "MIN_FILES_BYTES = 0"),
    (ML, "a changed database dump is accepted", 'if actual.get("db_bytes") != db.get("bytes"):', "if False:"),
    (ML, "a database hash mismatch is accepted", 'if actual.get("db_sha256") != db.get("sha256"):', "if False:"),
    (ML, "a dump with no options table is accepted", 'if not actual.get("db_has_options_table"):', "if False:"),
    (ML, "a file hash mismatch is accepted", 'if actual.get("files_sha256") != files.get("sha256"):', "if False:"),
    (ML, "an archive with no plugins is accepted", 'if not actual.get("files_has_plugins"):', "if False:"),
    (ML, "an archive with no core files is accepted", 'if not actual.get("files_has_core"):', "if False:"),
    # snapshots: a restore that did not restore looks fine
    (ML, "a core version change is ignored", 'if before.get("core") != after.get("core"):', "if False:"),
    (ML, "a plugin version change is ignored", "        if b != a:\n", "        if False:\n"),
    (ML, "a file change is ignored", 'if before.get("tree") != after.get("tree"):', "if False:"),
    (ML, "an options change is ignored", 'if before.get("options") != after.get("options"):', "if False:"),
    # the run
    (ML, "an unhealthy site is updated anyway", 'if not pre["ok"]:', "if False:"),
    (ML, "an unverified backup lets the update start", '    if problems:\n        log("ABORT"', '    if False:\n        log("ABORT"'),
    (ML, "the update runs before the backup is verified", "    backup = lab.backup(site)\n", "    lab.mainwp_update(site, list(plugins), core)\n    backup = lab.backup(site)\n"),
    (ML, "a broken site is not rolled back", "        lab.restore(site, backup)\n        restored", "        restored"),
    (ML, "a restore that left a difference is called a success", '    if diffs or not again["ok"]:', "    if False:"),
    (ML, "a restore that left the site down is called a success", '    if diffs or not again["ok"]:', "    if diffs:"),
    (ML, "a restore that raises is not caught", "    except Exception as e:", "    except KeyError as e:"),
    (ML, "a failed rollback has the exit code of a good one", "EXIT_ROLLBACK_FAILED = 20", "EXIT_ROLLBACK_FAILED = 10"),
    (ML, "an update that moved nothing is called updated", 'if post["ok"] and moved:', 'if post["ok"]:'),
    (ML, "an update that moved nothing is not told apart", 'if post["ok"] and not moved:', "if False:"),
    (ML, "the health after the update is not looked at", '    post = lab.health(site)\n', '    post = {"ok": True, "checks": []}\n'),
    (ML, "the dashboard is not re-synced after a rollback", '    log("MAINWP-SYNC", lab.mainwp_sync(site))', "    pass"),
    # the monitor
    (ML, "the monitor ignores its own check", 'results[site] = res["ok"] and up', "results[site] = up"),
    (ML, "the monitor ignores the dashboard check", 'results[site] = res["ok"] and up', 'results[site] = res["ok"]'),
    (ML, "a down site is logged as up", 'state = "UP" if res["ok"] else "DOWN"', 'state = "UP"'),
    # the real lab
    (MT, "the real restore leaves the docroot in place", " -delete", " -print"),
    (MT, "the real restore skips the database import", 'self.wp(site, "db", "import"', 'self.wp(site, "db", "export"'),
    (MT, "the planted restore that does nothing no longer plants", 'if os.environ.get("MAINT_PLANT") == "norestore":\n            return', "if False:\n            return"),
]


def run_tests(folder):
    try:
        return subprocess.run([sys.executable, os.path.join(folder, "tests", "test_maint.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=folder).returncode
    except subprocess.TimeoutExpired:
        return 124


def main():
    base = tempfile.mkdtemp(prefix="maint-mut-base-")
    failed = []
    try:
        for part in ("scripts", "tests", "feed-src"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(base, part), ignore=shutil.ignore_patterns("__pycache__"))
        if run_tests(base) != 0:
            print("BASELINE FAIL: the unbroken lab does not pass its tests")
            return 1
        print("PASS baseline: the unbroken lab passes")
        for rel, name, old, new in MUTANTS:
            work = tempfile.mkdtemp(prefix="maint-mut-")
            try:
                folder = os.path.join(work, "lab")
                shutil.copytree(base, folder)
                path = os.path.join(folder, rel)
                with open(path, encoding="utf-8", newline="") as fh:
                    text = fh.read().replace("\r\n", "\n")
                if text.count(old) != 1:
                    print("FAIL %s: the anchor matches %d places in %s, expected exactly 1" % (name, text.count(old), rel))
                    failed.append(name)
                    continue
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(text.replace(old, new, 1))
                if run_tests(folder) != 0:
                    print("PASS %s: a test caught it" % name)
                else:
                    print("FAIL %s: the tests passed on a broken lab" % name)
                    failed.append(name)
            finally:
                shutil.rmtree(work, ignore_errors=True)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print("\n%d/%d breaks caught" % (len(MUTANTS) - len(failed), len(MUTANTS)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
