# Marketing lab

Ad, email and banner copy for the invented shop in `checkout-lab/` (Barako coffee, calamansi honey, a tea sampler and a gift box), a script that checks the copy against channel limits and against the shop's own prices, a script that draws three promotional graphics from the same words, and a script that cuts short vertical clips with burned-in captions out of a long video. Nothing here was run as a live campaign: no ad account, no spend and no audience were used, and no click or sales figure is claimed.

## The copy

`copy.json` holds one set per channel:

| Channel | Fields |
|---|---|
| Google Search ad | six headlines, two descriptions |
| Meta feed ad | primary text, headline, description, call to action |
| Email | subject, preheader, call to action |
| Banner and social graphics | headline, sub line, price line, offer, call to action |

`facts.json` is the shop's price list: the four prices, the 150 peso flat rate, free shipping from 1500 pesos, the coupon `WELCOME10` at 10 percent, and the two payment methods. They are the same numbers `checkout-lab/scripts/setup.sh` builds into the shop.

## What the copy check refuses

`scripts/copy_check.py` reads both files and refuses:

- a field over its limit (Google Search headline 30 characters and description 90, Meta headline 40 and description 30, Meta primary text 125, email subject 50 and preheader 90, and a length for each banner line);
- a peso amount that is not a price, the flat rate or the free shipping line;
- a percentage that no coupon gives, and a code the shop does not have;
- an exclamation mark in a Google Search ad;
- fewer headlines or descriptions than Google takes, a repeated headline, and a call to action that does not open with an action word.

```bash
python marketing-lab/scripts/copy_check.py
```

## The graphics

`scripts/render_assets.py` draws the banner block as a Meta feed square (1080 by 1080), a story (1080 by 1920) and a web banner (1200 by 628) with Playwright and Chromium, into `docs/assets/`. Before it draws, it measures the palette the way WCAG 2.1 does and stops if the text on the background, the amber accent on the background or the button label on the button falls under 4.5.

| Feed | Story | Banner |
|---|---|---|
| ![feed](assets/feed_1080x1080.png) | ![story](assets/story_1080x1920.png) | ![banner](assets/banner_1200x628.png) |

## The video clip cutter

`scripts/clip_video.py` takes a long video and a list of clips (a name, a start, an end and caption cues counted from the start of the clip, see `clips.example.json`) and writes one 1080 by 1920 MP4 per clip: cut with ffmpeg, cropped to 9:16 around the middle of the frame, with the cues burned in from a generated `.ass` file and the sound kept as AAC. It reads the source with ffprobe first and writes nothing when the list is wrong: a cut past the end of the source, a clip over 60 seconds, a cue outside its clip, cues that overlap, a caption line over 42 characters or more than two lines, braces or a backslash in caption text (they start styling codes in the subtitle format), two clips with one name. After each cut it reads the file back and reports a wrong size, a codec that is not H.264, a missing sound track and a length more than a quarter of a second off.

```bash
python marketing-lab/scripts/clip_video.py marketing-lab/clips.example.json out
```

The tests build a 12 second sample video with ffmpeg's own test sources (a grey frame with a red bar on the left edge and a green bar in the middle, and a tone), cut it twice, once with a cue and once with none, and compare the pictures: the red bar must be gone, the green bar must stay, the caption must show while its cue is on and be gone after it, and nothing outside the caption area may change. The checks on the list and the crop maths run without ffmpeg; the group that cuts needs ffmpeg built with libass and says it was skipped when that is missing. CI installs ffmpeg.

It has been run on generated test video only. No real footage, no speech and no face tracking are involved: the crop is always the middle of the frame, and the captions are the text you give it, not a transcript.
## The ad video checker

`scripts/video_qc.py` takes a short ad and a creative brief (JSON or YAML, see `brief.example.yaml`: price, earlier price, discount, code, required phrases, call to action, length range, aspect ratio) and writes `report.json` and `report.html`. Every issue has a time, a frame and the state `pending` until a person decides it.

| Issue | When |
|---|---|
| `missing_caption` | speech is heard and no caption is on screen for that stretch |
| `caption_mismatch` | the caption and the voice use different words or numbers |
| `wrong_offer` | a price, percentage or code on screen or in the voice is not the brief's |
| `out_of_sync`, `too_brief` | the caption is more than the tolerance (0.5 s) early or late, is up under 0.8 s, or needs over 22 characters a second |
| `length`, `aspect`, `missing_cta`, `missing_phrase`, `no_speech` | the file or the whole ad against the brief |

```bash
pip install -r marketing-lab/requirements-qc.txt     # plus ffmpeg with libass and the Tesseract program
python marketing-lab/scripts/video_qc.py check ad.mp4 marketing-lab/brief.example.yaml out
python marketing-lab/scripts/video_qc.py review out --accept ID --reject ID --note "why"
```

`review` records each decision. A rejected issue is kept as a false positive in `out/false_positives.json`, and checking the unchanged video again keeps the decisions. Speech is read by faster-whisper (`small.en`, CPU, int8), screen text by Tesseract on five frames a second, and the rules in `scripts/qc_rules.py` need neither. No language model and no paid key are used.

### Watching a folder

