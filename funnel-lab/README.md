# Elementor funnel with a 50/50 test

![The two landing page versions served at /free-design: version A on the left, version B on the right](docs/two-versions.png)

Five pages built in free Elementor for Tidewell, an invented kitchen and bathroom brand, exported as static files and served by Cloudflare Pages with a split test, a lead store, GA4 and Microsoft Clarity behind them.

Live: https://tidewell-funnel.pages.dev (the split test is at [/free-design](https://tidewell-funnel.pages.dev/free-design))

A second Elementor site from this repo, the Crumb and Co bakery page from [lovable-lab](https://github.com/Exalt24/wordpress-elementor-lab/blob/main/lovable-lab/README.md): https://crumb-and-co-bakery.pages.dev

## How a lead travels

1. `/free-design` is one address for two Elementor pages. `functions/free-design.js` picks a version with equal chance before any HTML is sent, holds it in a cookie for 30 days and counts the new visitor in D1.
2. UTM tags from the first page a visitor lands on are kept in a cookie, so the source survives a click from the home page to the form.
3. The form posts to `/api/lead`, which validates it, drops honeypot submissions and stores the lead in D1 with its version, source, medium and campaign, then sends the visitor to `/thank-you/?v=a` or `?v=b`.
4. `static/track.js` sends the version to GA4 (user property `page_variant`, events `variant_view` and `generate_lead`) and to Clarity (custom tag `page_variant`).
5. `python funnel-lab/scripts/report.py` prints visitors, leads and conversion rate per version, and names a winner only at p below 0.05 with at least 100 visitors on each.

## The WordPress plugins

The same two landing pages also run under Split Test For Elementor (free), with the thank-you page as the conversion, and a CartFlows checkout with WooCommerce takes a paid design visit at €45, payable at the visit.

![Split Test For Elementor statistics: version A 24 views and 6 conversions, version B 16 views and 4](docs/split-test-statistics.png)

![The CartFlows checkout step for the design visit](docs/cartflows-checkout.png)

## Gravity Forms

The same lead form is also built in Gravity Forms 3.3.0: version and UTM source, medium and campaign in hidden fields filled from the address, a kitchen or bathroom question shown by conditional logic, and an email notification to the site owner. It ran on a temporary 7-day demo site from GravityKit, a Gravity Forms certified developer, not on the live funnel. The export is [gravity-form.json](gravity-form.json) and the four test entries are [docs/gravity_entries.csv](docs/gravity_entries.csv).

![One Gravity Forms entry with its test version and UTM source](docs/gravity-entry.png)

## Checked

All traffic on 2026-12-23 was scripted and tagged `scripted_test`, so none of it says which page converts better.

- Live funnel ([docs/scripted_run.txt](docs/scripted_run.txt)): five pages at 1280 and 390 pixels with no failed request, broken image or sideways scroll; 200 new visitors split between the versions; 20 returns held their version; form submissions read back from D1 with the right version and campaign; a bad email and an unknown version refused.
- GA4 Realtime report after 16 visits and 6 submissions: 16 `variant_view`, 7 `generate_lead`, 8 users on version a and 8 on version b.
- Clarity live recordings listed the same visits, landing page and `/thank-you/?v=` entries included.
- Split Test For Elementor: its statistics screen matched the 40 scripted visitors and 10 conversions.
- Gravity Forms: 4 entries from `gravity_demo_run.cjs` read back with the right version and source, and each room choice showed only its own questions. Each entry notes that WordPress passed the notification to the sending server; no email reached the inbox from the demo site.
- CartFlows: scripted orders read back from WooCommerce as processing, €45.00, cash on delivery, with the flow and checkout step ids.

## Run it

```
python funnel-lab/scripts/setup.py --shop           # local WordPress, Elementor, pages, WooCommerce, CartFlows, the split test plugin
node funnel-lab/scripts/build_funnel.cjs ./shots    # builds and publishes the pages in the Elementor editor
python funnel-lab/scripts/export_site.py            # static copy into funnel-lab/site/
node funnel-lab/scripts/split_plugin_run.cjs ./shots
node funnel-lab/scripts/cartflows_order.cjs ./shots
node --test funnel-lab/tests/funnel.test.js
python funnel-lab/tests/test_report.py
python funnel-lab/tests/mutation_check.py
```

To deploy, create a D1 database, put its id in `wrangler.toml`, apply `schema.sql` with `wrangler d1 execute --remote --file schema.sql`, then run `wrangler pages deploy` from `funnel-lab/`. `live_check.cjs` repeats the scripted run and `analytics_run.cjs` sends visits GA4 and Clarity will count.

## Limits

- Elementor Pro and ConvertBox are paid and not used. Elementor's pricing page shows no free trial, only a 30-day money-back guarantee on annual plans.
- The live funnel's form is an HTML widget, since Gravity Forms needs a licence on a site of your own.
- No CRM is connected, and leads stay in D1. On the Bitrix24 free plan the inbound webhook, local apps and CRM forms answer "Not available on your current plan" or ask for a paid plan.
- The live split is the Pages function. The plugin and the CartFlows checkout need a running WordPress, so they are on the local copy only.
- GA4 and Clarity load without a consent banner; a site with real European visitors needs one.
- There is no rate limit on the form, and a visitor without cookies counts again on each visit.
