"""Bring the QA lab up and deploy the sample Grav site to its two environments.

    python scripts/lab.py up                 start Kiwi TCMS and both Grav containers, install Grav's theme and plugins
    python scripts/lab.py deploy staging     release-2 to staging
    python scripts/lab.py deploy live        release-2 to live, with the deploy mistake the lab models
    python scripts/lab.py fix-live           the corrected file to live (the developer's fix after the defect report)
    python scripts/lab.py kiwi-init          migrate Kiwi's database and make its one lab user
    python scripts/lab.py down               stop and remove everything (volumes too)

Local only, throwaway passwords, Docker needed. The live deploy leaves out one paragraph on purpose:
it is the defect the QA run is meant to catch on live (see qa-lab/README.md).
"""
import subprocess
import sys
import time
import urllib.request
import urllib.error
import ssl
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
PROJECT = "qalab"
ENVS = {"staging": ("qa_grav_staging", 8101), "live": ("qa_grav_live", 8102)}
PLUGINS = ["sitemap", "langswitcher"]


def run(args, check=True, quiet=False):
    try:
        p = subprocess.run(args, capture_output=True, text=True, cwd=LAB, timeout=600)
    except subprocess.TimeoutExpired:
        sys.exit("TIMED OUT after 600 s: " + " ".join(args))
    if check and p.returncode != 0:
        sys.exit("FAILED: " + " ".join(args) + "\n" + (p.stdout + p.stderr)[-1500:])
    if not quiet and p.stdout.strip():
        print(p.stdout.strip()[-400:])
    return p


def dexec(container, cmd, user="abc"):
    return run(["docker", "exec", "-u", user, container, "sh", "-c", cmd], quiet=True)


def wait_http(url, tries=40, insecure=False):
    ctx = ssl._create_unverified_context() if insecure else None
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=5, context=ctx)
            return True
        except urllib.error.HTTPError:
            return True  # any HTTP answer means the server is up
        except Exception:
            time.sleep(3)
    sys.exit("no answer from " + url)


def up():
    run(["docker", "compose", "-p", PROJECT, "up", "-d"])
    for env, (container, port) in ENVS.items():
        wait_http(f"http://localhost:{port}/")
        # Grav 2 serves nothing until a theme exists and redirects to its admin until an account exists,
        # so the lab disables both admin plugins and installs the Quark 2 theme and two plugins with GPM.
        dexec(container, "mkdir -p /config/www/user/themes /config/www/user/config/plugins && chown -R abc:users /config/www/user", user="root")
        for plugin in ("admin2", "api"):
            dexec(container, f"printf 'enabled: false\\n' > /config/www/user/config/plugins/{plugin}.yaml")
        dexec(container, "cd /app/www/public && php bin/gpm install quark2 " + " ".join(PLUGINS) + " -y")
        for plugin in PLUGINS:
            dexec(container, f"printf 'enabled: true\\n' > /config/www/user/config/plugins/{plugin}.yaml")
        for name in ("system.yaml", "site.yaml"):
            run(["docker", "cp", str(LAB / "site" / "config" / name), f"{container}:/config/www/user/config/{name}"])
        dexec(container, "chown -R abc:users /config/www/user", user="root")
        print(f"{env}: Grav ready on http://localhost:{port}/")
    print("Kiwi TCMS: https://localhost:8443/ (run `kiwi-init` once)")


def _copy_pages(container, src):
    run(["docker", "cp", f"{src}/.", f"{container}:/config/www/user/pages/"])


def deploy(env, defect=False):
    container, port = ENVS[env]
    dexec(container, "rm -rf /config/www/user/pages/*", user="root")
    _copy_pages(container, LAB / "site" / "release-2" / "pages")
    if defect:
        _copy_pages(container, LAB / "site" / "live-deploy-defect" / "pages")
    dexec(container, "chown -R abc:users /config/www/user && cd /app/www/public && php bin/grav clearcache")
    wait_http(f"http://localhost:{port}/en/treatment-information")
    print(f"{env}: release-2 deployed" + (" with the missing paragraph" if defect else ""))


def fix_live():
    container, port = ENVS["live"]
    src = LAB / "site" / "release-2" / "pages" / "02.treatment-information" / "default.pt.md"
    run(["docker", "cp", str(src), f"{container}:/config/www/user/pages/02.treatment-information/default.pt.md"])
    dexec(container, "chown -R abc:users /config/www/user && cd /app/www/public && php bin/grav clearcache")
    print("live: the Portuguese Treatment information page was replaced with the release-2 file")


def kiwi_init():
    wait_http("https://localhost:8443/accounts/login/", insecure=True)
    run(["docker", "exec", "qa_kiwi_web", "/Kiwi/manage.py", "migrate"], quiet=True)
    run(["docker", "exec", "-e", "DJANGO_SUPERUSER_PASSWORD=qa-lab-only", "qa_kiwi_web", "/Kiwi/manage.py",
         "createsuperuser", "--noinput", "--username", "qa", "--email", "qa@lab.test"], check=False)
    print("Kiwi TCMS ready: https://localhost:8443/ (user qa, a throwaway lab password)")


def down():
    run(["docker", "compose", "-p", PROJECT, "down", "-v"])


if __name__ == "__main__":
    cmd = sys.argv[1:2]
    if cmd == ["up"]:
        up()
    elif cmd == ["deploy"] and sys.argv[2:3] == ["staging"]:
        deploy("staging")
    elif cmd == ["deploy"] and sys.argv[2:3] == ["live"]:
        deploy("live", defect=True)
    elif cmd == ["fix-live"]:
        fix_live()
    elif cmd == ["kiwi-init"]:
        kiwi_init()
    elif cmd == ["down"]:
        down()
    else:
        print(__doc__)
