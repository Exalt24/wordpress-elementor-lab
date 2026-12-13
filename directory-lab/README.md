# Directory lab

A local WordPress business directory on the free Directorist plugin, with a paid featured listing sold through WooCommerce and one company pinned to the top of every search it matches.

![Search result for plumber: the pinned company first, the company that paid for a featured slot second with its Featured badge](docs/search-featured.png)

Every business, person, phone number and address in it is invented. Everything runs on loopback in Docker.

## What it does

The directory is a normal Directorist site: 35 invented listings in eight categories and three areas, a search page, category pages, an Add Listing page and a dashboard. Two things are added on top, in one must-use plugin (`mu-plugins/directory-lab.php`).

**The owner's company is pinned.** Lakeshore Home Services carries a `_dl_pinned` flag. A `posts_orderby` rule puts every pinned listing ahead of the order Directorist already chose, so the pinned company is first on the listings page, in a search it matches and on its category page, above featured listings and above newer ones. It is the oldest listing in the seed on purpose, so only the rule can put it first. A search it does not match, such as sourdough, does not show it.

**A featured slot is a WooCommerce product.** Directorist's own paid plans are a separate add-on, so the lab uses a plain WooCommerce product, "Featured listing, 30 days". The listing id travels with the cart line and the order line. When an order is paid (processing or completed) the listing gets Directorist's own `_featured` flag and an end time 30 days out. A cancel or refund after payment takes it back, and a daily job ends slots that have run out. A listing featured by hand has no end time, so the job leaves it alone.

Only the author of a published listing can put it in a cart. Another shop owner, a logged out visitor and a listing id that does not exist are all refused with a notice.

## Run it

```
python directory-lab/scripts/run_lab.py          build, check in a browser, write docs/run_checks.txt, remove everything
python directory-lab/scripts/run_lab.py --keep   leave it running on http://localhost:8120
```

Needs Docker, Python 3 and node with Playwright. The run installs WordPress 7, Directorist 8.13 and the current WooCommerce, seeds the data with `scripts/seed_directory.php`, then `scripts/live_check.cjs` drives a real Chromium. Local-only logins are in the seed and the script (`labadmin`, `bobs`, `lakeshore`); there is nothing to protect.

## What was measured

23 browser checks on the running site, all passing in a from-scratch run (full list: [docs/run_checks.txt](docs/run_checks.txt)):

| Check | Result |
|---|---|
| All listings page, owner company is the oldest listing | first on the page |
| Search for plumber (5 matches) and cleaning | owner company first in both |
| Category Plumbing (5 listings) | owner company first |
| Search for sourdough | owner company not shown |
| Bob's Plumbing before paying | last of five in the plumber search |
| Bank transfer order placed | on hold, listing not featured, still last |
| Order marked paid | featured, ends 30 days out, second after the owner company, Featured badge on the card |
| Another owner, a logged out visitor, a missing listing id | all refused at the cart |
| End time passed, daily job run | feature removed, last again |
| Refund after payment | feature removed |

The rules without WordPress are in `mu-plugins/directory-lab/logic.php` and tested in plain PHP: 37 checks in `tests/test_logic.php`, each on a good input and a hostile one (an id that tries to close the SQL, a table name with a semicolon, a refund before payment). `tests/mutation_check.py` breaks 25 guards one at a time and needs a test to go red each time; all 25 were caught.

```
php directory-lab/tests/test_logic.php
python directory-lab/tests/mutation_check.py
```

## Notes

- A real shop would use a payment gateway; the lab uses bank transfer and marks the order paid by hand, which is what a bank transfer shop does when the money arrives.
- The pinned order applies to Directorist listing and search queries (`post_type` `at_biz_dir`). A map view and a widget that builds its own query are outside what was checked.
- Directorist itself, WooCommerce and the theme come from wordpress.org at build time and are not kept in this repo.
