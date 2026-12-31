#!/usr/bin/env python
"""Stand up the local WordPress for this site: Elementor, Hello Elementor, the WebP photos in the media library with their alt text,
and ten empty page shells. Writes local-service-lab/.pages.json for scripts/build_site.cjs. Safe to run twice.
Run scripts/photos.py first. Stop it afterwards with: python local-service-lab/scripts/setup.py --down"""
import json
import sys
import time
import urllib.error
import urllib.request

import lab  # sets the compose project before the funnel lab's helpers are used

BASE = "http://localhost:8087"
SITE = json.loads((lab.LAB / "wp" / "mu-plugins" / "site.json").read_text(encoding="utf-8"))
SOURCES = json.loads((lab.LAB / "photos" / "sources.json").read_text(encoding="utf-8"))
funnel_setup = lab.funnel("setup")
compose, wp = funnel_setup.compose, funnel_setup.wp


def note(name, entry, numbers):
    """What the media library shows beside the picture: how small it became and where it came from."""
    before = name.endswith("-before")
    worn = " The wear on this copy was painted in code." if before else ""
    return (f"Source JPEG {round(numbers['source_bytes'] / 1024)} KB, saved as WebP {round(numbers['webp_bytes'] / 1024)} KB "  # rounded as WordPress rounds its file size
            f"at {numbers['width']}x{numbers['height']}.{worn} {entry['license']}: {entry['page']}")


def media():
    report = json.loads((lab.LAB / "photos" / "report.json").read_text(encoding="utf-8"))
    images = {}
    compose("exec", "-T", "wordpress", "mkdir", "-p", "/var/www/html/lsl-import")
    for name, numbers in report.items():
        entry = SOURCES[name.removesuffix("-before")]
        alt = entry["alt"] if not name.endswith("-before") else f"Before refinishing, worn and stained: {entry['alt'][0].lower()}{entry['alt'][1:]}"
        compose("cp", str(lab.LAB / "photos" / "webp" / f"{name}.webp"), f"wordpress:/var/www/html/lsl-import/{name}.webp")
        compose("exec", "-T", "wordpress", "chmod", "644", f"/var/www/html/lsl-import/{name}.webp")
        for old in wp("post", "list", "--post_type=attachment", f"--name={name}", "--field=ID", check=False).split():
            wp("post", "delete", old, "--force")  # imported again each run, so an edited photo reaches the library
        mid = wp("media", "import", f"/var/www/html/lsl-import/{name}.webp", f"--title={name}", "--porcelain").split()[-1]
        wp("post", "meta", "update", mid, "_wp_attachment_image_alt", alt)
        wp("post", "update", mid, f"--post_content={note(name, entry, numbers)}")
        images[name] = {"id": int(mid), "url": wp("post", "get", mid, "--field=guid").split()[-1]}
        print("media", name, mid)
    return images


def main():
    if "--down" in sys.argv[1:]:
        compose("down", "--volumes", "--remove-orphans")
        print("local site removed")
        return
    compose("up", "-d", "db", "wordpress")
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/wp-admin/install.php", timeout=5).close()
            break
        except (urllib.error.URLError, OSError):
            time.sleep(3)
    wp("core", "install", f"--url={BASE}", f"--title={SITE['business']['name']}", "--admin_user=admin", "--admin_password=admin-local-only",
       "--admin_email=lab@example.com", "--skip-email", check=False)
    compose("exec", "-T", "wordpress", "sh", "-c", "mkdir -p /var/www/html/wp-content/uploads && chown -R www-data:www-data /var/www/html/wp-content/uploads")
    wp("plugin", "install", "elementor", "--activate")
    wp("theme", "install", "hello-elementor", "--activate")
    wp("rewrite", "structure", "/%postname%/", "--hard")
    wp("option", "update", "blogdescription", "")
    for option, value in (("elementor_css_print_method", "internal"), ("elementor_disable_color_schemes", "yes"), ("elementor_disable_typography_schemes", "yes")):
        wp("option", "update", option, value)
    state = {"pages": {}, "images": media(), "elementor": wp("plugin", "get", "elementor", "--field=version")}
    for slug, page in SITE["pages"].items():
        found = wp("post", "list", "--post_type=page", f"--name={slug}", "--field=ID")
        title = page["title"].split(" | ")[0]
        pid = found.split()[0] if found else wp("post", "create", "--post_type=page", f"--post_title={title}", f"--post_name={slug}",
                                                "--post_status=publish", "--porcelain").split()[-1]
        wp("post", "meta", "update", pid, "_elementor_edit_mode", "builder")
        wp("post", "meta", "update", pid, "_wp_page_template", "elementor_canvas")
        state["pages"][slug] = int(pid)
    wp("option", "update", "show_on_front", "page")
    wp("option", "update", "page_on_front", str(state["pages"]["home"]))
    (lab.LAB / ".pages.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"{len(state['pages'])} pages and {len(state['images'])} pictures ready, Elementor {state['elementor']}")


if __name__ == "__main__":
    main()
