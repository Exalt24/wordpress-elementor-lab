# Security lab

A penetration test, a fix and a compromise clean-up, all run on a WordPress that I own and that listens on this machine only. The target is a small plugin I wrote with deliberate flaws, an old release of a real plugin and a default WordPress, so every tool had something to find and every finding can be checked against a fix. Nothing here touches a third party's site.

## Limits

- Own lab. The only reachable target is `127.0.0.1:8097` and the Docker service named `wordpress`; `scripts/scope_guard.py` refuses any other host before a socket opens, and the tool containers run inside the lab's own Docker network.
- A sample site with invented users and items. It is not a real engagement, there was no client, no scope letter and no real data.
- The flaws are ones I wrote, so the tools found what I put there. This is practice of the method and of the report, not research into new vulnerabilities, and no CVE is claimed.
- WPScan ran without an API token, so it listed no known vulnerabilities for any plugin or theme (see the table below). Its output is enumeration only: versions, users, exposed files and a password attempt.
- Burp Suite Community (v2026.11.3) was used by hand on 2026-12-09, and only by hand: its browser proxied through port 8080 to the lab, the HTTP history listed the session's requests, Repeater changed a search value (`q=hello` to `q=burptest`) and replayed the guestbook post, Decoder reversed a URL encoded string and Comparer set two responses side by side. Its scanner is Pro only and Intruder was not used. OWASP ZAP (baseline and active scan) did the scanning, and `scripts/attack_checks.py` sends the hand written requests.
- The planted malware files are inert stand-ins: they carry the text a scanner looks for but sit behind `if (defined('LAB_PLANTED_ACTIVE'))`, which nothing defines, so no planted code can run.

## What is set up

| Part | What it is |
|---|---|
| `docker-compose.yml` | WordPress 7 on Apache and MariaDB 11, published on `127.0.0.1:8097` only. `LAB_PLUGIN` (or `security-lab/.env`) chooses the folder mounted as the `lab-demo` plugin |
| `plugin-vulnerable/lab-demo/` | A small item directory with five deliberate flaws: an SQL injection in the item route, a reflected XSS in the search page, a stored XSS and a missing nonce in the guestbook, an `admin-ajax` route that writes any option for anyone, and a REST route that lists users with no permission check |
| `plugin-fixed/lab-demo/` | The same plugin repaired: prepared statements, escaping on output, sanitising on input, a nonce and a capability check on every write, an allowlist for the setting key, a permission callback, plus hardening for XML-RPC, user listing, login lockout, login messages and four response headers |
| Contact Form 7 5.8 | An old release of a real wordpress.org plugin, installed from the official download and never edited, so a scanner has an outdated component to name and `wp plugin verify-checksums` has a real plugin to check |
| Weak login | The administrator password starts as `welcome123`, a word in a 15 word list in `wordlists/passwords.txt` |
| `scripts/` | `setup.sh` builds it, `run_tools.sh` runs the scanners, `attack_checks.py` is the hand written probes, `fix.sh` applies the fixes, `plant_compromise.py`, `incident.py` and `run_incident.sh` are the compromise exercise, `summarise_scan.py` counts what each tool reported |
| `kali/Dockerfile` | The `kalilinux/kali-rolling` image with `sqlmap`, `nikto` and `wapiti` installed from Kali's own repository |

## What each tool did and did not report

Counts are read from the saved files in `docs/outputs/` by `scripts/summarise_scan.py`. "Before" is the vulnerable plugin, "after" is the fixed one.

| Tool | Before | After | What it did not see |
|---|---|---|---|
| WPScan (official image, no token) | 5 interesting findings (headers, robots.txt, XML-RPC, readme, WP-Cron), 3 users (`admin`, `maria-editor`, `shop-manager`), Contact Form 7 5.8 out of date, 0 vulnerabilities listed | 4 interesting findings (no XML-RPC), 1 user, no outdated plugin (Contact Form 7 6.2.6), 0 vulnerabilities listed | Any known vulnerability, because that needs a token. It cannot see the `lab-demo` plugin at all: it is not on wordpress.org, so it is not in WPScan's plugin list |
| WPScan password attempt, 15 words, user `admin` | valid login found: `admin` / `welcome123` | no valid password found | |
| sqlmap (Kali), item route | 1 injectable parameter (`id`), 2 techniques (boolean-based blind and UNION), 3 rows dumped | 0 injectable parameters, 0 rows | It only tests the URL it is given. It did not find the route by itself |
| nikto (Kali) | 13 items | 10 items (five missing headers became two: CSP and HSTS) | None of the five code flaws. One item was wrong: it matched my own `/guestbook/` page to an old guestbook product and printed CVE-2003-1182, which is a false positive |
| wapiti (Kali) | 1 vulnerability (reflected XSS in `q`) over 54 crawled pages | 0 vulnerabilities | The SQL injection (no page links to the route), the stored XSS, the missing nonce, the option write, the member list |
| OWASP ZAP baseline (passive) | 24 alert types: 1 high, 7 medium, 9 low, 7 informational | 23 alert types: 1 high, 6 medium, 9 low, 7 informational | It sends no attack, so it raised no injection or XSS alert, only an informational "potential XSS" note |
| OWASP ZAP active scan, search page | 34 alert types, 4 high, including Cross Site Scripting (Reflected) and (Persistent) | 32 alert types, 3 high; both XSS alerts gone | |
| OWASP ZAP active scan, item route | 36 alert types, 6 high, including SQL Injection, SQL Injection (MySQL, time based) and both XSS alerts | 33 alert types, 3 high; the SQL injection and XSS alerts gone | |
| `attack_checks.py`, 11 hand written probes | 11 of 11 present | 0 of 11 present | Only the eleven things it was written to test |

