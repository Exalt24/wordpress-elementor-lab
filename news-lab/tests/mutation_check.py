# LIFESPAN: permanent
"""Deliberate breakage check for the news lab's decisions.

    python news-lab/tests/mutation_check.py

Copies scripts/, stub/, mu-plugins/ and tests/ to a temporary folder, breaks one rule at a time (the tracking links, the ranking, the topic
filter in PHP, the stand-in publisher) and runs the offline tests. A break counts as caught only when a test goes red. The unbroken copy
must pass first, and each anchor must match exactly one place.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NL, ST, TF = "scripts/newslab.py", "stub/stub_server.py", "mu-plugins/lab-team-filter.php"
MUTANTS = [
    # tracking links and the ranking
    (NL, "the link carries the wrong medium", '"utm_medium": "banner"', '"utm_medium": "email"'),
    (NL, "the placement is not in the link", '"utm_content": content', '"utm_content": campaign'),
    (NL, "the site is not in the link", '"utm_source": f"site-{site}"', '"utm_source": "site"'),
    (NL, "the ranking puts the smallest first", "key=lambda t: (-t[2], t[0], t[1])", "key=lambda t: (t[2], t[0], t[1])"),
    (NL, "ties are not in site order", "key=lambda t: (-t[2], t[0], t[1])", "key=lambda t: (-t[2],)"),
    (NL, "an inquiry with no site is ranked", 'for r in rows if r.get("utm_source"))', "for r in rows)"),
    (NL, "untagged inquiries are counted wrong", 'return sum(1 for r in rows if not r.get("utm_source"))', 'return sum(1 for r in rows if r.get("utm_source"))'),
    (NL, "the report hides untagged inquiries", "    if untagged(rows):", "    if False:"),
    (NL, "the report total is wrong", 'f"Inquiries by site and placement ({len(rows)} in total)"', 'f"Inquiries by site and placement ({len(ranked)} in total)"'),
    (NL, "a blank log line breaks the reader", "if line.strip()]", "]"),
    (NL, "a topic match needs every keyword", "if any(k in t.lower() for k in keywords)", "if all(k in t.lower() for k in keywords)"),
    (NL, "a topic match is case sensitive", "if any(k in t.lower() for k in keywords)", "if any(k in t for k in keywords)"),
    # the importer filter, in PHP
    (TF, "an empty keyword list drops everything", "    if (!$keywords) {\n        return true;\n    }", "    if (!$keywords) {\n        return false;\n    }"),
    (TF, "matching is case sensitive", "    $text = strtolower($text);\n    foreach", "    foreach"),
    (TF, "keywords keep their spaces", "array_filter(array_map('trim', explode(',', $raw)), 'strlen')", "array_filter(explode(',', $raw), 'strlen')"),
    (TF, "blank keywords are kept", "array_values(array_filter(array_map('trim', explode(',', $raw)), 'strlen'))", "array_map('trim', explode(',', $raw))"),
    (TF, "the excerpt is not read", "($item->getExcerpt() ?? '')", "''"),
    (TF, "the title is not read", "($item->getTitle() ?? '') . ' ' .", "'' . ' ' .") ,
    (TF, "an item already dropped crashes the filter", "    if ($item === null) {\n        return null;\n    }\n", ""),
    (TF, "a keyword has to start the text", "strpos($text, $keyword) !== false", "strpos($text, $keyword) === 0"),
    (TF, "the filter keeps everything", "return lab_is_team_text($text, lab_team_keywords()) ? $item : null;", "return $item;"),
    (TF, "the filter drops everything", "return lab_is_team_text($text, lab_team_keywords()) ? $item : null;", "return null;"),
    (TF, "the prune count is not kept", "            $removed++;\n", ""),
    (TF, "the prune reads only the title", "$post->post_title . ' ' . $post->post_content . ' ' . $post->post_excerpt", "$post->post_title"),
    (TF, "the prune deletes matching posts", "if (!lab_is_team_text($post->post_title", "if (lab_is_team_text($post->post_title"),
    # the stand-in publisher
    (ST, "every story has the same id", 'f"story-{n:03d}"', '"story-001"'),
    (ST, "a batch can be published twice", "if b in BATCHES and b not in STATE.batches:", "if b in BATCHES:"),
    (ST, "an unknown batch is accepted", "if b in BATCHES and b not in STATE.batches:", "if b not in STATE.batches:"),
    (ST, "the team feed carries every story", 'if s["tag"] == "aviation-team"]', 'if s["tag"] != ""]'),
    (ST, "the banner can be cached", '"Cache-Control": "no-store"', '"Cache-Control": "max-age=600"'),
    (ST, "an unknown banner version is taken", 'if body["version"] in BANNERS:', "if True:"),
    (ST, "the banner never changes", "STATE.banner = body[\"version\"]", "pass"),
    (ST, "reset keeps the logs", 'p.write_text("", encoding="utf-8")', "pass"),
    (ST, "reset keeps the published batches", "self.batches = [1]", "self.batches = getattr(self, 'batches', [1])"),
    (ST, "an inquiry loses its placement", 'log("inquiries.jsonl", {k: q.get(k, "") for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content")})', 'log("inquiries.jsonl", {k: q.get(k, "") for k in ("utm_source", "utm_medium", "utm_campaign")})'),
    (ST, "a quote page load is not logged", 'log("visits.jsonl", {k: q.get(k, "") for k in ("utm_source", "utm_medium", "utm_campaign", "utm_content")})', "pass"),
    (ST, "the quote form drops the tracking values", 'value="{escape(q.get(k, ""))}"', 'value=""'),
    (ST, "the banner is not a PNG", 'b"\\x89PNG\\r\\n\\x1a\\n" + chunk', 'b"\\x89PNX\\r\\n\\x1a\\n" + chunk'),
    (ST, "the feed has no dates", "<pubDate>{format_datetime(s['when'])}</pubDate>", "<pubDate></pubDate>"),
]


LAST_OUTPUT = ""


def run_tests(folder):
    global LAST_OUTPUT
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", os.path.join(folder, "tests"), "-q", "-x", "-p", "no:cacheprovider"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240, cwd=folder)
        LAST_OUTPUT = p.stdout[-2000:] + p.stderr[-1000:]
        return p.returncode
    except subprocess.TimeoutExpired:
        return 124


def main():
    base = tempfile.mkdtemp(prefix="news-mut-base-")
    # mkdtemp makes the folder private (0700); the PHP test mounts it into a docker container that runs as another user
    os.chmod(base, 0o755)
    failed = []
    try:
        for part in ("scripts", "stub", "mu-plugins", "tests"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(base, part), ignore=shutil.ignore_patterns("__pycache__"))
        if run_tests(base) != 0:
            print("BASELINE FAIL: the unbroken lab does not pass its tests")
            print(LAST_OUTPUT)
            return 1
        print("PASS baseline: the unbroken lab passes")
        for rel, name, old, new in MUTANTS:
            work = tempfile.mkdtemp(prefix="news-mut-")
            try:
                folder = os.path.join(work, "lab")
                shutil.copytree(base, folder)
                path = os.path.join(folder, rel)
                with open(path, encoding="utf-8", newline="") as fh:
                    text = fh.read().replace("\r\n", "\n")
                if text.count(old) != 1:
                    print("FAIL %s: the anchor matches %d places in %s, expected exactly 1" % (name, text.count(old), rel))
                    failed.append(name)
                    continue
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(text.replace(old, new, 1))
                if run_tests(folder) != 0:
                    print("PASS %s: a test caught it" % name)
                else:
                    print("FAIL %s: the tests passed on a broken lab" % name)
                    failed.append(name)
            finally:
                shutil.rmtree(work, ignore_errors=True)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print("\n%d/%d breaks caught" % (len(MUTANTS) - len(failed), len(MUTANTS)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
