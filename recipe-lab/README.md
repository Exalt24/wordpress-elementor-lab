# Recipe lab

A food blog redesign done the way a client job runs: a live site with 408 recipe posts on GeneratePress, a backup that is restored to prove it, a staging copy where the redesign and the updates go first, a checker that proves nothing the owner said must not change did change, and a launch that only happens when staging passes.

It all runs on one machine in Docker. The recipes, photos and the ad script are invented stand-ins; no recipe plugin, no ad network and no real site is involved.

## What is set up

| Part | What it does |
|---|---|
| `docker-compose.yml` | The live site (`http://localhost:8110`) and its staging copy (`http://localhost:8111`) on one MariaDB with two databases. Plugins and themes are separate per site, so an update on staging cannot touch live; the uploads folder is shared, where a real host copies it |
| `scripts/seed_content.php` | 8 categories and 408 recipe posts with a recipe card in the body, recipe data for the structured data, a generated photo per category, a menu of the categories and the permalink structure `/%postname%/` |
| `themes/recipe-child/` | A GeneratePress child theme: colours, a system font stack, footer line, and the custom code a food blog's child theme tends to carry (an ad script in the head and an ad slot after the second paragraph of every recipe, both stand-ins loaded from the theme) |
| `mu-plugins/recipe-home.php` | The new homepage: recipes shown by category, four newest per category, an ad slot between every two sections. One option, `recipe_home_layout`, switches it on, so the code is on live and staging and only the option decides; the launch flips it |
| `mu-plugins/recipe-schema.php` | Recipe structured data on every post. It lives in a plugin so a theme switch cannot lose it |
| `mu-plugins/staging-noindex.php` | `X-Robots-Tag: noindex, nofollow` on the staging copy only |
| `scripts/run_lab.py` | `up`, `install`, `backup`, `staging`, `updates`, `check`, `compare`, `faults`, `launch`, `down`, or `all` |
| `scripts/redesign_check.py` | Reads the public sitemap and compares post addresses with the other site, checks the homepage (category sections, recipes per section, links that must be real posts, ad slots, mobile menu button), a sample of posts (ad script and slot, recipe card, valid Recipe data, canonical) and speed signals from the HTML |

## Results (own run, 2026-12-13)

| Step | Result |
|---|---|
| Backup (`docs/backup.txt`) | the live database dumped, loaded into a scratch database and counted: 408 published posts in the dump, 408 on live |
| Staging copy and updates (`docs/updates.txt`) | the database cloned with addresses rewritten, the same theme and plugin versions installed, then the one pending plugin update (Classic Editor 1.6.2 to 1.7.0) applied on staging first |
| Live before, staging after (`docs/run_checks.txt`) | 408 post addresses on both and the same; homepage 8 category sections with 4 recipes each; 0 problems on either site |
| Launch (`docs/run_launch.txt`) | staging passed, backup taken and restored, the plugin updated on live, the option flipped, the same checks run on live against staging: 0 problems; the launch step undoes the option itself when live fails |
| Keep or switch (`docs/theme_compare.txt`) | the same checks with Kadence active and none of the child theme's code: addresses, recipe cards and Recipe data survive, the ad script and the recipe ad slots are gone on every sampled post and Kadence loads one more render blocking stylesheet than the limit of 3. Switching needs that code moved into a plugin first |
| Four deliberate faults on staging (`docs/faults.txt`) | a changed permalink structure, one edited slug, one post's recipe data deleted and the homepage switched back to the latest posts layout: each named by the checker, then undone |

The speed checks are static signals read from the served HTML (page size, render blocking files, pictures without a size, loading hints on the first picture, time to first byte). They are not a Lighthouse run; the bullion shop and the HubSpot lab in this repo hold the Lighthouse numbers.

## Tests

`tests/test_redesign_check.py` (29 offline cases: a clean page passes, each defective page fails exactly the check built to fail it) and `tests/mutation_check.py`, which takes every rule in the checker out one at a time and needs a test to go red each time (50 of 50 caught on 2026-12-13).

## Run it

```bash
python recipe-lab/scripts/run_lab.py all
python recipe-lab/tests/test_redesign_check.py
python recipe-lab/tests/mutation_check.py
```

`all` needs Docker and Python 3, takes about twenty minutes (the local WordPress answers in about two seconds a page) and ends with `docker compose down -v`; `--keep` leaves both sites running. Login on both: `admin` / `admin-local-only`.

## Limits

The Feast Plugin is a paid product and is not here, so the homepage is built as a theme independent plugin on GeneratePress and a child theme; its recipe index, category pages and Modern Homepage are not shown. The ad script is a stand-in that only marks each slot as filled, so nothing here runs against Mediavine or any ad network. The staging copy shares the uploads folder and one database server with live, where a managed host gives each its own. Backups restore into a scratch database on the same server, not onto a second machine.
