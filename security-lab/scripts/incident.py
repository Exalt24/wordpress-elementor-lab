# LIFESPAN: permanent
"""Compromise investigation for the lab's WordPress: detect, plan the cleanup, score against what was planted.

   python security-lab/scripts/incident.py snapshot --out out/baseline.json            (on a site known to be clean)
   python security-lab/scripts/incident.py detect --baseline out/baseline.json --out out/findings.json
   python security-lab/scripts/incident.py plan --findings out/findings.json [--run]
   python security-lab/scripts/incident.py score --findings out/findings.json --manifest out/planted.json

detect asks the site six questions: do the WordPress core files and the wordpress.org plugin files match the published checksums, is there PHP that carries
the signature of a backdoor, is there PHP in the uploads folder, is there an administrator that was not there before, is there a scheduled task that was not
there before, does an option hold code, and is there a must-use plugin that was not there before. Everything the site reports goes through small parse
functions that the tests feed with canned output, so the decisions are tested without a running site. The live part runs docker compose in this folder.
"""
import argparse
import json
import os
import re
import subprocess
import sys

LAB = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WEBROOT = "/var/www/html"

# Signatures of PHP that runs text it did not write: decode then evaluate, evaluate or execute what the request carries, or evaluate what an option holds.
PATTERNS = [
    ("eval-of-decoded-text", r"eval\s*\(\s*(?:@\s*)?(?:base64_decode|gzinflate|gzuncompress|str_rot13)\s*\("),
    ("decode-of-request-data", r"(?:base64_decode|gzinflate|gzuncompress)\s*\(\s*\$_(?:GET|POST|REQUEST|COOKIE)"),
    ("shell-command-from-request", r"(?:system|exec|shell_exec|passthru|popen|proc_open)\s*\(\s*(?:@\s*)?\$_(?:GET|POST|REQUEST|COOKIE)"),
    ("assert-of-request-data", r"\bassert\s*\(\s*\$_(?:GET|POST|REQUEST|COOKIE)"),
    ("eval-of-stored-value", r"eval\s*\(\s*(?:@\s*)?(?:get_option|get_site_option|get_transient|get_post_meta)\s*\("),
    ("preg-replace-e-modifier", r"preg_replace\s*\(\s*['\"][^'\"]{0,200}/[a-z]*e[a-z]*['\"]"),
]
COMBINED = "|".join("(?:%s)" % p for _, p in PATTERNS)
# Option values that hold code: the same decode-and-run words, searched in the database.
OPTION_SQL_REGEX = "base64_decode|gzinflate|eval *\\\\("

CORE_MODIFIED = "core-modified"
CORE_EXTRA = "core-extra"
CORE_MISSING = "core-missing"
PLUGIN_MODIFIED = "plugin-modified"
PLUGIN_EXTRA = "plugin-extra"
PLUGIN_MISSING = "plugin-missing"
PATTERN = "backdoor-pattern"
UPLOADS_PHP = "php-in-uploads"
ROGUE_ADMIN = "rogue-admin"
ROGUE_CRON = "rogue-cron"
ROGUE_OPTION = "option-holds-code"
NEW_MU_PLUGIN = "new-mu-plugin"


def finding(category, item, detail=""):
    return {"category": category, "item": item, "detail": detail}


def classify_match(text):
    for name, rx in PATTERNS:
        if re.search(rx, text):
            return name
    return "pattern"


