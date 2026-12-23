# SCORM 1.2 course package

A short course, "Turn a recorded walkthrough into an SOP": three lessons with an objective each and a five question check, pass mark 80. The content lives in [`scorm/course.json`](../scorm/course.json), and `build_package.py` turns it into a SCORM 1.2 zip with its own manifest and runtime, written by hand in plain JavaScript.

```
python scorm/build_package.py      # writes scorm/dist/sop-from-a-recording.zip
node scorm/drive.cjs               # imports it into the running lab and takes it as a student
python -m unittest discover -s scorm
```

Checked in the lab's Moodle 5.0: a student reads two pages, leaves, comes back to the same page, passes the check, and the gradebook shows 100.

```
imported {"cmid":2,"scos":1,"version":"SCORM_1.2"}
left on Page 3 of 4 | resumed on Page 3 of 4
player says: You scored 100%. Passed.
gradebook: 100
PASS
```

## The same topic in Articulate Rise 360

A one lesson Rise course (a numbered list block), published from Rise as a standard SCORM 1.2 package, imported into the same Moodle and read as a student. Moodle recorded cmi.core.lesson_status as passed and kept the lesson location.

## Course materials for the same topic in Canva

Two learner materials made in Canva on the free plan, each starting from a free Canva template with the text written for this course:

- [a one page infographic](../canva/sop-infographic.png) of the six steps
- [a four slide deck](../canva/sop-slides.pdf): cover, objectives, the six steps and a practice task
