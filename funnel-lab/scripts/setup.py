#!/usr/bin/env python
"""Stand up the local WordPress for the funnel pages: the repo's docker-compose services, Elementor, Hello Elementor, the two photos and
the five empty page shells. Writes funnel-lab/.pages.json (page ids and media URLs) for scripts/build_funnel.cjs. Safe to run twice."""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parent
BASE = "http://localhost:8087"
PAGES = {
    "home": "Tidewell Kitchens and Baths",
    "bathrooms": "Bathroom design",
    "lp-a": "Free kitchen and bathroom design",
    "lp-b": "Book a design visit",
    "thank-you": "Thank you",
}
IMAGES = ["kitchen.jpg", "bathroom.jpg"]


def compose(*args, check=True):
    r = subprocess.run(["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if check and r.returncode:
        sys.exit(f"docker compose {' '.join(args)} failed:\n{r.stderr[-800:]}")
    return r


def wp(*args, check=True):
    return compose("run", "--rm", "-T", "cli", "wp", "--path=/var/www/html", *args, check=check).stdout.strip()


def main():
    compose("up", "-d", "db", "wordpress")
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/wp-admin/install.php", timeout=5).close()
            break
        except (urllib.error.URLError, OSError):
            time.sleep(3)
    wp("core", "install", f"--url={BASE}", "--title=Tidewell", "--admin_user=admin", "--admin_password=admin-local-only",
       "--admin_email=lab@example.com", "--skip-email", check=False)
    wp("plugin", "install", "elementor", "--activate")
    wp("theme", "install", "hello-elementor", "--activate")
    wp("rewrite", "structure", "/%postname%/", "--hard")
    wp("option", "update", "blogname", "Tidewell Kitchens and Baths")
    state = {"pages": {}, "images": {}, "elementor": wp("plugin", "get", "elementor", "--field=version")}
    for name in IMAGES:
        compose("cp", str(LAB / "images" / name), f"wordpress:/tmp/{name}")
        compose("exec", "-T", "wordpress", "sh", "-c", f"cp /tmp/{name} /var/www/html/{name} && chmod 644 /var/www/html/{name}")
        found = wp("post", "list", "--post_type=attachment", f"--name={name.split('.')[0]}", "--field=ID", check=False)
        mid = found.split()[0] if found else wp("media", "import", f"/var/www/html/{name}", "--porcelain").split()[-1]
        state["images"][name.split(".")[0]] = {"id": int(mid), "url": wp("post", "get", mid, "--field=guid").split()[-1]}
    for slug, title in PAGES.items():
        found = wp("post", "list", "--post_type=page", f"--name={slug}", "--field=ID")
        pid = found.split()[0] if found else wp("post", "create", "--post_type=page", f"--post_title={title}", f"--post_name={slug}",
                                                "--post_status=publish", "--porcelain").split()[-1]
        wp("post", "meta", "update", pid, "_elementor_edit_mode", "builder")
        wp("post", "meta", "update", pid, "_wp_page_template", "elementor_canvas")
        state["pages"][slug] = int(pid)
    wp("option", "update", "show_on_front", "page")
    wp("option", "update", "page_on_front", str(state["pages"]["home"]))
    (LAB / ".pages.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(json.dumps(state))


if __name__ == "__main__":
    main()
