# LIFESPAN: permanent
"""Offline tests for the maintenance lab's decisions: what counts as a healthy page, a trustworthy backup, a restore that really put the
site back, and the whole safe-update run with a rollback. A fake lab stands in for Docker, WP-CLI and MainWP, so nothing here starts a
process. Each defect that matters is planted in the fake (a 500 the check could ignore, an empty backup, a restore that does nothing)
and a test must see it.

    python maintenance-lab/tests/test_maint.py
"""
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import maintlib  # noqa: E402
import build_feed  # noqa: E402

RESULTS = []


def check(name, good, detail=""):
    RESULTS.append(good)
    print(("PASS  " if good else "FAIL  ") + name + ("" if good else "   <- " + detail))


# ---------------------------------------------------------------- health

GOOD_PAGE = "<html><body><p>hello</p><p class='lab-widget'>lab-widget 1.0.0 active</p></body></html>"
HEALTH_CASES = [
    # name, status, body, marker, elapsed ms, healthy, text the reason must contain
    ("a normal page with its marker", 200, GOOD_PAGE, "lab-widget", 300, True, "ok"),
    ("a 500 answer", 500, GOOD_PAGE, "lab-widget", 300, False, "HTTP 500"),
    ("a 502 answer", 502, GOOD_PAGE, "lab-widget", 300, False, "HTTP 502"),
    ("a 404 answer", 404, GOOD_PAGE, "lab-widget", 300, False, "HTTP 404"),
    ("a redirect that was not followed", 302, "", "lab-widget", 300, False, "HTTP 302"),
    ("no answer at all", 0, "", "lab-widget", 300, False, "no response"),
    ("a 200 with an empty body and a marker asked for", 200, "   ", "lab-widget", 300, False, "empty page"),
    ("a 200 with an empty body and no marker asked for", 200, "   ", None, 300, False, "empty page"),
    ("a 200 that is the critical error screen", 200, "<p>There has been a critical error on this website.</p>lab-widget", "lab-widget", 300, False, "critical error"),
    ("a 200 that prints a fatal error", 200, "Fatal error: Call to undefined function x() lab-widget", "lab-widget", 300, False, "fatal error"),
    ("a 200 that prints a parse error", 200, "Parse error: syntax error lab-widget", "lab-widget", 300, False, "parse error"),
    ("a 200 that prints an uncaught exception", 200, "Uncaught Exception lab-widget", "lab-widget", 300, False, "uncaught"),
    ("a 200 with the database down", 200, "Error establishing a database connection", None, 300, False, "database connection"),
    ("a 200 with the marker missing", 200, "<html><body>hello</body></html>", "lab-widget", 300, False, "marker missing"),
    ("a 200 with the marker in another case than asked", 200, "<p>lab-widget 1.0.0</p>", "Lab-Widget", 300, True, "ok"),
    ("a 200 that took too long", 200, GOOD_PAGE, "lab-widget", 9000, False, "slow"),
    ("a 200 at exactly the slow limit", 200, GOOD_PAGE, "lab-widget", maintlib.SLOW_MS, True, "ok"),
    ("a 200 with no marker asked for", 200, "<html>hello</html>", None, 300, True, "ok"),
]


def test_classify_health():
    for name, status, body, marker, ms, want, reason_has in HEALTH_CASES:
        got, reason = maintlib.classify_health(status, body, marker, ms)
        check("health: " + name, got == want and reason_has.lower() in reason.lower(), "got %s (%s)" % (got, reason))


def make_fetch(front=(200, GOOD_PAGE, 120), login=(200, "<form><input name='user_login'></form>", 90)):
    def fetch(url):
        return front if url.endswith("/") and "wp-login" not in url else login
    return fetch


def test_check_site():
    check("site: front page and login page both fine", maintlib.check_site(make_fetch(), "http://x", "lab-widget")["ok"])
    r = maintlib.check_site(make_fetch(front=(500, "boom", 50)), "http://x", "lab-widget")
    check("site: a 500 on the front page fails the site", not r["ok"] and r["checks"][0]["ok"] is False and r["checks"][1]["ok"] is True)
    r = maintlib.check_site(make_fetch(login=(500, "boom", 50)), "http://x", "lab-widget")
    check("site: a 500 on the login page fails the site while the front page is fine", not r["ok"] and r["checks"][0]["ok"] is True)
    r = maintlib.check_site(make_fetch(login=(200, "<html>a login page without the form</html>", 50)), "http://x", "lab-widget")
    check("site: a login page without its form fails", not r["ok"])
    summary = maintlib.health_summary(maintlib.check_site(make_fetch(front=(500, "boom", 50)), "http://x", "lab-widget"))
    check("site: the summary names the failing page and reason", "HTTP 500" in summary and "x/" in summary, summary)
    check("site: a healthy summary is just ok", maintlib.health_summary(maintlib.check_site(make_fetch(), "http://x", "lab-widget")) == "ok")


