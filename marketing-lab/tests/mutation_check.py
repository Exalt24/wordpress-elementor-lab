# LIFESPAN: permanent
"""Deliberate breakage check for the marketing lab.   python marketing-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one rule in scripts/copy_check.py or scripts/render_assets.py at a time and runs the offline tests.
A break is caught only when a test goes red. The unbroken copy must pass first and each break must match exactly one place in its file.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
CC = "scripts/copy_check.py"
RA = "scripts/render_assets.py"
CV = "scripts/clip_video.py"
MUTANTS = [
    ("the length limit is exclusive", CC, "if limit and len(t) > limit:", "if limit and len(t) >= limit:"),
    ("lengths are no longer checked", CC, "if limit and len(t) > limit:", "if False:"),
    ("a price is no longer compared", CC, "if n not in amounts:", "if False:"),
    ("the flat rate stops counting as a known figure", CC, "out.add(facts[\"flat_rate\"])", "pass"),
    ("the free shipping line stops counting as a known figure", CC, "out.add(facts[\"free_shipping_from\"])", "pass"),
    ("a percentage is no longer compared", CC, "if int(m.group(1)) not in percents:", "if False:"),
    ("the word percent is no longer read", CC, "(?:%|percent)", "(?:%)"),
    ("a code is no longer compared", CC, "if m.group(0) not in codes:", "if False:"),
    ("the exclamation rule is dropped", CC, "if channel == \"google_search_ad\" and \"!\" in t:", "if False:"),
    ("the exclamation rule reaches every channel", CC, "if channel == \"google_search_ad\" and \"!\" in t:", "if \"!\" in t:"),
    ("the entry counts are no longer compared", CC, "if not low <= n <= high:", "if False:"),
    ("a repeated headline passes", CC, "if len(set(heads)) != len(heads):", "if False:"),
    ("the call to action is no longer compared", CC, "if not cta.lower().startswith(CTA_VERBS):", "if False:"),
    ("the call to action becomes case sensitive", CC, "if not cta.lower().startswith(CTA_VERBS):", "if not cta.startswith(CTA_VERBS):"),
    ("the contrast threshold drops", RA, "MIN_CONTRAST = 4.5", "MIN_CONTRAST = 1.5"),
    ("the contrast ratio loses its offset", RA, "return (la + 0.05) / (lb + 0.05)", "return la / lb"),
    ("the button label is no longer checked", RA, "(\"button_label\", \"accent\")", "(\"text\", \"background\")"),
    ("text in the markup is no longer escaped", RA, "e = {k: html.escape(v) for k, v in banner.items()}", "e = dict(banner)"),
    ("the markup drops the call to action", RA, "<div class=\"cta\">%s</div>", "<div class=\"cta\"></div>"),
    ("a cut past the end of the source is allowed", CV, "if end > source_seconds:", "if False:"),
    ("a clip of exactly 60 seconds is refused", CV, "if length > MAX_CLIP_SECONDS:", "if length >= MAX_CLIP_SECONDS:"),
    ("a cue may end after its clip", CV, "if b > length:", "if False:"),
    ("overlapping cues are allowed", CV, "if a < last_to:", "if False:"),
    ("a long caption line is allowed", CV, "if any(len(line) > MAX_LINE_CHARS for line in lines):", "if False:"),
    ("a cue may have any number of lines", CV, "if len(lines) > MAX_CUE_LINES:", "if False:"),
    ("braces in cue text are allowed", CV, "if any(ch in text for ch in FORBIDDEN_TEXT):", "if False:"),
    ("two clips may share a name", CV, "if len(set(names)) != len(names):", "if False:"),
    ("the crop is anchored to the corner", CV, "return cw, ch, (width - cw) // 2, (height - ch) // 2", "return cw, ch, 0, 0"),
    ("the crop width may be odd", CV, "cw -= cw % 2", "pass"),
    ("the minutes in a time stamp run past 59", CV, "cs // 6000 % 60", "cs // 6000"),
    ("a line break in a cue is lost", CV, 'c["text"].replace("\\n", "\\\\N")', 'c["text"]'),
    ("the cue ends where it starts", CV, 'stamp(c["from"]), stamp(c["to"])', 'stamp(c["from"]), stamp(c["from"])'),
    ("the cut seeks after the input", CV, '"-ss", "%.3f" % start, "-i", source,', '"-i", source, "-ss", "%.3f" % start,'),
    ("the cut length is the end time", CV, '"-t", "%.3f" % (end - start)', '"-t", "%.3f" % end'),
    ("the clip is not cropped", CV, '"crop=%d:%d:%d:%d,scale=%d:%d,subtitles=%s" % (cw, ch, x, y, WIDTH, HEIGHT, ass_name)', '"scale=%d:%d,subtitles=%s" % (WIDTH, HEIGHT, ass_name)'),
    ("the sound is dropped", CV, '"-c:a", "aac", "-b:a", "128k",', '"-an",'),
    ("a wrong output size is not reported", CV, 'if (info["width"], info["height"]) != (WIDTH, HEIGHT):', "if False:"),
    ("a wrong codec is not reported", CV, 'if info["codec"] != "h264":', "if False:"),
    ("a missing sound track is not reported", CV, 'if not info["has_audio"]:', "if False:"),
    ("a wrong length is not reported", CV, 'if abs(info["seconds"] - want_seconds) > LENGTH_TOLERANCE:', "if False:"),
    ("a bad spec still runs ffmpeg", CV, "if bad:", "if False:"),
]

def run_tests(folder):
    for name in ("test_marketing_lab.py", "test_clip_video.py"):
        r = subprocess.run([sys.executable, os.path.join(folder, "tests", name)], capture_output=True, text=True, encoding="utf-8", timeout=120)
        if r.returncode != 0:
            return False
    return True


def main():
    base = tempfile.mkdtemp(prefix="mktmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs"))
        if not run_tests(clean):
            print("FAIL  the unbroken copy does not pass its own tests")
            return 1
        caught = 0
        for i, (name, rel, old, new) in enumerate(MUTANTS):
            folder = os.path.join(base, "m%d" % i)
            shutil.copytree(clean, folder)
            path = os.path.join(folder, rel)
            src = open(path, encoding="utf-8", newline="").read()
            if src.count(old) != 1:
                print("FAIL  %s: the text to break matches %d places, not 1" % (name, src.count(old)))
                return 1
            open(path, "w", encoding="utf-8", newline="").write(src.replace(old, new))
            red = not run_tests(folder)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
