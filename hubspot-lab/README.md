# HubSpot CMS theme lab

![The live landing page at 1280 px wide and at 390 px wide](docs/hero.png)

*The landing page, live on HubSpot, at 1280 px and 390 px. The business is invented.*

A custom HubSpot CMS theme written in HubL (5 templates, 3 global partials and 8 reusable modules with fields), uploaded with the HubSpot CLI and published as live pages for an invented physiotherapy clinic.

Live pages: [landing page](https://248176622.hs-sites-na2.com/book) (a form that creates a contact), [home page](https://248176622.hs-sites-na2.com/) and [services](https://248176622.hs-sites-na2.com/services) (rows read from a HubDB table). All three score 15 of 15 on this repo's SEO audit, have 0 axe violations at 1280 px and 390 px, and the form submission created a contact in the portal. The pages sit on a developer test account whose Content Hub Enterprise trial runs to 26 February 2027; if a link is dead, [docs/](docs/) holds the screenshots.

## What I wrote

Everything is in [`enquiry-theme/`](enquiry-theme/): 5 page templates (home, landing page, services, blog listing, blog post), 3 global partials and 8 modules with fields, written by hand with nothing from the page builder. Theme settings (colours, font stack, width, corner radius) are fields, so a marketer changes the look without touching code, and the blog has its own templates. [docs/theme-files.md](docs/theme-files.md) lists every file and what it does.

## What the pages measured

Every figure below is a saved run: [docs/seo_audit_live.txt](docs/seo_audit_live.txt), [docs/contrast_live.txt](docs/contrast_live.txt), [docs/a11y_run.txt](docs/a11y_run.txt).

| Check | Result |
|---|---|
| This repo's `scripts/seo_audit.py` (15 checks) | 15 of 15 on all three pages. The first run was 14 of 15: the Open Graph check wanted `og:type` and `standard_header_includes` does not write one, so `base.html` does |
| axe-core 4.10, WCAG 2 A and AA rules, 2 widths, 3 pages | 0 violations in all six runs |
| Keyboard, 40 Tab presses per page | 0 stops without a visible outline |
| `scripts/contrast_check.cjs` (computed colours) | 0 text colours under WCAG AA, lowest ratio 6.24; the first run found two links under 44 px, both fixed, and the last run has none |
| Horizontal overflow | None at 1280 px or 390 px. One run found 426 px of overflow on the landing page header at 390 px; the Call button now shows only the word on a phone |
| Form | A submission from a real Edge window made a contact with source FORM (read back with `hs api`, lifecycle stage Lead). The submit request returned 200 |

![The home page at 1280 px](docs/home-1280.png)

![The services page at 390 px, rows read from HubDB](docs/services-390.png)

## The follow-up workflow

![The workflow switched on, with the branch on Lead Status](docs/workflow-on.png)

"Book an assessment follow-up" starts when the landing page form is submitted: it sets Lead Status, creates a call task, sends an internal email, waits a day, then branches on Lead Status. The Workflows write API refused my key (403), so I built it in the editor. A hand enrolment of the form-made test contact logged the first three steps and the start of the delay as Success; I did not see the form trigger fire. [docs/follow-up-workflow.md](docs/follow-up-workflow.md) has the six steps and what ran.

## CRM data, pipelines and webhooks

Three small Python programs in [`crm-migration/`](crm-migration/), standard library only, each run against the same test portal.

- **`migrate.py` loads a messy contact export.** [`data/legacy_contacts.csv`](crm-migration/data/legacy_contacts.csv) has 14 rows with the usual faults: shouting names, padded and `mailto:` emails, phone numbers in five shapes, blank statuses, three rows with no usable email and two people entered twice. It cleans each row, says why a row was dropped, merges duplicates on email (the fuller record wins), creates two custom properties (`legacy_id`, `migration_batch`), upserts in batches of 100 keyed on email, then reads every record back and compares the values. The live run ([docs/migration_live.json](docs/migration_live.json)) rejected 3 rows, merged 2 and created 9 contacts, and the read back matched; run again ([rerun](docs/migration_live_rerun.json)) it created 0 and updated 9.
- **`pipelines.py` sets up the sales and support side.** A deal pipeline "Physio referrals" (five stages with win probabilities) and a ticket pipeline "Clinic support" (four stages, open and closed states), then three deals and two tickets in them, each linked to a migrated contact. Nothing is made twice ([docs/pipelines_live.json](docs/pipelines_live.json), then the [rerun](docs/pipelines_live_rerun.json) with nothing created). The first live run failed: a deal names its pipeline `pipeline` and a ticket names it `hs_pipeline`, and the code used the ticket field for both. The stand-in server in `tests/test_pipelines.py` now refuses a deal that uses the wrong one.
- **`webhook_receiver.py` accepts HubSpot webhooks only when they are signed, and tidies each new contact.** It checks the v3 signature (an HMAC of method, URL, body and timestamp), refuses a request older than five minutes and skips an event id it has seen, because HubSpot retries a batch that did not get a 200. With a service key set it runs `normalise_contact.py` over each new contact and writes the tidy name and phone back, so the tidying does not depend on a plan that has custom code. It runs on Render's free plan, and the private app subscribes contact creation to it ([`private-app/src/app/webhooks/`](private-app/src/app/webhooks), uploaded 2026-12-31). It was written from HubSpot's webhook documentation and is tested with requests the tests sign themselves. The hosted copy then ran against HubSpot itself: a test contact created with a shouting, padded name and a local phone number read back tidied 4 seconds later and was deleted ([docs/webhook_live.json](docs/webhook_live.json)). The signing key is the app's client secret (the app's Auth tab), set as `HUBSPOT_CLIENT_SECRET`; the receiver warns at startup when that value is not shaped like one. Render's free plan sleeps when idle, so open the service's address to wake it before a demo.
- **[`custom-code/normalise_contact.py`](custom-code/normalise_contact.py) tidies a phone and name** with the rules from `migrate.py` and returns a `needs_review` flag. It is the importable twin of the action that runs in a workflow (below).