# ---------------------------------------------------------------- backup verification

def good_backup():
    manifest = {"db": {"bytes": 134000, "sha256": "aa"}, "files": {"bytes": 29000000, "sha256": "bb"}}
    actual = {"db_bytes": 134000, "db_sha256": "aa", "db_has_options_table": True, "files_bytes": 29000000, "files_sha256": "bb", "files_has_plugins": True, "files_has_core": True}
    return manifest, actual


def test_verify_backup():
    m, a = good_backup()
    check("backup: a complete backup has no problems", maintlib.verify_backup(m, a) == [])
    planted = [
        ("an empty database dump", {"db_bytes": 0, "db_sha256": "aa"}, "database dump is 0 bytes"),
        ("a database dump cut off at 900 bytes", {"db_bytes": 900, "db_sha256": "aa"}, "database dump is 900 bytes"),
        ("a database dump changed after it was written", {"db_bytes": 134001}, "size changed"),
        ("a database dump with the wrong hash", {"db_sha256": "zz"}, "database dump hash"),
        ("a database dump without the options table", {"db_has_options_table": False}, "no options table"),
        ("an empty file archive", {"files_bytes": 0, "files_sha256": "bb"}, "file archive is 0 bytes"),
        ("a file archive with the wrong hash", {"files_sha256": "zz"}, "file archive hash"),
        ("a file archive without the plugins folder", {"files_has_plugins": False}, "no wp-content/plugins"),
        ("a file archive without the core files", {"files_has_core": False}, "no wp-includes"),
    ]
    for name, change, expect in planted:
        m, a = good_backup()
        a.update(change)
        problems = maintlib.verify_backup(m, a)
        check("backup: " + name + " is refused", any(expect in p for p in problems), str(problems))
    m, a = good_backup()
    check("backup: a manifest with nothing recorded does not pass", maintlib.verify_backup({}, a) != [])
    check("backup: nothing measured does not pass", maintlib.verify_backup(m, {}) != [])


