# LIFESPAN: permanent
"""Builds a tax season print kit and its landing page from marketing-lab/print-kit/kit.json.

    python marketing-lab/scripts/render_print.py [out_dir]

Writes an EDDM postcard (9 x 6.25 in, two sides) and a letter flyer as print PDFs with 0.125 in bleed, PNG previews of each, and landing.html.
Each printed piece carries its own QR code, tagged with utm_source=print and utm_content=<piece>, so scans can be told apart in analytics.
Rendering needs Playwright with Chromium, segno (QR) and PyMuPDF (previews); the HTML and URL functions need only segno.
"""
import html
import io
import json
import os
import sys
from urllib.parse import urlencode

import segno

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "print-kit"))
BLEED = 0.125
# trim sizes in inches, width x height
PIECES = {"postcard_front": (9.0, 6.25), "postcard_back": (9.0, 6.25), "flyer": (8.5, 11.0)}
SAFE = 0.25  # text stays at least this far inside the trim line


def load_kit():
    with open(os.path.join(ROOT, "kit.json"), encoding="utf-8") as f:
        return json.load(f)


def tracked_url(kit, piece):
    medium = "eddm" if piece.startswith("postcard") else "flyer"
    query = urlencode({"utm_source": "print", "utm_medium": medium, "utm_campaign": kit["campaign"], "utm_content": piece})
    return kit["landing_url"] + "?" + query


def qr_svg(url, ink="#000000"):
    buf = io.BytesIO()
    # a four module quiet zone on white, error level M: the usual print settings
    segno.make(url, error="m").save(buf, kind="svg", border=4, dark=ink, light="#ffffff", xmldecl=False, svgns=True, omitsize=True)
    return buf.getvalue().decode("utf-8")


def _css(kit, width, height):
    p = kit["palette"]
    w, h = width + 2 * BLEED, height + 2 * BLEED
    return """@page{size:%sin %sin;margin:0}
*{box-sizing:border-box}
html,body{margin:0;width:%sin;height:%sin;background:%s;color:%s;font-family:'Segoe UI',Arial,sans-serif;-webkit-print-color-adjust:exact}
.page{position:relative;width:%sin;height:%sin;overflow:hidden}
.in{position:absolute;left:%sin;top:%sin;right:%sin;bottom:%sin}
h1{margin:0;font-family:Georgia,serif;line-height:1.08}
p,ul{margin:0}ul{padding-left:1.1em;line-height:1.45}
.band{position:absolute;left:0;right:0;background:%s;color:%s}
.firm{font-weight:700;letter-spacing:.02em}
.offer{color:%s;font-weight:700}
.qr{background:#fff;padding:.04in}.qr svg{display:block;width:100%%;height:100%%}
""" % (w, h, w, h, p["paper"], p["ink"], w, h, BLEED + SAFE, BLEED + SAFE, BLEED + SAFE, BLEED + SAFE, p["band"], p["band_text"], p["accent"])


def steps_html(kit):
    box = '<div style="flex:1;border-top:4px solid %s;padding-top:.1in"><div style="font-size:24pt;font-weight:700;color:%s">%d</div><div style="font-size:12.5pt">%s</div></div>'
    accent = kit["palette"]["accent"]
    return "".join(box % (accent, accent, n, html.escape(s)) for n, s in enumerate(kit["steps"], 1))


def html_for(piece, kit):
    width, height = PIECES[piece]
    e = {k: html.escape(v) for k, v in kit.items() if isinstance(v, str)}
    items = lambda key: "".join("<li>%s</li>" % html.escape(x) for x in kit[key])
    qr = qr_svg(tracked_url(kit, piece))
    if piece == "postcard_front":
        body = """<div class="band" style="top:0;height:1.3in"></div>
<div class="in">
<div class="firm" style="position:absolute;top:0;left:0;color:%s;font-size:22pt">%s</div>
<div style="position:absolute;top:.46in;left:0;color:%s;font-size:12pt">%s</div>
<h1 style="position:absolute;top:1.45in;left:0;width:5.6in;font-size:33pt">%s</h1>
<p class="offer" style="position:absolute;bottom:.55in;left:0;width:5.6in;font-size:17pt">%s</p>
<div style="position:absolute;right:0;top:1.3in;width:2in;height:2in;border-radius:50%%;background:%s;color:#fff;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;font-weight:700;line-height:1.2"><span style="font-size:28pt">%s</span><span style="font-size:12pt;width:1.5in">%s</span></div>
<p style="position:absolute;bottom:0;left:0;font-size:15pt;font-weight:600">%s</p>
<div class="qr" style="position:absolute;right:0;bottom:.3in;width:1.75in;height:1.75in">%s</div>
<p style="position:absolute;right:0;bottom:0;width:1.75in;text-align:center;font-size:10pt">Scan to book</p>
</div>""" % (kit["palette"]["band_text"], e["firm"], kit["palette"]["band_text"], e["tagline"], e["headline"], e["season_line"], kit["palette"]["accent"], e["badge_big"], e["badge_small"], e["phone"], qr)
    elif piece == "postcard_back":
        body = """<div class="in">
<div class="firm" style="font-size:16pt">%s</div>
<p style="font-size:10pt">%s</p>
<p style="position:absolute;top:.75in;left:0;font-size:12pt;font-weight:700">What to bring</p>
<ul style="position:absolute;top:1.05in;left:0;width:3.9in;font-size:11pt">%s</ul>
<div class="qr" style="position:absolute;left:0;bottom:0;width:1.3in;height:1.3in">%s</div>
<p style="position:absolute;left:1.45in;bottom:.1in;width:2.4in;font-size:11pt">Scan to book your appointment, or call<br><b>%s</b></p>
<div style="position:absolute;right:0;top:0;width:1.6in;border:1px solid %s;text-align:center;font-size:9pt;line-height:1.35;padding:.06in">PRSRT STD<br>ECRWSS<br>U.S. POSTAGE<br>PAID<br>EDDM RETAIL</div>
<p style="position:absolute;right:.2in;top:2.9in;width:2.9in;font-size:14pt;line-height:1.4">Local<br>Postal Customer</p>
</div>""" % (e["firm"], e["address"], items("bring"), qr, e["phone"], kit["palette"]["ink"])
    else:
        body = """<div class="band" style="top:0;height:2.1in"></div>
<div class="in">
<div class="firm" style="color:%s;font-size:30pt">%s</div>
<p style="color:%s;font-size:14pt;margin-top:.08in">%s</p>
<h1 style="position:absolute;top:2.15in;left:0;right:0;font-size:38pt">%s</h1>
<p class="offer" style="position:absolute;top:3.7in;left:0;font-size:19pt">%s</p>
<p style="position:absolute;top:4.45in;left:0;font-size:14pt;font-weight:700">What we prepare</p>
<ul style="position:absolute;top:4.8in;left:0;width:3.8in;font-size:12.5pt">%s</ul>
<p style="position:absolute;top:4.45in;left:4.2in;font-size:14pt;font-weight:700">What to bring</p>
<ul style="position:absolute;top:4.8in;left:4.2in;right:0;font-size:12.5pt">%s</ul>
<div style="position:absolute;top:6.9in;left:0;right:0;display:flex;gap:.15in">%s</div>
<div class="qr" style="position:absolute;left:0;bottom:0;width:2in;height:2in">%s</div>
<p style="position:absolute;left:2.25in;bottom:.35in;right:0;font-size:15pt;line-height:1.5">Scan to book, or call <b>%s</b><br>%s<br>%s</p>
</div>""" % (kit["palette"]["band_text"], e["firm"], kit["palette"]["band_text"], e["tagline"], e["headline"], e["offer"], items("services"), items("bring"), steps_html(kit), qr, e["phone"], e["email"], e["address"])
    return "<!doctype html><html><head><meta charset=\"utf-8\"><style>%s</style></head><body><div class=\"page\">%s</div></body></html>" % (_css(kit, width, height), body)


