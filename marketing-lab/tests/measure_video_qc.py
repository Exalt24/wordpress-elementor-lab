# LIFESPAN: permanent
"""Measures the ad video checker on videos with faults planted in them.   python marketing-lab/tests/measure_video_qc.py work_dir [dev|heldout|fresh|hard ...]

Every video is made here: the voice is Windows built in speech synthesis, the pictures are ffmpeg's own sources and the captions are burned in
with libass, so the time of every planted fault is known. A planted fault counts as caught when an issue of its type overlaps its time. Every
issue on a clean video is a false alarm. dev is the set the rules were adjusted against. heldout was run once, its failures were fixed, and fresh
was then written and run once (one bug it showed was fixed afterwards); hard holds conditions the caption reader was not built for.
Needs Windows (for the voice), ffmpeg with libass, Tesseract and faster-whisper. The videos go into work_dir, which belongs outside the repo.
"""
import json
import os
import subprocess
import sys
import textwrap
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import clip_video as cv  # noqa: E402
import video_qc as vq  # noqa: E402

LEAD, GAP, TAIL, SLACK = 0.5, 0.45, 0.8, 1.5
FILE_TYPES = {"length", "aspect", "missing_cta", "missing_phrase"}
DAVID, ZIRA = "Microsoft David Desktop", "Microsoft Zira Desktop"
NAVY, WINE, FOREST, SLATE = ("color=c=0x23364a", "color=c=0x5a1e2b", "color=c=0x1f4d36", "color=c=0x3b3f46")


def brief(price, was, discount, code, cta, phrase, **extra):
    out = {"offer": {"price": price, "discount": discount, "code": code}, "cta": cta, "required_phrases": [phrase], "length_seconds": [6, 40], "aspect": "9:16"}
    if was:
        out["offer"]["was_price"] = was
    out.update(extra)
    return out


COFFEE = brief("$29", "$39", "25%", "SAVE25", "shop now", "free shipping")
COURSE = brief("$49", "$80", "40%", "LEARN40", "sign up today", "money back")
FITNESS = brief("$12", "$20", "40%", "FIT40", "start your free trial", "cancel anytime")
PETS = brief("$18", None, "15%", "PAWS15", "order yours today", "vet approved")
LAMP = brief("$34", "$45", "20%", "GLOW20", "get yours now", "two year warranty")


def L(say, cap=True, **how):
    """A spoken line. cap True shows the words as said, a string shows that instead, None shows nothing. shift and hold move or cut its caption."""
    return dict(say=say, cap=say if cap is True else cap, **how)


def coffee():
    return [L("Small batch coffee, roasted every Monday."), L("Now only $29, down from $39."), L("That is 25% off your first bag."), L("Use code SAVE25 at checkout."), L("Free shipping on every order. Shop now.")]


def course():
    return [L("Learn spreadsheets in one weekend."), L("The full course is just $49 today."), L("You save 40% off the $80 price."), L("Enter code LEARN40 before Friday."), L("Money back if it is not for you. Sign up today.")]


def fitness():
    return [L("Short workouts that fit a busy morning."), L("The yearly plan is $12 a month."), L("That is 40% off the usual $20."), L("Join with code FIT40 this week."), L("Cancel anytime. Start your free trial.")]


def pets():
    return [L("Your dog can taste the difference."), L("Each bag is $18 with real chicken."), L("Get 15% off when you subscribe."), L("Type code PAWS15 at the till."), L("Every recipe is vet approved. Order yours today.")]


def lamp():
    return [L("Read at night without tired eyes."), L("This desk lamp is now $34."), L("It was $45, so you keep 20% off."), L("Apply code GLOW20 in your cart."), L("It has a two year warranty. Get yours now.")]


def put(lines, index, **change):
    lines[index] = dict(lines[index], **change)
    return lines


def V(name, b, lines, plants=(), **style):
    return {"name": name, "brief": b, "lines": lines, "plants": list(plants), "style": style}


