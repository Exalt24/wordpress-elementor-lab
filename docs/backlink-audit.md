# Backlink audit

`scripts/backlink_audit.py` reads a links export saved as CSV (Search Console, Ahrefs, Semrush or Moz; the column names are matched by alias) and says what a person should look at first. It reads the file it is given and calls no service.

```
python scripts/backlink_audit.py links.csv --brand "Harbour Lane Painting,Harbour Lane" --keywords "house painter,exterior painting" \
    --previous last_month.csv --pages pages.txt
```

What it reports:

- links, referring domains (a registrable domain, so `a.b.example.co.uk` counts as `example.co.uk`) and how many links are followed (`nofollow`, `sponsored` and `ugc` are not);
- the anchor texts split into brand, bare address, generic, keyword match and other;
- one domain holding a large share of the links (a footer or sitewide link), one page holding most of them, a mostly nofollow profile, keyword anchors over a share, no brand anchor at all;
- which common home service directories (Yelp, BBB, Angi, HomeAdvisor, Thumbtack, Nextdoor, Facebook, Yellow Pages, MapQuest, Houzz) have no link;
- given a pages list, the pages with no backlink; given the previous export, the domains that are new and the ones that were lost.

The thresholds are rules of thumb for a person to review. They are not Google rules, so the report says `REVIEW`, never "penalty". The exit code is 1 when there is a `REVIEW` line.

## Sample run

The sample is an invented painting company with invented linking sites (`tests/fixtures/backlinks_sample.csv`, a previous export and a page list beside it). Output kept in [backlink_audit_sample.txt](backlink_audit_sample.txt):

```
links: 26   referring domains: 13   followed: 19
anchors: bare address 1, brand 8, generic 2, keyword 15
top domains: shoreline-realty.example (12), homeblog-weekly.example (2), painting-directory.example (2), angi.com (1), bbb.org (1)
since the previous export: 11 new domains, 1 lost

fix first:
  [REVIEW] shoreline-realty.example holds 12 of 26 links (46%), a sitewide or footer link is likely
  [REVIEW] 22 of 26 links point at https://harbourlane-painting.example, the inner pages earn almost nothing
  [REVIEW] 15 of 26 anchors match a target keyword (57%), read them for an unnatural pattern
  [TODO] no link from homeadvisor.com, thumbtack.com, yellowpages.com, mapquest.com, houzz.com
  [TODO] 2 listed page(s) have no backlink at all, for example https://harbourlane-painting.example/services/interior-painting/
  [REVIEW] 1 domain(s) linked before and no longer do: old-directory-closed.example
```

## How it was checked

`tests/test_backlink_audit.py` builds a clean profile that gives no line to review, then adds one defect at a time and expects exactly that line. `tests/mutation_backlink_audit.py` breaks one guard of the script at a time and needs the test to go red each time. CI runs both.

## Limits

- It audits an export, not the web: no link is fetched, no domain is scored and there is no spam or toxicity score, because that needs a paid index.
- The sample is invented. No client site, ranking or traffic is behind it.
- Link quality (is the linking site real, is the link earned) stays a human read. The audit finds the patterns to read first.
