#!/usr/bin/env python
"""Export the published pages from the local WordPress as a static site in local-service-lab/live/site/, with robots.txt and a sitemap.

The asset download is the funnel lab's (funnel-lab/scripts/export_site.py). Run scripts/build_site.cjs first.
Exit 1 if any referenced file is missing or a local address is left in the output."""
import json
import shutil
import sys

import lab

export_site = lab.funnel("export_site")
OUT = lab.LAB / "live" / "site"
SITE = json.loads((lab.LAB / "wp" / "mu-plugins" / "site.json").read_text(encoding="utf-8"))
HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
/wp-content/*
  Cache-Control: public, max-age=31536000, immutable
/wp-includes/*
  Cache-Control: public, max-age=31536000, immutable
"""


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    queue = []

    def localise(text):
        for match in export_site.ASSET.finditer(text):
            queue.append(match.group(1).replace("\\/", "/"))
        return text.replace("http:\\/\\/localhost:8087", "").replace("http://localhost:8087", "")

    for page in SITE["pages"].values():
        folder = page["path"].strip("/")
        html = localise(export_site.clean_head(export_site.fetch(page["path"]).decode("utf-8")))
        # clean_head drops every canonical and alternate link WordPress writes, the plugin's own canonical among them.
        html = html.replace("</head>", f'<link rel="canonical" href="{SITE["public_url"]}{page["path"]}">\n<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n</head>', 1)
        target = OUT / folder / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8", newline="\n")
    missing = export_site.download(queue, OUT)
    urls = "".join(f"  <url><loc>{SITE['public_url']}{p['path']}</loc></url>\n" for p in SITE["pages"].values() if not p.get("noindex"))
    files = {
        "sitemap.xml": f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
        "robots.txt": f"User-agent: *\nAllow: /\nSitemap: {SITE['public_url']}/sitemap.xml\n",
        "_headers": HEADERS,
        "favicon.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#12263a"/>'
                       '<path d="M6 17h20v2a7 7 0 0 1-7 7h-6a7 7 0 0 1-7-7z" fill="#fff"/><circle cx="21" cy="9" r="3" fill="#b45309"/></svg>\n',
    }
    for name, text in files.items():
        (OUT / name).write_text(text, encoding="utf-8", newline="\n")
    left = [str(p.relative_to(OUT)) for p in OUT.rglob("*.html") if "localhost" in p.read_text(encoding="utf-8")]
    exported = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"exported {len(exported)} files, {sum(p.stat().st_size for p in exported) // 1024} KB")
    if missing or left:
        print("missing:", missing, "local address left in:", left)
        sys.exit(1)


if __name__ == "__main__":
    main()
