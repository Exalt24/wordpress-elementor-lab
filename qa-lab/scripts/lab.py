"""Bring the QA lab up and deploy the sample Grav site to its two environments.

    python scripts/lab.py up                  start Kiwi TCMS and both Grav containers, install Grav's theme and plugins
    python scripts/lab.py kiwi-init           migrate Kiwi's database and make its one lab user
    python scripts/lab.py deploy staging first    release-2 as first deployed to staging (two links carry a language prefix, no language switcher)
    python scripts/lab.py deploy staging fixed    the developer's fix on top of release-2 (switcher, x-default in the sitemap, links)
    python scripts/lab.py deploy live             release-2 with the fix to live, with the deploy mistake the lab models
    python scripts/lab.py fix-live                the correct Portuguese page to live (the fix after the live defect report)
    python scripts/lab.py down                    stop and remove everything, volumes too

Local only, throwaway passwords, Docker needed. The live deploy leaves out one paragraph on purpose:
it is the defect the QA run is meant to catch on live (see qa-lab/README.md).
"""
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error
import ssl
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
SITE = LAB / "site"
PROJECT = "qalab"
ENVS = {"staging": ("qa_grav_staging", 8101), "live": ("qa_grav_live", 8102)}
PLUGINS = ["sitemap", "langswitcher"]
USER = "/config/www/user"
THEME_TEMPLATES = f"{USER}/themes/quark2/templates"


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


def own(container):
    dexec(container, f"chown -R abc:users {USER}", user="root")


def clearcache(container):
    dexec(container, "cd /app/www/public && php bin/grav clearcache")


def system_yaml(port):
    """The shared system.yaml plus this environment's own base URL, so canonical links name the right host and port."""
    text = (SITE / "config" / "system.yaml").read_text(encoding="utf-8")
    return text.rstrip("\n") + f"\n\ncustom_base_url: 'http://localhost:{port}'\n"


def push_system_yaml(container, port):
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "system.yaml"
        target.write_text(system_yaml(port), encoding="utf-8")
        run(["docker", "cp", str(target), f"{container}:{USER}/config/system.yaml"])


def up():
    run(["docker", "compose", "-p", PROJECT, "up", "-d"])
    for env, (container, port) in ENVS.items():
        wait_http(f"http://localhost:{port}/")
        # Grav 2 serves nothing until a theme exists and redirects to its admin until an account exists,
        # so the lab disables both admin plugins and installs the Quark 2 theme and two plugins with GPM.
        dexec(container, f"mkdir -p {USER}/themes {USER}/config/plugins && chown -R abc:users {USER}", user="root")
        for plugin in ("admin2", "api"):
            dexec(container, f"printf 'enabled: false\\n' > {USER}/config/plugins/{plugin}.yaml")
        dexec(container, "cd /app/www/public && php bin/gpm install quark2 " + " ".join(PLUGINS) + " -y")
        for plugin in PLUGINS:
            dexec(container, f"printf 'enabled: true\\n' > {USER}/config/plugins/{plugin}.yaml")
        nav = f"{THEME_TEMPLATES}/partials/navigation.html.twig"
        dexec(container, f"test -f {nav}.orig || cp {nav} {nav}.orig")
        push_system_yaml(container, port)
        run(["docker", "cp", str(SITE / "config" / "site.yaml"), f"{container}:{USER}/config/site.yaml"])
        own(container)
        print(f"{env}: Grav ready on http://localhost:{port}/")
    print("Kiwi TCMS: https://localhost:8443/ (run `kiwi-init` once)")


def copy_tree(container, src, dest):
    run(["docker", "cp", f"{src}/.", f"{container}:{dest}/"])


def deploy(env, stage):
    container, port = ENVS[env]
    dexec(container, f"rm -rf {USER}/pages/*", user="root")
    push_system_yaml(container, port)  # every deploy starts from the shared settings, so a changed setting never outlives its test
    copy_tree(container, SITE / "release-2" / "pages", f"{USER}/pages")
    # The two theme files the developer changes for QA-101: put the originals back first, then add the fix when the stage has it.
    nav = f"{THEME_TEMPLATES}/partials/navigation.html.twig"
    dexec(container, f"cp {nav}.orig {nav}; rm -f {THEME_TEMPLATES}/sitemap.xml.twig", user="root")
    if stage == "first":
        copy_tree(container, SITE / "first-deploy" / "pages", f"{USER}/pages")
    else:
        copy_tree(container, SITE / "dev-fix" / "templates", THEME_TEMPLATES)
    if stage == "live":
        copy_tree(container, SITE / "live-deploy-defect" / "pages", f"{USER}/pages")
    own(container)
    clearcache(container)
    wait_http(f"http://localhost:{port}/en/treatment-information")
    print(f"{env}: release-2 deployed ({stage})")


def fix_live():
    container, port = ENVS["live"]
    src = SITE / "release-2" / "pages" / "02.treatment-information" / "default.pt.md"
    run(["docker", "cp", str(src), f"{container}:{USER}/pages/02.treatment-information/default.pt.md"])
    own(container)
    clearcache(container)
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
    args = sys.argv[1:]
    if args == ["up"]:
        up()
    elif args[:1] == ["deploy"] and args[1:2] == ["staging"] and args[2:3] in (["first"], ["fixed"]):
        deploy("staging", args[2])
    elif args == ["deploy", "live"]:
        deploy("live", "live")
    elif args == ["fix-live"]:
        fix_live()
    elif args == ["kiwi-init"]:
        kiwi_init()
    elif args == ["down"]:
        down()
    else:
        print(__doc__)
