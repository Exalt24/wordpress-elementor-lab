# LIFESPAN: permanent
"""Checks a short ad video against its creative brief and writes a report a person signs off.

    python marketing-lab/scripts/video_qc.py check  ad.mp4 brief.yaml out_dir [--model small.en] [--fps 5]
    python marketing-lab/scripts/video_qc.py review out_dir [--accept ID ...] [--reject ID ...] [--note "why"]

check writes out_dir/report.json and out_dir/report.html with a time and a frame for every issue, all marked pending. review records each
decision; a rejected issue is kept as a false positive in out_dir/false_positives.json. Exit code: 0 nothing to do, 1 issues are open or
accepted, 2 the input could not be checked.

Speech comes from faster-whisper on the CPU, screen text from the Tesseract program on sampled frames. The rules are in qc_rules.py.
"""
import argparse
import base64
import functools
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import qc_rules as rules  # noqa: E402

FPS = 5.0
OCR_SHORT_SIDE = 720      # frames are read with their shorter side at this many pixels, so landscape text is not shrunk away
BRIGHT = 190              # captions are read as white or yellow text: pixels with red and green both above this become ink
MIN_CONFIDENCE = 50.0
MIN_CONFIDENCE_IF_SAID = 30.0     # a code such as PAWS15 is no dictionary word, so Tesseract scores a correct reading low
MIN_WORD_HEIGHT = 12
STROKE_RADIUS = 14        # bright areas wider than twice this are background, not letter strokes


def run_tool(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=kw.pop("timeout", 300), check=True, **kw).stdout


def tesseract_path():
    for path in (os.environ.get("TESSERACT_CMD"), shutil.which("tesseract"), r"C:\Program Files\Tesseract-OCR\tesseract.exe"):
        if path and os.path.isfile(path):
            return path
    raise RuntimeError("Tesseract is not installed (winget install UB-Mannheim.TesseractOCR, or apt-get install tesseract-ocr)")


def probe(path):
    info = json.loads(run_tool(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path]))
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise RuntimeError("there is no video stream")
    width, height = video["width"], video["height"]
    turn = next((d.get("rotation") for d in video.get("side_data_list") or [] if "rotation" in d), 0)
    if int(turn or 0) % 180:
        width, height = height, width
    return {"width": width, "height": height, "seconds": float(info["format"]["duration"]), "has_audio": any(s["codec_type"] == "audio" for s in info["streams"])}


# ---------- screen ----------

def lines_from_tsv(tsv, said=frozenset()):
    """Tesseract's word table as lines of text, each with the height of its middle in pixels. Words are grouped by where they sit, since sparse
    reading often puts each word in a block of its own. A doubtful reading of a word with a digit is kept only when the voice says the same
    (said, from qc_rules.said_keys). Keeping every doubtful one let misreadings through."""
    words = []
    for row in tsv.splitlines()[1:]:
        cell = row.split("\t")
        if len(cell) < 12:
            continue
        text = cell[11].strip()
        left, top, width, height, conf = int(cell[6]), int(cell[7]), int(cell[8]), int(cell[9]), float(cell[10])
        confirmed = conf >= MIN_CONFIDENCE_IF_SAID and any(c.isdigit() for c in text) and rules.code_key(text) in said
        if (conf < MIN_CONFIDENCE and not confirmed) or height < MIN_WORD_HEIGHT or not any(c.isalnum() for c in text):
            continue
        words.append({"text": text, "x": left, "y": top + height / 2.0, "h": height})
    lines = []
    for w in sorted(words, key=lambda w: w["y"]):
        line = lines[-1] if lines else None
        if line and w["y"] - line["y"] <= 0.6 * max(w["h"], line["h"]):
            line["words"].append(w)
            line["y"] = sum(x["y"] for x in line["words"]) / len(line["words"])
            line["h"] = max(line["h"], w["h"])
        else:
            lines.append({"y": w["y"], "h": w["h"], "words": [w]})
    return [{"y": line["y"], "text": " ".join(w["text"] for w in sorted(line["words"], key=lambda w: w["x"]))} for line in lines]


