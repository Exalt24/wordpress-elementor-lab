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

## What the OpenCart store shows

OpenCart is a PHP storefront, so the fixes live in PHP and Twig, not in a plugin screen. `bash opencart/scripts/run_lab.sh` builds the stock store, audits three pages, applies the fix and audits them again. Both outputs are in `docs/opencart_before.txt` and `docs/opencart_after.txt`.

| Page | Fresh OpenCart | After the fix |
|---|---|---|
| Home | 8 of 15: title is "Your Store", no meta description, no `h1`, no canonical, no Open Graph, no JSON-LD, and a slideshow link to a demo product that returns a 404 | 15 of 15 |
| Category | 10 of 15: a 9 character title, no meta description, heading levels jump from `h1` to `h4`, no Open Graph, no JSON-LD | 15 of 15 |
| Product | 10 of 15: a 17 character title, no meta description, headings jump from `h2` to `h5`, no Open Graph, no JSON-LD | 15 of 15 |

What changed, and where (settings and data, crawl and index, structured data, headings and titles), and the bug the crawl found in the audit's own link check: [docs/opencart-fix.md](opencart-fix.md).

## What the bullion shop shows

A shop that prices gold and silver from the spot price needs a current price on every page view, and the price must never be wrong. `bullion-shop/` builds that on WooCommerce against a stand-in feed with invented prices and measures the same shop before, with one saved price reading, and with the render blocking files trimmed.

Six page loads made 72 feed calls before and 0 with the saved price. Time to first byte went from 1.92 s to 0.07 s and the mobile Lighthouse score from 89 to 98 with the lean assets. The tables, the 13 outside hardening probes (1 of 13 before, 13 of 13 after) and the 14 live checks on a dead or wild feed are in [bullion-shop/docs/bullion-shop.md](../bullion-shop/docs/bullion-shop.md). Tests: 85 PHP checks, 32 Python checks and all the guards in `tests/mutation_check.py`. Run it with `bash bullion-shop/scripts/run_lab.sh` (Docker, Python 3, bash, curl; about 20 minutes); the admin password is made on your machine in `bullion-shop/build/admin_password.txt`.

## What the maintenance lab shows

`maintenance-lab/` runs three WordPress sites in Docker: a hub with the free MainWP Dashboard plugin and two sites with the free MainWP Child plugin. `scripts/maint.py update` checks a site, takes and verifies a backup, updates through MainWP, checks the site again and restores the backup if the front page fails. In the recorded run three updates went through, a planted bad release was rolled back, a planted rollback that restores nothing was reported as failed and a monitor logged a 500. 81 offline checks and 43 deliberate breaks each turn a test red. The backup is my own script, not UpdraftPlus or WPvivid: [maintenance-lab/README.md](../maintenance-lab/README.md).

## What the manifest builder shows

`elementor/seller-audit.layout.json` describes the landing page in 5 sections and 28 elements with design token names only. `python scripts/elementor_draft.py push elementor/seller-audit.layout.json` builds it, saves a draft and reads it back in the editor: the editor held all 28 elements with every sent setting, and `--promote` published it.

Two broken trees were caught the same way. A widget type the editor does not have, and two elements sharing an id, were each dropped by the editor without a message (3 elements sent, 2 held), so the draft was deleted. A manifest with `#ff0000` instead of a colour name was refused before any request. The builder's output equals what Elementor 4.4.2 exported for the same page apart from the ids and the HTML the editor rewrites. Tests: 36 builder tests, 22 comparison checks, 46 PHP checks, 25 live checks and 46 more guards in `tests/mutation_check.py`. They found three defects, fixed and listed in [docs/elementor-manifest.md](elementor-manifest.md) with the limits.


## What the directory lab shows

A business directory has to put the site owner's company first and sell a featured slot without a paid add-on. `directory-lab/` does both on the free Directorist plugin with 35 invented listings: a pinned company sorts above featured and newer listings in the listing page, search and category results, and a WooCommerce product feeds Directorist's own featured flag when an order is paid and takes it back on a refund or after 30 days.

23 browser checks passed on a from-scratch run, 37 PHP rule checks pass and all 25 deliberate guard breaks were caught. Details: [directory-lab/README.md](../directory-lab/README.md). Run it with `python directory-lab/scripts/run_lab.py` (Docker, Python 3, node with Playwright).

## Lab summaries

Moved from the README intro on 2026-12-11 to keep it short.

