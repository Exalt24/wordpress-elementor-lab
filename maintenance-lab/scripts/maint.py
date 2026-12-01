# LIFESPAN: permanent
"""Maintenance runs on the lab's three WordPress sites: backup, restore, health, a safe update through MainWP and a multi-site monitor.

    python scripts/maint.py status                        the sites MainWP manages and the updates it sees
    python scripts/maint.py health a                      the deep health check of one site
    python scripts/maint.py backup a                      database dump and file archive, verified
    python scripts/maint.py restore a backups/<folder>    put a site back from a backup and compare it with the manifest
    python scripts/maint.py update a --plugin lab-widget/lab-widget.php [--core]
    python scripts/maint.py raw-update b --plugin <slug>  the careless way: MainWP updates with no backup and no check (for the monitor demo)
    python scripts/maint.py monitor [--once]              check every site, write logs/monitor.log

Sites are a (site-a, port 8094) and b (site-b, port 8095); the hub (8093) runs MainWP Dashboard and talks to both through the MainWP Child
plugin. The decisions live in maintlib.py. Set MAINT_PLANT=norestore to plant a restore that does nothing, so a run shows the rollback
check catching it.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import maintlib  # noqa: E402

LAB = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BACKUPS = os.path.join(LAB, "backups")
LOGS = os.path.join(LAB, "logs")
KEY_FILE = os.path.join(LAB, ".mainwp_key")
SITES = {
    "a": {"service": "site-a", "cli": "cli-a", "port": 8094, "url": "http://host.docker.internal:8094/", "marker": "lab-widget"},
    "b": {"service": "site-b", "cli": "cli-b", "port": 8095, "url": "http://host.docker.internal:8095/", "marker": "lab-widget"},
}
SNAPSHOT_PHP = (
    "require_once ABSPATH.'wp-admin/includes/plugin.php'; global $wpdb;"
    "$p=[]; foreach (get_plugins() as $f=>$d) { $p[$f]=$d['Version']; }"
    "echo json_encode(['core'=>get_bloginfo('version'),'plugins'=>$p,'options'=>(int)$wpdb->get_var(\"SELECT COUNT(*) FROM {$wpdb->options} WHERE option_name NOT LIKE '%transient%'\")]);"  # transients expire and vanish on their own, so they are not counted
)


def run(cmd, check=True, input_text=None, timeout=600):
    res = subprocess.run(cmd, cwd=LAB, capture_output=True, text=True, input=input_text, timeout=timeout, encoding="utf-8", errors="replace")
    if check and res.returncode != 0:
        raise RuntimeError("command failed (%d): %s\n%s" % (res.returncode, " ".join(cmd), (res.stderr or res.stdout)[-800:]))
    return res


def fetch(url):
    started = time.time()
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace"), int((time.time() - started) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), int((time.time() - started) * 1000)
    except Exception:
        return 0, "", int((time.time() - started) * 1000)


class RealLab:
    """Docker, WP-CLI and the MainWP REST API behind the interface maintlib.safe_update expects."""

    def __init__(self):
        self._ids = {}

    def wp(self, site, *args):
        cli = SITES[site]["cli"]
        return run(["docker", "compose", "--profile", "tools", "run", "--rm", "-T", cli, "wp", "--path=/var/www/html"] + list(args)).stdout

    def sh(self, site, script, check=True):
        return run(["docker", "compose", "exec", "-T", SITES[site]["service"], "sh", "-c", script], check=check)

    def health(self, site):
        return maintlib.check_site(fetch, "http://localhost:%d" % SITES[site]["port"], SITES[site]["marker"])

    def snapshot(self, site):
        snap = json.loads(self.wp(site, "eval", SNAPSHOT_PHP).strip().splitlines()[-1])
        tree = self.sh(site, "cd /var/www/html && find wp-content/plugins wp-includes wp-admin -type f | sort | xargs sha256sum | sha256sum").stdout.split()[0]
        snap["tree"] = tree
        return snap

    def backup(self, site):
        name = "%s-%s" % (SITES[site]["service"], time.strftime("%Y%m%d-%H%M%S"))
        folder = os.path.join(BACKUPS, name)
        os.makedirs(folder, exist_ok=True)
        snapshot = self.snapshot(site)  # before the dump, so the snapshot and the dump describe the same moment
        self.wp(site, "db", "export", "/backups/%s/db.sql" % name)
        self.sh(site, "tar czf /backups/%s/files.tgz -C /var/www/html --exclude=./wp-content/mu-plugins --exclude=./wp-content/upgrade --exclude=./wp-content/cache ." % name)
        manifest = {
            "name": name,
            "site": SITES[site]["service"],
            "made": maintlib.stamp_now(),
            "db": {"file": "db.sql", "bytes": os.path.getsize(os.path.join(folder, "db.sql")), "sha256": maintlib.sha256_file(os.path.join(folder, "db.sql"))},
            "files": {"file": "files.tgz", "bytes": os.path.getsize(os.path.join(folder, "files.tgz")), "sha256": maintlib.sha256_file(os.path.join(folder, "files.tgz"))},
            "snapshot": snapshot,
        }
        with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(manifest, f, indent=2)
            f.write("\n")
        return {"name": name, "folder": folder, "manifest": manifest}

    def verify_backup(self, site, backup):
        folder = backup["folder"]
        db_path, tar_path = os.path.join(folder, "db.sql"), os.path.join(folder, "files.tgz")
        actual = {
            "db_bytes": os.path.getsize(db_path) if os.path.exists(db_path) else 0,
            "db_sha256": maintlib.sha256_file(db_path) if os.path.exists(db_path) else "",
            "files_bytes": os.path.getsize(tar_path) if os.path.exists(tar_path) else 0,
            "files_sha256": maintlib.sha256_file(tar_path) if os.path.exists(tar_path) else "",
        }
        with open(db_path, "r", encoding="utf-8", errors="replace") as f:
            head = f.read()
        actual["db_has_options_table"] = "CREATE TABLE `wp_options`" in head
        listing = run(["docker", "compose", "exec", "-T", SITES[site]["service"], "sh", "-c", "tar tzf /backups/%s/files.tgz | head -100000" % backup["name"]], check=False).stdout
        actual["files_has_plugins"] = "./wp-content/plugins/" in listing
        actual["files_has_core"] = "./wp-includes/" in listing
        return maintlib.verify_backup(backup["manifest"], actual)

    def restore(self, site, backup):
        name = backup["name"]
        if os.environ.get("MAINT_PLANT") == "norestore":
            return  # planted defect: claims to restore and touches nothing
        self.sh(site, "find /var/www/html -mindepth 1 -not -path '*/wp-content/mu-plugins*' -not -path /var/www/html/wp-content -delete")
        self.sh(site, "tar xzf /backups/%s/files.tgz -C /var/www/html" % name)
        self.wp(site, "db", "import", "/backups/%s/db.sql" % name)

    def _key(self):
        with open(KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()

    def mainwp(self, method, path, data=None):
        cmd = ["docker", "compose", "exec", "-T", "hub", "curl", "-s", "-u", self._key(), "-X", method, "http://127.0.0.1/index.php?rest_route=/mainwp/v2/" + path]
        for k, v in (data or {}).items():
            cmd += ["--data-urlencode", "%s=%s" % (k, v)]
        out = run(cmd).stdout
        try:
            return json.loads(out)
        except ValueError:
            raise RuntimeError("MainWP answered something that is not JSON: " + out[:300])

    def site_id(self, site):
        if site not in self._ids:
            rows = self.mainwp("GET", "sites")["data"]
            for row in rows:
                for key, meta in SITES.items():
                    if row["url"].rstrip("/") == meta["url"].rstrip("/"):
                        self._ids[key] = row["id"]
        return self._ids[site]

    def mainwp_update(self, site, plugins, core):
        sid = self.site_id(site)
        self.mainwp("POST", "sites/%s/sync" % sid)
        parts = []
        if plugins:
            res = self.mainwp("POST", "updates/%s/update/plugins" % sid, {"slug": ",".join(plugins)})
            parts.append("plugins %s: %s" % (",".join(plugins), json.dumps(res.get("data", res))[:300]))
        if core:
            res = self.mainwp("POST", "updates/%s/update/wp" % sid)
            parts.append("core: " + json.dumps(res.get("data", res))[:300])
        self.mainwp("POST", "sites/%s/sync" % sid)
        return "through MainWP REST on the hub, " + "; ".join(parts)

    def mainwp_sync(self, site):
        for attempt in (1, 2):  # the first sync right after a restore can find the site still settling
            res = self.mainwp("POST", "sites/%s/sync" % self.site_id(site))
            data = res.get("data")
            if isinstance(data, dict):
                break
            time.sleep(2)
        else:
            return "dashboard sync did not complete: " + json.dumps(res)[:300]
        plugins = json.loads(data["plugins"]) if isinstance(data.get("plugins"), str) else []
        return "dashboard re-synced: wp %s, %s" % (data.get("wp_version"), ", ".join("%s %s" % (p["slug"].split("/")[0], p.get("version")) for p in plugins))

    def mainwp_monitor(self, site):
        res = self.mainwp("POST", "monitors/%s/check" % self.site_id(site))
        data = res.get("data", {})
        return data.get("uptime_status") == "up", data.get("http_code")


def logger_for(path, site):
    os.makedirs(LOGS, exist_ok=True)

    def log(event, detail):
        line = maintlib.format_log_line(site, event, detail)
        print(line)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
    return log


def cmd_status(lab, args):
    rows = lab.mainwp("GET", "sites")["data"]
    for row in rows:
        sid = row["id"]
        upd = lab.mainwp("GET", "updates/%s" % sid)["data"]
        plugins = {k: "%s -> %s" % (v["Version"], v["update"]["new_version"]) for k, v in upd.get("plugins", {}).items()}
        print("%s %s | wp %s | updates: %s" % (sid, row["url"], row.get("wp_version"), json.dumps(plugins)))
        if upd.get("wp"):
            print("  core: %s -> %s" % (upd["wp"].get("current"), upd["wp"].get("new")))
    return 0


def cmd_health(lab, args):
    res = lab.health(args.site)
    print(args.site, maintlib.health_summary(res))
    return 0 if res["ok"] else 1


def cmd_backup(lab, args):
    backup = lab.backup(args.site)
    problems = lab.verify_backup(args.site, backup)
    print(backup["name"], "problems: " + ("; ".join(problems) if problems else "none"))
    return 1 if problems else 0


def cmd_restore(lab, args):
    folder = os.path.abspath(args.folder)
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    lab.restore(args.site, {"name": os.path.basename(folder), "folder": folder, "manifest": manifest})
    diffs = maintlib.compare_snapshots(manifest["snapshot"], lab.snapshot(args.site))
    print("restored" if not diffs else "differs: " + "; ".join(diffs))
    print(lab.mainwp_sync(args.site))  # the dashboard otherwise keeps showing the versions the site had before the restore
    return 0 if not diffs else 1


def cmd_update(lab, args):
    log = logger_for(os.path.join(LOGS, "maintenance.log"), SITES[args.site]["service"])
    code, outcome = maintlib.safe_update(lab, args.site, plugins=args.plugin or [], core=args.core, log=log)
    print("RESULT:", outcome, "(exit %d)" % code)
    return code


def cmd_raw_update(lab, args):
    print(lab.mainwp_update(args.site, args.plugin or [], args.core))
    return 0


def cmd_monitor(lab, args):
    os.makedirs(LOGS, exist_ok=True)
    path = os.path.join(LOGS, "monitor.log")

    def log(site, event, detail):
        line = maintlib.format_log_line(SITES[site]["service"], event, detail)
        print(line)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")

    results = maintlib.monitor_once(lab, sorted(SITES), log)
    return 0 if all(results.values()) else 1


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    for name in ("health", "backup"):
        s = sub.add_parser(name)
        s.add_argument("site", choices=sorted(SITES))
    s = sub.add_parser("restore")
    s.add_argument("site", choices=sorted(SITES))
    s.add_argument("folder")
    s = sub.add_parser("update")
    s.add_argument("site", choices=sorted(SITES))
    s.add_argument("--plugin", action="append")
    s.add_argument("--core", action="store_true")
    s = sub.add_parser("raw-update")
    s.add_argument("site", choices=sorted(SITES))
    s.add_argument("--plugin", action="append")
    s.add_argument("--core", action="store_true")
    s = sub.add_parser("monitor")
    s.add_argument("--once", action="store_true")
    args = p.parse_args(argv)
    handlers = {"status": cmd_status, "health": cmd_health, "backup": cmd_backup, "restore": cmd_restore, "update": cmd_update, "raw-update": cmd_raw_update, "monitor": cmd_monitor}
    return handlers[args.cmd](RealLab(), args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
