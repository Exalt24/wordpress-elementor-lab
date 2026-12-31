#!/usr/bin/env python
"""Turn the source photos in photos/sources.json into the site's WebP files.

Each photo is downloaded from the address recorded beside its licence, resized to at most 1600 pixels on the long side and saved as WebP.
A photo with a "wear" block also gets a "-before" copy: stains, rust, chips and a dated colour are painted in code over the marked
surfaces, so a before and after pair is the same shot. Writes photos/webp/ and photos/report.json (source and WebP sizes).
Needs Pillow (pip install pillow). Usage: python local-service-lab/scripts/photos.py"""
import io
import json
import random
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

LAB = Path(__file__).resolve().parents[1]
SOURCES = LAB / "photos" / "sources.json"
CACHE = LAB / "photos" / ".cache"
OUT = LAB / "photos" / "webp"
LONG_SIDE = 1600
QUALITY = 78
AGENT = {"User-Agent": "lab-photo-fetch/1.0 (generic)"}


def fetch(name, url):
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / f"{name}.jpg"
    if not target.exists():
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=90) as response:
                    target.write_bytes(response.read())
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(20)
    return target


def noise(size, cell, rng):
    """Soft blotches between 0 and 255, the same every run for the same seed."""
    small = (max(2, size[0] // cell), max(2, size[1] // cell))
    data = bytes(rng.randrange(256) for _ in range(small[0] * small[1]))
    return Image.frombytes("L", small, data).resize(size, Image.BICUBIC)


def spot(size, x, y, radius, softness=0.5):
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse([x - radius, y - radius * 0.6, x + radius, y + radius * 0.6], fill=255)
    return mask.filter(ImageFilter.GaussianBlur(radius * softness))


def paint(image, colour, mask, strength):
    """Lay a colour over the picture where the mask is, keeping the light and shade underneath."""
    tinted = ImageChops.multiply(image, Image.new("RGB", image.size, colour))
    tinted = Image.blend(tinted, Image.new("RGB", image.size, colour), 0.04)
    return Image.composite(tinted, image, mask.point(lambda v: int(v * strength)))


def wear(image, spec, seed):
    rng = random.Random(seed)
    size = image.size
    surface = Image.new("L", size, 0)
    for polygon in spec["regions"]:
        ImageDraw.Draw(surface).polygon([tuple(p) for p in polygon], fill=255)
    surface = surface.filter(ImageFilter.GaussianBlur(1.2))

    def inside(mask):
        return ImageChops.multiply(mask, surface)

    out = paint(image, tuple(min(255, c + 45) for c in spec["tone"]), surface, spec["strength"])
    blotches = noise(size, 38, rng).point(lambda v: max(0, v - 120) * 2)
    out = paint(out, tuple(spec["tone"]), inside(blotches), spec.get("blotch", 0.4))
    if spec.get("speckle"):
        dots = noise(size, 2, rng).point(lambda v: 255 if v > 168 else 0)
        out = paint(out, (74, 58, 40), inside(dots), spec["speckle"])
    for x, y, radius in spec.get("grime", []):
        out = paint(out, (96, 82, 50), inside(ImageChops.multiply(spot(size, x, y, radius), noise(size, 14, rng).point(lambda v: min(255, v + 90)))), spec.get("dirt", 0.75))
    for x, y, length in spec.get("rust", []):
        streak = Image.new("L", size, 0)
        draw = ImageDraw.Draw(streak)
        for _ in range(7):
            start = x + rng.uniform(-length * 0.12, length * 0.12)
            draw.line([(start, y), (start + rng.uniform(-5, 5), y + rng.uniform(length * 0.5, length))], fill=rng.randrange(150, 255), width=max(2, length // 22))
        draw.ellipse([x - length * 0.16, y - length * 0.08, x + length * 0.16, y + length * 0.1], fill=230)
        out = paint(out, (150, 78, 28), inside(streak.filter(ImageFilter.GaussianBlur(max(1, length // 45)))), 0.9)
    for x, y, radius in spec.get("burn", []):
        out = paint(out, (90, 62, 36), inside(spot(size, x, y, radius, 0.25)), 0.95)
        out = paint(out, (30, 20, 14), inside(spot(size, x, y, radius * 0.45, 0.2)), 0.85)
    for x, y, radius in spec.get("chips", []):
        chip = Image.new("L", size, 0)
        points = [(x + rng.uniform(-radius, radius), y + rng.uniform(-radius * 0.7, radius * 0.7)) for _ in range(7)]
        ImageDraw.Draw(chip).polygon(points, fill=255)
        out = Image.composite(Image.new("RGB", size, (48, 40, 32)), out, chip.filter(ImageFilter.GaussianBlur(0.7)))
    return ImageEnhance.Contrast(out).enhance(1.02) if spec else out


def save(image, path):
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=QUALITY, method=6)
    path.write_bytes(buffer.getvalue())
    return len(buffer.getvalue())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, entry in json.loads(SOURCES.read_text(encoding="utf-8")).items():
        source = fetch(name, entry["url"])
        image = Image.open(source).convert("RGB")
        scale = min(1.0, LONG_SIDE / max(image.size))
        spec = entry.get("wear")
        # The wear polygons are drawn on the source picture, so wear is painted before any resize.
        lifted = ImageEnhance.Brightness(image).enhance(entry.get("brighten", 1.0))
        versions = {name: lifted}
        if spec:
            versions[f"{name}-before"] = wear(image, spec, name)
        for out_name, picture in versions.items():
            if entry.get("crop"):  # the same box for both copies, so a pair stays the same shot
                picture = picture.crop(tuple(entry["crop"]))
            if scale < 1.0:
                picture = picture.resize((round(picture.width * scale), round(picture.height * scale)), Image.LANCZOS)
            written = save(picture, OUT / f"{out_name}.webp")
            report[out_name] = {"source_bytes": source.stat().st_size, "webp_bytes": written, "width": picture.width, "height": picture.height}
            print(f"{out_name}: {source.stat().st_size // 1024} KB source, {written // 1024} KB WebP, {picture.width}x{picture.height}")
    (LAB / "photos" / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
