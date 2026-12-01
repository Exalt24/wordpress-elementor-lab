# LIFESPAN: permanent
"""Builds the lab-widget packages the update feed serves, from feed-src/ into feed/, and writes feed/feed.json for the offered version.

    python scripts/build_feed.py            builds every zip and offers nothing (feed.json holds the installed 1.0.0)
    python scripts/build_feed.py --offer 1.1.0
The zips are built with a fixed timestamp so the same source always gives the same bytes.
"""
import json
import os
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "feed-src")
OUT = os.path.join(ROOT, "feed")
PACKAGE_URL = "http://host.docker.internal:8093/lab-feed/lab-widget-{}.zip"


def build_zip(version):
    src = os.path.join(SRC, "lab-widget-" + version, "lab-widget.php")
    target = os.path.join(OUT, "lab-widget-" + version + ".zip")
    info = zipfile.ZipInfo("lab-widget/lab-widget.php", date_time=(2026, 1, 1, 0, 0, 0))
    info.external_attr = 0o644 << 16
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        with open(src, "rb") as f:
            z.writestr(info, f.read())
    return target


def feed_for(version):
    return {"lab-widget/lab-widget.php": {"version": version, "package": PACKAGE_URL.format(version)}}


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    versions = sorted(d.split("-")[-1] for d in os.listdir(SRC) if d.startswith("lab-widget-"))
    for v in versions:
        build_zip(v)
    offer = "1.0.0"
    if "--offer" in argv:
        offer = argv[argv.index("--offer") + 1]
        if offer not in versions:
            print("no such version: " + offer)
            return 2
    with open(os.path.join(OUT, "feed.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(feed_for(offer), f, indent=2)
        f.write("\n")
    print("built " + ", ".join(versions) + "; the feed offers " + offer)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
