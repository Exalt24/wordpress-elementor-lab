# Elementor funnel with a 50/50 test

![The two landing page versions served at /free-design: version A on the left, version B on the right](docs/two-versions.png)

Five pages built in free Elementor for Tidewell, an invented kitchen and bathroom brand, exported as static files and served by Cloudflare Pages with a split test and a lead store behind them.

Live: https://tidewell-funnel.pages.dev (the split test is at [/free-design](https://tidewell-funnel.pages.dev/free-design))

## How a lead travels

1. `/free-design` is one address for two Elementor pages. `functions/free-design.js` picks a version with equal chance before any HTML is sent, holds it in a cookie for 30 days and counts the new visitor in D1.
2. UTM tags from the first page a visitor lands on are kept in a cookie, so the source survives a click from the home page to the form.
3. The form posts to `/api/lead`, which validates it, drops honeypot submissions and stores the lead in D1 with its version, source, medium and campaign, then sends the visitor to the thank-you page.
4. `python funnel-lab/scripts/report.py` prints visitors, leads and conversion rate per version, and names a winner only at p below 0.05 with at least 100 visitors on each.

## Checked

A scripted run on 2026-12-23 ([docs/scripted_run.txt](docs/scripted_run.txt)): five pages at 1280 and 390 pixels with no failed request, broken image or sideways scroll; 200 new visitors split 98 to 102; 20 returns held their version; 4 form submissions read back from D1 with the right version and campaign; a bad email and an unknown version refused. All of that traffic is the script's own, so it says nothing about which page converts better.

## Run it

```
python funnel-lab/scripts/setup.py                  # local WordPress, Elementor, photos, page shells
node funnel-lab/scripts/build_funnel.cjs ./shots    # builds and publishes the pages in the Elementor editor
python funnel-lab/scripts/export_site.py            # static copy into funnel-lab/site/
node --test funnel-lab/tests/funnel.test.js
python funnel-lab/tests/test_report.py
python funnel-lab/tests/mutation_check.py
```

To deploy, create a D1 database, put its id in `wrangler.toml`, apply `schema.sql` with `wrangler d1 execute --remote --file schema.sql`, then run `wrangler pages deploy` from `funnel-lab/`. `node funnel-lab/scripts/live_check.cjs ./shots` repeats the scripted run.

## Limits

- Free Elementor only. Elementor Pro, Gravity Forms, CartFlows, ConvertBox and Split Test For Elementor are not used: the form is an HTML widget and the split is the Pages function.
- No CRM, GA4 or Microsoft Clarity is connected. Leads stay in D1.
- There is no rate limit on the form, and a visitor without cookies counts again on each visit.
