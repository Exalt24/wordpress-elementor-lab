#!/usr/bin/env python
"""Export the five published Elementor pages from the local WordPress as a static site in funnel-lab/site/.

Every stylesheet, script, image and font the pages load from WordPress is downloaded and the addresses are rewritten to the site root.
The two landing page versions are written to /lp-a/ and /lp-b/; functions/free-design.js serves one of them at /free-design.
Run scripts/build_funnel.cjs first. Exit 1 if any referenced file is missing or a local address is left in the output."""
import contextlib
import posixpath
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
OUT = LAB / "site"
BASE = "http://localhost:8087"
PAGES = {"home": "", "bathrooms": "bathrooms", "lp-a": "lp-a", "lp-b": "lp-b", "thank-you": "thank-you"}
ASSET = re.compile(r"""(?:http:\\?/\\?/localhost:8087)?((?:\\?/)(?:wp-content|wp-includes)\\?/[^"'\s()<>,?#]{1,300}\.[a-zA-Z0-9]{2,5})(\?[^"'\s()<>,]{0,200})?""")
CSS_URL = re.compile(r"""url\(\s{0,20}['"]?(?!data:|https?:)([^'")?#]{1,300})[^'")]{0,300}['"]?\s{0,20}\)""")

HEADERS = {}


def fetch(path):
    request = urllib.request.Request(BASE + urllib.parse.quote(path, safe="/%"), headers=HEADERS)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def clean_head(html):
    """Drop what only a running WordPress answers: API discovery, feeds, shortlinks, the emoji loader and speculation rules."""
    for pattern in (
        r"<link[^>]{1,400}rel=['\"](?:https://api\.w\.org/|EditURI|wlwmanifest|shortlink|alternate|profile|pingback|canonical)['\"][^>]{0,400}>\s{0,20}",
        r"<meta name=['\"]generator['\"][^>]{0,400}>\s{0,20}",
        r"<script[^>]{1,400}id=['\"]wp-emoji-settings['\"][\s\S]{0,4000}?</script>\s{0,20}",
        r"<script[^>]{0,400}>[^<]{0,2000}(?:wpEmojiSettings|wp-emoji-loader)[\s\S]{0,4000}?</script>\s{0,20}",
        r"<script type=['\"]speculationrules['\"]>[\s\S]{0,4000}?</script>\s{0,20}",
    ):
        html = re.sub(pattern, "", html)
    return html


def script_chunks():
    """Elementor asks for these while the page runs, so no HTML names them: list the folder in the container and take every one."""
    folder = "wp-content/plugins/elementor/assets/js/chunks"
    run = subprocess.run(["docker", "compose", "exec", "-T", "wordpress", "ls", f"/var/www/html/{folder}"], cwd=LAB.parent, capture_output=True,
                         text=True, encoding="utf-8", timeout=120, check=True)
    return [f"/{folder}/{name}" for name in run.stdout.split() if name.endswith(".min.js")]


@contextlib.contextmanager
def only_plugins(*keep):
    """The shop, checkout and split test plugins add their own styles and scripts to every page, so the export's requests load without them.

    wp/mu-plugins/export-plugins.php filters the plugin list for requests that carry the header, so nothing is switched off in the database."""
    HEADERS["X-Export-Plugins"] = ",".join(keep)
    try:
        yield
    finally:
        HEADERS.clear()


def download(queue, out):
    """Fetch every queued asset, and whatever its stylesheets point at, into the output folder. Returns what was missing."""
    seen, missing = set(), []

    def localise(text):
        for match in ASSET.finditer(text):
            queue.append(match.group(1).replace("\\/", "/"))
        return text.replace("http:\\/\\/localhost:8087", "").replace("http://localhost:8087", "")

    while queue:
        path = queue.pop()
        if path in seen:
            continue
        seen.add(path)
        try:
            body = fetch(path)
        except urllib.error.HTTPError as error:
            missing.append(f"{path} ({error.code})")
            continue
        if path.endswith(".css"):
            text = body.decode("utf-8", "replace")
            for match in CSS_URL.finditer(text):
                ref = match.group(1)
                if not ref.startswith("/"):
                    ref = posixpath.normpath(posixpath.join(posixpath.dirname(path), ref))
                queue.append(ref)
            body = localise(text).encode("utf-8")
        target = out / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    return missing


def main():
    with only_plugins("elementor"):
        export()


def export():
    shutil.rmtree(OUT, ignore_errors=True)
    queue = []

    def localise(text):
        for match in ASSET.finditer(text):
            queue.append(match.group(1).replace("\\/", "/"))
        return text.replace("http:\\/\\/localhost:8087", "").replace("http://localhost:8087", "")

    for slug, folder in PAGES.items():
        html = fetch(f"/{folder}/" if folder else "/").decode("utf-8")
        html = localise(clean_head(html))
        variant = ""
        if slug.startswith("lp-"):
            html = html.replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1)
            variant = f' data-variant="{slug[-1]}"'
        html = html.replace("</head>", f'<script src="/track.js"{variant}></script>\n</head>', 1)
        target = OUT / folder / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8", newline="\n")
    queue.extend(script_chunks())
    missing = download(queue, OUT)
    shutil.copytree(LAB / "static", OUT, dirs_exist_ok=True)
    left = [str(p.relative_to(OUT)) for p in OUT.rglob("*.html") if "localhost" in p.read_text(encoding="utf-8")]
    files = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"exported {len(files)} files, {sum(p.stat().st_size for p in files) // 1024} KB")
    if missing or left:
        print("missing:", missing, "local address left in:", left)
        sys.exit(1)


if __name__ == "__main__":
    main()
