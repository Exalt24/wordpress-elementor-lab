# WordPress and Elementor lab

![The Elementor editor holding the page, the published page, then the technical SEO audit failing three checks and passing all fifteen after the fix](docs/demo.gif)

Landing page built in the real Elementor editor on local WordPress, audited with a 15 check SEO script, and the same audit run on a stock OpenCart store that an extension then fixes.

[![tests](https://github.com/Exalt24/wordpress-elementor-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Exalt24/wordpress-elementor-lab/actions/workflows/ci.yml)

The audit found three things missing. A small must-use plugin fixes them, and a re-run passes. Everything runs locally in Docker. The page is a demo for an Amazon seller-audit service concept and says so in its footer.

The same audit then ran on a stock OpenCart 4 store with a small catalogue. A fresh OpenCart scores 8, 10 and 10 of 15 on its home, category and product pages, and an extension plus a few settings take all three to 15 of 15. See [What the OpenCart store shows](docs/other-lab-results.md#what-the-opencart-store-shows).

The other labs are in the table below, each with its own page and numbers; summaries: [docs/other-lab-results.md](docs/other-lab-results.md#lab-summaries).

## What is in it

| Part | What it does |
|---|---|
| `docker-compose.yml`, `scripts/setup.sh` | WordPress 6 and MariaDB in Docker, WP-CLI install, the free Elementor plugin (`setup.sh` installs the current version) and the Hello Elementor theme |
| `scripts/build_page.cjs` | Opens the Elementor editor in a headless browser and builds the page with the editor's own command API (`$e.run('document/elements/create')`), then saves with the editor's publish command. Five sections: hero, three audit cards, how it works, request, footer note. Free widgets only |
| `elementor/`, `scripts/elementor_draft.py`, `scripts/manifest_to_elementor.py`, `wp/mu-plugins/elementor-draft-route.php` | A layout manifest of design token names becomes Elementor's element tree, is saved as a draft through a small REST route and read back in the real editor: [docs/elementor-manifest.md](docs/elementor-manifest.md) |
| `scripts/seo_audit.py` | A 15-check technical SEO audit: status and redirects, title and meta description length, one h1, heading order, image alt text, canonical, language, viewport, Open Graph, valid JSON-LD, broken links, response time, page weight. Standard library only |
| `wp/mu-plugins/seo-basics.php` | The fix for what the audit found: meta description from the page excerpt, Open Graph tags and a Service JSON-LD block |
| `tests/test_seo_audit.py` | Ten offline tests: a clean page passes everything, eight pages with exactly one defect each fail exactly that check, and a relative link is checked against the page's `<base href>` |
| `scripts/keyword_research.py` | Keyword and topic research from Google, Bing and DuckDuckGo autocomplete (no key): expands seeds with question and modifier words, scores them, groups them into pages and writes a content map with internal links and title and meta drafts |
| `scripts/ai_visibility.py` | Asks a model a list of questions several times and counts how often named organisations appear in the answers, with a 95 percent Wilson interval. Runs on a local Ollama model, any OpenAI compatible endpoint or the Perplexity Sonar API |
| `tests/test_keyword_research.py`, `tests/test_ai_visibility.py`, `tests/mutation_check.py` | 37 and 36 offline checks, and a script that breaks the guards one at a time (Python and PHP) and needs a test to go red each time; the 21 visibility script breaks were all caught on 2026-12-11 (the rest not rerun). CI runs all |
| `scripts/backlink_audit.py`, `tests/test_backlink_audit.py`, `tests/mutation_backlink_audit.py` | A backlink audit of a links export (CSV from Search Console, Ahrefs, Semrush or Moz): anchor classes, a sitewide domain, missing directories, domains lost since the last export. [docs/backlink-audit.md](docs/backlink-audit.md) |
| `opencart/` | A stock OpenCart 4.1 store in Docker (PHP 8.2, MariaDB) with a six product sample catalogue, and the fix as an OpenCart extension, `opencart/extension/seolab/`, wired in with six events so no core file is edited: canonical links, meta descriptions, Open Graph, JSON-LD, a home page `h1`, heading order, a title length rule and an XML sitemap |
| `opencart/tests/test_markup.php` | 29 offline PHP checks on the markup builders, each on a good input and a hostile or empty one (a product name that tries to close the JSON-LD script tag, an out of stock product). CI runs them on Linux |
| `bullion-shop/` | A local WooCommerce shop in Docker with twelve invented gold and silver products priced live from a stand-in metals feed, with a cached price reading, Product and Offer markup, a Merchant Center feed and hardening. Every number: [bullion-shop/docs/bullion-shop.md](bullion-shop/docs/bullion-shop.md) |
| `moodle-lab/` | A local Moodle 5.0 LMS in Docker with a course, a teacher and a student made through its web service API, and five Tier 1 support tickets reproduced, diagnosed, fixed and checked as the student: [moodle-lab/docs/moodle-support-cases.md](moodle-lab/docs/moodle-support-cases.md). A SCORM 1.2 course package built from scratch, with the instructional design written down (an objective per lesson and a scored check): [moodle-lab/docs/scorm-package.md](moodle-lab/docs/scorm-package.md) |
| `hubspot-lab/` | A custom HubSpot CMS theme written in HubL (5 page templates, 3 partials, 8 modules) uploaded with the HubSpot CLI and published as 3 live pages and a blog; Lighthouse, the SEO audit, axe and 10 deliberate breaks are in its README, with the CRM API programs, workflows, lead scoring and a private app: [hubspot-lab/README.md](hubspot-lab/README.md) |
| `breakdance-lab/` | A page built inside the Breakdance builder (free plugin 3.0.4) on local WordPress by a script that clicks it: Add, Section, Heading, Text, Button, then Save. `check_page.py` compares the published HTML with `page.json`, 10 single defects each fail it, and the page was viewed at 1280 and 390 pixels wide: [breakdance-lab/README.md](breakdance-lab/README.md) |
| `webflow-lab/` | A Webflow Data API v2 client that keeps a CMS collection in step with a JSON file and reads form submissions, and a signed, duplicate-safe form webhook receiver, tested against a stand-in written from Webflow's documentation; 28 of 28 deliberate breaks caught: [webflow-lab/README.md](webflow-lab/README.md) |
| `funnel-lab/` | Elementor funnel with a 50/50 split, UTM-tagged leads, GA4, Clarity, CartFlows and Split Test For Elementor, live at https://tidewell-funnel.pages.dev; the same lead form is also built in Gravity Forms on a demo site: [funnel-lab/README.md](funnel-lab/README.md) |
| `checkout-lab/` | A local WooCommerce shop (variable and grouped products, shipping lines, a coupon, cash on delivery and bank transfer) and `scripts/checkout_check.py`, which places seven orders through the Store API and checks every total against a rule table; 13 deliberate breaks, all caught: [checkout-lab/docs/checkout-lab.md](checkout-lab/docs/checkout-lab.md) |
| `marketing-lab/` | Ad copy, email subject lines and banner text for the checkout lab shop, a checker against channel limits and the shop prices, three social graphics, a tax season print kit (EDDM postcard, flyer, QR codes and a landing page), a clip cutter for captioned 9:16 clips and an ad video checker that compares burned-in captions, speech and offer against a brief and leaves each issue for a person to accept or reject, measured on generated ads: [marketing-lab/docs/marketing-lab.md](marketing-lab/docs/marketing-lab.md) |
| `hosting-lab/` | Two name servers for an invented domain and WordPress behind Caddy on HTTPS: a DNS rules check (SPF, DKIM, DMARC, MX, CNAME), an old against new name server comparison that names every record that differs, and a certificate and redirect check; 26 deliberate breaks, all caught: [hosting-lab/docs/hosting-lab.md](hosting-lab/docs/hosting-lab.md) |
| `base44-calculator` | A getaway cost calculator built with Base44 on its free plan at https://cove-stay-calc.base44.app, checked by 12 matching runs, with a quote form that sends each request to a HighLevel developer sandbox as a contact, note and opportunity (3 of 3 read back through the API on 2026-12-15): [docs/base44-calculator.md](docs/base44-calculator.md) |
| `base44-website` | A sample website for an invented window cleaning business built with Base44 on its free plan at https://bright-pane-pros.base44.app: home page with prices, a booking request form that was submitted once on the published site, and a staff page behind sign-in |
| `proxy-lab/` | A Cloudflare Worker that puts WordPress under `/blog` and another origin everywhere else on one address, with `wp-config.php` for the proxy, a redirect and mixed content checker and a 300 post crawl fixed with WP-CLI `search-replace`; 4 configuration faults found, 26 of 26 breaks caught: [proxy-lab/README.md](proxy-lab/README.md) |
| `recipe-lab/` | A food blog redesign run like a client job: 408 recipe posts on free GeneratePress with a child theme, a backup restored, a staging copy, and `scripts/redesign_check.py` comparing staging with live; 50 of 50 checker breaks caught: [recipe-lab/README.md](recipe-lab/README.md) |
| `multilingual-lab/` | A two language WordPress site on the free Polylang plugin, `scripts/hreflang_audit.py` (10 checks including every alternate's return link), a must-use plugin that adds the missing `x-default`, 11 offline cases and 11 deliberate breaks, and Screaming Frog Hreflang exports before and after: [multilingual-lab/docs/multilingual-lab.md](multilingual-lab/docs/multilingual-lab.md) |
| `security-lab/` | A penetration test, a fix and a compromise clean-up on a WordPress I own, loopback only, with WPScan, sqlmap, ZAP and hand written probes; 110 deliberate breaks, all caught: [security-lab/docs/security-lab.md](security-lab/docs/security-lab.md) |
| `genesis-lab/` | DEV and PROD WordPress, a safe sync and a jQuery AJAX case study filter, two child themes, a PSD page: [genesis-lab/README.md](genesis-lab/README.md) |
| `maintenance-lab/` | MainWP Dashboard and two managed WordPress sites in Docker: verified backups, updates through MainWP with a rollback, and a monitor with a log: [maintenance-lab/README.md](maintenance-lab/README.md) |
| `news-lab/` | Five WordPress sites and a stand-in publisher: an automated news feed kept on topic with WP RSS Aggregator, and one Advanced Ads promotion run across all five with the inquiries told apart by site and placement: [news-lab/README.md](news-lab/README.md) |
| `directory-lab/` | A Directorist business directory with one company pinned first in every search and a paid featured slot sold through WooCommerce: [directory-lab/README.md](directory-lab/README.md) |
| `lovable-lab/` | A Lovable bakery site rebuilt in Elementor, matched side by side, live at https://crumb-and-co-bakery.pages.dev: [lovable-lab/README.md](lovable-lab/README.md) |
| `docs/launched-site.md` | A public six page WordPress.com site on the free plan, built in the block editor from the keyword map: https://emergencycaretrainingguidesample.wordpress.com/ . Audited with the same 15 checks, then a design pass against three medical education sites, and `scripts/contrast_check.cjs` for contrast, tap size and overflow |
| `qa-lab/` | Kiwi TCMS (test plan, runs, executions with screenshots, bugs) and a two language Grav site in two environments, with a ticket analysis, twelve numbered cases run by Playwright with device emulation, four test runs and a break check: [qa-lab/README.md](qa-lab/README.md) |
| `docs/qa-defect-report.md` | A QA defect report from testing the launched site and a second sample site at 1280 and 390 pixels wide: 9 reproduced defects with steps, expected and actual results, cropped screenshots and a suggested fix each, then what was found clean |

## Audit findings

The first run on the new page scored **12 of 15**. It was missing the meta description, the Open Graph tags and any structured data. After the mu-plugin and a page excerpt it scores **15 of 15**. Both outputs are kept in `docs/seo_before.txt` and `docs/seo_after.txt`. The setup script mounts the mu-plugin and sets the excerpt from the start, so a fresh run gives 15 of 15; to see the 12 of 15 again, remove the `wp/mu-plugins` mount from `docker-compose.yml` and the excerpt step from `scripts/setup.sh` first.

![The page at 390 px wide, with the cards stacked](docs/page-phone.png)

## More results

Results for OpenCart, the bullion shop, maintenance, the manifest builder, HubSpot, Moodle, the keyword and AI answer scripts and the WordPress.com site: [docs/other-lab-results.md](docs/other-lab-results.md).

## Run it

The OpenCart store needs only Docker, Python 3, `bash` and `curl`: `bash opencart/scripts/run_lab.sh` (about two minutes), then browse `http://localhost:8088/` and the admin at `/admin/` (`admin` / `admin-local-only`). `bash opencart/scripts/setup.sh` returns it to the stock store and `bash opencart/scripts/fix.sh` applies the fix again. The WordPress part below needs the extras it lists.

Needs Docker, Python 3, `bash` and `curl`, and Node with Playwright installed globally (`npm install -g playwright`). The build and screenshot scripts load Playwright from a Windows user's global npm folder; on another system change the `require` line at the top of each.

```
bash scripts/setup.sh
node scripts/build_page.cjs ./shots $(cat .page_id)
python scripts/seo_audit.py http://localhost:8087/seller-audit/
python tests/test_seo_audit.py
```

The keyword and AI answer scripts need only Python 3 (the AI one also a local Ollama model or an OpenAI compatible endpoint). Details: [docs/seo-keyword-and-ai-visibility.md](docs/seo-keyword-and-ai-visibility.md).

```
python scripts/keyword_research.py "emergency medicine cme" "acls recertification online" "ultrasound course for emergency physicians" --replay tests/fixtures/suggestions.json
python scripts/ai_visibility.py --questions tests/fixtures/questions.txt --entities "ACEP,Medscape" --model qwen3.5:9b
python tests/test_keyword_research.py && python tests/test_ai_visibility.py && python tests/mutation_check.py
```

The manifest builder and its tests need only Python 3; the draft and editor check also need the running lab and Playwright.

```
python scripts/manifest_to_elementor.py elementor/seller-audit.layout.json
python scripts/elementor_draft.py push elementor/seller-audit.layout.json
python tests/test_manifest_to_elementor.py && node tests/test_editor_compare.cjs && php tests/test_elementor_route.php
python tests/live_elementor_pipeline.py
```

The local login is `admin` / `admin-local-only` at `http://localhost:8087/wp-admin`, a site that `scripts/setup.sh` creates.

## Scope and next steps

- It runs as a local site in Docker. The page is a demo for a service concept, the OpenCart shop is a sample outdoor store with six products, and the bullion shop uses sample products and a stand-in price feed.
- The page was assembled through the editor's command API in a headless browser, and Elementor itself produced and saved the page data. The manifest route writes the same data directly and relies on the editor read back to prove it opens. Only free widgets are used, so the request section is a mailto line.
- `hubspot-lab/` does not run in Docker: it is uploaded to a HubSpot developer test account, whose pages HubSpot serves with a noindex header. Its checks are offline structure tests plus live audits of the three published pages.
- The keyword suggestions are not search volumes, because no keyless source gives volumes. The sample AI answer check asked a local model, which does not browse. The Perplexity engine was written from Perplexity's API pages and tested against a stand-in server, so the answers in the sample report come from that server. ChatGPT and Google AI Overviews are not checked.
- The audit checks one page's technical basics, with alt text and heading order as its accessibility checks.