def dev_set():
    return [
        V("clean_coffee", COFFEE, coffee()),
        V("clean_course", COURSE, course(), voice=ZIRA, bg=WINE),
        V("clean_coffee_head", COFFEE, coffee(), voice=ZIRA, bg=FOREST, headline="25% OFF THIS WEEK"),
        V("clean_course_busy", COURSE, course(), bg="testsrc2", rate=1),
        V("missing_one", COFFEE, put(coffee(), 2, cap=None), [("missing_caption", 2)]),
        V("missing_two", COURSE, put(put(course(), 0, cap=None), 3, cap=None), [("missing_caption", 0), ("missing_caption", 3)], voice=ZIRA),
        V("word_swap", COFFEE, put(coffee(), 0, cap="Small batch coffee, roasted every Friday."), [("caption_mismatch", 0)]),
        V("price_screen", COFFEE, put(coffee(), 1, cap="Now only $19, down from $39."), [("wrong_offer", 1), ("caption_mismatch", 1)]),
        V("price_voice", COURSE, put(course(), 1, say="The full course is just $59 today.", cap="The full course is just $59 today."), [("wrong_offer", 1)]),
        V("head_discount", COFFEE, coffee(), [("wrong_offer", "head")], headline="35% OFF THIS WEEK"),
        V("code_voice", COURSE, put(course(), 3, say="Enter code LEARN50 before Friday.", cap="Enter code LEARN50 before Friday."), [("wrong_offer", 3)], voice=ZIRA),
        V("late", COFFEE, put(coffee(), 2, shift=1.2), [("out_of_sync", 2)]),
        V("early", COURSE, put(course(), 3, shift=-1.1), [("out_of_sync", 3)], voice=ZIRA),
        V("brief_flash", COFFEE, put(coffee(), 3, hold=0.4), [("too_brief", 3)]),
        V("too_long", dict(COFFEE, length_seconds=[5, 9]), coffee(), [("length", None)]),
        V("landscape", COURSE, course(), [("aspect", None)], size=(1920, 1080)),
        V("no_cta", COFFEE, put(coffee(), 4, say="Free shipping on every order.", cap="Free shipping on every order."), [("missing_cta", None)]),
    ]


