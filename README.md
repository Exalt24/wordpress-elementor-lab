# WordPress and Elementor lab

![The Elementor editor holding the page, the published page, then the technical SEO audit failing three checks and passing all fifteen after the fix](docs/demo.gif)

Landing page built in the real Elementor editor on local WordPress, audited with a 15 check SEO script, and the same audit run on a stock OpenCart store that an extension then fixes.

[![tests](https://github.com/Exalt24/wordpress-elementor-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Exalt24/wordpress-elementor-lab/actions/workflows/ci.yml)

The audit found three things missing. A small must-use plugin fixes them, and a re-run passes. Everything runs locally in Docker. The page is a demo for an Amazon seller-audit service concept and says so in its footer.

The same audit then ran on a stock OpenCart 4 store (PHP) with a small sample catalogue. A fresh OpenCart scores 8, 10 and 10 of 15 on its home, category and product pages, and an extension plus a few settings take all three to 15 of 15. See [What the OpenCart store shows](docs/other-lab-results.md#what-the-opencart-store-shows).

A custom HubSpot CMS theme in [`hubspot-lab/`](hubspot-lab/README.md) is live as three published pages, built from 8 HubL modules and checked by 15 of 15 on the same SEO audit.

A WooCommerce shop in [`bullion-shop/`](bullion-shop/docs/bullion-shop.md) prices twelve invented gold and silver products live from a stand-in metals feed. One saved price reading instead of a feed call per product cut the shop page's server response from 1969 ms to 233 ms.

A WooCommerce shop in [`checkout-lab/`](checkout-lab/docs/checkout-lab.md) with a variable and a grouped product, flat rate and free shipping rules, a coupon and cash on delivery and bank transfer payments has seven orders placed through the Store API, each total checked against a rule table; a free shipping line set one step wrong turns one of eight checks red.

A WordPress site I own in [`security-lab/`](security-lab/docs/security-lab.md), on loopback only, was scanned before and after a fix. WPScan, sqlmap, nikto, wapiti and OWASP ZAP found the planted SQL injection, two cross site scripting flaws, an open XML-RPC and a password in a common list; 11 of 11 hand written probes passed before the fix and none did after. A second run planted nine signs of a compromise, found 9 of 9 and cleaned the site until WordPress core and plugin checksums verified again. The write-up is [security-assessment.md](security-lab/docs/security-assessment.md). I also used Burp Suite Community by hand on it, without its scanner, and the flaws are ones I wrote.

A two language WordPress site in [`multilingual-lab/`](multilingual-lab/docs/multilingual-lab.md) (Polylang, English and Portuguese) is checked by an hreflang audit script. The audit found that Polylang adds no `x-default` alternate on inner pages, a small must-use plugin fixes it, and the Screaming Frog Hreflang report went from four pages missing `x-default` to none.

A three page sample site in [`wix-lab/`](wix-lab/README.md) was built in the Wix editor on the free plan and published at https://danielalexiscruzpr.wixsite.com/refill-corner: a home page with a campaign sign up form, an outlets page with a call button per outlet and a pricing page with three plans, each with its own page title and description. I loaded it at 1280 and 390 wide, ran this repo's SEO audit on the live pages (12 to 13 of 15) and submitted the form once, which showed up in the Wix dashboard. It is a sample on the free plan with invented content, a Wix banner and no client.

## What is in it

| Part | What it does |
|---|---|
| `docker-compose.yml`, `scripts/setup.sh` | WordPress 6 and MariaDB in Docker, WP-CLI install, the free Elementor plugin (`setup.sh` installs the current version) and the Hello Elementor theme |
| `scripts/build_page.cjs` | Opens the Elementor editor in a headless browser and builds the page with the editor's own command API (`$e.run('document/elements/create')`), then saves with the editor's publish command. Five sections: hero, three audit cards, how it works, request, footer note. Free widgets only |
| `elementor/`, `scripts/elementor_draft.py`, `scripts/manifest_to_elementor.py`, `wp/mu-plugins/elementor-draft-route.php` | A layout manifest of design token names becomes Elementor's element tree, is saved as a draft through a small REST route and read back in the real editor: [docs/elementor-manifest.md](docs/elementor-manifest.md) |
| `scripts/seo_audit.py` | A 15-check technical SEO audit: status and redirects, title and meta description length, one h1, heading order, image alt text, canonical, language, viewport, Open Graph, valid JSON-LD, broken links, response time, page weight. Standard library only |
| `wp/mu-plugins/seo-basics.php` | The fix for what the audit found: meta description from the page excerpt, Open Graph tags and a Service JSON-LD block |
| `tests/test_seo_audit.py` | Ten offline tests: a clean page passes everything, eight pages with exactly one defect each fail exactly that check, and a relative link is checked against the page's `<base href>` (the OpenCart crawl showed the audit was getting that wrong) |
| `scripts/keyword_research.py` | Keyword and topic research from Google, Bing and DuckDuckGo autocomplete (no key): expands seeds with question and modifier words, scores by source agreement and position, groups the keywords into pages and writes a content map with internal links and title and meta drafts |
| `scripts/ai_visibility.py` | Asks a model a list of questions several times and counts how often named organisations appear in the answers, with a 95 percent Wilson interval. Runs on a local Ollama model, any OpenAI compatible endpoint or the Perplexity Sonar API, whose answers come with the pages they cite, so the report also lists the sites cited most |
| `tests/test_keyword_research.py`, `tests/test_ai_visibility.py`, `tests/mutation_check.py` | 37 and 36 offline checks, and a script that breaks the guards one at a time (Python and PHP) and needs a test to go red each time; the 21 visibility script breaks were all caught on 2026-12-11 (the rest were not rerun). CI runs all of them |
| `opencart/` | A stock OpenCart 4.1 store in Docker (PHP 8.2, MariaDB) with a six product sample catalogue, and the fix as an OpenCart extension, `opencart/extension/seolab/`, wired in with six events so no core file is edited: canonical links, meta descriptions, Open Graph, JSON-LD, a home page `h1`, heading order, a title length rule and an XML sitemap. `opencart/scripts/run_lab.sh` builds the store, audits it, applies the fix, audits again and writes `docs/opencart_before.txt`, `docs/opencart_after.txt` and `docs/opencart_checks.txt` |
| `opencart/tests/test_markup.php` | 29 offline PHP checks on the markup builders, each on a good input and a hostile or empty one (a product name that tries to close the JSON-LD script tag, a sitemap address with an ampersand, an out of stock product). CI runs them on Linux with the runner's PHP |
| `bullion-shop/` | A local WooCommerce shop in Docker with twelve invented gold and silver products priced live from a stand-in metals feed, with a cached price reading, Product and Offer markup, a Merchant Center feed and hardening. Every number: [bullion-shop/docs/bullion-shop.md](bullion-shop/docs/bullion-shop.md) |
| `moodle-lab/` | A local Moodle 5.0 LMS in Docker with a course, a teacher and a student made through its web service API, and five Tier 1 support tickets reproduced, diagnosed, fixed and checked as the student: [moodle-lab/docs/moodle-support-cases.md](moodle-lab/docs/moodle-support-cases.md) |
| `hubspot-lab/` | A custom HubSpot CMS theme written in HubL: 3 page templates, 3 global partials and 8 modules with fields, uploaded with the HubSpot CLI and published as 3 live pages (landing page with a form, home, a services list read from HubDB). 15 of 15 on the SEO audit, 0 axe violations, 10 of 10 deliberate breaks caught by `hubspot-lab/tests/test_theme.py`. A HubSpot workflow, "Book an assessment follow-up", is on in the portal (form trigger, Lead Status, call task, email, one day delay, branch) and was run once by manual enrolment: [hubspot-lab/README.md](hubspot-lab/README.md#the-follow-up-workflow) |
| `checkout-lab/` | A local WooCommerce shop (variable and grouped products, a flat rate and a free shipping line, a coupon, cash on delivery and bank transfer) and `scripts/checkout_check.py`, which places seven orders through the Store API and checks every total against a rule table; 13 deliberate breaks, all caught: [checkout-lab/docs/checkout-lab.md](checkout-lab/docs/checkout-lab.md) |
| `marketing-lab/` | Ad copy, email subject lines and banner text for the checkout lab's shop, a script that checks them against channel limits and the shop's prices, and three social media graphics drawn from the same words after a palette contrast check; 19 deliberate breaks, all caught: [marketing-lab/docs/marketing-lab.md](marketing-lab/docs/marketing-lab.md) |
| `hosting-lab/` | Two name servers for an invented domain and WordPress behind Caddy on HTTPS: a DNS rules check (SPF, DKIM, DMARC, MX, CNAME), an old against new name server comparison that names every record that differs, and a certificate and redirect check; 26 deliberate breaks, all caught: [hosting-lab/docs/hosting-lab.md](hosting-lab/docs/hosting-lab.md) |
| `multilingual-lab/` | A two language WordPress site on the free Polylang plugin, `scripts/hreflang_audit.py` (10 checks including every alternate's return link), a must-use plugin that adds the missing `x-default`, 11 offline cases and 11 deliberate breaks, and Screaming Frog Hreflang exports before and after: [multilingual-lab/docs/multilingual-lab.md](multilingual-lab/docs/multilingual-lab.md) |
| `security-lab/` | A penetration test, a fix and a compromise clean-up on a WordPress I own, loopback only: a small plugin with five planted flaws, an old Contact Form 7, WPScan, sqlmap, nikto and wapiti from Kali, OWASP ZAP and 11 hand written probes, then nine planted signs of a compromise found with core and plugin checksum checks and cleaned up; 110 deliberate breaks, all caught. Burp Suite Community used by hand, no scanner: [security-lab/docs/security-lab.md](security-lab/docs/security-lab.md) |
| `genesis-lab/` | DEV and PROD WordPress, a safe sync, a case study plugin with a jQuery AJAX filter, two child themes, a PSD page: [genesis-lab/README.md](genesis-lab/README.md) |
| `maintenance-lab/` | MainWP Dashboard and two managed WordPress sites in Docker: verified backups, updates through MainWP with a rollback, and a monitor with a log: [maintenance-lab/README.md](maintenance-lab/README.md) |
| `docs/launched-site.md` | A public six page WordPress.com site on the free plan, built in the block editor from the keyword research content map: https://emergencycaretrainingguidesample.wordpress.com/ . Audited with the same 15 checks, then a design pass against three medical education sites with before and after screenshots, and `scripts/contrast_check.cjs` for computed contrast, tap size and overflow |
| `docs/qa-defect-report.md` | A QA defect report from testing the launched site and a second sample site at 1280 and 390 pixels wide: 9 reproduced defects with steps, expected and actual results, cropped screenshots and a suggested fix each, then what was found clean |

## What the audit found

The first run on the freshly built page scored **12 of 15**. It was missing the meta description, the Open Graph tags and any structured data. After the mu-plugin and a page excerpt it scores **15 of 15**. Both outputs are kept in `docs/seo_before.txt` and `docs/seo_after.txt`. The setup script mounts the mu-plugin and sets the excerpt from the start, so a fresh run gives 15 of 15; to see the 12 of 15 again, remove the `wp/mu-plugins` mount from `docker-compose.yml` and the excerpt step from `scripts/setup.sh` first.

![The page at 390 px wide, with the cards stacked](docs/page-phone.png)

## More results

The OpenCart store, the bullion shop, the maintenance lab, the manifest builder, the HubSpot lab's live pages and checks, the Moodle lab, the keyword and AI answer scripts and the launched WordPress.com site each have their results in [docs/other-lab-results.md](docs/other-lab-results.md).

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
- The keyword suggestions are not search volumes, because no keyless source gives volumes. The sample AI answer check asked a local model, which does not browse. The Perplexity engine was written from Perplexity's API pages and tested against a stand-in server, with no Perplexity key, so no real Perplexity answer is here. ChatGPT and Google AI Overviews are not checked.
- The audit checks one page's technical basics, with alt text and heading order as its accessibility checks.
