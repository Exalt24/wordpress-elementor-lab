# LIFESPAN: permanent
"""Renders the print kit into a temporary folder and checks the files a print shop and a phone would receive.

Needs Playwright with Chromium, segno, PyMuPDF and OpenCV. Run: python marketing-lab/tests/test_print_kit.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import cv2  # noqa: E402
import fitz  # noqa: E402
import numpy as np  # noqa: E402

import render_print as rp  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(detail)))
    if not ok:
        FAILS.append(name)


def scan(pdf):
    with fitz.open(pdf) as doc:
        pix = doc[0].get_pixmap(dpi=200, colorspace=fitz.csGRAY)
    image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    text, points, _ = cv2.QRCodeDetector().detectAndDecode(image)
    side = 0 if points is None else float(np.linalg.norm(points[0][0] - points[0][1])) / 200
    return text, side


def main():
    kit = rp.load_kit()
    out = tempfile.mkdtemp(prefix="printkit-")
    rp.render(out, kit)
    for piece, (width, height) in rp.PIECES.items():
        pdf = os.path.join(out, piece + ".pdf")
        with fitz.open(pdf) as doc:
            pages, rect = doc.page_count, doc[0].rect
            words = doc[0].get_text("words")
        want = ((width + 2 * rp.BLEED) * 72, (height + 2 * rp.BLEED) * 72)
        check(piece + " is one page at trim plus bleed", pages == 1 and abs(rect.width - want[0]) < 1.5 and abs(rect.height - want[1]) < 1.5, (pages, rect, want))
        edge = (rp.BLEED + rp.SAFE) * 72 - 2
        outside = [w[4] for w in words if w[0] < edge or w[1] < edge or w[2] > rect.width - edge or w[3] > rect.height - edge]
        check(piece + " keeps its text inside the safe margin", words and not outside, outside)
        text, side = scan(pdf)
        check(piece + " QR reads back as its own tracked link", text == rp.tracked_url(kit, piece), text)
        check(piece + " QR prints at least 0.8 in wide", side >= 0.8, side)
    back = os.path.join(out, "postcard_back.pdf")
    with fitz.open(back) as doc:
        flat = " ".join(doc[0].get_text().split())
    check("postcard back carries the EDDM Retail indicia and simplified address", "EDDM RETAIL" in flat and "Local Postal Customer" in flat, flat)
    width, height = rp.PIECES["postcard_front"]
    # USPS DMM quick service guide 140: one side over 10.5 in long or 6.125 in high, and no more than 15 x 12 in
    check("postcard size qualifies as an EDDM flat", (width > 10.5 or height > 6.125) and width <= 15 and height <= 12, (width, height))
    urls = [rp.tracked_url(kit, p) for p in rp.PIECES]
    check("every piece has a different tracked link", len(set(urls)) == len(urls), urls)
    with open(os.path.join(out, "index.html"), encoding="utf-8") as f:
        page = f.read()
    check("landing page has a viewport, a phone link and an email link", all(s in page for s in ('name="viewport"', 'href="tel:5550100142"', "mailto:" + kit["email"])))
    check("landing page has every service and every item to bring", all(x.replace("'", "&#x27;") in page for x in kit["services"] + kit["bring"]))
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
