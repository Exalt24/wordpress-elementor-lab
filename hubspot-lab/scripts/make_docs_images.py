# LIFESPAN: one-off
"""Turns the raw full page screenshots of the live pages (scripts/shoot.cjs output in a temp folder) into the README images.

    python hubspot-lab/scripts/make_docs_images.py <folder holding home/ book/ services/ with live_desktop.png and live_phone.png>

Writes hubspot-lab/docs/{home,landing,services}-{1280,390}.png, docs/hero.png (landing page, desktop and phone side by side) and the theme preview
enquiry-theme/images/theme-screenshot.png. Phone shots are taken at device scale 2 and are halved here so every file shows a true 390 px layout.
"""
import sys
from pathlib import Path
from PIL import Image

src = Path(sys.argv[1])
lab = Path(__file__).resolve().parent.parent
docs = lab / "docs"
pairs = {"home": "home", "book": "landing", "services": "services"}
for folder, name in pairs.items():
    d = Image.open(src / folder / "live_desktop.png").convert("RGB")
    p = Image.open(src / folder / "live_phone.png").convert("RGB")
    p = p.resize((p.width // 2, p.height // 2), Image.LANCZOS)
    d.save(docs / ("%s-1280.png" % name), optimize=True)
    p.save(docs / ("%s-390.png" % name), optimize=True)
    print(name, d.size, p.size)

d = Image.open(src / "book" / "live_desktop.png").convert("RGB").crop((0, 0, 1280, 960))
p = Image.open(src / "book" / "live_phone.png").convert("RGB")
p = p.resize((p.width // 2, p.height // 2), Image.LANCZOS).crop((0, 0, 390, 844))
bg = (232, 238, 240)
canvas = Image.new("RGB", (1280 + 390 + 90, 960 + 60), bg)
canvas.paste(d, (30, 30))
canvas.paste(p, (1280 + 60, 30 + 58))
canvas.save(docs / "hero.png", optimize=True)

shot = Image.open(src / "home" / "live_desktop.png").convert("RGB").crop((0, 0, 1280, 800)).resize((640, 400), Image.LANCZOS)
shot.save(lab / "enquiry-theme" / "images" / "theme-screenshot.png", optimize=True)
print("done")
