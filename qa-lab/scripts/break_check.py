"""Break the staging site on purpose, one thing at a time, and check that the test case written for that thing goes red.

    python scripts/break_check.py                 all breaks
    python scripts/break_check.py TC-02 TC-09     only the breaks aimed at those cases

A suite that never fails proves nothing, so each of the twelve cases gets one deliberate break. After each break the
fixed release-2 is deployed again, so the next break starts from a site where the whole suite is green. Staging only.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab  # noqa: E402

CONTAINER, PORT = lab.ENVS["staging"]
BASE = f"http://localhost:{PORT}"
PAGES = lab.SITE / "release-2" / "pages"
TREAT_EN = PAGES / "02.treatment-information" / "default.en.md"
TREAT_PT = PAGES / "02.treatment-information" / "default.pt.md"
HOME_EN = PAGES / "01.home" / "default.en.md"
CONTACT_EN = PAGES / "03.contact" / "default.en.md"
NAV = f"{lab.THEME_TEMPLATES}/partials/navigation.html.twig"


def put(src_file, replace, new, dest_rel):
    """Copy a release-2 page to the staging site with one change."""
    text = src_file.read_text(encoding="utf-8")
    assert replace in text, f"{replace!r} not in {src_file.name}"
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "page.md"
        p.write_text(text.replace(replace, new, 1), encoding="utf-8")
        lab.run(["docker", "cp", str(p), f"{CONTAINER}:{lab.USER}/pages/{dest_rel}"])


EN_DISC = "> **Important:** This page gives general information only. It is not medical advice and does not replace a consultation with a licensed clinician. If you are in crisis, call your local emergency number."


def b_h1():            put(TREAT_EN, "# Treatment information", "## Treatment information", "02.treatment-information/default.en.md")
def b_en_wording():    put(TREAT_EN, "replace a consultation with a licensed clinician", "replace a consultation with a clinician", "02.treatment-information/default.en.md")
def _pt_twice():
    text = TREAT_PT.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("> **Importante:**"))
    put(TREAT_PT, line, line + "\n\n" + line, "02.treatment-information/default.pt.md")
EN_SENTENCES = EN_DISC.split("**Important:** ", 1)[1]


def b_hidden():        put(TREAT_EN, EN_DISC, f'<blockquote style="display:none"><strong>Important:</strong> {EN_SENTENCES}</blockquote>', "02.treatment-information/default.en.md")
def b_claim():         put(HOME_EN, "A sample site for a made-up", "Guaranteed results: a sample site for a made-up", "01.home/default.en.md")
def b_switcher():      lab.dexec(CONTAINER, f"cp {NAV}.orig {NAV}", user="root")
def b_same_title():    put(TREAT_PT, "title: Informação sobre o tratamento", "title: Treatment information", "02.treatment-information/default.pt.md")
def b_dead_link():     put(CONTACT_EN, "Back to [Treatment information](/treatment-information)", "Back to [Treatment information](/treatment-info)", "03.contact/default.en.md")
def b_no_xdefault():   lab.dexec(CONTAINER, f"rm -f {lab.THEME_TEMPLATES}/sitemap.xml.twig", user="root")
def b_canonical():
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "system.yaml"
        p.write_text(lab.system_yaml(PORT).replace(f"localhost:{PORT}", "localhost:8999"), encoding="utf-8")
        lab.run(["docker", "cp", str(p), f"{CONTAINER}:{lab.USER}/config/system.yaml"])
def b_wide():          put(HOME_EN, "# Harbor Lane Recovery", '# Harbor Lane Recovery\n\n<div style="width:1600px;height:10px;background:#ccc"></div>', "01.home/default.en.md")
def b_mailto():        put(CONTACT_EN, "hello@harborlane.example](mailto:hello@harborlane.example", "hello@harborlane.example](mailto:helo@harborlane.example", "03.contact/default.en.md")
def b_small_text():    put(TREAT_EN, EN_DISC, f'<blockquote><p style="font-size:10px"><strong>Important:</strong> {EN_SENTENCES}</p></blockquote>', "02.treatment-information/default.en.md")

BREAKS = [
    ("TC-01", "heading level changed, so the page has no h1", b_h1),
    ("TC-02", "one word dropped from the English disclaimer", b_en_wording),
    ("TC-03", "Portuguese disclaimer shown twice", _pt_twice),
    ("TC-04", "English disclaimer wrapped in display none", b_hidden),
    ("TC-04", "English disclaimer set at 10 px", b_small_text),
    ("TC-05", "a guaranteed-results claim added to the home page", b_claim),
    ("TC-06", "language switcher taken out of the menu", b_switcher),
    ("TC-07", "Portuguese page given the English title", b_same_title),
    ("TC-08", "contact page links to an address that does not exist", b_dead_link),
    ("TC-09", "x-default taken out of the sitemap", b_no_xdefault),
    ("TC-10", "canonical host and port changed", b_canonical),
    ("TC-11", "a 1600 px wide block on the home page", b_wide),
    ("TC-12", "one letter wrong in the contact email", b_mailto),
]


def run_case(tc):
    with tempfile.TemporaryDirectory() as out:
        env = dict(os.environ, ONLY=tc)
        p = subprocess.run(["node", str(lab.LAB / "checks" / "run_checks.cjs"), "staging", BASE, out], capture_output=True, text=True, env=env, timeout=300)
        data = json.loads((Path(out) / "results.json").read_text(encoding="utf-8"))
    return data["cases"][0]


def main(only):
    todo = [b for b in BREAKS if not only or b[0] in only]
    missed = 0
    for tc, what, apply in todo:
        lab.deploy("staging", "fixed")
        apply()
        lab.own(CONTAINER)
        lab.clearcache(CONTAINER)
        res = run_case(tc)
        ok = res["status"] == "FAILED"
        missed += 0 if ok else 1
        print(f"{'CAUGHT' if ok else 'MISSED'}  {tc}  {what}  ->  {res['detail'][:110]}")
    lab.deploy("staging", "fixed")
    clean = run_case("TC-02")["status"]
    print(f"\n{len(todo) - missed} of {len(todo)} breaks caught; staging restored (TC-02 now {clean})")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main(set(sys.argv[1:])))
