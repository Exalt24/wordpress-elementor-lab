#!/usr/bin/env python3
# LIFESPAN: permanent
"""Builds the proxy lab from nothing, runs the checks once correct and once per deliberate fault, writes proxy-lab/docs/run_*.txt, and tears it down.

    python proxy-lab/scripts/run_lab.py            # full run, then docker compose down -v and the Worker stopped
    python proxy-lab/scripts/run_lab.py --keep     # leave the stack and the Worker running

Needs Docker, Node with npm, and Python 3. The Worker runs in workerd through wrangler dev on https://localhost:8787 (self signed certificate).
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.request

LAB = pathlib.Path(__file__).resolve().parent.parent
WORKER = LAB / "worker"
DOCS = LAB / "docs"
PUBLIC = "https://localhost:8787"
ORIGINS = "127.0.0.1:8090,127.0.0.1:8091"
sys.path.insert(0, str(LAB / "scripts"))
import proxy_check  # noqa: E402

# (run name, LAB_BREAK for WordPress, Worker REWRITE_LOCATION, what the check must name)
SCENARIOS = [
    ("correct", "", "on", None),
    ("no_forwarded_proto", "no-forwarded-proto", "on", "redirect loop"),  # FORCE_SSL_ADMIN sends /wp-admin/ to https, WordPress sees http again, round and round
    ("no_forwarded_host", "no-forwarded-host", "on", "redirect loop"),
    ("home_on_origin", "home-on-origin", "on", "no usable answer"),
    ("home_on_origin_no_location_rewrite", "home-on-origin", "off", "left the public host"),
]


def run(cmd, env=None, check=True, cwd=LAB):
    full = dict(os.environ, MSYS_NO_PATHCONV="1")
    full.update(env or {})
    r = subprocess.run(cmd, cwd=cwd, env=full, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=480)
    if check and r.returncode != 0:
        raise SystemExit("command failed: %s\n%s\n%s" % (" ".join(cmd), r.stdout[-2000:], r.stderr[-2000:]))
    return r


def wp(*args):
    return run(["docker", "compose", "run", "--rm", "-T", "cli", "php", "-d", "memory_limit=512M", "/usr/local/bin/wp", "--path=/var/www/html", *args])


def wait_for(url, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        try:
            proxy_check.fetch(url, timeout=3)  # one request, redirects not followed: the first answer of an origin is enough
            return True
        except Exception:
            time.sleep(2)
    return False


def start_worker(rewrite):
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    log = open(DOCS / ".worker.log", "w", encoding="utf-8")
    proc = subprocess.Popen([npx, "wrangler", "dev", "--port", "8787", "--local-protocol", "https", "--var", "REWRITE_LOCATION:" + rewrite],
                            cwd=WORKER, stdout=log, stderr=subprocess.STDOUT)
    end = time.time() + 90
    while time.time() < end:
        if "Ready on" in (DOCS / ".worker.log").read_text(encoding="utf-8", errors="replace"):
            return proc
        time.sleep(1)
    stop_worker(proc)
    raise SystemExit("the Worker did not start")


def stop_worker(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=60)
    else:
        proc.terminate()


def audit_text(args):
    import contextlib
    import io
    import content_audit
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = content_audit.main([PUBLIC, "--origins", ORIGINS, "--insecure", "--connect-ip", "127.0.0.1", "--show", "40", *args])
    return code, buf.getvalue()


def content_stage():
    """300 posts with an image each and planted migration faults: audit, fix the fixable class with WP-CLI search-replace, audit again."""
    print(wp("eval-file", "/seed/seed_content.php").stdout.strip())
    code1, before = audit_text([])
    (DOCS / "content_audit_before.txt").write_text("after seeding: six posts name the old origin address, two posts have a missing image\n" + before, encoding="utf-8")
    sr = wp("search-replace", "http://127.0.0.1:8090/blog", PUBLIC + "/blog", "--all-tables", "--report-changed-only").stdout
    (DOCS / "content_fix.txt").write_text("wp search-replace http://127.0.0.1:8090/blog " + PUBLIC + "/blog --all-tables --report-changed-only\n" + sr, encoding="utf-8")
    code2, after = audit_text([])
    (DOCS / "content_audit_after.txt").write_text("after the search-replace: the two missing images are still named\n" + after, encoding="utf-8")
    found = re.search(r"(\d{1,6}) problem\(s\)", before)
    ok1 = code1 != 0 and "origin address" in before and "broken image" in before and bool(found) and int(found.group(1)) >= 8
    ok2 = code2 != 0 and "origin address" not in after and "2 problem(s)" in after
    print("%-40s %s" % ("content_before_fix", "as expected" if ok1 else "NOT AS EXPECTED"))
    print("%-40s %s" % ("content_after_fix", "as expected" if ok2 else "NOT AS EXPECTED"))
    return {"content_before_fix": ok1, "content_after_fix": ok2}


def main():
    keep = "--keep" in sys.argv
    DOCS.mkdir(exist_ok=True)
    if not (WORKER / "node_modules").exists():
        run([shutil.which("npm") or "npm", "install"], cwd=WORKER)
    run(["docker", "compose", "up", "-d", "db", "wordpress", "site"])
    for _ in range(60):
        if run(["docker", "compose", "exec", "-T", "wordpress", "sh", "-c", "test -f /var/www/html/wp-config.php"], check=False).returncode == 0:
            break
        time.sleep(2)
    wp("core", "install", "--url=" + PUBLIC + "/blog", "--title=Proxy Lab Blog", "--admin_user=admin", "--admin_password=admin-local-only",
       "--admin_email=lab@example.com", "--skip-email")
    wp("rewrite", "structure", "/%postname%/", "--hard")
    results = {}
    worker = None
    try:
        for name, brk, rewrite, expect in SCENARIOS:
            run(["docker", "compose", "up", "-d", "--force-recreate", "wordpress"], env={"LAB_BREAK": brk})
            if not wait_for("http://127.0.0.1:8090/blog/"):
                raise SystemExit("WordPress did not come up for " + name)
            if worker is None or getattr(worker, "rewrite", None) != rewrite:
                if worker:
                    stop_worker(worker)
                worker = start_worker(rewrite)
                worker.rewrite = rewrite
            time.sleep(2)
            import io
            import contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = proxy_check.main([PUBLIC, "--origins", ORIGINS, "--insecure", "--connect-ip", "127.0.0.1"])
            out = buf.getvalue()
            header = "run: %s | WordPress LAB_BREAK=%r | Worker REWRITE_LOCATION=%s\n" % (name, brk, rewrite)
            (DOCS / ("run_" + name + ".txt")).write_text(header + out, encoding="utf-8")
            ok = (code == 0) if expect is None else (code != 0 and expect in out)
            results[name] = ok
            print("%-40s %s" % (name, "as expected" if ok else "NOT AS EXPECTED"))
            if name == "correct":
                results.update(content_stage())
    finally:
        if worker and not keep:
            stop_worker(worker)
        if not keep:
            run(["docker", "compose", "down", "-v"], check=False)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