No scanner found the option write, the open member list or the missing login lockout; the hand written probes did. No scanner found the SQL injection until it was pointed at the route.

## The compromise exercise

`scripts/run_incident.sh` plants nine signs of a compromise in the lab, finds them from the site's own state, cleans up from the findings and checks again.

| Planted | How it is found |
|---|---|
| A webshell signature in `wp-content/uploads/2026/12/cache-helper.php` | PHP in the uploads folder, and the signature scan |
| A shell command line appended to `wp-includes/functions.php` | `wp core verify-checksums`, and the signature scan |
| An extra file `wp-includes/wp-feed-cache.php` | `wp core verify-checksums` ("File should not exist"), and the signature scan |
| A decode and run line appended to a file of the real Contact Form 7 plugin | `wp plugin verify-checksums`, and the signature scan |
| An encoded payload appended to the active theme's `functions.php` | the signature scan (WP-CLI has no theme checksum command) |
| A must-use plugin `object-cache-helper.php` that evaluates an option | a must-use plugin not in the baseline, and the signature scan |
| An option `lab_cache_blob` holding the code the loader would run | a database search of option values |
| An administrator `wp_support` | administrators compared with the baseline |
| A scheduled task `lab_wp_cache_sync` | scheduled tasks compared with the baseline |

`incident.py detect` also reports what it finds on the clean site, which must be nothing. The first run on the clean site reported `wp-config-docker.php`, a file the official Docker image ships next to WordPress. It is recorded in the baseline as a known file, and a new extra file is still reported.

`incident.py plan --run` turns the findings into commands: a file WordPress.org publishes a checksum for is replaced by the published copy (`wp core download --force --skip-content`, `wp plugin install <plugin> --version=<version> --force`, `wp theme install --force`), a file that does not belong is deleted, the rogue administrator, task and option are removed, the login salts are rotated and the administrator password is reset. A path outside `wp-content`, `wp-includes` and `wp-admin`, or one with an odd character, is never deleted by the script: it goes on a list for a person.

Result: 14 findings on the compromised site and all 9 planted items detected (9 of 9, no finding left unexplained). The clean site raised 0 findings before the planting and the site raised 0 after the cleanup. `wp core verify-checksums` passes again (it still names `wp-config-docker.php`, the Docker image's own file, as an extra) and `wp plugin verify-checksums` verifies 3 of 4 plugins (the fourth is my own `lab-demo`, which has no published checksums). The only administrator is `admin`. Outputs: `docs/outputs/incident_*`.

## What the tests cover

- `tests/test_security_lab.py`: 183 Python checks, no Docker and no network. They cover the scope rule, each probe against a fake vulnerable site and a fake repaired one (and against sites that answer almost like the flaw), the scan parsers, every detection signature against code that should and should not match, every parse of `wp` output, the whole `detect` run against canned answers (a failed question stops the run instead of reading as a clean site), the cleanup plan (including 300 random sets of findings that must never delete an unsafe path) and the scoring.
- `tests/test_plugin.php`: runs both plugins' handlers against stand-ins for the WordPress functions. 42 checks on the repaired plugin; the same file run on the vulnerable plugin proves each flaw is reachable (18 checks), so the test can tell the two apart.
- `tests/mutation_check.py`: 110 deliberate breaks, one at a time, in the scope rule, the probes, the signatures, the parsers, the cleanup plan, the scoring and the repaired plugin. Each one turned a test red. Four of the first 98 breaks survived and one more survived in a later round; tests were added until none did. Writing the tests also found four defects in the lab's own code: a user name in front of the host passed the scope rule, the cleanup plan crashed on a plugin of unknown version, the repaired plugin's login message filter hid its own lockout message, and a failed check in `detect` read as a clean site until it was made to stop the run.

A few ZAP alerts stay after the fix and are not flaws I left: it still raises Absence of Anti-CSRF Tokens on the guestbook because it does not know WordPress's token name `_wpnonce` (the form carries one and a post without it is refused), CORS Misconfiguration on the REST API root (WordPress core's own header behaviour), the PHP version, and a low-confidence "Path Traversal" on `admin-post.php`. I checked that last one by hand: the `_wp_http_referer` field only picks where the page redirects to after a post, `wp_safe_redirect` sends an address on another host to the home page, and a `../` path stays on this site, so no file is read.

CI runs the Python tests, the PHP tests and the breaks on Linux with the runner's PHP; no Docker job runs on a push.

## Run it

```bash
bash security-lab/scripts/setup.sh
python security-lab/scripts/attack_checks.py --expect vulnerable
bash security-lab/scripts/run_tools.sh before
bash security-lab/scripts/fix.sh
python security-lab/scripts/attack_checks.py --expect fixed
bash security-lab/scripts/run_tools.sh after
bash security-lab/scripts/run_incident.sh
python security-lab/scripts/summarise_scan.py before after
python security-lab/tests/test_security_lab.py
python security-lab/tests/mutation_check.py
```

Needs Docker, Python 3, `bash` and `curl`; the tool images (WPScan, Kali, ZAP) are pulled on first use and the whole run takes about 30 minutes. `php` is needed for the plugin tests (or the `php:8.2-cli` image). `docker compose --profile tools down -v` removes the containers and volumes. The findings, with evidence, severity, fix and retest for each, are in [security-assessment.md](security-assessment.md).
