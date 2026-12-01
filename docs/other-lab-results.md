# Results of the other labs

Moved out of the main README to keep it short. Paths in the text are from the repository root.

## What the Moodle lab shows

`moodle-lab/` runs Moodle 5.0 locally, makes the people and the course through its web service API, breaks one thing per ticket and fixes it the way an admin would, then logs in as the student to check. The five tickets are a student missing from the roster, a course set to Hide, a lockout flag (the log shows 3 wrong passwords, then refusals with the lockout code), a restrict access date typed with the wrong year and an activity set to Hide.

17 offline checks on the diagnosis code, 17 live checks against the container and 16 deliberate breaks that each turn a test red. Run it with `bash moodle-lab/scripts/setup.sh` (Docker, Python 3, bash, curl; about five minutes), then `python moodle-lab/scripts/cases.py --shots`. What was hard, the screenshots and the limits (built and tested against a local Moodle with seeded course data; Blackboard, Canvas, D2L, SSO and LTI are separate platforms) are in [moodle-lab/docs/moodle-support-cases.md](../moodle-lab/docs/moodle-support-cases.md).

## What the keyword and AI scripts found

Three seeds about emergency medicine training gave 166 distinct keywords grouped into 14 pages around a pillar page ([docs/keyword-research-sample.md](keyword-research-sample.md)). A local qwen3.5:9b model, asked 12 of those questions three times each, named the American Heart Association in 24 of 36 answers (67 percent, interval 50 to 80) and ACEP and Medscape in 2 each; the table per question is in [docs/ai-visibility-sample.md](ai-visibility-sample.md).

## What the launched site shows

A six page site on a free WordPress.com subdomain, built from the keyword research content map, scores 12 to 13 of 15 on the audit, with a design pass and a QA defect report. Details, screenshots and the free plan limits: [docs/launched-site.md](launched-site.md), [docs/launched-site-summary.md](launched-site-summary.md) and [docs/qa-defect-report.md](qa-defect-report.md).

## The HubSpot lab

`hubspot-lab/` is a custom HubSpot CMS theme for an invented physiotherapy clinic, written in HubL and uploaded with `hs cms upload` to a developer test account, where it runs as three published pages: [landing page](https://248176622.hs-sites-na2.com/book), [home](https://248176622.hs-sites-na2.com/) and [services](https://248176622.hs-sites-na2.com/services). The HubSpot form on the landing page created a contact in the portal; two submissions from headless Chromium did not, and the README says so. Four uploads or renders failed in ways the files did not show, and each is now a check in `hubspot-lab/tests/test_theme.py`. The full table of templates and modules, the numbers and the limits are in [hubspot-lab/README.md](hubspot-lab/README.md).
