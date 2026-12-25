# LIFESPAN: permanent
"""Deliberate breakage check for the marketing lab.   python marketing-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one rule in one of its scripts at a time and runs the offline tests.
A break is caught only when a test goes red. The unbroken copy must pass every test file first and each break must match exactly one place in
its file. A broken copy then runs only the test file of the script it broke, and renders the checker's video only where nothing else would see
the break, so the whole check stays inside a CI job.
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
QR = "scripts/qc_rules.py"
VQ = "scripts/video_qc.py"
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
    ("number words are no longer read", QR, "if t in UNITS or t in TENS:", "if False:"),
    ("a near word no longer counts", QR, "ratio() >= 0.8", "ratio() >= 1.0"),
    ("a glued code word stays glued", QR, "out += [\"code\", raw[4:]]", "out.append(raw)"),
    ("one word on screen and two said reads as a mismatch", QR, "code_key(toks[i]) in pairs_there or ", ""),
    ("two words on screen and one said reads as a mismatch", QR, "or any(0 <= a < len(toks) - 1", "and any(0 <= a < len(toks) - 1"),
    ("a word start in a pause stays there", QR, "start = b\n", "pass\n"),
    ("a different number may count as the same", QR, "return mixed and code_key(a) == code_key(b)", "return True"),
    ("a partial reading starts a new caption", QR, "len(pairs) >= 0.7 * min(len(ta), len(tb))", "False"),
    ("captions that differ in a price are merged", QR, "if number_left(ta, {i for i, _ in pairs}) and number_left(tb, {j for _, j in pairs}):", "if False:"),
    ("a tie goes to the run of speech that matches fewer words", QR, "-len(pairs), len(window))", "len(window))"),
    ("codes are checked with no offer in the brief", QR, "elif t in CODE_WORDS and offer:", "elif t in CODE_WORDS:"),
    ("an unknown brief key passes", QR, "out = [\"unknown key in the brief: %s\" % k for k in sorted(set(brief) - BRIEF_KEYS)]", "out = []"),
    ("a wrong price passes", QR, "if t not in money:", "if False:"),
    ("a wrong percentage passes", QR, "if t not in percents:", "if False:"),
    ("a wrong code after the word code passes", QR, "if code_key(found) != want_key and code_key(names[j]) != want_key:", "if False:"),
    ("a changed caption word passes", QR, "if extra or dropped:", "if False:"),
    ("words dropped from a caption are ignored", QR, "if extra or dropped:", "if extra:"),
    ("a caption for words never said passes", QR, "if p is None or p[\"score\"] < NOT_SAID_SCORE:", "if p is None:"),
    ("a short caption passes", QR, "if seconds < least - 1e-9:", "if False:"),
    ("a caption too fast to read passes", QR, "elif chars / seconds > fastest:", "elif False:"),
    ("a late caption passes", QR, "if late > tol or (late < -tol and head_read):", "if late < -tol and head_read:"),
    ("an early caption passes", QR, "if late > tol or (late < -tol and head_read):", "if late > tol:"),
    ("a lost first word reads as early", QR, "if late > tol or (late < -tol and head_read):", "if abs(late) > tol:"),
    ("a caption leaving early passes", QR, "elif last[\"end\"] - c[\"end\"] > tol and seconds >= least and tail_read:", "elif False:"),
    ("uncaptioned speech passes", QR, "covered[k] or gap:\n            if stretch and (", "covered[k] or gap:\n            if False and ("),
    ("a long pause no longer splits a stretch", QR, "w[\"start\"] - stretch[-1][\"end\"] > WORD_GAP_SECONDS", "False"),
    ("a short video passes", QR, "if seconds < span[0]:", "if False:"),
    ("a long video passes", QR, "elif seconds > span[1]:", "elif False:"),
    ("the wrong aspect passes", QR, "> ASPECT_TOLERANCE:", "> 10:"),
    ("one frame is enough for an offer issue", QR, "if e[\"frames\"] < MIN_OFFER_FRAMES:", "if False:"),
    ("a flickering offer is reported twice", QR, "if again:", "if False:"),
    ("a missing call to action passes", QR, "if brief.get(\"cta\"):", "if False:"),
    ("accepted issues no longer fail the video", QR, "return \"fail\" if \"accepted\" in states else \"pass\"", "return \"pass\""),
    ("a rejection is not marked as a false positive", QR, "i[\"false_positive\"] = i[\"id\"] in reject", "i[\"false_positive\"] = False"),
    ("an unknown id is accepted", QR, "if unknown:", "if False:"),
    ("a second run forgets the decisions", VQ, "issues = rules.carry_over(issues, old[\"issues\"])", "pass"),
    ("headline text is read as a caption", VQ, "if x[\"y\"] >= band_top * height)", "if x[\"y\"] >= 0)"),
    ("low confidence words are kept", VQ, "if (conf < MIN_CONFIDENCE and not confirmed) or", "if"),
    ("a doubtful code the voice says is dropped", VQ, "if (conf < MIN_CONFIDENCE and not confirmed) or", "if conf < MIN_CONFIDENCE or"),
    ("every doubtful code is kept", VQ, "and rules.code_key(text) in said", ""),
    ("a code said as two words does not confirm the reading", QR, "| {code_key(a + b) for a, b in zip(toks, toks[1:])}", ""),
    ("text in the report is not escaped", VQ, "e = lambda v: html.escape(str(v), quote=True)", "e = lambda v: str(v)"),
    ("rejected issues are not saved", VQ, "if i[\"status\"] == \"rejected\"]", "if False]"),
    ("the frames are no longer made black on white", VQ, "blend=all_mode=subtract,negate", "blend=all_mode=subtract"),
    ("solid bright areas stay in the frames", VQ, "[all][solid]blend=all_mode=subtract,", "[solid]nullsink;[all]"),
    ("the frames are read by one colour alone", VQ, "[r][g]blend=all_mode=darken,", "[g]nullsink;[r]"),
    ("the frames are read by the other colour alone", VQ, "[r][g]blend=all_mode=darken,", "[r]nullsink;[g]"),
    ("the watcher checks a file again every pass", VQ, "if fh.read().strip() == digest:", "if False:"),
    ("a file still being written is taken", VQ, "< settle:", "< 0:"),
    ("a failed check is not retried", VQ, "range(1, tries + 1)", "range(1, 2)"),
    ("the watcher posts nothing", VQ, "if notify:\n            notify(line)", "if False:\n            notify(line)"),
    ("other files are checked as video", VQ, "not name.lower().endswith(VIDEO_TYPES) or ", ""),
]

TESTS = {CC: "test_marketing_lab.py", RA: "test_marketing_lab.py", CV: "test_clip_video.py", QR: "test_video_qc.py", VQ: "test_video_qc.py"}
NEEDS_VIDEO = {"a second run forgets the decisions"}


def run_tests(folder, names, video=True):
    env = dict(os.environ, QC_NO_MEDIA="" if video else "1")
    for name in names:
        r = subprocess.run([sys.executable, os.path.join(folder, "tests", name)], capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
        if r.returncode != 0:
            return False
    return True


def main():
    base = tempfile.mkdtemp(prefix="mktmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs"))
        if not run_tests(clean, sorted(set(TESTS.values()))):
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
            red = not run_tests(folder, [TESTS[rel]], name in NEEDS_VIDEO)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
