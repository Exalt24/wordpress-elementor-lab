#!/usr/bin/env python3
# LIFESPAN: permanent
"""Runs the recipe blog redesign the way a client job goes: live site, backup and restore test, staging copy, updates and redesign on staging,
checks, a theme comparison, deliberate faults, then the launch to live.

    python recipe-lab/scripts/run_lab.py all            # everything, writes recipe-lab/docs/*.txt, then docker compose down -v
    python recipe-lab/scripts/run_lab.py all --keep     # leave the stack running (live http://localhost:8110, staging http://localhost:8111)
    python recipe-lab/scripts/run_lab.py <step>         # up, install, backup, staging, updates, check, compare, faults, launch, down

Needs Docker and Python 3. Login on both sites: admin / admin-local-only.
"""
import datetime
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

LAB = pathlib.Path(__file__).resolve().parent.parent
DOCS = LAB / "docs"
BACKUPS = LAB / "backups"
LIVE = "http://localhost:8110"
STAGING = "http://localhost:8111"
sys.path.insert(0, str(LAB / "scripts"))
import redesign_check as rc  # noqa: E402

PLUGIN = "classic-editor"
OLD_PLUGIN_VERSION = "1.6.2"  # one version behind on purpose, so the site has a pending update to apply safely


def run(cmd, check=True, stdin=None, timeout=600):
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    r = subprocess.run(cmd, cwd=LAB, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=stdin)
    if check and r.returncode != 0:
        raise SystemExit("command failed: %s\n%s\n%s" % (" ".join(cmd), r.stdout[-2000:], r.stderr[-2000:]))
    return r


def wp(site, *args, check=True):
    service = "cli-live" if site == "live" else "cli-staging"
    r = run(["docker", "compose", "run", "--rm", "-T", service, "php", "-d", "memory_limit=512M", "/usr/local/bin/wp", "--path=/var/www/html", *args], check=check)
    return r.stdout.strip()


def sql(query, database):
    r = run(["docker", "compose", "exec", "-T", "db", "mariadb", "-uroot", "-proot-local-only", "-N", "-B", database, "-e", query])
    return r.stdout.strip()


def wait_for(url, seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=5)
            return True
        except Exception as e:  # a 302 to the installer or a 500 while WordPress starts both count as "up enough" once the server answers
            if hasattr(e, "code"):
                return True
            time.sleep(2)
    return False


def say(lines, name=None):
    text = "\n".join(lines) if isinstance(lines, list) else lines
    print(text)
    if name:
        DOCS.mkdir(exist_ok=True)
        (DOCS / name).write_text(text + "\n", encoding="utf-8")


def report(title, base, expect, against=None, sample=30):
    lines = ["== %s ==" % title]
    problems = rc.run(base, expect, against, sample, out=lines.append)
    lines += ["PROBLEM: " + p for p in problems]
    lines.append("%d problem(s)" % len(problems))
    return lines, problems


def published_posts(site):
    return int(wp(site, "post", "list", "--post_type=post", "--post_status=publish", "--format=count"))


def step_up():
    run(["docker", "compose", "up", "-d", "db", "live", "staging"])
    for url in (LIVE, STAGING):
        if not wait_for(url):
            raise SystemExit("%s did not come up" % url)
    for svc in ("live", "staging"):
        run(["docker", "compose", "exec", "-T", "-u", "root", svc, "chown", "-R", "www-data:www-data", "/var/www/html/wp-content/uploads"])


def step_install():
    wp("live", "core", "install", "--url=" + LIVE, "--title=Plain Plate Kitchen", "--admin_user=admin", "--admin_password=admin-local-only", "--admin_email=lab@example.test", "--skip-email")
    wp("live", "theme", "install", "generatepress")
    wp("live", "theme", "activate", "recipe-child")
    wp("live", "plugin", "install", PLUGIN, "--version=" + OLD_PLUGIN_VERSION, "--activate")
    say(wp("live", "eval-file", "/seed/seed_content.php"))