`watch` checks each new or changed video in a folder, retries a failed check once, records the failure and carries on with the other files. With `SLACK_WEBHOOK_URL` set, each result is posted as one line. A file written in the last few seconds waits for the next pass. It was run against a local stand-in for the webhook, not a real Slack workspace.

```bash
python marketing-lab/scripts/video_qc.py watch drop_folder marketing-lab/brief.example.yaml results
```

### What it was built against and measured on

The ads are generated by `tests/measure_video_qc.py`: the two Windows speech synthesis voices, ffmpeg's own backgrounds, captions burned in with libass, invented products and faults planted at known times. A fault counts as caught when an issue of its type overlaps it, and every issue on a clean ad counts as a false alarm. Measured on 2026-12-25.

| Set | Ads | Planted faults caught | False alarms on clean ads |
|---|---|---|---|
| held out, first run, rules frozen beforehand | 30 | 21 of 22 | 27, on 6 of 10 ads |
| fresh, first run, written after the fixes that followed | 25 | 16 of 16 | 35, on 8 of 10 ads |
| held out again, final code (no longer unseen) | 30 | 21 of 22 | 24, on 5 of 10 ads |
| fresh again, final code (no longer unseen) | 25 | 16 of 16 | 34, on 8 of 10 ads |
| hard conditions, final code | 12 | 2 of 5 | 17, on 5 of 7 ads |

The first two rows are the honest estimate. In the final run, one clean ad on ffmpeg's moving test pattern raised 15 of the held out alarms and 19 of the fresh ones. The set the rules were adjusted against ends at 15 of 15 with 4 alarms, all on that pattern, which says less than the rows above. The one held out miss was the test script's mistake: the next caption clipped the planted late one to 0.13 s, and the speech was reported as uncaptioned instead. A clean ad is about 15 seconds, so outside the test pattern expect an issue or two to reject on many ads.

```bash
python marketing-lab/tests/measure_video_qc.py WORK_DIR dev heldout fresh hard   # Windows, a few minutes per set
```

### What it gets wrong

- **Codes and unusual words by ear.** The speech model wrote PAWS15 as "pause 15", CARRY20 as "carrie 20" and "built" as "billed". Each raises a mismatch, and a misheard code also raises `wrong_offer`.
- **Word times.** A sentence's first word is sometimes placed more than 0.5 s early even after pauses are trimmed, so a correct caption reads as late. A caption moved 0.6 s late on purpose was missed.
- **Busy or bright backgrounds.** Only white or yellow captions are read. On a near white background captions are mostly unread and a wrong discount in a headline was missed. Moving clutter splits one caption into several readings.
- **Words the reader drops.** Tesseract scores codes and brand names low. A doubtful word with a digit is kept only when the voice says the same.
- **Caption position.** Text is a caption when it sits in the lower 40 percent of the frame. Captions in the middle need `caption_band_top` in the brief.
- **Near words.** "mourning" on screen for a spoken "morning" passes, because near spellings are treated as reading slips.
- **Very short captions** can fall between the sampled frames, which are 0.2 s apart.
- **Not tried:** real footage, human voices, music under speech, word by word animated captions, dark text, other languages.
## Tests

`tests/test_video_qc.py` holds the ad video checker's rules on hand written transcripts, the review step, the report, the frame preparation and one short burned-in video read back with Tesseract, with the transcript passed in. `tests/test_marketing_lab.py` runs offline checks on the limits (both sides of each one), the price, percentage and code rules, the contrast formula and the markup, which must carry every banner line and escape markup in a line. `tests/test_clip_video.py` holds the clip cutter's checks. `tests/mutation_check.py` breaks 88 rules in the lab's scripts one at a time, and on 2026-12-25 every break turned a test red.

```bash
python marketing-lab/tests/test_marketing_lab.py
python marketing-lab/tests/test_clip_video.py
python marketing-lab/tests/test_video_qc.py
python marketing-lab/tests/mutation_check.py
```

## Print kit for a tax preparation season

`scripts/render_print.py` builds a print kit for a sample tax firm from `print-kit/kit.json` into `docs/print-kit/`: an Every Door Direct Mail postcard (9 x 6.25 inches, two sides, with the EDDM Retail indicia and the simplified address), a letter flyer and a landing page, live at https://tax-season-preview.pages.dev. The PDFs carry 0.125 inch bleed. Each piece has its own QR code whose link is tagged `utm_source=print`, `utm_medium=eddm` or `flyer`, and `utm_content=<piece>`, and the landing page puts that tag into the booking email's subject.

| Postcard front | Postcard back | Flyer |
|---|---|---|
| ![front](print-kit/postcard_front.png) | ![back](print-kit/postcard_back.png) | ![flyer](print-kit/flyer.png) |

```bash
python marketing-lab/scripts/render_print.py
python marketing-lab/tests/test_print_kit.py
```

The test renders the kit, scans each PDF's QR code with OpenCV and compares it with the link that piece should carry, checks page size with bleed, the text safe margin, the printed size of the code and the EDDM flat size rule. The postcard size rule is from the USPS DMM quick service guide for EDDM Retail. Nothing was printed or mailed.
## Limits

The shop and its products are invented and the copy has never run as a live ad, so there is no click-through, conversion or return on spend. The channel limits are the ones the platforms publish today and change from time to time. The graphics are plain text on a colour block, not photography or a drawn brand mark. The clip cutter and the ad video checker ran on generated test video only.