def split_band(lines, height, band_top):
    """(caption text, other text): lines in the lower band are captions, everything above is headline or product text."""
    caption = " ".join(x["text"] for x in lines if x["y"] >= band_top * height)
    other = " ".join(x["text"] for x in lines if x["y"] < band_top * height)
    return caption, other


def ink_filter(fps, width, height):
    """Frames as black ink on white for the reader. A pixel is ink when the lower of its red and green values is high (white and yellow text,
    not cyan, magenta or blue clutter), less every solid bright area (the pixels that survive shrinking and growing the mask). Without that
    last step a bright bar behind a caption becomes a black block that upsets Tesseract's page layout."""
    scale = "%d:-2" % OCR_SHORT_SIDE if width <= height else "-2:%d" % OCR_SHORT_SIDE
    solid = ",".join(["erosion"] * STROKE_RADIUS + ["dilation"] * STROKE_RADIUS)
    return ("fps=%g,scale=%s,format=gbrp,extractplanes=r+g[r][g];[r][g]blend=all_mode=darken,lut=y='if(gt(val,%d),255,0)',"
            "split[all][copy];[copy]%s[solid];[all][solid]blend=all_mode=subtract,negate" % (fps, scale, BRIGHT, solid))


def read_screen(video, media, fps, band_top, work, said=frozenset()):
    run_tool(["ffmpeg", "-y", "-v", "error", "-i", video, "-vf", ink_filter(fps, media["width"], media["height"]), os.path.join(work, "f%05d.png")])
    height = OCR_SHORT_SIDE * max(1.0, media["height"] / media["width"])
    names = sorted(n for n in os.listdir(work) if n.endswith(".png"))
    digests = {}
    for n in names:
        with open(os.path.join(work, n), "rb") as fh:
            digests[n] = hashlib.sha1(fh.read()).hexdigest()
    unique = {d: n for n, d in digests.items()}
    exe = tesseract_path()
    env = dict(os.environ, OMP_THREAD_LIMIT="1")

    def read(item):
        digest, name = item
        return digest, lines_from_tsv(run_tool([exe, os.path.join(work, name), "stdout", "--psm", "11", "-l", "eng", "tsv"], env=env), said)

    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) // 2)) as pool:
        read_lines = dict(pool.map(read, unique.items()))
    captions, others = [], []
    for i, n in enumerate(names):
        caption, other = split_band(read_lines[digests[n]], height, band_top)
        captions.append((i / fps, caption))
        others.append((i / fps, other))
    return rules.merge_samples(captions, 1.0 / fps, "caption") + rules.merge_samples(others, 1.0 / fps, "other")


# ---------- speech ----------

@functools.lru_cache(maxsize=2)
def load_model(model_name):
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    from faster_whisper import WhisperModel

    # four threads: on a busy machine more of them mostly spin waiting for each other
    return WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=min(4, os.cpu_count() or 4))


def transcribe(video, model_name):
    """Words with their times. The brief is never given to the model as a hint, so a wrong price is not nudged toward the right one."""
    model = load_model(model_name)
    segments, _ = model.transcribe(video, word_timestamps=True, vad_filter=True, condition_on_previous_text=False,
                                   language="en" if model_name.endswith(".en") else None)
    return [{"text": w.word.strip(), "start": float(w.start), "end": float(w.end)} for s in segments for w in s.words or []]


def silences(video):
    """[(start, end)] of the quiet stretches in the sound track. Music under the voice leaves none, and word times then stay as they were."""
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", video, "-vn", "-af", "silencedetect=noise=-38dB:d=0.15", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", log)]
    return list(zip(starts, ends + [float("inf")] * (len(starts) - len(ends))))


# ---------- report ----------

def load_brief(path):
    with open(path, encoding="utf-8-sig") as fh:
        text = fh.read()
    if path.lower().endswith((".yml", ".yaml")):
        import yaml

        return yaml.safe_load(text)
    return json.loads(text)


