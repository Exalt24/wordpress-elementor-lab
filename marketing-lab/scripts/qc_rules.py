# LIFESPAN: permanent
"""The rules behind the ad video checker. Plain Python with no ffmpeg, OCR or speech model, so every rule can be tested on hand written input.

A transcript is a list of words {"text", "start", "end"}. A screen event is one piece of text that stayed on screen: {"text", "start", "end",
"frames", "where": "caption" or "other"}. video_qc.py makes both from a real file and passes them to check().
"""
import difflib
import hashlib
import re
from collections import Counter

DEFAULTS = {"tolerance_seconds": 0.5, "min_caption_seconds": 0.8, "max_chars_per_second": 22.0, "caption_band_top": 0.6}
BRIEF_KEYS = {"offer", "required_phrases", "cta", "length_seconds", "aspect", "other_amounts", "other_percentages"} | set(DEFAULTS)
OFFER_KEYS = {"price", "was_price", "discount", "code"}

SEARCH_SECONDS = 4.0      # how far from a caption its words are looked for in the speech
PLACE_SCORE = 0.5         # at or above this a caption is taken to belong to the words it matched
NOT_SAID_SCORE = 0.34     # below this the caption is text that is not spoken near it at all
MIN_UNCOVERED_WORDS = 3   # uncaptioned speech is reported from this many words
MIN_UNCOVERED_SECONDS = 1.0
WORD_GAP_SECONDS = 1.0    # a longer pause starts a new stretch of speech
ASPECT_TOLERANCE = 0.02
MIN_OFFER_FRAMES = 2      # text read in one frame only is too likely to be a misread to raise an offer issue

FILLER = {"a", "an", "the", "and", "so", "to", "of", "uh", "um", "just", "your", "you", "it", "is"}
UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
CODE_WORDS = {"code", "coupon", "promo"}
NOT_A_CODE = {"at", "for", "to", "and", "on", "the", "in", "when", "now", "today", "a", "of", "with"}
TOKEN = re.compile(r"[$€£₱]\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?%|[a-z0-9]+(?:[.,]\d+)*(?:'[a-z]+)?|%")


# ---------- text ----------

def _number_text(value):
    """'29.00' and '1,500' written one way."""
    value = value.replace(",", "")
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value


def _split(text):
    out = []
    for raw in TOKEN.findall(text.lower().replace("’", "'")):
        raw = raw.replace(" ", "")
        if raw[0] in "$€£₱":
            out.append(raw[0] + _number_text(raw[1:]))
        elif raw[0].isdigit() and raw.endswith("%"):
            out.append(_number_text(raw[:-1]) + "%")
        elif raw[0].isdigit() and re.fullmatch(r"[\d.,]+", raw):
            out.append(_number_text(raw))
        elif re.fullmatch(r"code[a-z]+\d+", raw):          # the speech model sometimes writes "code FIT40" as one word
            out += ["code", raw[4:]]
        else:
            out.append(raw)
    return out


