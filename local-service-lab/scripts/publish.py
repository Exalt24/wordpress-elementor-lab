#!/usr/bin/env python
"""Export the site, check it, and deploy it to Cloudflare Pages. Nothing is deployed when a heading, alt text or schema check fails.

Needs a signed-in wrangler, or CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in the environment."""
import shutil
import subprocess
import sys

import check_site
import export_static


def main():
    export_static.main()
    if check_site.main([]):
        sys.exit("not deployed: fix the faults above")
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    subprocess.run([npx, "--yes", "wrangler@4", "pages", "deploy", "--branch", "main", "--commit-dirty=true"],
                   cwd=export_static.lab.LAB / "live", check=True, timeout=600)


if __name__ == "__main__":
    main()