def landing_html(kit):
    e = {k: html.escape(v) for k, v in kit.items() if isinstance(v, str)}
    p = kit["palette"]
    items = lambda key: "".join("<li>%s</li>" % html.escape(x) for x in kit[key])
    tel = "".join(c for c in kit["phone"] if c.isdigit())
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(firm)s | Tax preparation appointments</title>
<meta name="description" content="%(tagline)s. %(offer)s.">
<meta name="robots" content="noindex">
<style>
body{margin:0;font-family:'Segoe UI',Arial,sans-serif;background:%(paper)s;color:%(ink)s;line-height:1.55}
header{background:%(band)s;color:%(band_text)s;padding:20px}
main,.wrap{max-width:860px;margin:0 auto}main{padding:24px 20px 56px}
h1{font-family:Georgia,serif;font-size:clamp(28px,6vw,46px);line-height:1.12;margin:8px 0 12px}
.offer{color:%(accent)s;font-weight:700;font-size:20px}
.cta{display:inline-block;background:%(accent)s;color:#fff;text-decoration:none;font-weight:700;padding:14px 22px;border-radius:8px;margin:6px 10px 6px 0}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:24px}
footer{font-size:14px;margin-top:36px}
</style></head><body>
<header><div class="wrap"><strong>%(firm)s</strong><br>%(tagline)s</div></header>
<main>
<h1>%(headline)s</h1>
<p class="offer">%(offer)s</p>
<p><a class="cta" href="tel:%(tel)s">Call %(phone)s</a><a class="cta" id="mail" href="mailto:%(email)s?subject=Tax%%20appointment">Email to book</a></p>
<div class="cols"><section><h2>What we prepare</h2><ul>%(services)s</ul></section><section><h2>What to bring</h2><ul>%(bring)s</ul></section></div>
<footer>%(address)s</footer>
</main>
<script>
// carry the printed piece that was scanned into the email subject, so a booking says where it came from
var from = new URLSearchParams(location.search).get("utm_content");
if (from && /^[a-z_]+$/.test(from)) document.getElementById("mail").href += "%%20(" + from + ")";
</script>
</body></html>""" % dict(e, paper=p["paper"], ink=p["ink"], band=p["band"], band_text=p["band_text"], accent=p["accent"], tel=tel,
                        services=items("services"), bring=items("bring"))


def render(out_dir, kit):
    import fitz
    from playwright.sync_api import sync_playwright

    os.makedirs(out_dir, exist_ok=True)
    written = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for piece, (width, height) in PIECES.items():
            page = browser.new_page()
            page.set_content(html_for(piece, kit))
            pdf = os.path.join(out_dir, piece + ".pdf")
            page.pdf(path=pdf, width="%sin" % (width + 2 * BLEED), height="%sin" % (height + 2 * BLEED), print_background=True)
            page.close()
            with fitz.open(pdf) as doc:
                png = os.path.join(out_dir, piece + ".png")
                doc[0].get_pixmap(dpi=150).save(png)
            written += [pdf, png]
        browser.close()
    landing = os.path.join(out_dir, "index.html")
    with open(landing, "w", encoding="utf-8", newline="\n") as f:
        f.write(landing_html(kit))
    return written + [landing]


def main(argv):
    for path in render(argv[0] if argv else os.path.join(ROOT, "..", "docs", "print-kit"), load_kit()):
        print("wrote " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
