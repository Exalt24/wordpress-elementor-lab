# LIFESPAN: permanent
"""Builds the directory lab from nothing, checks it in a real browser and takes it down.

    python directory-lab/scripts/run_lab.py            build, check, write docs/run_checks.txt, remove everything
    python directory-lab/scripts/run_lab.py --keep     build and leave it running on http://localhost:8120
    python directory-lab/scripts/run_lab.py --no-check build and seed only (implies --keep)

Needs Docker, node with Playwright and a Chromium for it. Everything runs on loopback; the sample data is invented.
"""
import argparse
import os
import subprocess
import sys
import time
import urllib.request

LAB = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
URL = "http://localhost:8120"


def sh(args, timeout=600, check=True):
    out = subprocess.run(args, cwd=LAB, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if check and out.returncode != 0:
        print(out.stdout[-2000:] + out.stderr[-2000:])
        raise SystemExit("failed: " + " ".join(args))
    return out


def wp(*args, timeout=600):
    return sh(["docker", "compose", "run", "--rm", "cli", "wp", *args], timeout=timeout)


def wait_for_site(seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(URL + "/wp-login.php", timeout=5) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        time.sleep(1.5)
    raise SystemExit("the site did not come up")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--no-check", action="store_true")
    a = ap.parse_args()
    keep = a.keep or a.no_check
    sh(["docker", "compose", "down", "-v"], check=False)
    sh(["docker", "compose", "up", "-d"])
    try:
        wait_for_site()
        wp("core", "install", "--url=" + URL, "--title=Harbor Street Business Directory", "--admin_user=labadmin",
           "--admin_password=lab-admin-local-only", "--admin_email=admin@example.test", "--skip-email")
        wp("plugin", "install", "directorist", "woocommerce", "--activate", timeout=900)
        versions = wp("plugin", "list", "--fields=name,version", "--format=csv").stdout
        print(versions.strip())
        print(wp("eval-file", "/lab/seed_directory.php").stdout.strip().splitlines()[-1])
        code = 0
        if not a.no_check:
            out = subprocess.run(["node", os.path.join("scripts", "live_check.cjs")], cwd=LAB, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
            report = out.stdout + out.stderr
            print(report)
            with open(os.path.join(LAB, "docs", "run_checks.txt"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(versions.strip() + "\n\n" + report)
            code = out.returncode
        return code
    finally:
        if not keep:
            sh(["docker", "compose", "down", "-v"], check=False)


if __name__ == "__main__":
    sys.exit(main())
