# news-lab

![The Team news page after the feed fix: four team stories, the promotion banner above and below them](docs/team-news.png)

*The Team news page on site 1 after the feed fix: only team stories, and the shared promotion banner (already switched to its second artwork) at the top and the end of the page.*

Five WordPress sites and one stand-in publisher in Docker, built for two jobs a content manager of several sites does: keep an automated news feed on topic, and run one promotion across all five sites with the results told apart by site and placement.

It is a separate compose project, in the same pattern as `maintenance-lab/` (one MariaDB, WordPress 6 on Apache, WP-CLI as a tools profile). `site-1` (port 8191) runs the free WP RSS Aggregator plugin and a Team news page. All five sites (8191 to 8195) run the free Advanced Ads plugin. The publisher (`stub/stub_server.py`, port 8200) is written for the lab: a mixed local feed, a banner file and the brand's quote request page. No real publisher, no real advertiser and no real traffic is involved.

## The news feed

A local publisher covers an aviation team, but its feed also carries real estate listings and high school sports. The first import stores all of it and the Team news page shows all of it. `python scripts/newslab.py feed-fix` then does what a person would do, in order:

1. **Find how they got through.** The free WP RSS Aggregator has no keyword filter (that is a paid add-on), so nothing was stopping them.
2. **Stop them at the next import.** `mu-plugins/lab-team-filter.php` uses the importer's own `wpra.importer.item.filter` hook (found by reading the plugin's source) and drops an item before it is stored unless its title or excerpt mentions a keyword kept in one option.
3. **Clean up what is already stored.** The same rule, run over the stored items, deleted the four unrelated ones.
4. **Check the next import.** The publisher then adds a second batch (one new team story, one real estate story and one school sports story). Only the team story was stored, and the Team news page shows it and none of the unrelated ones.

The recorded output is [docs/live-run.txt](docs/live-run.txt): 7 stored items before, 4 removed, then 4 after the next import with none off topic.

## One promotion across five sites

`python scripts/newslab.py promo` puts the promotion on every site: two placements each (top of the post and end of the post), one Advanced Ads ad per placement. Every ad shows the same banner file from one address on the publisher, so the artwork is replaced in one place. Every ad links to the brand's quote page with the site and the placement carried in standard tracking fields (`utm_source=site-2`, `utm_medium=banner`, `utm_campaign=winter-promo`, `utm_content=top-of-post`). After the artwork was changed once at the publisher, all five sites served the new image from the same address (`distinct_banner_urls: 1`, artwork now `v2`).

`python scripts/newslab.py traffic` has visitors follow the banner links read from each site's own page (so a missing or mis-tagged placement stops the run) and send inquiries; `python scripts/newslab.py report` ranks the inquiries by site and placement from the quote page's log. In the recorded run `site-2`, top of post brought 9 of 25 inquiries and `site-4` brought 1, and an inquiry with no tracking is counted apart instead of being ranked.

## What is in it

| Part | What it does |
|---|---|
| `docker-compose.yml`, `scripts/init-databases.sql` | One MariaDB, five WordPress sites, the stand-in publisher and a WP-CLI container per site |
| `scripts/newslab.py` | `setup`, `feed-fix`, `promo`, `traffic`, `report` and `down`; the decisions at the top (tracking links, ranking, the report) have no Docker in them |
| `mu-plugins/lab-team-filter.php` | The importer filter and the clean-up of stored items |
| `mu-plugins/lab-announce.php` | Creates or updates the ad and its placement on a site, so a second run changes nothing |
| `mu-plugins/lab-allow-local-feeds.php` | Lets the sites fetch from the lab's publisher (WordPress refuses a private address by default) |
| `stub/stub_server.py` | The publisher, the banner and the quote page |
| `tests/` | Offline tests and a script that breaks the rules one at a time |

## What the tests catch

`python -m pytest tests` runs 31 offline tests: the tracking links, the ranking (order, ties, untagged inquiries), the report, the topic rule, the publisher (feeds, batches, banner versions, the quote log, reset) and the PHP filter run in the same PHP image the sites use. `python tests/mutation_check.py` breaks one rule at a time in the Python, the PHP and the publisher, and needs a test to go red each time; the recorded run is [docs/mutation-run.txt](docs/mutation-run.txt).

## Run it

```
python scripts/newslab.py setup      # about three minutes; sites are at http://localhost:8191 to 8195
python scripts/newslab.py feed-fix
python scripts/newslab.py promo
python scripts/newslab.py traffic
python scripts/newslab.py report
python scripts/newslab.py down
```

## What it is not

Local containers and a stand-in publisher: no hosting dashboard (Bluehost or any other), no Elementor or tagDiv theme in this folder, no paid WP RSS Aggregator add-on and no Advanced Ads add-on, and no ad network or affiliate offer. The tracking is a UTM convention read from the quote page's own log, not Google Analytics. The traffic is a script following links, so the ranking shows the method and not any real audience.