def heldout_set():
    return [
        V("h_clean_fitness", FITNESS, fitness()),
        V("h_clean_pets", PETS, pets(), voice=ZIRA, bg=SLATE),
        V("h_clean_lamp", LAMP, lamp(), bg=WINE, rate=1),
        V("h_clean_fitness_head", FITNESS, fitness(), voice=ZIRA, headline="40% OFF TODAY", rate=1),
        V("h_clean_pets_busy", PETS, pets(), bg="testsrc2"),
        V("h_clean_lamp_head", LAMP, lamp(), voice=ZIRA, bg=FOREST, headline="NOW $34"),
        V("h_clean_fitness_fast", FITNESS, fitness(), bg=SLATE, rate=2),
        V("h_clean_pets_slow", PETS, pets(), bg=NAVY, rate=-1),
        V("h_clean_lamp_grad", LAMP, lamp(), bg="gradients=c0=0x102040:c1=0x401030:speed=0.02"),
        V("h_clean_pets_square", dict(PETS, aspect="1:1"), pets(), voice=ZIRA, size=(1080, 1080)),
        V("h_missing_first", FITNESS, put(fitness(), 0, cap=None), [("missing_caption", 0)], voice=ZIRA),
        V("h_missing_last", PETS, put(pets(), 4, cap=None), [("missing_caption", 4)], bg=SLATE),
        V("h_missing_mid", LAMP, put(lamp(), 2, cap=None), [("missing_caption", 2)], bg=FOREST),
        V("h_swap_word", PETS, put(pets(), 0, cap="Your cat can taste the difference."), [("caption_mismatch", 0)]),
        V("h_swap_number", FITNESS, put(fitness(), 1, cap="The yearly plan is $21 a month."), [("caption_mismatch", 1), ("wrong_offer", 1)], voice=ZIRA),
        V("h_dropped_not", COURSE, put(course(), 0, say="This is not a monthly subscription.", cap="This is a monthly subscription."), [("caption_mismatch", 0)]),
        V("h_price_voice", LAMP, put(lamp(), 1, say="This desk lamp is now $39.", cap="This desk lamp is now $39."), [("wrong_offer", 1)], voice=ZIRA),
        V("h_discount_voice", PETS, put(pets(), 2, say="Get 50% off when you subscribe.", cap="Get 50% off when you subscribe."), [("wrong_offer", 2)]),
        V("h_code_screen", FITNESS, put(fitness(), 3, cap="Join with code FIT50 this week."), [("wrong_offer", 3), ("caption_mismatch", 3)]),
        V("h_head_price", LAMP, lamp(), [("wrong_offer", "head")], headline="NOW $24", voice=ZIRA),
        V("h_head_code", PETS, pets(), [("wrong_offer", "head")], headline="CODE PAWS25"),
        V("h_late_small", FITNESS, put(fitness(), 1, shift=0.8), [("out_of_sync", 1)]),
        V("h_late_big", LAMP, put(lamp(), 0, shift=2.0), [("out_of_sync", 0)], bg=SLATE),
        V("h_early", PETS, put(pets(), 3, shift=-0.9), [("out_of_sync", 3)], voice=ZIRA),
        V("h_flash", LAMP, put(lamp(), 3, hold=0.4), [("too_brief", 3)]),
        V("h_flash_two", FITNESS, put(fitness(), 2, hold=0.6), [("too_brief", 2)], voice=ZIRA),
        V("h_too_short", dict(PETS, length_seconds=[30, 45]), pets(), [("length", None)]),
        V("h_square", LAMP, lamp(), [("aspect", None)], size=(1080, 1080)),
        V("h_no_cta", FITNESS, put(fitness(), 4, say="Cancel anytime you like.", cap="Cancel anytime you like."), [("missing_cta", None)]),
        V("h_no_phrase", PETS, put(pets(), 4, say="Order yours today.", cap="Order yours today."), [("missing_phrase", None)]),
    ]


def hard_set():
    """Conditions the reader of captions was not built for."""
    return [
        V("x_clean_light_bg", COFFEE, coffee(), bg="color=c=0xf0f0f0"),
        V("x_clean_yellow", COURSE, course(), colour="&H0000FFFF"),
        V("x_clean_small", FITNESS, fitness(), font=38),
        V("x_clean_noisy_voice", PETS, pets(), noise=0.06, voice=ZIRA),
        V("x_clean_mandelbrot", LAMP, lamp(), bg="mandelbrot"),
        V("x_clean_mid_captions", COFFEE, coffee(), margin_v=900),
        V("x_clean_brand", PETS, put(pets(), 0, say="Zylkene keeps your Weimaraner calm.", cap="Zylkene keeps your Weimaraner calm.")),
        V("x_missing_noisy", COFFEE, put(coffee(), 2, cap=None), [("missing_caption", 2)], noise=0.06),
        V("x_swap_yellow", COURSE, put(course(), 0, cap="Learn spreadsheets in one evening."), [("caption_mismatch", 0)], colour="&H0000FFFF"),
        V("x_head_light_bg", COFFEE, coffee(), [("wrong_offer", "head")], bg="color=c=0xf0f0f0", headline="35% OFF THIS WEEK"),
        V("x_late_slight", LAMP, put(lamp(), 1, shift=0.6), [("out_of_sync", 1)]),
        V("x_homophone", FITNESS, put(fitness(), 0, cap="Short workouts that fit a busy mourning."), [("caption_mismatch", 0)]),
    ]


GARDEN = brief("$22", "$30", "30%", "BLOOM30", "shop the sale", "next day delivery")
MUSIC = brief("$9", None, "50%", "TUNE50", "download the app", "no ads")
BAGS = brief("$64", "$80", "20%", "CARRY20", "order now", "lifetime repairs")


def garden():
    return [L("Seeds and soil, sent to your door."), L("The starter box is $22, not $30."), L("That is 30% off for the spring."), L("Use code BLOOM30 before Sunday."), L("Next day delivery. Shop the sale.")]


