# LIFESPAN: permanent
"""Cuts short vertical clips with burned-in captions out of a long video, and checks every clip it wrote.

    python marketing-lab/scripts/clip_video.py clips.json out_dir

clips.json is {"source": "talk.mp4", "clips": [{"name": "intro", "start": 12.0, "end": 31.5, "cues": [{"from": 0.0, "to": 3.5, "text": "..."}]}]}.
Cue times count from the start of the clip, not of the source. Each clip is cut from the source, cropped to 9:16 around the middle of the frame,
scaled to 1080 by 1920 and written as H.264 with AAC sound, with the cues burned in through a generated .ass subtitle file. The spec is checked
before ffmpeg runs (a cut past the end of the source, a clip over 60 seconds, a cue outside its clip, overlapping cues, a caption line that is too
long for a phone) and each output is read back with ffprobe (size, length, codec, a sound track). Needs ffmpeg built with libass; the checks do not.
"""
import json
import os
import subprocess
import sys

WIDTH, HEIGHT = 1080, 1920
MAX_CLIP_SECONDS = 60.0
MAX_LINE_CHARS = 42
MAX_CUE_LINES = 2
LENGTH_TOLERANCE = 0.25
FORBIDDEN_TEXT = ("{", "}", "\\")


def problems(spec, source_seconds):
    out = []
    clips = spec.get("clips") or []
    if not clips:
        out.append("the spec has no clips")
    names = [c.get("name") for c in clips]
    if len(set(names)) != len(names):
        out.append("two clips share a name")
    for c in clips:
        name = c.get("name") or "?"
        if not c.get("name") or not str(c["name"]).replace("-", "").replace("_", "").isalnum():
            out.append("%s: the name must be letters, digits, - and _" % name)
        start, end = c.get("start"), c.get("end")
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or start < 0 or end <= start:
            out.append("%s: start and end must be numbers with end after start" % name)
            continue
        if end > source_seconds:
            out.append("%s: ends at %.1f s, past the end of the source (%.1f s)" % (name, end, source_seconds))
        length = end - start
        if length > MAX_CLIP_SECONDS:
            out.append("%s: %.1f s is over the %d second limit" % (name, length, MAX_CLIP_SECONDS))
        last_to = 0.0
        for cue in c.get("cues") or []:
            a, b, text = cue.get("from"), cue.get("to"), cue.get("text")
            if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or a < 0 or b <= a:
                out.append("%s: a cue needs from and to with to after from" % name)
                continue
            if b > length:
                out.append("%s: a cue ends at %.1f s, after the clip (%.1f s)" % (name, b, length))
            if a < last_to:
                out.append("%s: a cue starts at %.1f s before the one before it ends" % (name, a))
            last_to = max(last_to, b)
            if not isinstance(text, str) or not text.strip():
                out.append("%s: a cue has no text" % name)
                continue
            if any(ch in text for ch in FORBIDDEN_TEXT):
                out.append("%s: cue text may not hold braces or a backslash" % name)
            lines = text.split("\n")
            if len(lines) > MAX_CUE_LINES:
                out.append("%s: a cue has %d lines, the limit is %d" % (name, len(lines), MAX_CUE_LINES))
            if any(len(line) > MAX_LINE_CHARS for line in lines):
                out.append("%s: a caption line is over %d characters" % (name, MAX_LINE_CHARS))
    return out


def crop_box(width, height):
    """The largest 9:16 box around the middle of the frame, with even sides (H.264 needs them)."""
    if width * 16 > height * 9:
        ch = height - height % 2
        cw = int(ch * 9 / 16)
        cw -= cw % 2
    else:
        cw = width - width % 2
        ch = int(cw * 16 / 9)
        ch -= ch % 2
    return cw, ch, (width - cw) // 2, (height - ch) // 2


def stamp(seconds):
    cs = int(round(seconds * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def ass_for(cues):
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 2\n\n"
        "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,Italic,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n"
        "Style: Default,Arial,64,&H00FFFFFF,&H00000000,&H80000000,1,0,1,4,0,2,60,60,320\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n" % (WIDTH, HEIGHT)
    )
    rows = ["Dialogue: 0,%s,%s,Default,,0,0,0,,%s" % (stamp(c["from"]), stamp(c["to"]), c["text"].replace("\n", "\\N")) for c in cues]
    return head + "\n".join(rows) + "\n"


def ffmpeg_args(source, start, end, box, ass_name, out_name):
    cw, ch, x, y = box
    vf = "crop=%d:%d:%d:%d,scale=%d:%d,subtitles=%s" % (cw, ch, x, y, WIDTH, HEIGHT, ass_name)
    return ["ffmpeg", "-y", "-loglevel", "error", "-ss", "%.3f" % start, "-i", source, "-t", "%.3f" % (end - start), "-vf", vf,
            "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", out_name]


def probe(path):
    raw = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout
    info = json.loads(raw)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    return {"width": video.get("width"), "height": video.get("height"), "codec": video.get("codec_name"), "has_audio": bool(audio), "seconds": float(info["format"]["duration"])}


def output_problems(info, want_seconds):
    out = []
    if (info["width"], info["height"]) != (WIDTH, HEIGHT):
        out.append("size is %sx%s, not %dx%d" % (info["width"], info["height"], WIDTH, HEIGHT))
    if info["codec"] != "h264":
        out.append("video codec is %s, not h264" % info["codec"])
    if not info["has_audio"]:
        out.append("there is no sound track")
    if abs(info["seconds"] - want_seconds) > LENGTH_TOLERANCE:
        out.append("length is %.2f s, wanted %.2f s" % (info["seconds"], want_seconds))
    return out


def run(spec, out_dir):
    source = os.path.abspath(spec["source"])
    src = probe(source)
    bad = problems(spec, src["seconds"])
    if bad:
        return {"written": [], "problems": bad}
    os.makedirs(out_dir, exist_ok=True)
    box = crop_box(src["width"], src["height"])
    found, written = [], []
    for c in spec["clips"]:
        ass_name = c["name"] + ".ass"
        with open(os.path.join(out_dir, ass_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(ass_for(c.get("cues") or []))
        out_name = c["name"] + ".mp4"
        done = subprocess.run(ffmpeg_args(source, c["start"], c["end"], box, ass_name, out_name), cwd=out_dir, capture_output=True, text=True, encoding="utf-8", timeout=300)
        if done.returncode != 0:
            found.append("%s: ffmpeg failed: %s" % (c["name"], done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "no message"))
            continue
        for p in output_problems(probe(os.path.join(out_dir, out_name)), c["end"] - c["start"]):
            found.append("%s: %s" % (c["name"], p))
        written.append(out_name)
    return {"written": written, "problems": found}


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as fh:
        spec = json.load(fh)
    result = run(spec, argv[2])
    for name in result["written"]:
        print("wrote " + name)
    for p in result["problems"]:
        print("PROBLEM  " + p)
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