def tokens(words):
    """Words (each with text, start, end) as comparable tokens: lower case, no punctuation, number words as digits, 'twenty five percent' as
    25% and 'nine dollars' as $9, so a caption written with digits matches a voice that says words."""
    flat = []
    for w in words:
        for t in _split(w["text"]):
            flat.append({"t": t, "start": w["start"], "end": w["end"]})
    out = []
    i = 0
    while i < len(flat):
        t = flat[i]["t"]
        if t in UNITS or t in TENS:
            total, part, j = 0, 0, i
            last = None
            while j < len(flat):
                x = flat[j]["t"]
                if x in TENS and last in (None, "hundred", "thousand"):
                    part += TENS[x]
                    last = "tens"
                elif x in UNITS and (last in (None, "hundred", "thousand") or (last == "tens" and 0 < UNITS[x] < 10)):
                    part += UNITS[x]
                    last = "unit"
                elif x == "hundred" and last in ("unit", "tens"):
                    part *= 100
                    last = "hundred"
                elif x == "thousand" and last in ("unit", "tens", "hundred"):
                    total += part * 1000
                    part = 0
                    last = "thousand"
                elif x == "and" and last in ("hundred", "thousand") and j + 1 < len(flat) and (flat[j + 1]["t"] in UNITS or flat[j + 1]["t"] in TENS):
                    pass
                else:
                    break
                j += 1
            out.append({"t": str(total + part), "start": flat[i]["start"], "end": flat[j - 1]["end"]})
            i = j
            continue
        out.append(dict(flat[i]))
        i += 1
    merged = []
    for tok in out:
        t = tok["t"]
        prev = merged[-1] if merged else None
        prev_is_number = prev is not None and re.fullmatch(r"\d+(?:\.\d+)?", prev["t"])
        if prev_is_number and t in ("%", "percent"):
            prev.update(t=prev["t"] + "%", end=tok["end"])
        elif prev is not None and t == "cent" and prev["t"] == "per" and len(merged) > 1 and re.fullmatch(r"\d+", merged[-2]["t"]):
            merged.pop()
            merged[-1].update(t=merged[-1]["t"] + "%", end=tok["end"])
        elif prev_is_number and t in ("dollars", "dollar", "bucks"):
            prev.update(t="$" + prev["t"], end=tok["end"])
        elif prev_is_number and t in ("pesos", "peso"):
            prev.update(t="₱" + prev["t"], end=tok["end"])
        elif prev is not None and prev["t"] == "php" and re.fullmatch(r"\d+(?:\.\d+)?", t):
            prev.update(t="₱" + t, end=tok["end"])
        else:
            merged.append(tok)
    return merged


def words_of(text):
    return [x["t"] for x in tokens([{"text": text, "start": 0.0, "end": 0.0}])]


def same_word(a, b):
    """Equal, or close enough to be a reading slip. A number must be exactly equal; a code such as SAVE25 may differ only in the characters OCR
    confuses."""
    if a == b:
        return True
    if any(c.isdigit() for c in a + b):
        mixed = any(any(c.isalpha() for c in w) and any(c.isdigit() for c in w) for w in (a, b))
        return mixed and code_key(a) == code_key(b)
    if min(len(a), len(b)) < 4:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def matched_pairs(a, b):
    """Index pairs of the longest common subsequence of two token lists, counting near words as equal."""
    n, m = len(a), len(b)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            table[i][j] = table[i + 1][j + 1] + 1 if same_word(a[i], b[j]) else max(table[i + 1][j], table[i][j + 1])
    out, i, j = [], 0, 0
    while i < n and j < m:
        if same_word(a[i], b[j]) and table[i][j] == table[i + 1][j + 1] + 1:
            out.append((i, j))
            i, j = i + 1, j + 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def similar_text(a, b):
    return difflib.SequenceMatcher(None, " ".join(words_of(a)), " ".join(words_of(b))).ratio()


def said_keys(words):
    """Every token of the transcript, and every neighbouring two written as one, folded as a code is."""
    toks = [x["t"] for x in tokens(words)]
    return {code_key(t) for t in toks} | {code_key(a + b) for a, b in zip(toks, toks[1:])}


# ---------- screen events ----------

def same_reading(a, b):
    """Two readings of one caption: nearly the same text, or one is mostly inside the other (a busy background loses words from a frame). Never
    when each has a number the other lacks, since two captions in a row often differ only in a price."""
    ta, tb = words_of(a), words_of(b)
    pairs = matched_pairs(ta, tb)

    def number_left(toks, used):
        return any(any(c.isdigit() for c in t) for i, t in enumerate(toks) if i not in used)

    if number_left(ta, {i for i, _ in pairs}) and number_left(tb, {j for _, j in pairs}):
        return False
    if similar_text(a, b) >= 0.8:
        return True
    return min(len(ta), len(tb)) >= 3 and len(pairs) >= 0.7 * min(len(ta), len(tb))


