# LIFESPAN: permanent
"""The decisions of the maintenance lab, kept apart from Docker so that offline tests can plant a defect in each one.

Nothing in here starts a process or opens a socket. maint.py supplies a real lab (Docker, WP-CLI, the MainWP REST API); the tests supply
a fake one. The four decisions:

  classify_health   is this page a healthy page (a 500, an empty page or the critical error screen is not)
  verify_backup     is this backup worth trusting before an update starts (an empty or truncated one is not)
  compare_snapshots did a restore put the site back exactly as it was before
  safe_update       the whole run: check, back up, verify the backup, update through MainWP, check again, roll back if the check fails
"""
import datetime
import hashlib

CRITICAL_TEXT = (
    "critical error on this website",
    "fatal error",
    "parse error",
    "uncaught ",
    "error establishing a database connection",
)
MIN_DB_BYTES = 20000       # a fresh WordPress dump is far larger; a few hundred bytes is an empty or cut off dump
MIN_FILES_BYTES = 5000000  # a WordPress docroot compresses to many megabytes
SLOW_MS = 5000

# exit codes of safe_update, so a scheduler or a person can tell the cases apart
EXIT_UPDATED = 0
EXIT_ABORTED = 1          # nothing was touched: the site was already unhealthy, or the backup did not verify
EXIT_NO_CHANGE = 4        # the update ran but the version did not move, nothing to roll back
EXIT_ROLLED_BACK = 10     # the update broke the site, the backup was restored and the site is healthy and identical again
EXIT_ROLLBACK_FAILED = 20  # the update broke the site and the restore did not put it back: a person must step in


def classify_health(status, body, marker=None, elapsed_ms=None):
    """Returns (ok, reason). A page is healthy only if it answered 200 with a real body that is not an error screen and carries the marker."""
    if not status:
        return False, "no response"
    if status != 200:
        return False, "HTTP %s" % status
    text = (body or "")
    if not text.strip():
        return False, "empty page"
    low = text.lower()
    for bad in CRITICAL_TEXT:
        if bad in low:
            return False, "error text on the page: " + bad
    if marker and marker.lower() not in low:
        return False, "expected marker missing: " + marker
    if elapsed_ms is not None and elapsed_ms > SLOW_MS:
        return False, "slow: %d ms" % elapsed_ms
    return True, "ok"


def check_site(fetch, base, marker):
    """Checks the front page (with its marker) and the login page. fetch(url) returns (status, body, elapsed_ms)."""
    checks = []
    status, body, ms = fetch(base + "/")
    ok, reason = classify_health(status, body, marker, ms)
    checks.append({"url": base + "/", "ok": ok, "reason": reason, "status": status, "ms": ms})
    status, body, ms = fetch(base + "/wp-login.php")
    ok2, reason2 = classify_health(status, body, "user_login", ms)
    checks.append({"url": base + "/wp-login.php", "ok": ok2, "reason": reason2, "status": status, "ms": ms})
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def health_summary(result):
    bad = [c for c in result["checks"] if not c["ok"]]
    if not bad:
        return "ok"
    return "; ".join("%s: %s" % (c["url"].split("//", 1)[-1], c["reason"]) for c in bad)


def verify_backup(manifest, actual):
    """manifest is what the backup recorded about itself, actual is what was measured on disk afterwards. Returns a list of problems, empty when the backup can be trusted."""
    problems = []
    db, files = manifest.get("db", {}), manifest.get("files", {})
    if actual.get("db_bytes", 0) < MIN_DB_BYTES:
        problems.append("database dump is %d bytes, under %d" % (actual.get("db_bytes", 0), MIN_DB_BYTES))
    if actual.get("db_bytes") != db.get("bytes"):
        problems.append("database dump size changed after it was written")
    if actual.get("db_sha256") != db.get("sha256"):
        problems.append("database dump hash does not match the recorded hash")
    if not actual.get("db_has_options_table"):
        problems.append("database dump has no options table")
    if actual.get("files_bytes", 0) < MIN_FILES_BYTES:
        problems.append("file archive is %d bytes, under %d" % (actual.get("files_bytes", 0), MIN_FILES_BYTES))
    if actual.get("files_sha256") != files.get("sha256"):
        problems.append("file archive hash does not match the recorded hash")
    if not actual.get("files_has_plugins"):
        problems.append("file archive holds no wp-content/plugins")
    if not actual.get("files_has_core"):
        problems.append("file archive holds no wp-includes (core files)")
    return problems


