# Multilingual lab

A local WordPress site in two languages (English and Portuguese) on the free Polylang plugin, an hreflang audit script, and a Screaming Frog crawl of the same site. Everything runs in Docker on one machine; the pages are four short invented ones (a home page and an about page in each language).

## What it shows

Polylang writes `hreflang` alternates for a translated page, so the first audit passed nine of ten checks. The one failure was real: Polylang adds an `x-default` alternate only on the front page and only when the default language is shown in the address, so the about pages and the Portuguese home page had none. Search engines use `x-default` to pick the page for a visitor whose language is not on the list.

`mu-plugins/hreflang-xdefault.php` adds it on every translated page through Polylang's `pll_rel_hreflang_attributes` filter, pointing at the default language version of that page. The audit then passes ten of ten on all four pages, and Screaming Frog's hreflang report went from four pages missing `x-default` to none.

| Run | Before the plugin | After the plugin |
|---|---|---|
| `hreflang_audit.py`, home page | 9 of 10 (no x-default) | 10 of 10 |
| `hreflang_audit.py`, all four pages | 9 of 10 on each | 10 of 10 on each |
| Screaming Frog, Hreflang, Missing X-Default | 4 pages | 0 pages |
| Screaming Frog, Missing Return Links, Missing Self Reference, Non-200 Hreflang URLs | 0 | 0 |

The raw outputs are `docs/hreflang_before.txt`, `docs/hreflang_after.txt` and the CSV exports in `docs/screaming-frog/`.

## The audit script

`scripts/hreflang_audit.py` (standard library only) reads one page, then fetches every alternate it names. Ten checks: at least two language alternates, well formed language tags, no tag declared twice, absolute addresses, the page lists itself, an `x-default` exists, the page's own `<html lang>` matches its self reference, the canonical is the self reference address, every alternate answers 200, and every alternate links back (a set with a missing return link is ignored by search engines).

`tests/test_hreflang_audit.py` runs eleven cases offline, one clean pair and ten defective pairs, each expected to fail exactly the checks it should. `tests/mutation_check.py` breaks the script eleven ways, one check at a time, and every break turns a test red.

## Screaming Frog

The Screaming Frog SEO Spider (the free version, no licence, run headless from its command line) crawled this site in list mode and exported its Hreflang tab and four filters of it. The same crawler read the live sample site from `roofing-site-lab` (34 HTML pages): no missing page titles, meta descriptions, h1 headings, image alt text or canonical tags, no 4xx responses and no noindex pages.

## Run it

```bash
bash multilingual-lab/scripts/setup.sh
python multilingual-lab/scripts/hreflang_audit.py http://localhost:8093/
python multilingual-lab/tests/test_hreflang_audit.py
python multilingual-lab/tests/mutation_check.py
```

## Limits

Four invented pages on a local site, two languages, one translation plugin. Polylang's free edition links translations by hand here (`pll_save_post_translations`), and automatic translation, translated product catalogues and per-language SEO titles are not built. The audit reads what the server sends, not what Google indexes, and nothing here measures rankings or traffic. The Screaming Frog free version stops at 500 URLs and has no scheduled crawls or JavaScript rendering.