def merge_samples(samples, interval, where):
    """[(time, text)] from sampled frames, as events. Neighbouring frames that read nearly the same are one event, and one missed frame does
    not split it. The event keeps the reading seen most often."""
    groups = []
    for t, text in samples:
        if not words_of(text):
            continue
        g = groups[-1] if groups else None
        if g and t - g["last"] <= interval * 2 + 1e-6 and (same_reading(g["texts"][-1], text) or same_reading(Counter(g["texts"]).most_common(1)[0][0], text)):
            g["last"] = t
            g["texts"].append(text)
        else:
            groups.append({"first": t, "last": t, "texts": [text]})
    def usual(texts):
        seen = Counter(texts)
        return max(seen, key=lambda k: (seen[k], len(k)))

    return [{"text": usual(g["texts"]), "start": max(0.0, g["first"] - interval / 2), "end": g["last"] + interval / 2,
             "frames": len(g["texts"]), "where": where} for g in groups]


# ---------- speech times ----------

def trim_to_sound(words, silences):
    """The speech model often starts a sentence's first word inside the pause before it, by up to most of a second. A start or an end that
    falls in a measured silence moves to where the sound begins or stops."""
    out = []
    for w in words:
        start, end = w["start"], w["end"]
        for a, b in silences:
            if a - 0.05 <= start < b < end:
                start = b
            if start < a < end <= b + 0.05:
                end = a
        out.append(dict(w, start=start, end=end))
    return out


# ---------- brief ----------

def brief_problems(brief):
    if not isinstance(brief, dict):
        return ["the brief must be a mapping"]
    out = ["unknown key in the brief: %s" % k for k in sorted(set(brief) - BRIEF_KEYS)]
    offer = brief.get("offer") or {}
    out += ["unknown key in the offer: %s" % k for k in sorted(set(offer) - OFFER_KEYS)]
    span = brief.get("length_seconds")
    if span is not None and not (isinstance(span, list) and len(span) == 2 and all(isinstance(v, (int, float)) for v in span) and 0 <= span[0] < span[1]):
        out.append("length_seconds must be [shortest, longest]")
    aspect = brief.get("aspect")
    if aspect is not None and not re.fullmatch(r"[1-9]\d*:[1-9]\d*", str(aspect)):
        out.append("aspect must look like 9:16 (quote it in YAML)")
    for k in DEFAULTS:
        if k in brief and not (isinstance(brief[k], (int, float)) and brief[k] > 0):
            out.append("%s must be a number above 0" % k)
    return out


def _allowed(brief):
    offer = brief.get("offer") or {}
    money, percents = set(), set()
    values = [offer.get("price"), offer.get("was_price"), offer.get("discount")] + list(brief.get("other_amounts") or []) + list(brief.get("other_percentages") or [])
    for v in values:
        if v is None:
            continue
        for t in words_of(str(v)):
            if t[0] in "$€£₱":
                money.add(t)
            elif t.endswith("%"):
                percents.add(t)
    return money, percents


def code_key(code):
    """A code with the characters OCR confuses folded together."""
    return re.sub(r"[^A-Z0-9]", "", code.upper()).replace("O", "0").replace("I", "1").replace("L", "1").replace("S", "5")


