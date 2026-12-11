# HubSpot CMS theme lab

![The live landing page at 1280 px wide and at 390 px wide](docs/hero.png)

*The landing page, live on HubSpot, at 1280 px and 390 px. The business is invented.*

A custom HubSpot CMS theme written in HubL (3 page templates, 3 global partials and 8 reusable modules with fields), uploaded with the HubSpot CLI and published as live pages for an invented physiotherapy clinic.

Live pages: [landing page](https://248176622.hs-sites-na2.com/book) (a form that creates a contact), [home page](https://248176622.hs-sites-na2.com/) and [services](https://248176622.hs-sites-na2.com/services) (rows read from a HubDB table). All three score 15 of 15 on this repo's SEO audit, have 0 axe violations at 1280 px and 390 px, and the form submission created a contact in the portal. The pages sit on a developer test account whose Content Hub Enterprise trial runs to 26 February 2027 and extends while API calls keep arriving; if a link is dead, [docs/](docs/) holds the screenshots.

## What I wrote

Everything is in [`enquiry-theme/`](enquiry-theme/) (44 files: 404 lines of HubL and HTML, 233 of CSS, 60 of JavaScript, 9 `fields.json`). Nothing in it came from the page builder.

| File | What it does |
|---|---|
| `theme.json`, `fields.json` | Theme settings. Six brand colours, a font stack choice and the content width and corner radius are fields, so a marketer changes the look in the theme settings and never in code |
| `css/main.css` | Processed as HubL: the fields above become CSS custom properties. Mobile first, base rules are the phone layout and `min-width` queries add the wide one. Restyles the forms embed's `hsfc-` classes |
| `js/main.js` | Mobile menu button with `aria-expanded`, Escape to close, and focus moved to the target of an in page link |
| `templates/layouts/base.html` | Base layout: `lang`, skip link, `main` landmark, `standard_header_includes` (canonical, Open Graph, tracking), page title and meta description from the page's own settings |
| `templates/home.html` | Home page: hero, feature grid, testimonials, FAQ, booking form, all as drag and drop sections with defaults set in the template |
| `templates/landing-page.html` | Lead capture page. Swaps the menu for the brand and a Call button, puts the form directly under the hero, overrides module defaults with `module_attribute` |
| `templates/services.html` | Services listing: a text only heading, then cards read from a HubDB table, then the form |
| `templates/partials/*.html` | Header, minimal landing header and footer as global partials, so each is edited once for every page |
| `modules/hero.module` | Eyebrow, heading level choice (one `h1` per page), intro, two buttons, repeatable reassurance points, image with alt text or the bundled SVG, three background tones |
| `modules/cta-form.module` | Heading, copy, numbered next steps and a HubSpot form field. Renders the form with the HubL `{% form %}` tag, and says so on the page when no form is chosen |
| `modules/testimonials.module` | Repeatable quotes in `figure`, `blockquote` and `figcaption`, with a field for the sample content notice |
| `modules/feature-grid.module` | Two to six cards with a preset SVG icon each, a column count field (2, 3, 4) and an optional link |
| `modules/faq.module` | Accessible accordion (buttons, `aria-expanded`, `aria-controls`, arrow keys, Home and End). Every answer is visible if JavaScript fails. Writes FAQPage JSON-LD from the same items |
| `modules/services-list.module` | Reads `hubdb_table_rows()` for a table named in a field and lists the rows; the empty table has its own message |
| `modules/site-header.module`, `modules/site-footer.module` | Menu, call to action and phone; business details that also feed the organisation JSON-LD (type `Physiotherapy`) |
| [`hubdb/northbank_services.json`](hubdb/northbank_services.json) | The HubDB table behind the services page: 6 invented services |

## What the pages measured

Every figure below is a saved run: [docs/seo_audit_live.txt](docs/seo_audit_live.txt), [docs/contrast_live.txt](docs/contrast_live.txt), [docs/a11y_run.txt](docs/a11y_run.txt).

| Check | Result |
|---|---|
| This repo's `scripts/seo_audit.py` (15 checks) | 15 of 15 on all three pages. The first run was 14 of 15: the Open Graph check wanted `og:type` and `standard_header_includes` does not write one, so `base.html` does |
| axe-core 4.10, WCAG 2 A and AA rules, 2 widths, 3 pages | 0 violations in all six runs |
| Keyboard, 40 Tab presses per page | 0 stops without a visible outline; Enter on the first accordion button flipped `aria-expanded` on both pages that were tried |
| `scripts/contrast_check.cjs` (computed colours) | 0 text colours under WCAG AA, lowest ratio 6.24; the first run found the brand link 32 px and the footer phone link 20 px high, both fixed to 44 px, and the last run has 0 targets under 44 px |
| Horizontal overflow | None at 1280 px or 390 px. One run found 426 px of overflow on the landing page header at 390 px after a first fix; the Call button now shows only the word on a phone and keeps the number in its `aria-label` |
| Form | A submission from a real Edge window made a contact with source FORM (read back with `hs api`, lifecycle stage Lead). The submit request returned 200 |

![The home page at 1280 px](docs/home-1280.png)

![The services page at 390 px, rows read from HubDB](docs/services-390.png)

## The follow-up workflow

![The workflow switched on, with the branch on Lead Status](docs/workflow-on.png)

A HubSpot workflow, "Book an assessment follow-up", is switched on in the portal. It starts when the "Book an assessment" form (the one on the landing page) is submitted, and runs six steps:

1. Edit record: set the contact's Lead Status to In Progress.
2. Create a task, "Call the new assessment request within one business day", type Call, assigned to the contact owner.
3. Send an internal email notification, "New assessment request", to the portal user.
4. Delay one day.
5. Branch on Lead Status. A contact still at In Progress goes on to step 6, anything else ends.
6. Edit record: set Lead Status to Attempted to Contact.

The Workflows write API refused my key (403), so I built it in the workflow editor.

What I ran and what I did not: I enrolled the existing form-made test contact by hand from the workflow's Enroll button. The run log for it shows the property update, the task creation, the internal email and the start of the delay each as Success. The task came out assigned to no one, because that contact has no owner; the owner field is a real setting I have not filled in. The branch and step 6 have not run, because the delay ends on 5 December 2026. I did not see the form trigger itself fire: my automated submissions (the headless problem above) made no contact, so there was nothing for the trigger to enrol.

## CRM data, pipelines and webhooks

Three small Python programs in [`crm-migration/`](crm-migration/), standard library only, each run against the same test portal.

- **`migrate.py` loads a messy contact export.** [`data/legacy_contacts.csv`](crm-migration/data/legacy_contacts.csv) has 14 rows with the usual faults: shouting names, padded and `mailto:` emails, phone numbers in five shapes, blank statuses, three rows with no usable email and two people entered twice. It cleans each row, says why a row was dropped, merges duplicates on email (the fuller record wins), creates two custom properties (`legacy_id`, `migration_batch`), upserts in batches of 100 keyed on email, then reads every record back and compares the values. It is a dry run unless `--apply` is given. The live run ([docs/migration_live.json](docs/migration_live.json)) rejected 3 rows, merged 2 and created 9 contacts, and the read back matched; run again ([rerun](docs/migration_live_rerun.json)) it created 0 and updated 9.
- **`pipelines.py` sets up the sales and support side.** A deal pipeline "Physio referrals" (five stages with win probabilities) and a ticket pipeline "Clinic support" (four stages, open and closed states), then three deals and two tickets in them, each linked to a migrated contact. Nothing is made twice ([docs/pipelines_live.json](docs/pipelines_live.json), then the [rerun](docs/pipelines_live_rerun.json) with nothing created). The first live run failed: a deal names its pipeline `pipeline` and a ticket names it `hs_pipeline`, and the code used the ticket field for both. The stand-in server in `tests/test_pipelines.py` now refuses a deal that uses the wrong one.
- **`webhook_receiver.py` accepts HubSpot webhooks only when they are signed.** It checks the v3 signature (an HMAC of method, URL, body and timestamp), refuses a request older than five minutes and skips an event id it has seen, because HubSpot retries a batch that did not get a 200. It was written from HubSpot's webhook documentation and tested with requests the tests sign themselves; HubSpot has not called it.

```
python -m unittest discover -s hubspot-lab/crm-migration/tests
```

22 tests, offline, against stand-in servers; breaking the pipeline field name and the signature check each turned tests red.

## What broke

- **Two uploads were refused for reasons the files do not show.** A group child named `label` ("field name cannot be 'label'") and a field of type `textarea` ("'unknown' is not a valid field type"). `tests/test_theme.py` now fails on each of them offline, together with the silent failure in the next item.
- **The header and footer rendered as nothing, twice, with no error.** First the partials pointed at `../modules/` from `templates/partials/`, which lands in the wrong folder (HubSpot resolves a path from the folder of the file that holds it, and the module folder is `../../modules/`). Then the partials had no `templateType: global_partial` annotation, which `global_partial` needs. The landing template had the same wrong path, written as `../partials/` from `templates/`. All three are checks in the test.
- **A published page keeps its pre rendered HTML.** After a template change the live page still showed the old markup until the page was published again (the response carries an `X-Hs-Prerendered` time). Changing a page's internal name and pressing Update re-rendered it.
- **Headless browser submissions made no contact.** Two form submissions from headless Chromium got a 200 from the submit request and no contact appeared in 8 minutes of polling the CRM search. The same form filled in a real Edge window made the contact in under a minute. I do not know HubSpot's reason, so `scripts/submit_test_form.cjs` prints the submit status code and the README does not claim it creates a contact.
- **Boolean overrides from a template were ignored.** `show_image=false` inside `dnd_module` left the image showing; setting it with `{% module_attribute "show_image" is_json=True %}false{% end_module_attribute %}` worked.

## Architecture

```mermaid
flowchart LR
  F[theme fields.json] --> C[css/main.css as HubL]
  T[templates] --> L[layouts/base.html]
  L --> P[global partials]
  P --> M[8 modules, each with fields.json]
  T --> M
  M --> H[(HubDB table)]
  M --> FM[HubSpot form]
  CLI[hs cms upload] --> T
  CLI --> M
```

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

Standard library only, under a second. It checks the JSON, field names and types, that every `module.x` and loop variable in a module's HTML is a field it defines, that every path resolves the way HubSpot resolves it, that block tags balance, template annotations, `alt` on images, button types and the base layout's landmarks. Then it copies the theme and breaks it 10 ways; each break must turn a check red, and 10 of 10 do. CI runs it.

The live checks need the pages up:

```
python scripts/seo_audit.py <page url>
node scripts/contrast_check.cjs <page url>
node hubspot-lab/scripts/a11y_check.cjs <path to axe.min.js> <page url>
node hubspot-lab/scripts/submit_test_form.cjs <page url> <email> <out dir>
```

## Limits

- Built and tested on a free developer test account against an invented clinic: sample copy, sample testimonials (marked as sample on the page), a made up address and phone number. No client has used it and there is no conversion data, so nothing here claims a conversion result.
- The CLI version used (8.19.0) has no `lint` command. The checks are the upload's own errors, `marketplace-validate` and `test_theme.py`. `marketplace-validate` reports 18 errors and 2 warnings ([docs/theme_validate.txt](docs/theme_validate.txt)); they are listing requirements for the HubSpot marketplace (the standard field names, separate blog templates, 5 sections, a `screenshotPath` per template, a module `icon`) and not pursued.
- The pages are on a `hs-sites` address, which HubSpot serves with `X-Robots-Tag: none`, so search engines are told not to index them. The SEO audit scores the markup (title, description, canonical, Open Graph, JSON-LD) and not rankings. No custom domain is connected.
- Tracking: the portal's script loader is in the page source (`standard_footer_includes`). I did not read any traffic report, because new traffic had not appeared when I looked; what I could read is the contact and its source.
- The form has no reCAPTCHA and no consent field; the form editor warns about both, and a real site should add them.
- The blog and the 404 page are not built. The testimonials field is `text`, because HubSpot refused `textarea`.
- The workflow is built and on, and was run once by manual enrolment. Its form trigger has not been seen to fire from a real visitor's submission, and the task has no owner (see the follow-up workflow section).
- Contrast and axe cover the colours the browser computed, not a manual screen reader pass.

## Stack

HubL, HTML, CSS (custom properties), JavaScript, HubDB, the HubSpot CLI 8.19, the HubSpot CRM API (batch upsert, pipelines, properties), webhooks, Python 3 and Node for the checks, axe-core.
