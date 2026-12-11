# QA lab

One ticket taken through a QA cycle the way an agency would run it: a numbered test suite, a run on staging, defects logged with evidence, a fix, a retest and a regression run, then the same on live.

The suite and the results sit in Kiwi TCMS, an open source test management system. The site under test is a Grav site in two languages.

![Kiwi TCMS showing the live run with 10 passed and 2 failed](docs/kiwi-run-r3-live.png)

The site is Harbor Lane Recovery, an invented recovery and wellbeing centre, so the content is health related and carries a regulated disclaimer. Everything runs locally in Docker. Staging and live are two Grav containers on one machine, and the live deploy leaves out one paragraph on purpose, which is the defect the third run is meant to find.

## What happened, run by run

| Run | Where | Result | What it shows |
|---|---|---|---|
| R1 | staging, first deploy | 9 passed, 3 failed | no language switcher on any page, two links with the language typed in twice (`/en/en/contact` and `/pt/pt/contacto`, both 404), no `x-default` in the sitemap |
| R2 | staging after the fix | 12 passed | retest of the three, regression of the other nine, the three bugs closed |
| R3 | live after the deploy | 10 passed, 2 failed | the Portuguese disclaimer is missing on live, found by two cases with one root cause and one bug |
| R4 | live after redeploying that page | 12 passed | retest and regression, the bug closed |

Each run is a Kiwi test run with one execution per case, its status, the detail line, the screenshots as attachments, and a bug for every failure ([run 3](docs/kiwi-run-r3-live.png), [the bug](docs/kiwi-bug-4.png), [the plan](docs/kiwi-plan.png)). The same files are in `results/`.

## What is in it

| Part | What it does |
|---|---|
| `ticket/QA-101.md` | The ticket, the questions the ticket leaves open and the answer each case assumes, and the acceptance criteria AC1 to AC9 each mapped to its cases |
| `suite/QA-101-cases.json` | Twelve numbered cases with manual steps and expected results, the same text Kiwi holds as the test plan. `approved_text.json` holds the approved disclaimers, menu labels and banned claims |
| `checks/run_checks.cjs` | Playwright in Chromium runs every case against one environment: the content and wording, the language switcher, a link sweep of every page, the sitemap's hreflang pairs, canonicals, and six pages at 1280, 768 and 390 pixels wide with device emulation (iPad Mini and iPhone 13) for sideways scroll, console errors and failed requests |
| `scripts/kiwi_report.py` | Puts the plan, a build, a test run, the executions, screenshots and bugs into Kiwi through its JSON-RPC API, adds a failing case to the bug of an earlier failure instead of making a second one, and closes a bug only after a passing retest |
| `scripts/lab.py` | Starts Kiwi and both Grav sites, installs Grav's theme and plugins, deploys the release to either environment and applies the developer's fix |
| `scripts/replay_story.py` | Replays the four runs end to end from a clean lab |
| `scripts/break_check.py` | One deliberate break for each of the twelve cases (13 in all, TC-04 has two), each of which has to turn its case red |
| `site/` | The Grav content in both languages, the config, the first deploy's two bad links, the developer fix (a language switcher in the menu and an `x-default` in the sitemap) and the live deploy's missing paragraph |

## The checks were checked

A suite that never fails proves nothing, so `scripts/break_check.py` breaks staging 13 ways, one thing at a time, and needs the case written for that thing to go red: a missing h1, a reworded disclaimer, the Portuguese one shown twice, the disclaimer hidden, set at 10 px, a guaranteed results claim, no switcher, the English title on the Portuguese page, a dead link, no `x-default`, a wrong canonical host, a 1600 px block, a typo in the email. All 13 are caught on the last run. The first run caught 12: TC-04 measured the outer quote block, so a 10 px paragraph inside it passed. It now measures the innermost element holding the wording and the break is caught.

No model judges any result here. Every verdict comes from a check that reads the page, and the break check is what shows the checks themselves can fail.

## Things the run found about Grav

- Grav adds the language prefix to absolute links in the content, so a link written as `/en/contact` renders as `/en/en/contact`. Links in the content are written without the prefix.
- The Quark 2 theme does not include the language switcher plugin, so installing the plugin does nothing visible until the menu partial includes it.
- The sitemap plugin leaves `x-default` out when the default language has its own prefix. The fix is a template override in the theme.
- Grav 2 shows nothing until a theme is installed and redirects to its admin until an account exists, so the lab disables both admin plugins and installs `quark2`, `sitemap` and `langswitcher` with GPM.

## Run it

Needs Docker, Python 3 with `requests`, and Node with Playwright installed globally.

```
python scripts/lab.py up
python scripts/lab.py kiwi-init
python scripts/replay_story.py
python scripts/break_check.py
node scripts/kiwi_screens.cjs docs
```

Kiwi is at https://localhost:8443/ (user `qa`, a throwaway lab password, self-signed certificate), staging at http://localhost:8101/ and live at http://localhost:8102/. `python scripts/lab.py down` removes everything.

## Limits

- A sample site with invented content and an invented ticket. No client, no real traffic, no real product owner: the answers to the ticket's open questions are mine.
- Staging and live are two containers of one image on one machine. The live defect is one I modelled by leaving a paragraph out of the deploy.
- Chromium with device emulation only. No real phone or tablet, no Firefox or WebKit here (the browser suite in `api-analytics-hub` covers three engines).
- The ticket is a markdown file, not an issue in a tracker, and Kiwi's bug records are its own, not a linked Jira or GitHub issue.
- Grav 2.2.43 with Quark 2 1.1.33, sitemap 5.3.4 and langswitcher 3.4.3, Kiwi TCMS 17.1 on PostgreSQL 17, run on 2026-12-11.