def thumbnail(video, at, media):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.2f" % max(0.0, min(at, media["seconds"] - 0.1)), "-i", video, "-frames:v", "1",
                          "-vf", "scale=240:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"], capture_output=True, timeout=60, check=True).stdout
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def clock(seconds):
    return "%d:%04.1f" % (int(seconds // 60), seconds % 60)


def render_html(report):
    e = lambda v: html.escape(str(v), quote=True)  # noqa: E731
    rows = []
    for i in report["issues"]:
        names = ("on screen", "said") if i["type"] == "caption_mismatch" else ("found", "expected")
        detail = "".join("<p><b>%s</b> %s</p>" % (label, e(i[key])) for label, key in zip(names + ("note",), ("found", "expected", "note")) if i.get(key))
        state = "rejected, false positive" if i["status"] == "rejected" else i["status"]
        rows.append("<article class=\"%s\"><img src=\"%s\" alt=\"frame at %s\"><div><h2>%s <span>%s to %s</span></h2><p>%s</p>%s"
                    "<p class=\"meta\">id <code>%s</code> | %s | <strong>%s</strong></p></div></article>"
                    % (e(i["status"]), e(i.get("thumbnail", "")), clock(i["start"]), e(i["type"].replace("_", " ")), clock(i["start"]), clock(i["end"]),
                       e(i["message"]), detail, e(i["id"]), e(i["source"]), e(state)))
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Video check: %s</title><style>"
            "body{font:15px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:860px;padding:0 1rem;color:#1b1b1b}"
            "article{display:flex;gap:1rem;border:1px solid #ccc;border-left:6px solid #b26a00;border-radius:6px;padding:1rem;margin:1rem 0}"
            "article.accepted{border-left-color:#a1231b}article.rejected{border-left-color:#777;opacity:.65}img{width:140px;height:auto;align-self:flex-start}"
            "h2{margin:0 0 .3rem;font-size:1.05rem}h2 span{font-weight:400;color:#555}p{margin:.2rem 0}.meta{color:#555}</style></head><body>"
            "<h1>%s</h1><p>%.1f s, %dx%d. %d issue(s). Result: <strong>%s</strong></p>"
            "<p class=\"meta\">Record decisions: <code>video_qc.py review OUT_DIR --accept ID --reject ID</code></p>%s</body></html>"
            % (e(report["video"]), e(report["video"]), report["media"]["seconds"], report["media"]["width"], report["media"]["height"],
               len(report["issues"]), e(report["result"]), "".join(rows) or "<p>No issues found.</p>"))


def write_report(out_dir, report):
    report["result"] = rules.verdict(report["issues"])
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "report.html"), "w", encoding="utf-8") as fh:
        fh.write(render_html(report))
    wrong = [{k: i.get(k) for k in ("id", "type", "source", "start", "end", "message", "found", "expected", "note")} for i in report["issues"] if i["status"] == "rejected"]
    with open(os.path.join(out_dir, "false_positives.json"), "w", encoding="utf-8") as fh:
        json.dump({"video": report["video"], "false_positives": wrong}, fh, indent=2, ensure_ascii=False)


def read_report(out_dir):
    with open(os.path.join(out_dir, "report.json"), encoding="utf-8") as fh:
        return json.load(fh)