def offer_findings(toks, brief):
    """(kind, found, expected, start, end) for every price, percentage or code in the tokens that the brief does not give."""
    offer = brief.get("offer") or {}
    money, percents = _allowed(brief)
    want = str(offer.get("code") or "")
    want_key = code_key(want)
    prefix = re.match(r"[A-Za-z]*", want).group(0).lower()
    out = []
    names = [x["t"] for x in toks]
    for i, x in enumerate(toks):
        t = x["t"]
        if t[0] in "$€£₱" and (money or offer):
            if t not in money:
                out.append(("price", t, ", ".join(sorted(money)) or "no price", x["start"], x["end"]))
        elif t.endswith("%") and len(t) > 1 and (percents or offer):
            if t not in percents:
                out.append(("discount", t, ", ".join(sorted(percents)) or "no percentage", x["start"], x["end"]))
        elif t in CODE_WORDS and offer:
            j = i + 1
            while j < len(names) and names[j] in CODE_WORDS | {"is"}:
                j += 1
            if (i + 1 < len(names) and names[i + 1] in CODE_WORDS) or j >= len(names) or names[j] in NOT_A_CODE:
                continue
            said = [names[j]]
            if j + 1 < len(names) and names[j].isalpha() and names[j + 1].isdigit():
                said.append(names[j + 1])
            found = "".join(said)
            if code_key(found) != want_key and code_key(names[j]) != want_key:
                out.append(("code", found.upper(), want or "no code", x["start"], toks[j + len(said) - 1]["end"]))
        elif prefix and re.fullmatch(re.escape(prefix) + r"\d+", t) and code_key(t) != want_key and not (i and names[i - 1] in CODE_WORDS | {"is"}):
            out.append(("code", t.upper(), want, x["start"], x["end"]))
    return out


def has_phrase(toks, phrase):
    want = words_of(phrase)
    have = [x if isinstance(x, str) else x["t"] for x in toks]
    n = len(want)
    return any(all(same_word(a, b) for a, b in zip(have[i:i + n], want)) for i in range(len(have) - n + 1)) if n else True


# ---------- captions against speech ----------

def place(caption, heard):
    """Where in the speech a caption belongs: the run of words near it that shares most with its text. None when nothing is near."""
    cap = words_of(caption["text"])
    n = len(cap)
    best = None
    for i, w in enumerate(heard):
        if not caption["start"] - SEARCH_SECONDS <= w["start"] <= caption["end"] + SEARCH_SECONDS:
            continue
        for length in range(max(1, n - 3), n + 4):
            window = heard[i:i + length]
            pairs = matched_pairs(cap, [x["t"] for x in window])
            if not pairs:
                continue
            score = 2.0 * len(pairs) / (n + len(window))
            key = (-score, abs(window[0]["start"] - caption["start"]), -len(pairs), len(window))
            if best is None or key < best["key"]:
                best = {"key": key, "score": score, "from": i, "words": window, "pairs": pairs, "cap": cap}
    return best


def text_differences(placed):
    """(words only the caption has, words only the voice has), filler words and single letters left out."""
    cap, window, pairs = placed["cap"], [x["t"] for x in placed["words"]], placed["pairs"]
    in_cap = {i for i, _ in pairs}
    in_window = {j for _, j in pairs}

    def real(t):
        return t not in FILLER and (len(t) > 1 or t.isdigit())

    def joined(toks, i, other):
        """One side wrote as two words what the other wrote as one, such as BLOOM30 on screen and "bloom 30" from the speech model."""
        whole = {code_key(t) for t in other}
        pairs_there = {code_key(a + b) for a, b in zip(other, other[1:])}
        return code_key(toks[i]) in pairs_there or any(0 <= a < len(toks) - 1 and code_key(toks[a] + toks[a + 1]) in whole for a in (i - 1, i))

    return ([t for i, t in enumerate(cap) if i not in in_cap and real(t) and not joined(cap, i, window)],
            [t for j, t in enumerate(window) if j not in in_window and real(t) and not joined(window, j, cap)])


def _said_during(heard, start, end):
    return " ".join(x["t"] for x in heard if start <= (x["start"] + x["end"]) / 2 <= end)


def issue(kind, source, start, end, message, found="", expected=""):
    start, end = round(max(0.0, start), 2), round(max(start, end, 0.0), 2)
    key = "%s|%s|%d|%s|%s" % (kind, source, int(start), found, expected)
    return {"id": hashlib.sha1(key.encode("utf-8")).hexdigest()[:8], "type": kind, "source": source, "start": start, "end": end,
            "message": message, "found": found, "expected": expected, "status": "pending"}


