"""Builds a SCORM 1.2 package from course.json: python scorm/build_package.py [out.zip]

One SCO holds the lessons and the quiz. It reports completion and score to the LMS, remembers the page a learner stopped on
(cmi.core.lesson_location and cmi.suspend_data) and keeps working, with a notice, when no LMS API is found. Standard library only.
"""
import html
import json
import os
import sys
import zipfile
from xml.sax.saxutils import escape, quoteattr

HERE = os.path.dirname(os.path.abspath(__file__))
STAMP = (2026, 1, 1, 0, 0, 0)  # fixed, so the same source gives the same zip


def manifest(course):
    title, ident = escape(course["title"]), quoteattr("course." + course["id"])
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<manifest identifier={ident} version="1.0"
  xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2"
  xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_rootv1p2"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.imsproject.org/xsd/imscp_rootv1p1p2 imscp_rootv1p1p2.xsd http://www.adlnet.org/xsd/adlcp_rootv1p2 adlcp_rootv1p2.xsd">
  <metadata><schema>ADL SCORM</schema><schemaversion>1.2</schemaversion></metadata>
  <organizations default="org">
    <organization identifier="org">
      <title>{title}</title>
      <item identifier="item1" identifierref="res1">
        <title>{title}</title>
        <adlcp:masteryscore>{int(course["pass_score"])}</adlcp:masteryscore>
      </item>
    </organization>
  </organizations>
  <resources>
    <resource identifier="res1" type="webcontent" adlcp:scormtype="sco" href="index.html">
      <file href="index.html"/>
      <file href="player.js"/>
      <file href="style.css"/>
    </resource>
  </resources>
</manifest>
"""


def page(course):
    e = html.escape
    pages = []
    for lesson in course["lessons"]:
        body = "".join(f"<p>{e(p)}</p>" for p in lesson["paragraphs"])
        pages.append(f'<section class="page" hidden><h2>{e(lesson["title"])}</h2><p class="objective">Objective: {e(lesson["objective"])}</p>{body}</section>')
    questions = []
    for n, q in enumerate(course["quiz"]):
        options = "".join(f'<label><input type="radio" name="q{n}" value="{i}"> {e(o)}</label>' for i, o in enumerate(q["options"]))
        questions.append(f'<fieldset data-answer="{int(q["answer"])}"><legend>{e(q["question"])}</legend>{options}</fieldset>')
    pages.append(f'<section class="page" hidden id="quiz"><h2>Check yourself</h2><form>{"".join(questions)}<button type="submit">Submit answers</button></form><p id="result" role="status"></p></section>')
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{e(course["title"])}</title><link rel="stylesheet" href="style.css"></head><body data-pass="{int(course["pass_score"])}">'
            f'<h1>{e(course["title"])}</h1><p id="offline" hidden>No LMS connection: progress is not saved.</p><main>{"".join(pages)}</main>'
            '<nav><button type="button" id="back">Back</button><span id="count"></span><button type="button" id="next">Next</button></nav>'
            '<script src="player.js"></script></body></html>\n')


def build(source, out):
    with open(source, encoding="utf-8") as fh:
        course = json.load(fh)
    for q in course["quiz"]:
        if not 0 <= q["answer"] < len(q["options"]):
            raise ValueError("answer index out of range: " + q["question"])
    files = {"imsmanifest.xml": manifest(course), "index.html": page(course)}
    for name in ("player.js", "style.css"):
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            files[name] = fh.read()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(zipfile.ZipInfo(name, STAMP), text.encode("utf-8"), zipfile.ZIP_DEFLATED)
    return out


if __name__ == "__main__":
    print(build(os.path.join(HERE, "course.json"), sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "dist", "sop-from-a-recording.zip")))