def scan_text(path, text):
    """The same signatures the live grep uses, applied to one file's text (the tests use it)."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        m = re.search(COMBINED, line)
        if m:
            out.append(finding(PATTERN, path, "line %d: %s (%s)" % (n, m.group(0)[:60], classify_match(m.group(0)))))
    return out


def parse_core_verify(text):
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*Warning: File doesn't verify against checksum: (\S+)", line)
        if m:
            out.append(finding(CORE_MODIFIED, m.group(1), "differs from the checksum WordPress.org publishes for this version"))
            continue
        m = re.match(r"\s*Warning: File should not exist: (\S+)", line)
        if m:
            out.append(finding(CORE_EXTRA, m.group(1), "not part of the WordPress release"))
            continue
        m = re.match(r"\s*Warning: File doesn't exist: (\S+)", line)
        if m:
            out.append(finding(CORE_MISSING, m.group(1), "part of the release but not on disk"))
    return out


def parse_plugin_verify(rows):
    """rows: the list wp plugin verify-checksums --format=json gives, each with plugin_name, file and message."""
    out = []
    for r in rows:
        path = "wp-content/plugins/%s/%s" % (r.get("plugin_name", ""), r.get("file", ""))
        msg = (r.get("message") or "").lower()
        if "checksum does not match" in msg:
            out.append(finding(PLUGIN_MODIFIED, path, "differs from the published checksum for this plugin version"))
        elif "added" in msg:
            out.append(finding(PLUGIN_EXTRA, path, "not part of the plugin release"))
        elif "missing" in msg:
            out.append(finding(PLUGIN_MISSING, path, "part of the release but not on disk"))
    return out


def parse_grep(text):
    """Lines of grep -rPnoH: path:line:matched text."""
    out = []
    seen = set()
    for line in text.splitlines():
        m = re.match(r"^(.+?):(\d+):(.*)$", line)
        if not m:
            continue
        path, n, match = m.group(1).lstrip("./"), m.group(2), m.group(3)
        key = (path, n)
        if key in seen:
            continue
        seen.add(key)
        out.append(finding(PATTERN, path, "line %s: %s (%s)" % (n, match[:60], classify_match(match))))
    return out


def parse_uploads(text, baseline_php=()):
    out = []
    for line in text.splitlines():
        p = line.strip().lstrip("./")
        if p and p not in baseline_php:
            out.append(finding(UPLOADS_PHP, p, "PHP does not belong in the uploads folder"))
    return out


def parse_admins(rows, baseline_admins):
    known = set(baseline_admins)
    return [finding(ROGUE_ADMIN, r["user_login"], "administrator not in the baseline (registered %s)" % r.get("user_registered", "unknown"))
            for r in rows if r.get("user_login") not in known]


def parse_cron(rows, baseline_hooks):
    known = set(baseline_hooks)
    seen = set()
    out = []
    for r in rows:
        hook = r.get("hook")
        if hook and hook not in known and hook not in seen:
            seen.add(hook)
            out.append(finding(ROGUE_CRON, hook, "scheduled task not in the baseline"))
    return out


def parse_option_names(text):
    return [finding(ROGUE_OPTION, line.strip(), "the value holds decode-and-run code")
            for line in text.splitlines() if line.strip() and not line.startswith(("option_name", "+"))]


def parse_mu_plugins(text, baseline_files):
    known = set(baseline_files)
    return [finding(NEW_MU_PLUGIN, "wp-content/mu-plugins/" + line.strip(), "must-use plugin not in the baseline: it loads on every request and cannot be switched off in the admin")
            for line in text.splitlines() if line.strip() and line.strip() not in known]


def dedupe(findings):
    seen, out = set(), []
    for f in findings:
        k = (f["category"], f["item"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def apply_baseline(findings, baseline):
    """Drops an extra-file finding for a file the clean site already had. A file in that list is still read by the signature scan."""
    accepted = set(baseline.get("accepted_extra", []))
    return [f for f in findings if not (f["category"] == CORE_EXTRA and f["item"] in accepted)]


def render(findings):
    if not findings:
        return "CLEAN  no findings"
    lines = ["FOUND  %-18s %s  (%s)" % (f["category"], f["item"], f["detail"]) for f in findings]
    lines.append("%d findings" % len(findings))
    return "\n".join(lines)


# ---- cleanup -------------------------------------------------------------------------------------------------

SAFE_PATH = re.compile(r"^(?:wp-content|wp-includes|wp-admin)/[A-Za-z0-9_./ -]+$")


def safe_path(path):
    return bool(SAFE_PATH.match(path)) and ".." not in path.split("/")


def plugin_slug(path):
    m = re.match(r"^wp-content/plugins/([^/]+)/", path)
    return m.group(1) if m else None


def theme_slug(path):
    m = re.match(r"^wp-content/themes/([^/]+)/", path)
    return m.group(1) if m else None


def cleanup_plan(findings, core_version, plugin_versions, theme_versions, new_admin_password_file="out/admin_password.txt"):
    """Turn findings into commands. A file that WordPress.org publishes a checksum for is replaced by the published copy; a file that does not belong
    is deleted; a file whose owner cannot be told is reported for a person to read, never deleted by the script."""
    steps, manual = [], []
    core_paths = {f["item"] for f in findings if f["category"] == CORE_MODIFIED}
    plugins_reinstall, themes_reinstall = set(), set()
    deletions = []
    for f in findings:
        c, item = f["category"], f["item"]
        if c in (CORE_EXTRA, PLUGIN_EXTRA, UPLOADS_PHP, NEW_MU_PLUGIN):
            deletions.append(item)
        elif c == PLUGIN_MODIFIED or c == PLUGIN_MISSING:
            plugins_reinstall.add(plugin_slug(item))
    for f in findings:
        if f["category"] != PATTERN:
            continue
        item = f["item"]
        if item in core_paths or item in deletions:
            continue
        if item.startswith(("wp-includes/", "wp-admin/")):
            core_paths.add(item)
        elif plugin_slug(item) in plugin_versions:
            plugins_reinstall.add(plugin_slug(item))
        elif theme_slug(item) in theme_versions:
            themes_reinstall.add(theme_slug(item))
        elif item.startswith(("wp-content/uploads/", "wp-content/mu-plugins/")):
            deletions.append(item)
        else:
            manual.append("read %s by hand: it carries a backdoor signature but no published copy exists to restore it from" % item)
    if core_paths:
        steps.append({"label": "restore the core files from the published release", "kind": "wp", "cmd": "core download --force --skip-content --version=%s" % core_version})
    for slug in sorted(s for s in plugins_reinstall if s):
        if slug not in plugin_versions or not re.match(r"^[a-z0-9-]+$", slug):
            manual.append("restore plugin %s by hand: its published version is not known" % slug)
            continue
        steps.append({"label": "reinstall plugin %s at its published version" % slug, "kind": "wp",
                      "cmd": "plugin install %s --version=%s --force" % (slug, plugin_versions[slug])})
    for slug in sorted(themes_reinstall):
        steps.append({"label": "reinstall theme %s from wordpress.org" % slug, "kind": "wp", "cmd": "theme install %s --force" % slug})
    for path in sorted(set(deletions)):
        if safe_path(path):
            steps.append({"label": "delete %s" % path, "kind": "sh", "cmd": "rm -f -- '%s/%s'" % (WEBROOT, path)})
        else:
            manual.append("delete %s by hand: the path is not under wp-content, wp-includes or wp-admin" % path)
    for f in findings:
        if f["category"] == ROGUE_ADMIN:
            steps.append({"label": "delete the administrator %s" % f["item"], "kind": "wp", "cmd": "user delete %s --yes --reassign=1" % f["item"]})
        elif f["category"] == ROGUE_CRON:
            steps.append({"label": "unschedule %s" % f["item"], "kind": "wp", "cmd": "cron event delete %s" % f["item"]})
        elif f["category"] == ROGUE_OPTION:
            steps.append({"label": "delete the option %s" % f["item"], "kind": "wp", "cmd": "option delete %s" % f["item"]})
    if findings:
        steps.append({"label": "rotate the login salts so every existing session ends", "kind": "wp", "cmd": "config shuffle-salts"})
        steps.append({"label": "set a new random password for the administrator account", "kind": "password", "cmd": "user update admin --user_pass=%s" % new_admin_password_file})
    return steps, manual


# ---- scoring -------------------------------------------------------------------------------------------------

def score(findings, manifest):
    """Every planted item lists what must be found for it as [category, text the item must contain]. Returns (hits, misses, unexplained)."""
    covered = set()
    hits, misses = [], []
    for item in manifest:
        ok = True
        for cat, needle in item["expect"]:
            matched = [i for i, f in enumerate(findings) if f["category"] == cat and needle in f["item"]]
            if not matched:
                ok = False
            covered.update(matched)
        (hits if ok else misses).append(item["id"])
    unexplained = [f for i, f in enumerate(findings) if i not in covered]
    return hits, misses, unexplained


# ---- live part -----------------------------------------------------------------------------------------------

def _run(argv, timeout=300):
    r = subprocess.run(argv, cwd=LAB, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       env=dict(os.environ, MSYS_NO_PATHCONV="1"))
    return r.returncode, r.stdout, r.stderr


def wp(*args):
    return _run(["docker", "compose", "run", "--rm", "-T", "cli", "php", "-d", "memory_limit=512M", "/usr/local/bin/wp", "--path=" + WEBROOT] + list(args))


def sh(command):
    return _run(["docker", "compose", "exec", "-T", "-w", WEBROOT, "wordpress", "sh", "-c", command])


def collect_baseline():
    users = must("the administrator list", wp("user", "list", "--role=administrator", "--fields=user_login", "--format=json"))
    cron = must("the scheduled task list", wp("cron", "event", "list", "--fields=hook", "--format=json"))
    mu = must("the must-use plugin list", sh("ls -1 wp-content/mu-plugins 2>/dev/null || true"))
    up = must("the uploads scan", sh(UPLOADS_CMD))
    rc, out, err = wp("core", "verify-checksums")
    # Files the clean site already has that the release does not (the Docker image ships wp-config-docker.php): known, not a finding.
    accepted = [f["item"] for f in parse_core_verify(out + "\n" + err) if f["category"] == CORE_EXTRA]
    return {"admins": [u["user_login"] for u in json_rows(users)], "cron_hooks": sorted({c["hook"] for c in json_rows(cron)}),
            "mu_plugins": [l for l in mu.splitlines() if l.strip()], "uploads_php": [l.strip().lstrip("./") for l in up.splitlines() if l.strip()],
            "accepted_extra": accepted}


class DetectError(Exception):
    """A question the investigation could not get an answer to. The run stops: a check that failed must never read as a clean site."""


def json_rows(text):
    """The JSON array WP-CLI prints on one line, ignoring the warning and success lines around it. Empty when there is none."""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return []


def must(step, result):
    rc, out, err = result
    if rc != 0:
        raise DetectError("%s failed with exit %d: %s" % (step, rc, (err or out).strip()[:300]))
    return out


GREP_CMD = "grep -rPnoH --include='*.php' --include='*.phtml' -e '%s' wp-content wp-includes wp-admin *.php 2>/dev/null; test $? -le 1"
UPLOADS_CMD = "find wp-content/uploads \\( -name '*.php' -o -name '*.phtml' -o -name '*.phar' \\) 2>/dev/null || true"


def detect(baseline, wp_fn=None, sh_fn=None):
    wp_fn, sh_fn = wp_fn or wp, sh_fn or sh
    found = []
    # verify-checksums exits 1 when it finds something; what matters is that it answered at all
    rc, out, err = wp_fn("core", "verify-checksums")
    core = parse_core_verify(out + "\n" + err)
    if rc not in (0, 1) or ("Success" not in out + err and not core):
        raise DetectError("the core checksum check gave no answer (exit %d): %s" % (rc, (err or out).strip()[:300]))
    found += core
    rc, out, err = wp_fn("plugin", "verify-checksums", "--all", "--format=json")
    rows = json_rows(out)
    if rc not in (0, 1) or (not rows and "Success" not in out + err):
        raise DetectError("the plugin checksum check gave no answer (exit %d): %s" % (rc, (err or out).strip()[:300]))
    found += parse_plugin_verify(rows)
    found += parse_grep(must("the signature scan", sh_fn(GREP_CMD % COMBINED.replace("'", "'" + chr(92) + "''"))))
    found += parse_uploads(must("the uploads scan", sh_fn(UPLOADS_CMD)), baseline["uploads_php"])
    found += parse_admins(json_rows(must("the administrator list", wp_fn("user", "list", "--role=administrator", "--fields=user_login,user_registered", "--format=json"))),
                          baseline["admins"])
    found += parse_cron(json_rows(must("the scheduled task list", wp_fn("cron", "event", "list", "--fields=hook", "--format=json"))), baseline["cron_hooks"])
    found += parse_option_names(must("the option scan", wp_fn("db", "query", "SELECT option_name FROM wp_options WHERE option_value REGEXP '%s'" % OPTION_SQL_REGEX,
                                                              "--skip-column-names")))
    found += parse_mu_plugins(must("the must-use plugin list", sh_fn("ls -1 wp-content/mu-plugins 2>/dev/null || true")), baseline["mu_plugins"])
    return apply_baseline(dedupe(found), baseline)


def run_plan(steps, password_target):
    import secrets
    for s in steps:
        print("STEP  " + s["label"])
        if s["kind"] == "wp":
            rc, out, err = wp(*s["cmd"].split())
        elif s["kind"] == "password":
            pw = secrets.token_urlsafe(18)
            os.makedirs(os.path.dirname(os.path.join(LAB, password_target)), exist_ok=True)
            with open(os.path.join(LAB, password_target), "w", encoding="utf-8") as f:
                f.write(pw)
            rc, out, err = wp(*("user update admin --user_pass=" + pw).split())
        else:
            rc, out, err = sh(s["cmd"])
        if rc != 0:
            print("  FAILED (exit %d): %s" % (rc, (err or out).strip()[:300]))
            return 1
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--out", required=True)
    d = sub.add_parser("detect")
    d.add_argument("--baseline", required=True)
    d.add_argument("--out", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--findings", required=True)
    p.add_argument("--run", action="store_true")
    c = sub.add_parser("score")
    c.add_argument("--findings", required=True)
    c.add_argument("--manifest", required=True)
    a = ap.parse_args()

    if a.cmd == "snapshot":
        base = collect_baseline()
        json.dump(base, open(a.out, "w", encoding="utf-8"), indent=2)
        print("baseline: %d administrators, %d cron hooks, %d must-use plugins, %d PHP files in uploads" %
              (len(base["admins"]), len(base["cron_hooks"]), len(base["mu_plugins"]), len(base["uploads_php"])))
        return 0
    if a.cmd == "detect":
        try:
            found = detect(json.load(open(a.baseline, encoding="utf-8")))
        except DetectError as e:
            print("ERROR  " + str(e))
            return 2
        json.dump(found, open(a.out, "w", encoding="utf-8"), indent=2)
        print(render(found))
        return 1 if found else 0
    if a.cmd == "plan":
        found = json.load(open(a.findings, encoding="utf-8"))
        try:
            ver = must("the core version", wp("core", "version"))
            pl = must("the plugin list", wp("plugin", "list", "--fields=name,version", "--format=json"))
            th = must("the theme list", wp("theme", "list", "--fields=name,version", "--format=json"))
        except DetectError as e:
            print("ERROR  " + str(e))
            return 2
        steps, manual = cleanup_plan(found, ver.strip(), {x["name"]: x["version"] for x in json_rows(pl)}, {x["name"]: x["version"] for x in json_rows(th)})
        for st in steps:
            print("PLAN  " + st["label"])
        for m in manual:
            print("MANUAL  " + m)
        if a.run:
            return run_plan(steps, "out/admin_password.txt")
        return 0
    if a.cmd == "score":
        found = json.load(open(a.findings, encoding="utf-8"))
        manifest = json.load(open(a.manifest, encoding="utf-8"))
        hits, misses, unexplained = score(found, manifest)
        print("planted items detected: %d of %d" % (len(hits), len(manifest)))
        for m in misses:
            print("  MISSED  " + m)
        for f in unexplained:
            print("  UNEXPLAINED FINDING  %s %s" % (f["category"], f["item"]))
        return 0 if not misses and not unexplained else 1


if __name__ == "__main__":
    sys.exit(main())