def caption_issues(heard, captions, brief):
    tol = brief.get("tolerance_seconds", DEFAULTS["tolerance_seconds"])
    least = brief.get("min_caption_seconds", DEFAULTS["min_caption_seconds"])
    fastest = brief.get("max_chars_per_second", DEFAULTS["max_chars_per_second"])
    out = []
    covered = [any(c["start"] - 0.15 <= (w["start"] + w["end"]) / 2 <= c["end"] + 0.15 for c in captions) for w in heard]
    for c in captions:
        seconds = c["end"] - c["start"]
        chars = len(" ".join(c["text"].split()))
        if seconds < least - 1e-9:
            out.append(issue("too_brief", "screen", c["start"], c["end"], "the caption is on screen for %.1f s, under the %.1f s minimum" % (seconds, least), c["text"]))
        elif chars / seconds > fastest:
            out.append(issue("too_brief", "screen", c["start"], c["end"], "%d characters in %.1f s is faster than %.0f a second" % (chars, seconds, fastest), c["text"]))
        if not heard:
            continue
        p = place(c, heard)
        if p is None or p["score"] < NOT_SAID_SCORE:
            said = _said_during(heard, c["start"], c["end"])
            out.append(issue("caption_mismatch", "screen", c["start"], c["end"], "the caption shows words that are not said here", c["text"], said))
            continue
        extra, dropped = text_differences(p)
        if extra or dropped:
            said = _said_during(heard, c["start"], c["end"]) or " ".join(x["t"] for x in p["words"])
            out.append(issue("caption_mismatch", "screen", c["start"], c["end"],
                             "caption and voice differ (only in the caption: %s; only said: %s)" % (", ".join(extra) or "nothing", ", ".join(dropped) or "nothing"), c["text"], said))
        if p["score"] < PLACE_SCORE:
            continue
        first, last = p["words"][p["pairs"][0][1]], p["words"][p["pairs"][-1][1]]
        for k in range(p["pairs"][0][1], p["pairs"][-1][1] + 1):
            covered[p["from"] + k] = True
        late = c["start"] - first["start"]
        head_read = p["pairs"][0][0] == 0                  # if the first word was lost, the first match starts later than the caption should
        tail_read = p["pairs"][-1][0] == len(p["cap"]) - 1
        if late > tol or (late < -tol and head_read):
            out.append(issue("out_of_sync", "screen", c["start"], c["end"],
                             "the caption appears %.1f s %s its words (limit %.1f s)" % (abs(late), "after" if late > 0 else "before", tol), c["text"]))
        elif last["end"] - c["end"] > tol and seconds >= least and tail_read:
            out.append(issue("out_of_sync", "screen", c["start"], c["end"],
                             "the caption leaves %.1f s before its words end (limit %.1f s)" % (last["end"] - c["end"], tol), c["text"]))
    stretch = []
    for k, w in enumerate(heard + [None]):
        gap = bool(stretch) and w is not None and w["start"] - stretch[-1]["end"] > WORD_GAP_SECONDS
        if w is None or covered[k] or gap:
            if stretch and (len(stretch) >= MIN_UNCOVERED_WORDS or stretch[-1]["end"] - stretch[0]["start"] >= MIN_UNCOVERED_SECONDS):
                out.append(issue("missing_caption", "speech", stretch[0]["start"], stretch[-1]["end"], "speech with no caption on screen",
                                 " ".join(x["t"] for x in stretch)))
            stretch = []
        if w is not None and not covered[k]:
            stretch.append(w)
    return out


# ---------- the whole check ----------