def step_backup():
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = "live-%s.sql" % stamp
    wp("live", "db", "export", "/backups/" + name)
    path = BACKUPS / name
    live_count = published_posts("live")
    # the restore test: load the dump into a scratch database and count what came back
    sql("DROP DATABASE IF EXISTS wp_restore_test; CREATE DATABASE wp_restore_test;", "mysql")
    with open(path, "rb") as fh:
        run(["docker", "compose", "exec", "-T", "db", "mariadb", "-uroot", "-proot-local-only", "wp_restore_test"], stdin=fh)
    restored = int(sql("SELECT COUNT(*) FROM wp_posts WHERE post_type='post' AND post_status='publish'", "wp_restore_test"))
    sql("DROP DATABASE wp_restore_test; CREATE DATABASE wp_restore_test;", "mysql")
    problems = rc.restore_problems(live_count, restored)
    say(["== backup and restore test ==", "dump %s, %d bytes" % (name, path.stat().st_size), "live has %d published posts, the dump restored %d" % (live_count, restored)]
        + ["PROBLEM: " + p for p in problems] + ["%d problem(s)" % len(problems)], "backup.txt")
    if problems:
        raise SystemExit(1)
    return name


def step_staging():
    """A staging copy of live: the database, with the addresses rewritten, and the same themes and plugins at the same versions."""
    name = "staging-clone.sql"
    wp("live", "db", "export", "/backups/" + name)
    with open(BACKUPS / name, "rb") as fh:
        run(["docker", "compose", "exec", "-T", "db", "mariadb", "-uroot", "-proot-local-only", "wp_staging"], stdin=fh)
    wp("staging", "search-replace", LIVE, STAGING, "--all-tables", "--skip-columns=guid", "--quiet")
    for kind in ("theme", "plugin"):
        import json
        items = json.loads(wp("live", kind, "list", "--format=json", "--fields=name,version,status"))
        for it in items:
            if it["name"] in ("recipe-child",) or it["name"].startswith("twenty"):
                continue
            if it["status"] in ("active", "inactive", "parent", "active-network") or kind == "theme":
                wp("staging", kind, "install", it["name"], "--version=" + it["version"], check=False)
    wp("staging", "theme", "activate", "recipe-child")
    wp("staging", "plugin", "activate", PLUGIN, check=False)
    wp("staging", "rewrite", "flush")
    wp("staging", "option", "update", "recipe_home_layout", "by_category")  # the redesign is switched on here and only here
    say("staging copy made: %s (homepage layout by_category), live stays on latest" % STAGING)


def step_updates():
    before = wp("staging", "plugin", "list", "--name=" + PLUGIN, "--field=version")
    dry = wp("staging", "plugin", "update", PLUGIN, "--dry-run")
    wp("staging", "plugin", "update", "--all")
    after = wp("staging", "plugin", "list", "--name=" + PLUGIN, "--field=version")
    say(["== pending updates, applied on staging first ==", "%s %s -> %s" % (PLUGIN, before, after), "dry run said:", dry], "updates.txt")


def step_check():
    out = []
    lines, p1 = report("live, before the redesign (homepage: latest posts)", LIVE, "latest")
    out += lines
    lines, p2 = report("staging, redesigned (homepage: by category), against live", STAGING, "by_category", against=LIVE)
    out += lines
    say(out, "run_checks.txt")
    return p1, p2


def step_compare():
    """Keep or switch: the same checks on staging with the Kadence theme active. Kadence has none of the child theme's code."""
    wp("staging", "theme", "install", "kadence", check=False)
    wp("staging", "theme", "activate", "kadence")
    try:
        lines, problems = report("staging with the Kadence theme and none of the child theme's code", STAGING, "by_category", against=LIVE, sample=30)
    finally:
        wp("staging", "theme", "activate", "recipe-child")
    say(lines + ["Reading: the post addresses, the recipe cards and the Recipe structured data (a plugin) survive the switch. The ad script and the ad slots inside recipes do not, "
                 "because that code lived in the GeneratePress child theme, and Kadence loads more render blocking stylesheets than GeneratePress. "
                 "A switch needs the ad code moved into a plugin first, or the ads stop."], "theme_compare.txt")
    return problems