def run_check(video, brief_path, out_dir, model_name="small.en", fps=FPS, hear=None):
    """hear(video, model_name) can be passed in so the frame and report path can be tested without the speech model."""
    brief = load_brief(brief_path)
    bad = rules.brief_problems(brief)
    if bad:
        raise ValueError("; ".join(bad))
    video = os.path.abspath(video)
    media = probe(video)
    words = rules.trim_to_sound((hear or transcribe)(video, model_name), silences(video)) if media["has_audio"] else []
    with tempfile.TemporaryDirectory(prefix="videoqc_") as work:
        events = read_screen(video, media, fps, brief.get("caption_band_top", rules.DEFAULTS["caption_band_top"]), work, rules.said_keys(words))
    issues = rules.check(media, words, events, brief)
    for i in issues:
        i["thumbnail"] = thumbnail(video, (i["start"] + i["end"]) / 2.0, media)
    with open(video, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(os.path.join(out_dir, "report.json")):
        old = read_report(out_dir)
        if old.get("video_sha256") == digest and old.get("brief") == brief:
            issues = rules.carry_over(issues, old["issues"])
    report = {"video": os.path.basename(video), "video_sha256": digest, "brief": brief, "media": media, "model": model_name, "issues": issues,
              "transcript": words, "screen": events}
    write_report(out_dir, report)
    return report


def run_review(out_dir, accept=(), reject=(), note=""):
    report = read_report(out_dir)
    report["issues"] = rules.decide(report["issues"], accept, reject, note)
    write_report(out_dir, report)
    return report


def show(report):
    for i in report["issues"]:
        print("%s  %s-%s  %-16s %-8s %s%s" % (i["id"], clock(i["start"]), clock(i["end"]), i["type"], i["status"], i["message"],
                                             "  [%s]" % i["found"] if i["found"] else ""))
    print("%d issue(s), result: %s" % (len(report["issues"]), report["result"]))


VIDEO_TYPES = (".mp4", ".mov", ".m4v", ".webm")


def post_slack(url, text):
    """Send one line to a Slack incoming webhook. A failed post is reported and never loses the report on disk."""
    try:
        request = urllib.request.Request(url, json.dumps({"text": text}).encode("utf-8"), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
        return True
    except (OSError, ValueError) as error:
        print("NOT POSTED  %s" % error, file=sys.stderr)
        return False


def file_digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def watch_once(folder, brief_path, out_root, check=run_check, notify=None, tries=2, settle=5.0, now=None):
    """Check every video in the folder that has no result for its current content. Returns one line per file handled."""
    lines = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not name.lower().endswith(VIDEO_TYPES) or not os.path.isfile(path):
            continue
        if (now or time.time)() - os.path.getmtime(path) < settle:
            continue  # still being written or synced: take it on a later pass
        out = os.path.join(out_root, name)
        digest = file_digest(path)
        seen = os.path.join(out, "seen.txt")
        if os.path.exists(seen):
            with open(seen, encoding="utf-8") as fh:
                if fh.read().strip() == digest:
                    continue
        for attempt in range(1, tries + 1):
            try:
                report = check(path, brief_path, out)
                line = "%s: %s, %d issue(s). Report: %s" % (name, report["result"], len(report["issues"]), os.path.join(out, "report.html"))
                break
            except Exception as error:  # a broken file must not stop the other files in the folder
                line = "%s: CHECK FAILED after %d tries: %s" % (name, attempt, error)
        os.makedirs(out, exist_ok=True)
        with open(seen, "w", encoding="utf-8") as fh:
            fh.write(digest)
        lines.append(line)
        if notify:
            notify(line)
    return lines


def watch(folder, brief_path, out_root, every=30.0, once=False, settle=5.0):
    url = os.environ.get("SLACK_WEBHOOK_URL", "")
    notify = (lambda line: post_slack(url, line)) if url else None
    while True:
        for line in watch_once(folder, brief_path, out_root, notify=notify, settle=settle):
            print(line, flush=True)
        if once:
            return 0
        time.sleep(every)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="video_qc.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("video")
    c.add_argument("brief")
    c.add_argument("out_dir")
    c.add_argument("--model", default="small.en")
    c.add_argument("--fps", type=float, default=FPS)
    r = sub.add_parser("review")
    r.add_argument("out_dir")
    r.add_argument("--accept", nargs="+", default=[])
    r.add_argument("--reject", nargs="+", default=[])
    r.add_argument("--note", default="")
    w = sub.add_parser("watch", help="check each new video in a folder; SLACK_WEBHOOK_URL posts the result")
    w.add_argument("folder")
    w.add_argument("brief")
    w.add_argument("out_root")
    w.add_argument("--every", type=float, default=30.0)
    w.add_argument("--settle", type=float, default=5.0)
    w.add_argument("--once", action="store_true")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        if args.command == "watch":
            return watch(args.folder, args.brief, args.out_root, args.every, args.once, args.settle)
        if args.command == "check":
            report = run_check(args.video, args.brief, args.out_dir, args.model, args.fps)
        else:
            report = run_review(args.out_dir, args.accept, args.reject, args.note)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print("ERROR  %s" % error)
        return 2
    show(report)
    return 0 if report["result"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