def file_issues(media, brief):
    out = []
    seconds = media["seconds"]
    span = brief.get("length_seconds")
    if span:
        if seconds < span[0]:
            out.append(issue("length", "file", 0.0, seconds, "the video is %.1f s, shorter than %.1f s" % (seconds, span[0]), "%.1f s" % seconds, "%s to %s s" % (span[0], span[1])))
        elif seconds > span[1]:
            out.append(issue("length", "file", span[1], seconds, "the video is %.1f s, longer than %.1f s" % (seconds, span[1]), "%.1f s" % seconds, "%s to %s s" % (span[0], span[1])))
    aspect = brief.get("aspect")
    if aspect:
        a, b = (int(v) for v in str(aspect).split(":"))
        have = media["width"] / media["height"]
        if abs(have - a / b) / (a / b) > ASPECT_TOLERANCE:
            out.append(issue("aspect", "file", 0.0, seconds, "the frame is %dx%d, not %s" % (media["width"], media["height"], aspect),
                             "%dx%d" % (media["width"], media["height"]), str(aspect)))
    return out


def check(media, words, events, brief):
    """All issues for one video, in time order. media is {"seconds", "width", "height"}."""
    heard = tokens(words)
    captions = [e for e in events if e["where"] == "caption"]
    out = file_issues(media, brief)
    if not heard:
        out.append(issue("no_speech", "speech", 0.0, media["seconds"], "no speech was heard, so captions were not compared with a voice"))
    out += caption_issues(heard, captions, brief)

    for kind, found, expected, start, end in offer_findings(heard, brief):
        out.append(issue("wrong_offer", "speech", start, end, "the voice gives %s %s, the brief has %s" % (kind, found, expected), found, expected))
    seen = []
    for e in sorted(events, key=lambda e: e["start"]):
        if e["frames"] < MIN_OFFER_FRAMES:
            continue
        for kind, found, expected, _, _ in offer_findings(tokens([{"text": e["text"], "start": e["start"], "end": e["end"]}]), brief):
            again = next((x for x in seen if x[0] == (kind, found) and e["start"] - x[1]["end"] <= 1.0), None)
            if again:
                again[1]["end"] = round(max(again[1]["end"], e["end"]), 2)
                continue
            row = issue("wrong_offer", "screen", e["start"], e["end"], "the screen shows %s %s, the brief has %s" % (kind, found, expected), found, expected)
            seen.append(((kind, found), row))
            out.append(row)

    screens = [words_of(e["text"]) for e in events]
    wanted = [("missing_phrase", "required phrase", p) for p in brief.get("required_phrases") or []]
    if brief.get("cta"):
        wanted.append(("missing_cta", "call to action", brief["cta"]))
    for kind, label, phrase in wanted:
        if not has_phrase(heard, phrase) and not any(has_phrase(s, phrase) for s in screens):
            out.append(issue(kind, "file", 0.0, media["seconds"], "the %s is neither said nor shown" % label, "", phrase))
    return sorted(out, key=lambda i: (i["start"], i["type"]))


# ---------- review ----------

def verdict(issues):
    states = {i["status"] for i in issues}
    if "pending" in states:
        return "pending review"
    return "fail" if "accepted" in states else "pass"


def decide(issues, accept=(), reject=(), note=""):
    """Records a person's decisions on a copy of the issues. Nothing changes when an id is unknown or is both accepted and rejected."""
    known = {i["id"] for i in issues}
    unknown = sorted((set(accept) | set(reject)) - known)
    if unknown:
        raise ValueError("no issue with id %s" % ", ".join(unknown))
    both = sorted(set(accept) & set(reject))
    if both:
        raise ValueError("accepted and rejected at once: %s" % ", ".join(both))
    out = []
    for i in issues:
        i = dict(i)
        if i["id"] in accept or i["id"] in reject:
            i["status"] = "accepted" if i["id"] in accept else "rejected"
            i["false_positive"] = i["id"] in reject
            i["note"] = note
        out.append(i)
    return out


def carry_over(new, old):
    """Keeps earlier decisions when the same video is checked again and an issue comes back unchanged."""
    before = {i["id"]: i for i in old if i.get("status") != "pending"}
    out = []
    for i in new:
        prior = before.get(i["id"])
        if prior:
            i = dict(i, status=prior["status"], false_positive=prior.get("false_positive", False), note=prior.get("note", ""))
        out.append(i)
    return out