def music():
    return [L("Practice piano on your own schedule."), L("It costs just $9 a month."), L("The first month is 50% off."), L("Redeem code TUNE50 when you join."), L("There are no ads. Download the app.")]


def bags():
    return [L("A backpack built for the daily train."), L("Yours for $64 instead of $80."), L("That saves you 20% this week."), L("Enter code CARRY20 to claim it."), L("Lifetime repairs included. Order now.")]


def fresh_set():
    """Written after the fixes that followed the first heldout run, and run once."""
    return [
        V("f_clean_garden", GARDEN, garden(), bg=FOREST),
        V("f_clean_music", MUSIC, music(), voice=ZIRA),
        V("f_clean_bags", BAGS, bags(), bg=SLATE, rate=1),
        V("f_clean_garden_head", GARDEN, garden(), voice=ZIRA, bg=WINE, headline="30% OFF SEEDS"),
        V("f_clean_music_head", MUSIC, music(), headline="NOW $9", rate=-1),
        V("f_clean_bags_grad", BAGS, bags(), voice=ZIRA, bg="gradients=c0=0x0a2a1a:c1=0x2a0a2a:speed=0.02"),
        V("f_clean_garden_fast", GARDEN, garden(), rate=1, voice=ZIRA),
        V("f_clean_music_wide", dict(MUSIC, aspect="16:9"), music(), size=(1920, 1080)),
        V("f_clean_bags_slow", BAGS, bags(), bg=WINE, rate=-1),
        V("f_clean_garden_busy", GARDEN, garden(), bg="testsrc2"),
        V("f_missing", GARDEN, put(garden(), 1, cap=None), [("missing_caption", 1)]),
        V("f_missing_end", MUSIC, put(music(), 4, cap=None), [("missing_caption", 4)], voice=ZIRA),
        V("f_swap", BAGS, put(bags(), 0, cap="A backpack built for the daily plane."), [("caption_mismatch", 0)]),
        V("f_swap_number", MUSIC, put(music(), 2, cap="The first month is 15% off."), [("caption_mismatch", 2), ("wrong_offer", 2)]),
        V("f_price_voice", GARDEN, put(garden(), 1, say="The starter box is $27, not $30.", cap="The starter box is $27, not $30."), [("wrong_offer", 1)], voice=ZIRA),
        V("f_code_voice", BAGS, put(bags(), 3, say="Enter code CARRY30 to claim it.", cap="Enter code CARRY30 to claim it."), [("wrong_offer", 3)]),
        V("f_head_discount", MUSIC, music(), [("wrong_offer", "head")], headline="70% OFF TODAY"),
        V("f_late", BAGS, put(bags(), 2, shift=0.9, pad=1.0), [("out_of_sync", 2)]),
        V("f_late_big", GARDEN, put(garden(), 0, shift=1.6, pad=2.0), [("out_of_sync", 0)]),
        V("f_early", MUSIC, put(music(), 3, shift=-1.0), [("out_of_sync", 3)], voice=ZIRA),
        V("f_flash", GARDEN, put(garden(), 2, hold=0.45), [("too_brief", 2)]),
        V("f_too_long", dict(BAGS, length_seconds=[4, 8]), bags(), [("length", None)]),
        V("f_wide", MUSIC, music(), [("aspect", None)], size=(1920, 1080)),
        V("f_no_cta", GARDEN, put(garden(), 4, say="Next day delivery on all boxes.", cap="Next day delivery on all boxes."), [("missing_cta", None)]),
        V("f_no_phrase", MUSIC, put(music(), 4, say="Download the app.", cap="Download the app."), [("missing_phrase", None)]),
    ]


SETS = {"dev": dev_set, "heldout": heldout_set, "fresh": fresh_set, "hard": hard_set}


def ps_quote(text):
    return "'" + text.replace("'", "''") + "'"


