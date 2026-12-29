#!/usr/bin/env python
"""Export the Crumb and Co bakery page from the local WordPress as a static site in lovable-lab/live/site/.

Contact Form 7 needs a running WordPress, so its scripts and hidden fields are dropped and the form posts to live/functions/api/message.js.
Run lovable-lab/scripts/run_lab.sh first. The asset download is the funnel lab's (funnel-lab/scripts/export_site.py)."""
import re
import shutil
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB.parent / "funnel-lab" / "scripts"))
import export_site  # noqa: E402

OUT = LAB / "live" / "site"
NOTE = '<p style="font-size:13px;opacity:.75">Crumb and Co is an invented bakery. Please use sample details.</p>'


def static_form(html):
    """Point the form at the Pages function and remove what only Contact Form 7's own script would use."""
    html, forms = re.subn(r'<form action="[^"]{0,200}" method="post" class="wpcf7-form[^"]{0,100}"[^>]{0,200}>',
                          '<form action="/api/message" method="post" class="wpcf7-form init crumb-form" aria-label="Contact form">', html)
    html = re.sub(r'<fieldset class="hidden-fields-container">[\s\S]{0,2000}?</fieldset>', "", html)
    for name, tag in (("your-name", "input"), ("your-email", "input"), ("your-message", "textarea")):
        html = re.sub(rf'<{tag}([^>]{{0,600}}name="{name}")', rf"<{tag} required\1", html)
    html = html.replace("</form>", NOTE + "</form>", 1)
    html = re.sub(r'<script[^>]{0,200}id="(?:contact-form-7|swv|wp-hooks|wp-i18n)[^"]{0,40}"[^>]{0,400}>[\s\S]{0,4000}?</script>\s{0,20}', "", html)
    if forms != 1:
        sys.exit(f"expected one Contact Form 7 form, found {forms}")
    return html


def own_site_name(html):
    """The local WordPress is shared with the funnel lab, whose setup.py names the whole site, so that name must not reach the bakery export."""
    html = re.sub(r"<title>Crumb and Co bakery &#8211; [^<]{0,100}</title>", "<title>Crumb and Co bakery</title>", html)
    html = re.sub(r"Crumb%20and%20Co%20bakery%20%E2%80%93%20[^\"]{0,100}(?=\")", "Crumb%20and%20Co%20bakery", html)
    return html.replace("Tidewell Kitchens and Baths", "Crumb and Co")


def main():
    with export_site.only_plugins("elementor", "contact-form-7"):
        html = export_site.fetch("/crumb-and-co/").decode("utf-8")
        shutil.rmtree(OUT, ignore_errors=True)
        queue = []
        html = static_form(export_site.clean_head(html))
        for match in export_site.ASSET.finditer(html):
            queue.append(match.group(1).replace("\\/", "/"))
        html = html.replace("http:\\/\\/localhost:8087", "").replace("http://localhost:8087", "").replace('href="/crumb-and-co/"', 'href="/"')
        html = own_site_name(html)
        OUT.mkdir(parents=True)
        (OUT / "index.html").write_text(html, encoding="utf-8", newline="\n")
        queue.extend(export_site.script_chunks())
        missing = export_site.download(queue, OUT)
    shutil.copytree(LAB / "live" / "static", OUT, dirs_exist_ok=True)
    files = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"exported {len(files)} files, {sum(p.stat().st_size for p in files) // 1024} KB")
    if missing or "localhost" in (OUT / "index.html").read_text(encoding="utf-8"):
        sys.exit(f"missing: {missing}, or a local address is left in the page")


if __name__ == "__main__":
    main()
