# Proxy lab

One public address in front of two servers: a Cloudflare Worker sends `/blog` and everything under it to WordPress and every other path to a main site, and a checker crawls the result the way a technical SEO review would.

It runs on one machine. The Worker runs in Cloudflare's local Worker runtime (workerd, started with `wrangler dev`) on `https://localhost:8787` with a self signed certificate. WordPress 7 and MariaDB run in Docker as the first origin. The second origin is a small nginx page that stands in for a hosted site builder; nothing here touches a registrar, a real domain or a paid host, and the Worker was not deployed to workers.dev.

## What is set up

| Part | What it does |
|---|---|
| `worker/src/route.js` | The routing rule (`/blog` and `/blog/...` to WordPress, `/blogger` and `/blog-archive` to the main site), the headers the origins see (`x-forwarded-proto`, `x-forwarded-host`, the client address in `x-forwarded-for`, no client `Host`), redirects not followed inside the Worker, and a rewrite of any `Location` that names an origin address onto the public address |
| `docker-compose.yml`, `apache/blog-alias.conf` | WordPress answering under `/blog` as a subdirectory install, `WP_HOME` and `WP_SITEURL` set in `wp-config.php` to the public address, `FORCE_SSL_ADMIN` on, the forwarded protocol and host read in `wp-config.php`, pretty permalinks written by WP-CLI |
| `scripts/proxy_check.py` | Follows every redirect by hand over 12 paths and names a loop, a hop onto an origin address, a wrong status, the wrong origin answering, an origin address in a link or asset, plain `http` content on an `https` page and a canonical on another host |
| `scripts/content_audit.py`, `scripts/seed_content.php` | Reads the WordPress sitemap through the public address, loads every post and fetches each image and link it carries once. The seed makes 300 posts with an uploaded image each and plants what a migration leaves behind: six posts whose image still names the old origin address and two whose image file is missing |
| `scripts/run_lab.py` | Builds all of it from nothing, runs the checks once correct and once per deliberate fault, writes `docs/run_*.txt` and `docs/content_*.txt`, and tears everything down |

## Results (own runs, 2026-12-13)

| Run | Result |
|---|---|
| Configured correctly (`docs/run_correct.txt`) | 12 paths, 0 problems: the blog, a post, the login page, the admin redirect, the sitemap, a 404 on each origin, `/blogger` on the main site and `/blog` redirected to `/blog/` |
| WordPress is not told the public scheme (`docs/run_no_forwarded_proto.txt`) | 6 problems: 17 to 19 plain `http` references on each blog page, and a redirect loop on `wp-login.php`, `wp-admin/` and the sitemap |
| WordPress is not told the public host (`docs/run_no_forwarded_host.txt`) | 9 problems: a redirect loop on `/blog/` and every post, each hop on `127.0.0.1:8787` instead of `localhost:8787` |
| `WP_HOME` points at the origin (`docs/run_home_on_origin.txt`) | 12 problems: redirects to `https://localhost:8090`, the origin port, which only speaks plain `http`, so the handshake fails |
| The same, with the Worker's `Location` rewrite off (`docs/run_home_on_origin_no_location_rewrite.txt`) | 14 problems: redirects onto `http://127.0.0.1:8090`, the origin address in the page, 56 plain `http` references |
| Content after seeding (`docs/content_audit_before.txt`) | 303 pages crawled, 603 targets fetched, 14 problems: the six old address images, each named twice (an origin address and plain `http`), and the two missing images |
| After `wp search-replace http://127.0.0.1:8090/blog https://localhost:8787/blog --all-tables` (`docs/content_fix.txt`, `docs/content_audit_after.txt`) | 12 replacements, 2 problems left: the two missing images, named with their post |

The stock WordPress Docker image already reads `X-Forwarded-Proto`, so the scheme fault is made by unsetting `HTTPS` in `wp-config.php`, the way a host that ignores the header behaves. The redirect loop is the real mechanism: `FORCE_SSL_ADMIN` sends the request to `https`, the Worker reaches the origin over `http` with the header ignored, and WordPress sends it to `https` again.

## Tests

`worker/test/route.test.js` (9 tests, a fake fetch for each origin), `tests/test_proxy_check.py` (17) and `tests/test_content_audit.py` (9) run offline. `tests/mutation_check.py` breaks 26 rules in the Worker, the checker and the crawler one at a time and needs a test to go red each time; 26 of 26 were caught on 2026-12-13 (one guard that no input could reach was deleted after the first run left it standing).

## Run it

```bash
python proxy-lab/scripts/run_lab.py
node --test proxy-lab/worker/test/route.test.js
python proxy-lab/tests/test_proxy_check.py
python proxy-lab/tests/test_content_audit.py
python proxy-lab/tests/mutation_check.py
```

`run_lab.py` needs Docker, Node and Python 3, installs `wrangler` into `worker/node_modules` and takes a few minutes; `--keep` leaves the stack and the Worker running on `https://localhost:8787`. The admin login is `admin` / `admin-local-only`.

## Limits

The main site is a stand-in, so no hosted site builder is shown here, and WordPress is not on a managed host: no caching layer, SFTP or SSH access of one, and no custom domain or real certificate. Both origins and the Worker share one machine, so the latency and caching of a real edge are not measured. The scheme fault is simulated as described above. Only GET requests are crawled.