def speak(lines, voice, rate, work):
    """One trimmed wav per line, and its length in seconds."""
    script = ["Add-Type -AssemblyName System.Speech", "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer", "$s.SelectVoice(%s)" % ps_quote(voice), "$s.Rate = %d" % rate]
    for i, line in enumerate(lines):
        script += ["$s.SetOutputToWaveFile(%s)" % ps_quote(os.path.join(work, "raw%d.wav" % i)), "$s.Speak(%s)" % ps_quote(line["say"]), "$s.SetOutputToNull()"]
    path = os.path.join(work, "speak.ps1")
    with open(path, "w", encoding="utf-8-sig") as fh:
        fh.write("\n".join(script) + "\n")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path], check=True, capture_output=True, timeout=120)
    lengths = []
    for i in range(len(lines)):
        trim = "silenceremove=start_periods=1:start_threshold=-50dB"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(work, "raw%d.wav" % i), "-af", "%s,areverse,%s,areverse" % (trim, trim),
                        os.path.join(work, "line%d.wav" % i)], check=True, timeout=60)
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", os.path.join(work, "line%d.wav" % i)],
                             capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout
        lengths.append(float(out))
    return lengths


def make(video, work):
    """Builds ad.mp4 and returns the planted faults with their times."""
    style, lines = video["style"], video["lines"]
    os.makedirs(work, exist_ok=True)
    lengths = speak(lines, style.get("voice", DAVID), style.get("rate", 0), work)
    starts, t = [], LEAD
    for line, n in zip(lines, lengths):
        starts.append(t)
        t += n + GAP + line.get("pad", 0.0)        # pad leaves room after a line, so a caption moved late is not clipped by the next one
    total = t - GAP + TAIL
    width, height = style.get("size", (1080, 1920))
    cues = []
    for line, start, n in zip(lines, starts, lengths):
        if line["cap"] is None:
            continue
        a = start + line.get("shift", 0.0)
        b = a + line.get("hold", n + 0.15)
        cues.append({"from": max(0.0, a), "to": min(total, b), "text": "\n".join(textwrap.wrap(line["cap"], 28))})
    for first, second in zip(cues, cues[1:]):
        first["to"] = min(first["to"], second["from"])
    ass = cv.ass_for(cues)
    ass = ass.replace("PlayResX: 1080\nPlayResY: 1920", "PlayResX: %d\nPlayResY: %d" % (width, height))
    margin = style.get("margin_v", 320 if height > 1500 else 90)
    ass = ass.replace("Style: Default,Arial,64,&H00FFFFFF", "Style: Default,Arial,%d,%s" % (style.get("font", 64), style.get("colour", "&H00FFFFFF"))).replace(",60,60,320\n", ",60,60,%d\n" % margin)
    head_span = (LEAD, LEAD + 4.0)
    if style.get("headline"):
        ass += "Dialogue: 0,%s,%s,Default,,0,0,0,,{\\an8\\fs100\\pos(%d,%d)}%s\n" % (cv.stamp(head_span[0]), cv.stamp(head_span[1]), width // 2, height // 8, style["headline"])
    with open(os.path.join(work, "c.ass"), "w", encoding="utf-8") as fh:
        fh.write(ass)
    bg = style.get("bg", NAVY)
    source = "%s%ss=%dx%d:r=25" % (bg, ":" if "=" in bg else "=", width, height)
    if bg != "mandelbrot":                      # it has no duration option; -t below ends the video either way
        source += ":d=%.2f" % total
    args = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", source]
    for i in range(len(lines)):
        args += ["-i", "line%d.wav" % i]
    parts = ["[%d:a]aresample=44100,adelay=%d:all=1[a%d]" % (i + 1, int(starts[i] * 1000), i) for i in range(len(lines))]
    mix = "".join("[a%d]" % i for i in range(len(lines))) + "amix=inputs=%d:normalize=0" % len(lines)
    if style.get("noise"):
        parts.append("anoisesrc=color=pink:amplitude=%.3f:d=%.2f[n]" % (style["noise"], total))
        mix = "".join("[a%d]" % i for i in range(len(lines))) + "[n]amix=inputs=%d:normalize=0" % (len(lines) + 1)
    parts.append(mix + ",apad[a]")
    args += ["-filter_complex", ";".join(parts + ["[0:v]subtitles=c.ass[v]"]), "-map", "[v]", "-map", "[a]", "-t", "%.2f" % total,
             "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "ad.mp4"]
    subprocess.run(args, cwd=work, check=True, timeout=300)
    plants = []
    for kind, where in video["plants"]:
        if where is None:
            plants.append({"type": kind, "window": None})
        elif where == "head":
            plants.append({"type": kind, "window": list(head_span)})
        else:
            a = starts[where] + min(0.0, lines[where].get("shift", 0.0))
            b = starts[where] + lengths[where] + max(0.0, lines[where].get("shift", 0.0))
            plants.append({"type": kind, "window": [a, b]})
    return plants


def overlaps(issue, plant):
    if plant["type"] != issue["type"]:
        return False
    if plant["window"] is None or plant["type"] in FILE_TYPES:
        return True
    a, b = plant["window"]
    return issue["start"] <= b + SLACK and issue["end"] >= a - SLACK


def score(plants, issues):
    """(caught flags per plant, issues that match no plant)."""
    caught = [any(overlaps(i, p) for i in issues) for p in plants]
    extra = [i for i in issues if not any(overlaps(i, p) for p in plants)]
    return caught, extra


def measure(name, root):
    rows = []
    for video in SETS[name]():
        work = os.path.join(root, name, video["name"])
        t0 = time.time()
        plants = make(video, work)
        with open(os.path.join(work, "brief.json"), "w", encoding="utf-8") as fh:
            json.dump(video["brief"], fh)
        out = os.path.join(work, "out")
        if os.path.exists(os.path.join(out, "report.json")):
            os.remove(os.path.join(out, "report.json"))
        report = vq.run_check(os.path.join(work, "ad.mp4"), os.path.join(work, "brief.json"), out)
        caught, extra = score(plants, report["issues"])
        row = {"video": video["name"], "clean": not plants, "seconds": round(report["media"]["seconds"], 1),
               "planted": [dict(p, caught=c) for p, c in zip(plants, caught)],
               "unplanted": [{k: i[k] for k in ("type", "source", "start", "end", "message", "found", "expected")} for i in extra]}
        rows.append(row)
        print("%-22s %4.0fs  caught %d/%d  unplanted %d  (%.0f s)" % (video["name"], row["seconds"], sum(caught), len(caught), len(extra), time.time() - t0), flush=True)
        for p in row["planted"]:
            if not p["caught"]:
                print("    MISSED  %s" % p["type"])
        for i in row["unplanted"]:
            print("    EXTRA   %s %s %.1f-%.1f %s | %s | %s" % (i["type"], i["source"], i["start"], i["end"], i["message"], i["found"], i["expected"]))
    return rows


def summary(rows):
    clean = [r for r in rows if r["clean"]]
    faulty = [r for r in rows if not r["clean"]]
    planted = [p for r in faulty for p in r["planted"]]
    by_type = {}
    for p in planted:
        got = by_type.setdefault(p["type"], [0, 0])
        got[0] += p["caught"]
        got[1] += 1
    return {"videos": len(rows), "clean_videos": len(clean), "planted": len(planted), "caught": sum(p["caught"] for p in planted),
            "by_type": {k: "%d of %d" % tuple(v) for k, v in sorted(by_type.items())},
            "false_alarms_on_clean": sum(len(r["unplanted"]) for r in clean), "clean_videos_with_a_false_alarm": sum(1 for r in clean if r["unplanted"]),
            "clean_seconds": round(sum(r["seconds"] for r in clean)), "extra_issues_on_faulty": sum(len(r["unplanted"]) for r in faulty)}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    root = os.path.abspath(argv[1])
    sys.stdout.reconfigure(errors="replace")
    for name in argv[2:] or list(SETS):
        rows = measure(name, root)
        result = {"set": name, "summary": summary(rows), "videos": rows}
        with open(os.path.join(root, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, ensure_ascii=False)
        print("\n%s: %s\n" % (name, json.dumps(result["summary"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