```
python -m unittest discover -s hubspot-lab/crm-migration/tests
```

37 tests, offline, against stand-in servers; breaking the pipeline field name and the signature check each turned tests red.

## Blog, speed, objects, automation and reports

All of this ran on the developer test account, through the portal's own screens and the CRM API.

- **Blog.** `blog-listing.html` and `blog-post.html` are applied to the portal blog, with one sample post ([listing](https://248176622.hs-sites-na2.com/blog), [post](https://248176622.hs-sites-na2.com/blog/what-to-expect-at-a-first-physiotherapy-assessment); [docs/blog-listing-1280.png](docs/blog-listing-1280.png), [docs/blog-post-390.png](docs/blog-post-390.png)).
- **Speed.** [`scripts/lighthouse_run.cjs`](scripts/lighthouse_run.cjs) ran Lighthouse 13.8.0 ten times over the live pages ([docs/lighthouse.json](docs/lighthouse.json)): mobile performance 91 to 97, desktop 100, accessibility 100, best practices 96. SEO scored 63 to 69 (the Limits section says why).
- **A custom object.** [`crm-migration/custom_objects.py`](crm-migration/custom_objects.py) creates "Treatment plans" (type `2-273391425`) with plan status and start date, adds 4 sample plans linked to contacts, and does nothing on a second run ([docs/custom_objects_live.json](docs/custom_objects_live.json)). The portal has a saved table view, "Active plans" ([screenshot](docs/screenshots/treatment-plans-saved-view.png)).- **A Service Hub workflow.** "Clinic support triage" runs on tickets in the "Clinic support" pipeline: create a task, wait one business day, branch on ticket status, then set priority to High. It is on, and enrolling the two existing tickets created two tasks, read back by API ([screenshot](docs/screenshots/service-hub-ticket-workflow.png)).
- **A sequence and an email template.** "New patient follow up" is a manual email task from the template "Assessment follow up" (with a first name token), a one day delay and a call task ([screenshot](docs/screenshots/sequence-new-patient-follow-up.png)). Enrolling is disabled until a mailbox is connected, so nothing was enrolled.
- **Lead scoring.** "Fit score" adds 30 for lifecycle stage Sales qualified lead or Opportunity and 20 when an associated treatment plan is Active. Read back through the API, 3 of 12 contacts score 30, 1 scores 20 and the rest 0 ([docs/lead_score_live.json](docs/lead_score_live.json), [screenshot](docs/screenshots/lead-score-fit-on.png)).
- **Reports.** The "Clinic overview" dashboard holds two reports built in the report builder: treatment plans by status, from the custom object, and tickets by status ([screenshot](docs/screenshots/dashboard-clinic-overview.png)).
- **A custom code action.** The workflow "Tidy new contact details" has a Python 3.14 Custom code action ([`custom-code/workflow_action.py`](custom-code/workflow_action.py)) followed by two Edit record steps that write its outputs back. Enrolling a test contact turned first name `  MARIA   santos ` into `Maria Santos` and phone `0917 555 0147` into `+639175550147`, and the action log shows every step as Success ([docs/custom_code_live.json](docs/custom_code_live.json), [log](docs/screenshots/custom-code-workflow-action-log.png)). The editor holds one file, so a test checks its copy of the cleaning rules against `migrate.py`.
- **A private app and a serverless function.** [`private-app/`](private-app) is a HubSpot developer project on platform version 2026.09: a privately distributed app with static auth and contact read and write scopes, plus an endpoint function, [`tidy-contact.js`](private-app/src/app/functions/tidy-contact.js), that cleans a name and a Philippine phone number. `hs project upload` deployed it and `hs project install-app` installed it in the test account. A plain GET to `/hs/serverless/api/tidy-contact` with `name=  MARIA   santos ` and `phone=0917 555 0147` answered 200 with `Maria Santos` and `+639175550147` ([docs/private_app_live.json](docs/private_app_live.json)). Four offline tests pass (`node --test private-app/tests/tidy-contact.test.js`).
- **An integration.** Google Calendar is connected to the Meetings tool through HubSpot's own Google connection, with calendar access only, and the booking page works without the "calendar is not connected" warning ([screenshot](docs/screenshots/google-calendar-connected-meetings.png)).
- **Breeze Assistant.** I asked the portal's Breeze Assistant which contacts have no owner and which to follow up first. It found 13 without an owner, picked Ben Santos with Carla Dela Cruz tied, and drafted a follow up email to Ben that I did not send ([answer](docs/screenshots/breeze-assistant-no-owner-followup.png), [draft](docs/screenshots/breeze-assistant-email-draft.png)).

## What broke

Seven things broke; each has its cause and the check that now catches it in [docs/what-broke.md](docs/what-broke.md).

- **Two uploads were refused for reasons the files do not show** (a group child named `label` and a field of type `textarea`); `tests/test_theme.py` now fails on each offline.
- **The header and footer rendered as nothing, twice, with no error**, from a wrong module path and a missing `global_partial` annotation; both are checks in the test.
- **A published page keeps its pre rendered HTML** until it is published again.
- **Headless browser submissions made no contact**, while the same form in a real Edge window did, so the README does not claim the script creates one.
- **Boolean overrides from a template were ignored** until set with `module_attribute`.
- **The first deployed function answered 500**, because it returned a plain object and HubSpot wants `statusCode`, `body` and `headers`; the second build returns 200.
- **The CLI login had gone stale** (`Couldn't find a refresh token`) until the account auth was made again.

## Run it

You need Node 18 or newer, a HubSpot developer account and a developer test account made from it (the trial includes Content Hub Enterprise, which custom themes and published pages need). Make a personal access key for the test account (Development, Keys) and a form in the portal.

```
npm install -g @hubspot/cli
hs account auth --pak <your key> --name themelab --default
hs hubdb create --path hubspot-lab/hubdb/northbank_services.json
hs cms upload hubspot-lab/enquiry-theme enquiry-theme
```

Then create a page from each template in Content, Website Pages, and put your own form's id in `modules/cta-form.module/fields.json` (the id there belongs to the form in my test account). `hs cms theme marketplace-validate enquiry-theme` checks the uploaded theme against HubSpot's marketplace rules.

## Tests

```
python hubspot-lab/tests/test_theme.py
```

Standard library only, under a second. It checks the JSON, field names and types, module variables, paths, balanced block tags, template annotations, `alt` on images, button types and the base layout's landmarks. Then it breaks a copy of the theme 10 ways, and 10 of 10 turn a check red. CI runs it.

The live checks need the pages up:

```
python scripts/seo_audit.py <page url>
node scripts/contrast_check.cjs <page url>
node hubspot-lab/scripts/a11y_check.cjs <path to axe.min.js> <page url>
node hubspot-lab/scripts/submit_test_form.cjs <page url> <email> <out dir>
```

## Limits

- Built and tested on a free developer test account against an invented clinic: sample copy, sample testimonials (marked as sample on the page), a made up address and phone number. No client has used it and there is no conversion data, so nothing here claims a conversion result.
- The CLI version used (8.19.0) has no `lint` command. The checks are the upload's own errors, `marketplace-validate` and `test_theme.py`. `marketplace-validate` reports 18 errors and 2 warnings ([docs/theme_validate.txt](docs/theme_validate.txt)); they are listing requirements for the HubSpot marketplace and not pursued.
- The pages are on a `hs-sites` address, which HubSpot serves with `X-Robots-Tag: none`, so search engines are told not to index them. The SEO audit scores the markup (title, description, canonical, Open Graph, JSON-LD) and not rankings. No custom domain is connected.
- No traffic report was read.
- The form has no reCAPTCHA and no consent field; the form editor warns about both, and a real site should add them.
- The 404 page is not built. The testimonials field is `text`, because HubSpot refused `textarea`.
- The follow-up workflow's form trigger has not been seen to fire from a real visitor's submission, and its task has no owner.
- The Custom code action, the sequence editor and lead scoring were open on the account's Enterprise trials, which end in about 78 days; I did not check which paid tier each needs.
- The endpoint function is public: HubSpot serves it without authentication, and it needs Content Hub Enterprise. It holds no data and makes no CRM call, so the app's contact scopes are declared and unused.
- Contrast and axe cover the colours the browser computed, not a manual screen reader pass.

## Stack

HubL, HTML, CSS (custom properties), JavaScript, HubDB, the HubSpot CLI 8.19, the HubSpot CRM API (batch upsert, pipelines, properties), webhooks, Python 3 and Node for the checks, axe-core.
