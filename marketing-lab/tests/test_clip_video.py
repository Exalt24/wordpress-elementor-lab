# LIFESPAN: permanent
"""Tests for the clip cutter.   python marketing-lab/tests/test_clip_video.py

The first group needs no ffmpeg: the spec checks, the crop maths, the caption file and the output checks. The second group builds a 12 second sample
video with ffmpeg's own test sources (a grey frame with a red bar on the left edge and a green bar in the middle, and a tone), cuts it twice, once
with a cue and once with none, and compares the pictures: the red bar must be cropped away, the green bar must stay, and the caption must show only
while its cue is on. That group is skipped, and says so, when ffmpeg with libass is missing.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import clip_video as cv  # noqa: E402

FAILS = []


def check(name, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   got %r, want %r" % (got, want)))
    if not ok:
        FAILS.append(name)


GOOD = {"source": "x.mp4", "clips": [{"name": "intro", "start": 2.0, "end": 9.0, "cues": [{"from": 0.5, "to": 3.0, "text": "First line"}, {"from": 3.0, "to": 6.0, "text": "Second line\nand a third"}]}]}


def changed(fn):
    s = copy.deepcopy(GOOD)
    fn(s)
    return s


def count(spec, needle, seconds=12.0):
    return sum(1 for p in cv.problems(spec, seconds) if needle in p)


def offline():
    check("a good spec has no problem", cv.problems(GOOD, 12.0), [])
    check("a spec with no clips is refused", count({"clips": []}, "no clips"), 1)
    check("a cut past the end of the source is refused", count(changed(lambda s: s["clips"][0].update(end=12.5)), "past the end"), 1)
    check("a cut that ends exactly at the end of the source is fine", count(changed(lambda s: s["clips"][0].update(end=12.0)), "past the end"), 0)
    check("an end before the start is refused", count(changed(lambda s: s["clips"][0].update(end=1.0)), "start and end"), 1)
    check("a negative start is refused", count(changed(lambda s: s["clips"][0].update(start=-1.0)), "start and end"), 1)
    check("a clip over 60 seconds is refused", count(changed(lambda s: s["clips"][0].update(start=0.0, end=61.0)), "second limit", 100.0), 1)
    check("a clip of exactly 60 seconds is fine", count(changed(lambda s: s["clips"][0].update(start=0.0, end=60.0)), "second limit", 100.0), 0)
    check("a cue after the clip ends is refused", count(changed(lambda s: s["clips"][0]["cues"][1].update(to=7.5)), "after the clip"), 1)
    check("a cue that ends with the clip is fine", count(changed(lambda s: s["clips"][0]["cues"][1].update(to=7.0)), "after the clip"), 0)
    check("overlapping cues are refused", count(changed(lambda s: s["clips"][0]["cues"][1].update(**{"from": 2.5})), "before the one before"), 1)
    check("touching cues are fine", count(GOOD, "before the one before"), 0)
    check("a cue with to before from is refused", count(changed(lambda s: s["clips"][0]["cues"][0].update(to=0.2)), "to after from"), 1)
    check("an empty cue is refused", count(changed(lambda s: s["clips"][0]["cues"][0].update(text="  ")), "no text"), 1)
    check("braces in a cue are refused", count(changed(lambda s: s["clips"][0]["cues"][0].update(text="a {\\b1}b")), "braces"), 1)
    check("three caption lines are refused", count(changed(lambda s: s["clips"][0]["cues"][0].update(text="a\nb\nc")), "lines, the limit"), 1)
    check("a long caption line is refused", count(changed(lambda s: s["clips"][0]["cues"][0].update(text="x" * 43)), "over 42"), 1)
    check("a caption line of 42 characters is fine", count(changed(lambda s: s["clips"][0]["cues"][0].update(text="x" * 42)), "over 42"), 0)
    check("two clips with one name are refused", count(changed(lambda s: s["clips"].append(copy.deepcopy(s["clips"][0]))), "share a name"), 1)
    check("a name with a path in it is refused", count(changed(lambda s: s["clips"][0].update(name="../x")), "letters, digits"), 1)

    check("a 16:9 frame is cropped to its middle", cv.crop_box(1280, 720), (404, 720, 438, 0))
    check("a frame that is already 9:16 is not cropped", cv.crop_box(1080, 1920), (1080, 1920, 0, 0))
    check("a frame narrower than 9:16 is cropped on top and bottom", cv.crop_box(720, 1600), (720, 1280, 0, 160))
    check("an odd source size gives even sides", [v % 2 for v in cv.crop_box(1281, 721)[:2]], [0, 0])
    check("a time stamp counts hundredths", cv.stamp(3725.456), "1:02:05.46")
    check("a time stamp under a minute", cv.stamp(3.5), "0:00:03.50")

    ass = cv.ass_for(GOOD["clips"][0]["cues"])
    check("the caption file has one line per cue", ass.count("Dialogue:"), 2)
    check("a new line in a cue becomes the ass line break", "Second line\\Nand a third" in ass, True)
    check("the caption file is the output size", "PlayResX: 1080" in ass and "PlayResY: 1920" in ass, True)
    check("the cue start and end are written", "Dialogue: 0,0:00:03.00,0:00:06.00," in ass, True)

    args = cv.ffmpeg_args("in.mp4", 2.0, 9.0, (404, 720, 438, 0), "intro.ass", "intro.mp4")
    check("the cut starts before the input so it seeks", args.index("-ss") < args.index("-i"), True)
    check("the cut length is end minus start", args[args.index("-t") + 1], "7.000")
    check("the filter crops, scales and burns in order", args[args.index("-vf") + 1], "crop=404:720:438:0,scale=1080:1920,subtitles=intro.ass")

    good = {"width": 1080, "height": 1920, "codec": "h264", "has_audio": True, "seconds": 7.1}
    check("a good output has no problem", cv.output_problems(good, 7.0), [])
    check("a wrong size is reported", len(cv.output_problems({**good, "width": 720}, 7.0)), 1)
    check("a wrong codec is reported", len(cv.output_problems({**good, "codec": "hevc"}, 7.0)), 1)
    check("a missing sound track is reported", len(cv.output_problems({**good, "has_audio": False}, 7.0)), 1)
    check("a length off by 0.3 seconds is reported", len(cv.output_problems({**good, "seconds": 7.3}, 7.0)), 1)
    check("a length off by 0.2 seconds is accepted", len(cv.output_problems({**good, "seconds": 7.2}, 7.0)), 0)


def frame(path, at):
    """One frame as raw RGB bytes, 1080x1920."""
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True, timeout=60).stdout


def pixel(buf, x, y):
    i = (y * cv.WIDTH + x) * 3
    return tuple(buf[i:i + 3])


def region_differs(a, b, y0, y1, step=8, enough=3000):
    """True when more than `enough` bytes in the rows differ by more than `step`. Two encodes of one picture differ by a few bytes along the
    edges of a bar; a caption changes thousands."""
    row = cv.WIDTH * 3
    return sum(1 for p, q in zip(a[y0 * row:y1 * row], b[y0 * row:y1 * row]) if abs(p - q) > step) > enough


def with_ffmpeg():
    have = shutil.which("ffmpeg") and shutil.which("ffprobe")
    filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8", timeout=30).stdout if have else ""
    if not have or " subtitles " not in filters:
        print("SKIP  the ffmpeg group: ffmpeg with libass is not installed")
        return
    base = tempfile.mkdtemp(prefix="clipvideo_")
    try:
        sample = os.path.join(base, "sample.mp4")
        make = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x808080:s=1280x720:r=25:d=12,drawbox=x=0:y=0:w=300:h=720:color=red:t=fill,drawbox=x=600:y=300:w=80:h=120:color=green:t=fill",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=12", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", sample]
        subprocess.run(make, check=True, timeout=120)
        spec = {"source": sample, "clips": [
            {"name": "with_cue", "start": 2.0, "end": 9.0, "cues": [{"from": 1.0, "to": 3.0, "text": "A caption on screen"}]},
            {"name": "no_cue", "start": 2.0, "end": 9.0, "cues": []},
        ]}
        out = os.path.join(base, "out")
        result = cv.run(spec, out)
        check("both clips are written with no problem", (result["written"], result["problems"]), (["with_cue.mp4", "no_cue.mp4"], []))
        info = cv.probe(os.path.join(out, "with_cue.mp4"))
        check("the clip is 1080 by 1920 H.264 with sound", (info["width"], info["height"], info["codec"], info["has_audio"]), (1080, 1920, "h264", True))
        check("the clip is about 7 seconds", abs(info["seconds"] - 7.0) <= 0.25, True)
        on = frame(os.path.join(out, "with_cue.mp4"), 2.0)
        off = frame(os.path.join(out, "with_cue.mp4"), 5.0)
        plain = frame(os.path.join(out, "no_cue.mp4"), 2.0)
        check("the caption shows while its cue is on", region_differs(on, plain, 1300, 1700), True)
        check("the caption is gone after its cue", region_differs(off, plain, 1300, 1700), False)
        check("nothing but the caption differs from the clip without cues", region_differs(on, plain, 0, 1200), False)
        reds = sum(1 for i in range(0, len(plain), 3) if plain[i] > 200 and plain[i + 1] < 60 and plain[i + 2] < 60)
        check("the red bar on the left edge is cropped away", reds, 0)
        greens = sum(1 for i in range(0, len(plain), 3) if plain[i] < 60 and plain[i + 1] > 100 and plain[i + 2] < 60)
        check("the green bar in the middle stays", greens > 1000, True)
        past = cv.run({**spec, "clips": [{"name": "late", "start": 8.0, "end": 14.0, "cues": []}]}, os.path.join(base, "out2"))
        check("a cut past the end writes nothing", (past["written"], len(past["problems"])), ([], 1))
        check("a cut past the end creates no output folder", os.path.exists(os.path.join(base, "out2")), False)
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    offline()
    with_ffmpeg()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)
