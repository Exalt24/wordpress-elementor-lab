# LIFESPAN: permanent
"""Renders the banner copy in copy.json into three promotional graphics (Meta feed square, story, web banner) and checks their colours.

    python marketing-lab/scripts/render_assets.py [out_dir]      writes feed_1080x1080.png, story_1080x1920.png, banner_1200x628.png

The graphics hold only the words in copy.json's "banner" block, so the copy checked by copy_check.py is the copy that is drawn. The palette is
checked for contrast the way WCAG 2.1 measures it (text on its background must reach 4.5, the button label on the button 4.5), and `html_for` is the
function the tests read. Rendering needs Playwright with Chromium; the checks do not.
"""
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))

PALETTE = {"background": "#1f3d2b", "text": "#fdf6e3", "accent": "#f2a900", "button_label": "#1f3d2b"}
SIZES = {"feed_1080x1080": (1080, 1080), "story_1080x1920": (1080, 1920), "banner_1200x628": (1200, 628)}
MIN_CONTRAST = 4.5


def _channel(v):
    v = v / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def luminance(hex_colour):
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def palette_problems(p=PALETTE):
    out = []
    for fg, bg in (("text", "background"), ("accent", "background"), ("button_label", "accent")):
        c = contrast(p[fg], p[bg])
        if c < MIN_CONTRAST:
            out.append("%s on %s has contrast %.2f, under %.1f" % (fg, bg, c, MIN_CONTRAST))
    return out


def html_for(size, banner, p=PALETTE):
    w, h = SIZES[size]
    big = int(min(w, h * 1.1) * (0.085 if h > w * 1.2 else 0.075))
    pad = int(w * 0.08)
    e = {k: html.escape(v) for k, v in banner.items()}
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:%dpx;height:%dpx;background:%s;font-family:'Segoe UI',Arial,sans-serif;color:%s}
.card{box-sizing:border-box;width:%dpx;height:%dpx;padding:%dpx;display:flex;flex-direction:column;justify-content:center;gap:%dpx}
.card{position:relative;overflow:hidden}
.card::before{content:"";position:absolute;right:-12%%;bottom:-12%%;width:55%%;aspect-ratio:1;border-radius:50%%;background:%s;opacity:.18}
.card::after{content:"";position:absolute;left:0;top:0;width:%dpx;height:100%%;background:%s}
h1{margin:0;font-size:%dpx;line-height:1.05}
.sub{font-size:%dpx;line-height:1.3;opacity:.95}
.price{font-size:%dpx;font-weight:600}
.offer{font-size:%dpx;color:%s;font-weight:700}
.cta{align-self:flex-start;background:%s;color:%s;font-size:%dpx;font-weight:700;padding:%dpx %dpx;border-radius:%dpx}
</style></head><body><div class="card" data-size="%s">
<h1>%s</h1><div class="sub">%s</div><div class="price">%s</div><div class="offer">%s</div><div class="cta">%s</div>
</div></body></html>""" % (
        w, h, p["background"], p["text"], w, h, pad, int(big * 0.35),
        p["accent"], max(8, int(w * 0.012)), p["accent"],
        big, int(big * 0.42), int(big * 0.42), int(big * 0.5), p["accent"],
        p["accent"], p["button_label"], int(big * 0.42), int(big * 0.22), int(big * 0.55), int(big * 0.2),
        size, e["headline"], e["sub"], e["price_line"], e["offer"], e["cta"])


def render(out_dir, banner):
    from playwright.sync_api import sync_playwright
    os.makedirs(out_dir, exist_ok=True)
    written = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for size, (w, h) in SIZES.items():
            page = browser.new_page(viewport={"width": w, "height": h})
            page.set_content(html_for(size, banner))
            path = os.path.join(out_dir, size + ".png")
            page.screenshot(path=path)
            written.append(path)
            page.close()
        browser.close()
    return written


def main(argv):
    with open(os.path.join(ROOT, "copy.json"), encoding="utf-8") as f:
        banner = json.load(f)["banner"]
    bad = palette_problems()
    for b in bad:
        print("FAIL  " + b)
    if bad:
        return 1
    for path in render(argv[0] if argv else os.path.join(ROOT, "docs", "assets"), banner):
        print("wrote " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