A custom HubSpot CMS theme in [`hubspot-lab/`](hubspot-lab/README.md) is live as three published pages, built from 8 HubL modules and checked by 15 of 15 on the same SEO audit.

A WooCommerce shop in [`bullion-shop/`](bullion-shop/docs/bullion-shop.md) prices twelve invented gold and silver products live from a stand-in metals feed. One saved price reading instead of a feed call per product cut the shop page's server response from 1969 ms to 233 ms.

A WooCommerce shop in [`checkout-lab/`](checkout-lab/docs/checkout-lab.md) with a variable and a grouped product, flat rate and free shipping rules, a coupon and cash on delivery and bank transfer payments has seven orders placed through the Store API, each total checked against a rule table; a free shipping line set one step wrong turns one of eight checks red.

A WordPress site I own in [`security-lab/`](security-lab/docs/security-lab.md), on loopback only, was scanned before and after a fix. WPScan, sqlmap, nikto, wapiti and OWASP ZAP found the planted SQL injection, two cross site scripting flaws, an open XML-RPC and a password in a common list; 11 of 11 hand written probes passed before the fix and none did after. A second run planted nine signs of a compromise, found 9 of 9 and cleaned the site until WordPress core and plugin checksums verified again. The write-up is [security-assessment.md](security-lab/docs/security-assessment.md). I also used Burp Suite Community by hand on it, without its scanner, and the flaws are ones I wrote.

A two language WordPress site in [`multilingual-lab/`](multilingual-lab/docs/multilingual-lab.md) (Polylang, English and Portuguese) is checked by an hreflang audit script. The audit found that Polylang adds no `x-default` alternate on inner pages, a small must-use plugin fixes it, and the Screaming Frog Hreflang report went from four pages missing `x-default` to none.

A three page sample site in [`wix-lab/`](wix-lab/README.md) was built in the Wix editor on the free plan and published at https://danielalexiscruzpr.wixsite.com/refill-corner: a home page with a campaign sign up form, an outlets page with a call button per outlet and a pricing page with three plans, each with its own page title and description. I loaded it at 1280 and 390 wide, ran this repo's SEO audit on the live pages (12 to 13 of 15) and submitted the form once, which showed up in the Wix dashboard. It is a sample site with sample data on the free plan, which adds a Wix banner. It also has a Wix automation that emails a program after an order and adds it to a Google Sheet, and one email campaign sent to the lab's own test inbox.

## Full lab rows moved from the README

The README keeps one short row for each lab; the longer wording is kept here.

| `hubspot-lab/` | A custom HubSpot CMS theme written in HubL: 5 page templates (home, landing page, services, blog listing, blog post), 3 global partials and 8 modules with fields, uploaded with the HubSpot CLI and published as 3 live pages and a blog. Lighthouse 13.8.0 ran ten times over the live pages (mobile performance 91 to 97, desktop 100), 15 of 15 on the SEO audit, 0 axe violations, 10 of 10 deliberate breaks caught by `hubspot-lab/tests/test_theme.py`. CRM API programs, portal workflows, a sequence, lead scoring, a dashboard and a private app with a serverless function are in its README: [hubspot-lab/README.md](hubspot-lab/README.md) |

| `recipe-lab/` | A food blog redesign run like a client job: 408 recipe posts on free GeneratePress with a child theme, a backup restored into a scratch database, a staging copy where the redesign (recipes shown by category) and a plugin update go first, and `scripts/redesign_check.py`, which compares staging with live: post addresses, recipe cards, Recipe data, ad slots and loading hints. Four deliberate faults and a Kadence switch that drops the child theme's ad code are named, 50 of 50 checker breaks caught: [recipe-lab/README.md](recipe-lab/README.md) |

| `security-lab/` | A penetration test, a fix and a compromise clean-up on a WordPress I own, loopback only: a plugin with five planted flaws and an old Contact Form 7 attacked with WPScan, sqlmap, ZAP and 11 hand written probes, then nine planted signs of a compromise found with checksum checks and cleaned up; 110 deliberate breaks, all caught. Burp Suite Community used by hand, no scanner: [security-lab/docs/security-lab.md](security-lab/docs/security-lab.md) |

| `marketing-lab/` | Ad copy, email subject lines and banner text for the checkout lab's shop, a script that checks them against channel limits and the shop's prices, three social media graphics drawn from the same words after a palette contrast check, and a clip cutter that turns a long video into captioned 9:16 clips with ffmpeg; 41 deliberate breaks, all caught: [marketing-lab/docs/marketing-lab.md](marketing-lab/docs/marketing-lab.md) |
