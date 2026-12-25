# LIFESPAN: permanent
"""Tests for the ad video checker.   python marketing-lab/tests/test_video_qc.py

The first group needs nothing but Python: the rules on hand written transcripts and screen events, the review step and the report. The second
group burns captions into a short video with ffmpeg and reads them back with Tesseract, with the transcript passed in, so no speech model is
needed. That group is skipped, and says so, when ffmpeg with libass or Tesseract is missing. The speech model is measured by measure_video_qc.py.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import clip_video as cv  # noqa: E402
import qc_rules as q  # noqa: E402
import video_qc as vq  # noqa: E402

FAILS = []


def check(name, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   got %r, want %r" % (got, want)))
    if not ok:
        FAILS.append(name)


def said(text, start=0.0, each=0.4):
    """A transcript with one word every `each` seconds from `start`."""
    return [{"text": w, "start": round(start + i * each, 2), "end": round(start + (i + 1) * each, 2)} for i, w in enumerate(text.split())]


def cap(text, start, end, frames=8, where="caption"):
    return {"text": text, "start": start, "end": end, "frames": frames, "where": where}


BRIEF = {"offer": {"price": "$29", "was_price": "$39", "discount": "25%", "code": "SAVE25"}, "cta": "shop now",
         "required_phrases": ["free shipping"], "length_seconds": [5, 30], "aspect": "9:16"}
MEDIA = {"seconds": 12.0, "width": 1080, "height": 1920}
VOICE = said("Our coffee is now twenty nine dollars", 0.0) + said("Free shipping this week so shop now", 4.0)
GOOD = [cap("Our coffee is now $29", 0.0, 2.8), cap("Free shipping this week, so shop now", 4.0, 6.8)]


def kinds(words=VOICE, events=GOOD, brief=BRIEF, media=MEDIA):
    return sorted(i["type"] for i in q.check(media, words, events, brief))


def one(issues, kind):
    return [i for i in issues if i["type"] == kind]


def text_rules():
    check("number words become digits", q.words_of("twenty five percent off"), ["25%", "off"])
    check("a hyphenated number is read", q.words_of("Twenty-nine dollars!"), ["$29"])
    check("hundreds with and are one number", q.words_of("one hundred and fifty pesos"), ["₱150"])
    check("per cent in two words is read", q.words_of("ten per cent"), ["10%"])
    check("a price with zero cents is the same price", q.words_of("$29.00"), ["$29"])
    check("a thousands comma is dropped", q.words_of("$1,500"), ["$1500"])
    check("PHP before an amount is pesos", q.words_of("PHP 420"), ["₱420"])
    check("a code glued to the word code is split", q.words_of("join with codeFIT40"), ["join", "with", "code", "fit40"])
    moved = q.trim_to_sound([{"text": "Each", "start": 2.1, "end": 3.0}, {"text": "bag", "start": 3.0, "end": 3.9}], [(2.0, 2.7), (3.6, 4.2)])
    check("a word start in a pause moves to the sound, and an end in one moves back", [(w["start"], w["end"]) for w in moved], [(2.7, 3.0), (3.0, 3.6)])
    check("a word with no pause near it keeps its times", q.trim_to_sound(said("steady"), [(5.0, 6.0)]), said("steady"))
    check("a near word counts as the same", q.same_word("returns", "return"), True)
    check("a different number never counts as the same", q.same_word("$299", "$298"), False)
    check("short different words are different", q.same_word("cat", "car"), False)

    samples = [(0.0, "Hello there"), (0.2, "Hello there"), (0.4, ""), (0.6, "Hello there"), (0.8, "Second line"), (1.0, "Second line")]
    events = q.merge_samples(samples, 0.2, "caption")
    check("one missed frame does not split a caption", [(e["text"], e["frames"]) for e in events], [("Hello there", 3), ("Second line", 2)])
    check("a caption's time covers half a frame on each side", (round(events[1]["start"], 2), round(events[1]["end"], 2)), (0.7, 1.1))
    partial = q.merge_samples([(0.0, "The is just $49 today"), (0.2, "The full course is just $49 today"), (0.4, "The full course is just $49 today")], 0.2, "caption")
    check("a frame that lost words belongs to the same caption", [(e["text"], e["frames"]) for e in partial], [("The full course is just $49 today", 3)])
    check("two captions that differ in their numbers stay two", q.same_reading("the yearly plan costs $12 a month", "the weekly plan costs $3 a month now"), False)


def brief_rules():
    check("a good brief has no problem", q.brief_problems(BRIEF), [])
    check("a misspelt key is refused", len(q.brief_problems({"offr": {}})), 1)
    check("a misspelt offer key is refused", len(q.brief_problems({"offer": {"discout": "1%"}})), 1)
    check("a length range the wrong way round is refused", len(q.brief_problems({"length_seconds": [30, 5]})), 1)
    check("an aspect that is not a ratio is refused", len(q.brief_problems({"aspect": 0.5625})), 1)
    check("a tolerance of zero is refused", len(q.brief_problems({"tolerance_seconds": 0})), 1)
    check("a brief that is a list is refused", len(q.brief_problems([])), 1)


def offer_rules():
    def found(text, brief=BRIEF):
        return [(k, f) for k, f, _, _, _ in q.offer_findings(q.tokens(said(text)), brief)]

    check("the brief's prices are accepted", found("was $39 now $29"), [])
    check("another price is wrong", found("only $19 today"), [("price", "$19")])
    check("the brief's discount is accepted", found("twenty five percent off"), [])
    check("another discount is wrong", found("thirty percent off"), [("discount", "30%")])
    check("an allowed extra percentage is accepted", found("100% cotton", dict(BRIEF, other_percentages=["100%"])), [])
    check("a spoken code is joined up", found("use code SAVE twenty five"), [])
    check("another spoken code is wrong", found("use code SAVE thirty"), [("code", "SAVE30")])
    check("a wrong code on screen is wrong once", found("Code: SAVE30"), [("code", "SAVE30")])
    check("promo code is reports once", found("your promo code is WELCOME"), [("code", "WELCOME")])
    check("a code with no keyword but the same prefix is caught", found("SAVE30 ends Friday"), [("code", "SAVE30")])
    check("a zero read as the letter O is accepted", found("code SAVE1O", {"offer": {"code": "SAVE10"}}), [])
    check("talking about the code is not a code", found("use the code at checkout"), [])
    check("with no offer in the brief nothing is checked", found("only $19 today with code SAVE99", {}), [])
    check("a code in an offer that gives none is wrong", found("use code SAVE99", {"offer": {"price": "$29"}}), [("code", "SAVE99")])


def caption_rules():
    check("captions that match the voice raise nothing", kinds(), [])
    check("speech with no caption is reported", kinds(events=GOOD[:1]).count("missing_caption"), 1)
    miss = one(q.check(MEDIA, VOICE, GOOD[:1], BRIEF), "missing_caption")[0]
    check("the missing caption carries the time of the speech", (miss["start"], miss["end"]), (4.0, 6.8))
    check("one stray uncaptioned word is not reported", kinds(VOICE + said("yes", 9.0)), [])
    check("a long pause splits two uncaptioned stretches",
          len(one(q.check(MEDIA, VOICE + said("one two three", 8.0) + said("four five six", 10.5), GOOD, BRIEF), "missing_caption")), 2)

    wrong = [GOOD[0], cap("Free returns this week, so shop now", 4.0, 6.8)]
    check("a changed word is a mismatch", kinds(events=wrong), ["caption_mismatch"])
    check("a changed number is a mismatch and a wrong offer", kinds(events=[cap("Our coffee is now $19", 0.0, 2.8), GOOD[1]]), ["caption_mismatch", "wrong_offer"])
    check("a caption splitting one said word is not a mismatch", kinds(said("visit sunflower farm today"), [cap("visit sun flower farm today", 0.0, 2.0)], {}), [])
    check("a code written as one against a voice written as two is not a mismatch", kinds(said("use code bloom 30 today"), [cap("use code BLOOM30 today", 0.0, 2.4)], {}), [])
    check("a caption joining two said words is not a mismatch", kinds(said("visit sun flower farm today"), [cap("visit sunflower farm today", 0.0, 2.0)], {}), [])
    check("a dropped not is a mismatch", kinds(said("this is not a subscription"), [cap("this is a subscription", 0.0, 2.0)], {}), ["caption_mismatch"])
    check("a dropped filler word is not", kinds(said("this is the best coffee"), [cap("this is best coffee", 0.0, 2.0)], {}), [])
    check("a caption for words never said is a mismatch", kinds(events=GOOD + [cap("Winter clearance ends Sunday", 8.0, 10.0)]), ["caption_mismatch"])

    far = one(q.check(MEDIA, VOICE, GOOD + [cap("Our winter clearance ends this Sunday night", 8.0, 10.0)], BRIEF), "caption_mismatch")
    check("a caption sharing one stray word is reported as not said", [i["message"] for i in far], ["the caption shows words that are not said here"])

    late = [GOOD[0], cap("Free shipping this week, so shop now", 5.2, 7.6)]
    check("a late caption is out of sync and not also missing", kinds(events=late), ["out_of_sync"])
    check("an early caption is out of sync", kinds(events=[GOOD[0], cap("Free shipping this week, so shop now", 3.0, 6.8)]), ["out_of_sync"])
    check("a caption half a second late is within tolerance", kinds(events=[GOOD[0], cap("Free shipping this week, so shop now", 4.5, 6.8)]), [])
    check("a wider tolerance in the brief is used", kinds(events=late, brief=dict(BRIEF, tolerance_seconds=1.5)), [])
    lost = kinds(said("you save forty percent off the price", 0.0), [cap("percent off the price", 0.0, 2.8)], {})
    check("a caption that lost its first words is a mismatch, not an early caption", lost, ["caption_mismatch"])
    check("a caption that leaves early is out of sync", "out_of_sync" in kinds(events=[GOOD[0], cap("Free shipping this week, so shop now", 4.0, 5.6)]), True)

    brief_cap = q.check(MEDIA, said("go", 0.0), [cap("go", 0.0, 0.4)], {})
    check("a caption under the minimum time is too brief", [i["type"] for i in brief_cap], ["too_brief"])
    check("a caption of exactly the minimum time is fine", q.check(MEDIA, said("go", 0.0), [cap("go", 0.0, 0.8)], {}), [])
    fast = q.check(MEDIA, said("extraordinarily comfortable", 0.0, 0.5), [cap("extraordinarily comfortable", 0.0, 1.0)], {})
    check("a caption too fast to read is too brief", [i["type"] for i in fast], ["too_brief"])
    check("with no speech it says captions were not compared", kinds([], [], {}), ["no_speech"])


def whole_rules():
    check("a short video is reported", kinds(media=dict(MEDIA, seconds=4.9)), ["length"])
    check("a long video is reported", kinds(media=dict(MEDIA, seconds=30.1)), ["length"])
    check("the edges of the length range are fine", (kinds(media=dict(MEDIA, seconds=5.0)), kinds(media=dict(MEDIA, seconds=30.0))), ([], []))
    check("a landscape frame is the wrong aspect", kinds(media=dict(MEDIA, width=1920, height=1080)), ["aspect"])
    check("a smaller frame of the right shape is fine", kinds(media=dict(MEDIA, width=720, height=1280)), [])

    check("a call to action neither said nor shown is reported", kinds(brief=dict(BRIEF, cta="order today")), ["missing_cta"])
    check("a call to action shown but not said counts", kinds(events=GOOD + [cap("Order today", 9.0, 11.0, where="other")], brief=dict(BRIEF, cta="order today")), [])
    check("a required phrase neither said nor shown is reported", kinds(brief=dict(BRIEF, required_phrases=["no contract"])), ["missing_phrase"])

    shown = GOOD + [cap("30% OFF", 1.0, 3.0, where="other")]
    check("a wrong discount in a headline is reported", kinds(events=shown), ["wrong_offer"])
    check("text read in a single frame is not trusted for the offer", kinds(events=GOOD + [cap("30% OFF", 1.0, 1.2, frames=1, where="other")]), [])
    broken = GOOD + [cap("30% OFF", 1.0, 2.0, where="other"), cap("30% OFF today", 2.4, 3.0, where="other")]
    row = one(q.check(MEDIA, VOICE, broken, BRIEF), "wrong_offer")
    check("one wrong offer that flickers is one issue with both times", [(i["start"], i["end"]) for i in row], [(1.0, 3.0)])
    spoken = one(q.check(MEDIA, VOICE + said("only $19 today", 8.0), GOOD + [cap("only $29 today", 8.0, 9.6)], BRIEF), "wrong_offer")
    check("a wrong price in the voice is reported from speech", [(i["source"], i["found"], i["start"]) for i in spoken], [("speech", "$19", 8.4)])


def review_rules():
    issues = q.check(MEDIA, VOICE, GOOD[:1], dict(BRIEF, cta="order today"))
    ids = [i["id"] for i in issues]
    check("every issue starts pending with a time and its own id", (all(i["status"] == "pending" and i["start"] <= i["end"] for i in issues), len(set(ids))), (True, len(ids)))
    check("open issues mean pending review", q.verdict(issues), "pending review")
    done = q.decide(issues, accept=[ids[0]], reject=ids[1:], note="checked")
    check("decisions are recorded", [(i["status"], i["false_positive"], i["note"]) for i in done][:2], [("accepted", False, "checked"), ("rejected", True, "checked")])
    check("an accepted issue fails the video", q.verdict(done), "fail")
    check("rejecting everything passes it", q.verdict(q.decide(issues, reject=ids)), "pass")
    check("the input is not changed", issues[0]["status"], "pending")
    for name, args in (("an unknown id is refused", {"accept": ["nope"]}), ("accepting and rejecting one id is refused", {"accept": [ids[0]], "reject": [ids[0]]})):
        try:
            q.decide(issues, **args)
            check(name, "no error", "error")
        except ValueError:
            check(name, "error", "error")
    again = q.carry_over(q.check(MEDIA, VOICE, GOOD[:1], dict(BRIEF, cta="order today")), done)
    check("a second run keeps the decisions", [i["status"] for i in again], [i["status"] for i in done])


def screen_and_report():
    head = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext\n"
    row = lambda left, top, conf, text: "5\t1\t1\t1\t1\t1\t%d\t%d\t50\t40\t%s\t%s\n" % (left, top, conf, text)  # noqa: E731
    lines = vq.lines_from_tsv(head + row(200, 100, 95, "OFF") + row(100, 104, 95, "25%") + row(100, 900, 95, "hello") + row(300, 900, 10, "noise") + row(400, 900, 95, "|"))
    doubtful = head + row(100, 900, 40, "PAWS15") + row(300, 900, 40, "noise") + row(500, 900, 40, "CARRY2Z0") + row(700, 900, 20, "TUNE50")
    said_aloud = q.said_keys(said("type code paws 15 or tune 50 with no noise"))
    check("a doubtful code is kept only when the voice says it and it is not too doubtful", [x["text"] for x in vq.lines_from_tsv(doubtful, said_aloud)], ["PAWS15"])
    check("with nothing said no doubtful word is kept", vq.lines_from_tsv(doubtful), [])
    check("words are joined into lines from left to right", [x["text"] for x in lines], ["25% OFF", "hello"])
    check("the lower band is captions and the rest is other text", vq.split_band(lines, 1280, 0.6), ("hello", "25% OFF"))
    check("minutes and seconds", vq.clock(75.25), "1:15.2")

    base = tempfile.mkdtemp(prefix="videoqc_report_")
    try:
        issues = q.check(MEDIA, VOICE, [cap("<script>alert(1)</script>", 0.0, 2.8), GOOD[1]], BRIEF)
        report = {"video": "a<b>.mp4", "media": MEDIA, "issues": issues}
        vq.write_report(base, report)
        page = open(os.path.join(base, "report.html"), encoding="utf-8").read()
        check("text from the video is escaped in the page", ("<script>" in page, "<b>.mp4" in page), (False, False))
        check("every issue has an article with its id", sum(1 for i in issues if "<code>%s</code>" % i["id"] in page), len(issues))
        after = vq.run_review(base, reject=[issues[0]["id"]], note="it is right")
        kept = json.load(open(os.path.join(base, "false_positives.json"), encoding="utf-8"))["false_positives"]
        check("a rejected issue is saved as a false positive", [(k["id"], k["note"]) for k in kept], [(issues[0]["id"], "it is right")])
        check("the saved report carries the decision", vq.read_report(base)["issues"][0]["status"], "rejected")
        check("review of an unknown id exits 2", vq.main(["review", base, "--accept", "nope"]), 2)
        check("the result follows the decisions", after["result"], "pending review" if len(issues) > 1 else "pass")
    finally:
        shutil.rmtree(base, ignore_errors=True)


def frame_preparation():
    """What the reader is given: a solid bright box, then thin white, yellow, cyan and magenta strokes, on a dark ground."""
    if not shutil.which("ffmpeg"):
        print("SKIP  the frame preparation check: ffmpeg is missing")
        return
    boxes = ",".join("drawbox=x=%d:y=100:w=%d:h=200:color=%s:t=fill" % b for b in ((50, 200, "white"), (400, 8, "white"), (500, 8, "yellow"), (600, 8, "cyan"), (650, 8, "magenta")))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x102040:s=720x1280:d=0.4,format=rgb24," + boxes, "-vf", vq.ink_filter(5, 720, 1280),
                          "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True, timeout=60).stdout

    def ink(x):
        return raw[200 * 720 + x] < 128

    check("a solid bright area is not ink, a thin white or yellow stroke is, cyan, magenta and the ground are not", [ink(150), ink(404), ink(504), ink(604), ink(654), ink(700)],
          [False, True, True, False, False, False])


def with_media():
    if os.environ.get("QC_NO_MEDIA"):
        print("SKIP  the video group: QC_NO_MEDIA is set")
        return
    have = shutil.which("ffmpeg") and shutil.which("ffprobe")
    filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8", timeout=30).stdout if have else ""
    try:
        vq.tesseract_path()
    except RuntimeError:
        have = False
    if not have or " subtitles " not in filters:
        print("SKIP  the video group: ffmpeg with libass and Tesseract are both needed")
        return
    base = tempfile.mkdtemp(prefix="videoqc_media_")
    try:
        cues = [{"from": 0.0, "to": 2.8, "text": "Our coffee is now $29"}, {"from": 4.0, "to": 6.8, "text": "Free shipping this week,\nso shop now"}]
        head = "Dialogue: 0,%s,%s,Default,,0,0,0,,{\\an8\\fs110}30%% OFF TODAY\n" % (cv.stamp(1.0), cv.stamp(3.0))
        with open(os.path.join(base, "c.ass"), "w", encoding="utf-8") as fh:
            fh.write(cv.ass_for(cues) + head)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x23364a:s=1080x1920:r=25:d=8", "-f", "lavfi", "-i", "sine=duration=8",
                        "-vf", "subtitles=c.ass", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "ad.mp4"], cwd=base, check=True, timeout=120)
        brief = os.path.join(base, "brief.json")
        with open(brief, "w", encoding="utf-8") as fh:
            json.dump(BRIEF, fh)
        out = os.path.join(base, "out")
        report = vq.run_check(os.path.join(base, "ad.mp4"), brief, out, hear=lambda video, model: VOICE)
        rows = report["issues"]
        check("captions read off the frames match the voice and the headline's wrong discount is the one issue", [(i["type"], i["found"]) for i in rows], [("wrong_offer", "30%")])
        check("its time is when the headline is up", bool(rows) and abs(rows[0]["start"] - 1.0) <= 0.3 and abs(rows[0]["end"] - 3.0) <= 0.3, True)
        check("each issue has a frame thumbnail", all(i["thumbnail"].startswith("data:image/jpeg;base64,/9j/") for i in rows), True)
        captions = [e for e in report["screen"] if e["where"] == "caption"]
        check("two captions are found at their times", [(round(e["start"]), round(e["end"])) for e in captions], [(0, 3), (4, 7)])
        vq.run_review(out, accept=[i["id"] for i in rows])
        again = vq.run_check(os.path.join(base, "ad.mp4"), brief, out, hear=lambda video, model: VOICE)
        check("checking the same video again keeps the decision", ([i["status"] for i in again["issues"]], again["result"]), (["accepted"], "fail"))
        other = said("Our tea is now nine dollars", 0.0) + said("Free shipping this week so shop now", 4.0)
        report = vq.run_check(os.path.join(base, "ad.mp4"), brief, os.path.join(base, "out2"), hear=lambda video, model: other)
        check("a voice that says something else is a caption mismatch", "caption_mismatch" in [i["type"] for i in report["issues"]], True)
        bad = os.path.join(base, "bad.json")
        with open(bad, "w", encoding="utf-8") as fh:
            json.dump({"prise": 1}, fh)
        check("a bad brief exits 2 and writes nothing", (vq.main(["check", os.path.join(base, "ad.mp4"), bad, os.path.join(base, "out3")]),
                                                         os.path.exists(os.path.join(base, "out3"))), (2, False))
    finally:
        shutil.rmtree(base, ignore_errors=True)


def watch_folder():
    """The drop folder: each file checked once, a failure retried and recorded, a changed file checked again."""
    base = tempfile.mkdtemp(prefix="videoqc_watch_")
    try:
        drop, out = os.path.join(base, "drop"), os.path.join(base, "out")
        os.makedirs(drop)
        for name, body in (("a.mp4", b"one"), ("broken.mp4", b"two"), ("notes.txt", b"skip")):
            with open(os.path.join(drop, name), "wb") as fh:
                fh.write(body)
        calls, sent = [], []

        def fake(video, brief, out_dir):
            calls.append(os.path.basename(video))
            if video.endswith("broken.mp4"):
                raise RuntimeError("no video stream")
            return {"result": "fail", "issues": [{}, {}]}

        later = lambda: time.time() + 60
        first = vq.watch_once(drop, "brief.json", out, check=fake, notify=sent.append, now=later)
        check("both videos are handled and the text file is left alone", [line.split(":")[0] for line in first], ["a.mp4", "broken.mp4"])
        check("a failing file is tried twice and the good one once", calls, ["a.mp4", "broken.mp4", "broken.mp4"])
        check("the result and the failure are both sent", ["2 issue(s)" in sent[0], "CHECK FAILED after 2 tries" in sent[1]], [True, True])
        check("nothing is checked twice", vq.watch_once(drop, "brief.json", out, check=fake, now=later), [])
        with open(os.path.join(drop, "a.mp4"), "wb") as fh:
            fh.write(b"a new cut")
        check("a changed file is checked again", [line.split(":")[0] for line in vq.watch_once(drop, "brief.json", out, check=fake, now=later)], ["a.mp4"])
        with open(os.path.join(drop, "fresh.mp4"), "wb") as fh:
            fh.write(b"still copying")
        check("a file written a moment ago waits", vq.watch_once(drop, "brief.json", out, check=fake), [])
        check("a webhook that cannot be reached is reported, not raised", vq.post_slack("http://127.0.0.1:9/none", "x"), False)
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    text_rules()
    brief_rules()
    offer_rules()
    caption_rules()
    whole_rules()
    review_rules()
    screen_and_report()
    frame_preparation()
    with_media()
    watch_folder()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)