FAULTS = [
    ("permalink structure changed to category/postname", ["rewrite", "structure", "/%category%/%postname%/", "--hard"], ["rewrite", "structure", "/%postname%/", "--hard"], "post address lost"),
    ("one post slug edited", None, None, "post address lost"),
    ("one post's recipe data deleted", None, None, "no Recipe structured data"),
    ("homepage layout switched back to latest", ["option", "update", "recipe_home_layout", "latest"], ["option", "update", "recipe_home_layout", "by_category"], "category sections"),
]


def step_faults():
    out = ["== deliberate faults on staging: each must be named by the check, then undone =="]
    # the post whose address sorts first is always in the checker's sample, so a fault on it is always in view
    slug = sorted(wp("staging", "post", "list", "--post_type=post", "--post_status=publish", "--field=post_name").split())[0]
    first = wp("staging", "post", "list", "--post_type=post", "--name=" + slug, "--field=ID").split()[0]
    for title, apply_, undo, expect in FAULTS:
        if title.startswith("one post slug"):
            wp("staging", "post", "update", first, "--post_name=changed-by-fault")
            undo_fn = lambda: wp("staging", "post", "update", first, "--post_name=" + slug)  # noqa: E731
        elif title.startswith("one post's recipe"):
            saved = wp("staging", "post", "meta", "get", first, "_recipe_data", "--format=json")
            wp("staging", "post", "meta", "delete", first, "_recipe_data")
            undo_fn = lambda: wp("staging", "post", "meta", "update", first, "_recipe_data", saved, "--format=json")  # noqa: E731
        else:
            wp("staging", *apply_)
            undo_fn = lambda u=undo: wp("staging", *u)  # noqa: E731
        try:
            problems = rc.run(STAGING, "by_category", against=LIVE, sample=3, out=lambda *_: None)
        finally:
            undo_fn()
        named = [p for p in problems if expect in p]
        out.append("%s %s: %d problem(s), first: %s" % ("CAUGHT" if named else "MISSED", title, len(problems), (named or problems or ["none"])[0]))
    clean = rc.run(STAGING, "by_category", against=LIVE, sample=3, out=lambda *_: None)
    out.append("after the undo: %d problem(s)" % len(clean))
    say(out, "faults.txt")
    return all(l.startswith("CAUGHT") for l in out[1:-1]) and not clean


def step_launch():
    """Launch only when staging passes: backup, the same updates, the homepage option on live, the same checks on live, and the undo if they fail."""
    _, p2 = step_check()
    if p2:
        raise SystemExit("staging does not pass, nothing was launched")
    step_backup()
    wp("live", "plugin", "update", "--all")
    previous = wp("live", "option", "get", "recipe_home_layout")
    wp("live", "option", "update", "recipe_home_layout", "by_category")
    lines, problems = report("live after the launch (homepage: by category), against staging", LIVE, "by_category", against=STAGING)
    if problems:
        wp("live", "option", "update", "recipe_home_layout", previous)
        lines.append("rolled back: homepage layout set to %s again" % previous)
    say(lines, "run_launch.txt")
    return not problems


def step_down():
    run(["docker", "compose", "down", "-v"])
    say("stack removed")


STEPS = {"up": step_up, "install": step_install, "backup": step_backup, "staging": step_staging, "updates": step_updates,
         "check": step_check, "compare": step_compare, "faults": step_faults, "launch": step_launch, "down": step_down}


def main(argv):
    if not argv or argv[0] not in list(STEPS) + ["all"]:
        raise SystemExit(__doc__)
    keep = "--keep" in argv
    if argv[0] != "all":
        STEPS[argv[0]]()
        return 0
    ok = True
    try:
        step_up()
        step_install()
        step_backup()
        step_staging()
        step_updates()
        _, p2 = step_check()
        ok = ok and not p2
        step_compare()
        ok = step_faults() and ok
        ok = step_launch() and ok
    finally:
        if not keep:
            step_down()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