def compare_snapshots(before, after):
    """A snapshot is {core, plugins {slug: version}, tree (hash of every plugin and core file), options (row count)}. Returns what differs."""
    diffs = []
    if before.get("core") != after.get("core"):
        diffs.append("core %s -> %s" % (before.get("core"), after.get("core")))
    for slug in sorted(set(before.get("plugins", {})) | set(after.get("plugins", {}))):
        b, a = before.get("plugins", {}).get(slug), after.get("plugins", {}).get(slug)
        if b != a:
            diffs.append("plugin %s %s -> %s" % (slug, b, a))
    if before.get("tree") != after.get("tree"):
        diffs.append("file tree hash differs")
    if before.get("options") != after.get("options"):
        diffs.append("options rows %s -> %s" % (before.get("options"), after.get("options")))
    return diffs


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def stamp_now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def format_log_line(site, event, detail, when=None):
    return "%s | %s | %s | %s" % (when or stamp_now(), site, event, detail.replace("\n", " "))


def safe_update(lab, site, plugins=(), core=False, log=None):
    """The whole maintenance run for one site. lab provides health, snapshot, backup, verify_backup, mainwp_update, mainwp_sync and restore.
    Returns (exit_code, outcome text). Every step is logged through log(event, detail)."""
    log = log or (lambda event, detail: None)
    log("UPDATE-START", "plugins=%s core=%s" % (",".join(plugins) or "none", core))

    pre = lab.health(site)
    if not pre["ok"]:
        log("ABORT", "site unhealthy before the update, not touching it: " + health_summary(pre))
        return EXIT_ABORTED, "aborted: the site was already unhealthy"
    log("HEALTH-BEFORE", "ok")

    backup = lab.backup(site)
    before = backup["manifest"]["snapshot"]  # taken by the backup itself, just before the dump, so a restore is compared with what was saved
    log("SNAPSHOT-BEFORE", "core %s, %d plugins, %s options rows" % (before.get("core"), len(before.get("plugins", {})), before.get("options")))
    problems = lab.verify_backup(site, backup)
    if problems:
        log("ABORT", "backup did not verify, update not started: " + "; ".join(problems))
        return EXIT_ABORTED, "aborted: the backup did not verify"
    log("BACKUP", "%s verified (database and files, hashes match)" % backup.get("name"))

    log("MAINWP-UPDATE", lab.mainwp_update(site, list(plugins), core))
    after_update = lab.snapshot(site)
    expected = {p: after_update.get("plugins", {}).get(p) for p in plugins}
    moved = [p for p in plugins if before.get("plugins", {}).get(p) != expected[p]] + (["core"] if core and before.get("core") != after_update.get("core") else [])
    for p in moved:
        if p != "core":
            log("VERSION", "%s %s -> %s" % (p, before["plugins"].get(p), expected[p]))
        else:
            log("VERSION", "core %s -> %s" % (before.get("core"), after_update.get("core")))

    post = lab.health(site)
    if post["ok"] and moved:
        log("HEALTH-AFTER", "ok")
        log("DONE", "updated and healthy")
        return EXIT_UPDATED, "updated and healthy"
    if post["ok"] and not moved:
        log("DONE", "nothing changed: the update did not move any version")
        return EXIT_NO_CHANGE, "no change"

    log("HEALTH-AFTER", "FAILED: " + health_summary(post))
    log("ROLLBACK-START", "restoring " + backup.get("name"))
    try:
        lab.restore(site, backup)
        restored = lab.snapshot(site)
    except Exception as e:  # a restore that stops half way is the worst case: say so and hand it to a person
        log("ROLLBACK-FAILED", "the restore stopped with an error: %s" % str(e)[-300:])
        return EXIT_ROLLBACK_FAILED, "rollback failed: the restore raised an error"
    diffs = compare_snapshots(before, restored)
    again = lab.health(site)
    if diffs or not again["ok"]:
        detail = "; ".join(diffs) if diffs else health_summary(again)
        log("ROLLBACK-FAILED", "the site is not back as it was: " + detail)
        return EXIT_ROLLBACK_FAILED, "rollback failed: " + detail
    log("MAINWP-SYNC", lab.mainwp_sync(site))  # the dashboard still holds the broken version until it syncs again
    log("ROLLBACK-OK", "files, plugin versions and options match the pre-update snapshot, site healthy again")
    return EXIT_ROLLED_BACK, "rolled back and healthy"


def monitor_once(lab, sites, log):
    """One pass over every site: our own deep check plus MainWP's uptime monitor. Logs each and returns {site: ok}."""
    results = {}
    for site in sites:
        res = lab.health(site)
        up, code = lab.mainwp_monitor(site)
        results[site] = res["ok"] and up
        state = "UP" if res["ok"] else "DOWN"
        log(site, "CHECK-" + state, "%s | mainwp monitor: http %s %s" % (health_summary(res), code, "up" if up else "down"))
    return results