def test_sha256_file():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"abc")
    try:
        check("hash: sha256 of abc", maintlib.sha256_file(f.name) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    finally:
        os.unlink(f.name)


# ---------------------------------------------------------------- snapshots

SNAP = {"core": "6.9.4", "plugins": {"lab-widget/lab-widget.php": "1.1.0", "akismet/akismet.php": "5.6"}, "tree": "t1", "options": 185}


def test_compare_snapshots():
    check("snapshot: identical snapshots differ in nothing", maintlib.compare_snapshots(SNAP, dict(SNAP)) == [])
    cases = [
        ("a plugin version", {"plugins": {"lab-widget/lab-widget.php": "2.0.0", "akismet/akismet.php": "5.6"}}, "lab-widget"),
        ("a plugin that disappeared", {"plugins": {"akismet/akismet.php": "5.6"}}, "lab-widget"),
        ("a plugin that appeared", {"plugins": {"lab-widget/lab-widget.php": "1.1.0", "akismet/akismet.php": "5.6", "x/x.php": "1"}}, "x/x.php"),
        ("the core version", {"core": "7.1.5"}, "core"),
        ("one changed file", {"tree": "t2"}, "file tree"),
        ("the options row count", {"options": 190}, "options rows"),
    ]
    for name, change, expect in cases:
        after = dict(SNAP)
        after.update(change)
        diffs = maintlib.compare_snapshots(SNAP, after)
        check("snapshot: " + name + " is reported", any(expect in d for d in diffs), str(diffs))
    check("snapshot: empty snapshots do not look identical to a full one", maintlib.compare_snapshots(SNAP, {}) != [])


# ---------------------------------------------------------------- the whole run against a fake lab

PLUGIN = "lab-widget/lab-widget.php"


class FakeLab:
    """One site that can be updated, can break and can be restored, with every call counted."""

    def __init__(self, release="1.1.0", breaks_site=False, empty_backup=False, restore_does_nothing=False, restore_raises=False,
                 restore_half=False, restore_leaves_down=False, unhealthy_before=False, update_moves_version=True, breaks_with_200=False):
        self.version, self.core, self.release, self.tree = "1.0.0", "6.9.4", release, "tree-1"
        self.options = 185
        self.breaks_site, self.empty_backup, self.restore_does_nothing = breaks_site, empty_backup, restore_does_nothing
        self.restore_raises, self.restore_half, self.update_moves_version, self.breaks_with_200 = restore_raises, restore_half, update_moves_version, breaks_with_200
        self.restore_leaves_down = restore_leaves_down
        self.broken = unhealthy_before
        self.calls = []

    def health(self, site):
        self.calls.append("health")
        if self.broken == "200":
            fetch = make_fetch(front=(200, "<p>There has been a critical error on this website.</p>", 80))
        elif self.broken:
            fetch = make_fetch(front=(500, "boom", 80))
        else:
            fetch = make_fetch(front=(200, GOOD_PAGE.replace("1.0.0", self.version), 80))
        return maintlib.check_site(fetch, "http://fake", "lab-widget")

    def snapshot(self, site):
        self.calls.append("snapshot")
        return {"core": self.core, "plugins": {PLUGIN: self.version}, "tree": self.tree, "options": self.options}

    def backup(self, site):
        self.calls.append("backup")
        return {"name": "fake-backup", "folder": "/nowhere", "manifest": {"snapshot": self.snapshot(site), "version": self.version, "tree": self.tree}}

    def verify_backup(self, site, backup):
        self.calls.append("verify_backup")
        return ["database dump is 0 bytes, under 20000"] if self.empty_backup else []

    def mainwp_update(self, site, plugins, core):
        self.calls.append("update")
        if self.update_moves_version:
            self.version, self.tree = self.release, "tree-2"
            if core:
                self.core = "7.1.5"
        if self.breaks_site:
            self.broken = "200" if self.breaks_with_200 else True
        return "fake update"

    def mainwp_sync(self, site):
        self.calls.append("sync")
        return "fake sync"

    def restore(self, site, backup):
        self.calls.append("restore")
        if self.restore_raises:
            raise RuntimeError("tar: unexpected end of archive")
        if self.restore_does_nothing:
            return
        self.version, self.core, self.tree = backup["manifest"]["version"], "6.9.4", backup["manifest"]["tree"]
        self.broken = True if self.restore_leaves_down else False
        if self.restore_half:
            self.version = "1.0.5"  # the site is up again, but not the version it was


def run_update(lab, core=False):
    events = []
    code, outcome = maintlib.safe_update(lab, "a", plugins=[PLUGIN], core=core, log=lambda e, d: events.append((e, d)))
    return code, outcome, [e for e, _ in events], events


def test_safe_update():
    lab = FakeLab()
    code, outcome, events, _ = run_update(lab)
    check("update: a good release is applied", code == maintlib.EXIT_UPDATED and lab.version == "1.1.0", "%s %s" % (code, outcome))
    check("update: a good release is never rolled back", "restore" not in lab.calls and "ROLLBACK-START" not in events)
    check("update: the backup is taken and verified before the update", lab.calls.index("backup") < lab.calls.index("verify_backup") < lab.calls.index("update"), str(lab.calls))
    check("update: the site is checked before and after", lab.calls.count("health") == 2, str(lab.calls))
    check("update: a good run logs the steps in order", [e for e in events if e in ("UPDATE-START", "HEALTH-BEFORE", "BACKUP", "MAINWP-UPDATE", "HEALTH-AFTER", "DONE")] == ["UPDATE-START", "HEALTH-BEFORE", "BACKUP", "MAINWP-UPDATE", "HEALTH-AFTER", "DONE"], str(events))

    lab = FakeLab(breaks_site=True)
    code, outcome, events, _ = run_update(lab)
    check("rollback: a release that breaks the front page is rolled back", code == maintlib.EXIT_ROLLED_BACK and lab.version == "1.0.0" and lab.tree == "tree-1", "%s %s %s" % (code, outcome, lab.version))
    check("rollback: it restores once and re-syncs the dashboard", lab.calls.count("restore") == 1 and "sync" in lab.calls, str(lab.calls))
    check("rollback: the site is healthy again afterwards", lab.health("a")["ok"])
    check("rollback: the log says so", "ROLLBACK-OK" in events and "ROLLBACK-FAILED" not in events, str(events))

    lab = FakeLab(breaks_site=True, breaks_with_200=True)
    code, outcome, events, _ = run_update(lab)
    check("rollback: a release that serves the critical error screen with a 200 is rolled back too", code == maintlib.EXIT_ROLLED_BACK and lab.version == "1.0.0", "%s %s" % (code, outcome))

    lab = FakeLab(breaks_site=True, restore_does_nothing=True)
    code, outcome, events, _ = run_update(lab)
    check("rollback: a restore that does nothing is reported as a failed rollback", code == maintlib.EXIT_ROLLBACK_FAILED and "ROLLBACK-FAILED" in events and "ROLLBACK-OK" not in events, "%s %s" % (code, events))

    lab = FakeLab(breaks_site=True, restore_raises=True)
    code, outcome, events, _ = run_update(lab)
    check("rollback: a restore that raises an error is a failed rollback, not a crash", code == maintlib.EXIT_ROLLBACK_FAILED and "ROLLBACK-FAILED" in events, "%s %s" % (code, events))

    lab = FakeLab(breaks_site=True, restore_half=True)
    code, outcome, events, _ = run_update(lab)
    check("rollback: a restore that leaves the wrong version is a failed rollback even though the site is up", code == maintlib.EXIT_ROLLBACK_FAILED and "plugin" in outcome, "%s %s" % (code, outcome))

    lab = FakeLab(breaks_site=True, restore_leaves_down=True)
    code, outcome, events, _ = run_update(lab)
    check("rollback: a restore that brings the versions back but leaves the site down is a failed rollback", code == maintlib.EXIT_ROLLBACK_FAILED and "ROLLBACK-OK" not in events, "%s %s" % (code, events))

    lab = FakeLab(empty_backup=True)
    code, outcome, events, _ = run_update(lab)
    check("backup: an empty backup stops the run before the update", code == maintlib.EXIT_ABORTED and "update" not in lab.calls and lab.version == "1.0.0", "%s %s" % (code, lab.calls))
    check("backup: the log names the reason", any(e == "ABORT" for e in events))

    lab = FakeLab(unhealthy_before=True)
    code, outcome, events, _ = run_update(lab)
    check("update: a site that is already down is not touched", code == maintlib.EXIT_ABORTED and "backup" not in lab.calls and "update" not in lab.calls, str(lab.calls))

    lab = FakeLab(update_moves_version=False)
    code, outcome, events, _ = run_update(lab)
    check("update: an update that moves no version is reported as no change, not as updated", code == maintlib.EXIT_NO_CHANGE and "restore" not in lab.calls, "%s %s" % (code, outcome))

    lab = FakeLab()
    code, outcome, events, _ = run_update(lab, core=True)
    check("update: a core update is recorded with its versions", code == maintlib.EXIT_UPDATED and any(e == "VERSION" for e in events) and lab.core == "7.1.5", "%s %s" % (code, events))

    codes = {maintlib.EXIT_UPDATED, maintlib.EXIT_ABORTED, maintlib.EXIT_NO_CHANGE, maintlib.EXIT_ROLLED_BACK, maintlib.EXIT_ROLLBACK_FAILED}
    check("update: the five outcomes have five different exit codes", len(codes) == 5)


# ---------------------------------------------------------------- the real lab's restore, with Docker replaced by a recorder

def test_real_restore():
    import maint

    class Recorder(maint.RealLab):
        def __init__(self):
            super().__init__()
            self.seen = []

        def sh(self, site, script, check=True):
            self.seen.append(("sh", script))

        def wp(self, site, *args):
            self.seen.append(("wp",) + args)

    backup = {"name": "b1", "folder": "/x", "manifest": {}}
    rec = Recorder()
    os.environ.pop("MAINT_PLANT", None)
    rec.restore("a", backup)
    kinds = [s[0] for s in rec.seen]
    check("real restore: it wipes the docroot, unpacks the archive and imports the dump", kinds == ["sh", "sh", "wp"] and "-delete" in rec.seen[0][1] and "files.tgz" in rec.seen[1][1] and rec.seen[2][1:3] == ("db", "import"), str(rec.seen))
    check("real restore: the wipe never touches the mounted mu-plugins folder", "mu-plugins" in rec.seen[0][1])
    os.environ["MAINT_PLANT"] = "norestore"
    try:
        rec = Recorder()
        rec.restore("a", backup)
        check("real restore: the planted norestore setting makes it touch nothing", rec.seen == [], str(rec.seen))
    finally:
        os.environ.pop("MAINT_PLANT", None)


# ---------------------------------------------------------------- monitor

class MonitorLab:
    def __init__(self, own, mainwp):
        self.own, self.mainwp = own, mainwp

    def health(self, site):
        fetch = make_fetch() if self.own[site] else make_fetch(front=(500, "boom", 40))
        return maintlib.check_site(fetch, "http://x", "lab-widget")

    def mainwp_monitor(self, site):
        return (self.mainwp[site], 200 if self.mainwp[site] else 500)


def run_monitor(own, mainwp):
    lines = []
    results = maintlib.monitor_once(MonitorLab(own, mainwp), ["a", "b"], lambda s, e, d: lines.append((s, e, d)))
    return results, lines


def test_monitor():
    results, lines = run_monitor({"a": True, "b": True}, {"a": True, "b": True})
    check("monitor: two healthy sites are both up and logged", results == {"a": True, "b": True} and [l[1] for l in lines] == ["CHECK-UP", "CHECK-UP"], str(lines))
    results, lines = run_monitor({"a": True, "b": False}, {"a": True, "b": True})
    check("monitor: one site answering 500 is down even if the dashboard monitor still says up", results == {"a": True, "b": False} and lines[1][1] == "CHECK-DOWN" and "HTTP 500" in lines[1][2], str(lines))
    results, lines = run_monitor({"a": True, "b": True}, {"a": False, "b": True})
    check("monitor: a site the dashboard monitor sees down is down even if our own check passes", results["a"] is False and results["b"] is True, str(results))
    results, lines = run_monitor({"a": False, "b": False}, {"a": False, "b": False})
    check("monitor: every site down is reported for every site", results == {"a": False, "b": False} and len(lines) == 2)
    check("monitor: each line names its site and carries the dashboard's answer", lines[0][0] == "a" and "mainwp monitor: http 500 down" in lines[0][2], str(lines[0]))


def test_log_line():
    line = maintlib.format_log_line("site-a", "BACKUP", "two\nlines", when="2026-12-01T10:00:00+08:00")
    check("log: one line with the time, site, event and detail", line == "2026-12-01T10:00:00+08:00 | site-a | BACKUP | two lines", line)
    check("log: a line without a given time gets one", len(maintlib.format_log_line("s", "E", "d").split(" | ")) == 4)


# ---------------------------------------------------------------- the update feed

def test_feed():
    with tempfile.TemporaryDirectory() as tmp:
        build_feed.OUT = os.path.join(tmp, "feed")
        check("feed: the build offers the version it is told to", build_feed.main(["--offer", "1.1.0"]) == 0 and '"version": "1.1.0"' in open(os.path.join(build_feed.OUT, "feed.json"), encoding="utf-8").read())
        zips = {v: os.path.join(build_feed.OUT, "lab-widget-%s.zip" % v) for v in ("1.0.0", "1.1.0", "2.0.0")}
        check("feed: every release is built", all(os.path.exists(p) for p in zips.values()))
        first = open(zips["2.0.0"], "rb").read()
        build_feed.main(["--offer", "1.1.0"])
        check("feed: the same source gives the same bytes", first == open(zips["2.0.0"], "rb").read())

        def body(v):
            with zipfile.ZipFile(zips[v]) as z:
                return z.read("lab-widget/lab-widget.php").decode()
        check("feed: each zip carries its own version", all(("Version: " + v) in body(v) for v in zips))
        check("feed: only 2.0.0 is the planted bad release", "lab_widget_render_v2" in body("2.0.0") and "lab_widget_render_v2" not in body("1.1.0") and "lab_widget_render_v2" not in body("1.0.0"))
        check("feed: a version that does not exist is refused", build_feed.main(["--offer", "9.9.9"]) == 2)


def main():
    for t in (test_classify_health, test_check_site, test_verify_backup, test_sha256_file, test_compare_snapshots, test_safe_update, test_real_restore, test_monitor, test_log_line, test_feed):
        t()
    passed = sum(RESULTS)
    print("\n%d of %d checks passed" % (passed, len(RESULTS)))
    print("all tests passed" if passed == len(RESULTS) else "SOME FAILED")
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
