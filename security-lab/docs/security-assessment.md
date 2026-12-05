# Security assessment of the lab WordPress

Scope: one WordPress 7.1.5 site that I built and own, on `127.0.0.1:8097`, with the `lab-demo` plugin (my own, deliberately flawed) and Contact Form 7 5.8. Tested on 2026-12-05 and 2026-12-06 with WPScan, sqlmap, nikto and wapiti, OWASP ZAP and 11 hand written probes. This is a practice write-up on a sample site: no client, no real data, no scope letter. The raw output of every tool is in `docs/outputs/`, named `before_*` for the vulnerable plugin and `after_*` for the repaired one.

Severity here is my own judgement of the damage on a real site with this flaw: Critical means an anonymous visitor can take over the site, High means data theft or script running in other visitors' browsers, Medium and Low are smaller steps.

## Summary

| ID | Finding | Severity | Found by | Fix | Retest |
|---|---|---|---|---|---|
| F1 | SQL injection in the item route | High | sqlmap, ZAP active scan, probe | prepared statement | sqlmap and the probe: not injectable |
| F2 | Reflected XSS in the search page | Medium | wapiti, ZAP active scan, probe | escape on output | wapiti 0, probe: gone |
| F3 | Stored XSS in the guestbook | High | ZAP active scan, probe | sanitise on input, escape on output | probe: gone |
| F4 | Guestbook accepts a post with no nonce | Medium | ZAP (no anti-CSRF token), probe | nonce on the form and the handler | probe: refused |
| F5 | Anyone can change any option through `admin-ajax` | Critical | probe only | login, capability, nonce and an allowlist | probe: refused |
| F6 | Member list route answers without a login | Medium | probe only | permission callback | probe: HTTP 401 |
| F7 | User names listed by the REST route and by `?author=1` | Low | WPScan, probe | both closed to visitors | probe: closed |
| F8 | XML-RPC answers requests | Low | WPScan, probe | refused before WordPress answers | probe: HTTP 403 |
| F9 | The administrator password is in a common list | Critical | WPScan password attempt, probe | new random password | WPScan: no valid password |
| F10 | Failed logins are never blocked | Medium | probe only | lockout after five failures | probe: lockout message |
| F11 | Contact Form 7 5.8, current release 6.2.6 | Low | WPScan | updated | WPScan: no outdated plugin |
| F12 | Few security headers, PHP version header sent | Low | nikto, ZAP | four headers added, version header removed on pages | nikto 13 to 10 items |

Not fixed and why: no `Content-Security-Policy` (a policy that does not break the block editor needs its own test), no HSTS (the lab is plain HTTP on loopback), the `Server` header and the `X-Powered-By` header on `admin-ajax.php` (a web server setting, not plugin code), and PHP 8.3.37 flagged as old by nikto (it comes with the Docker image).

## F1 SQL injection in the item route

Where: `wp-admin/admin-ajax.php?action=lab_item&id=1`, open to visitors because the item card calls it without a login.
Evidence: sqlmap (`docs/outputs/before_sqlmap.txt`) found parameter `id` injectable with two techniques, boolean-based blind and UNION query with 3 columns, read the current user (`wp@%`) and database (`wp`) and dumped all 3 rows of `wp_lab_items`, including the `internal_note` column with supplier costs. ZAP's active scan of the route raised SQL Injection and SQL Injection (MySQL, time based). The probe sent `id=1 AND 1=1` and `id=1 AND 1=2`, which gave one row and none, and a `UNION SELECT` that returned the user name `admin`.
Impact: anyone can read any table the database user can read, including the `wp_users` table with password hashes.
Fix: the id is cast to a whole number and goes through `$wpdb->prepare` with `%d`.
Retest: sqlmap says the parameter does not seem injectable (0 injectable parameters, 0 rows dumped); the probe finds the id read as a number.

## F2 Reflected XSS in the search page

Where: `/search/?q=`, the search term is written into the page as it arrived.
Evidence: wapiti reported one reflected XSS in parameter `q`; ZAP's active scan raised Cross Site Scripting (Reflected); the probe found `<script>lab_xss_reflected(1)</script>` unescaped in the page.
Impact: a link with a script in `q` runs that script in the visitor's browser on this site's origin.
Fix: `sanitize_text_field` on input and `esc_html` on output.
Retest: wapiti reports 0 vulnerabilities; the probe finds the term escaped.

## F3 Stored XSS in the guestbook

Where: the guestbook form and list. A post is saved as typed and printed as typed for every visitor.
Evidence: ZAP's active scan raised Cross Site Scripting (Persistent); the probe posted `<img src=x onerror=lab_xss_stored(1)>` and found it on the page as markup. wapiti and nikto did not find it.
Impact: a script runs in every visitor's browser, including an administrator's.
Fix: `sanitize_text_field` and `sanitize_textarea_field` on input, `esc_html` on output, and the stored test lines were deleted.
Retest: the probe finds the posted tag does not appear as markup; the PHP tests check both the stored text and the printed text.

## F4 The guestbook accepts a post with no nonce

Where: `admin-post.php?action=lab_sign`.
Evidence: ZAP raised Absence of Anti-CSRF Tokens on the guestbook page; the probe posted with no nonce and no referrer and the line was stored.
Impact: another site can make a visitor's browser post to this guestbook.
Fix: `wp_nonce_field` on the form and `check_admin_referer` in the handler.
Retest: the probe's post is refused and stores nothing. ZAP still raises Absence of Anti-CSRF Tokens on the guestbook after the fix, because it does not know WordPress's token name `_wpnonce`; the form does carry one (`<input type="hidden" id="_wpnonce" ...>`), so I treat that alert as a false positive.

## F5 Anyone can change any option through admin-ajax

Where: `admin-ajax.php?action=lab_set` with a `key` and a `value`. No nonce, no capability check, and the option name comes from the request.
Evidence: no scanner reported it. The probe, as an anonymous visitor, saved an option named `lab_probe_marker`. The same route, called with `users_can_register` and `default_role`, could open registration with the administrator role (I did not run that call).
Impact: full site takeover without a login.
Fix: the route exists for logged in users only, needs the `manage_options` capability and a valid nonce, and accepts one option name, `lab_notice`.
Retest: the probe gets HTTP 400 and nothing is saved; the PHP tests cover a visitor, an administrator without a nonce, a nonce without the capability, and `users_can_register` and `default_role` as keys.

## F6 Member list route answers without a login

Where: `/wp-json/lab/v1/members`, whose `permission_callback` was `__return_true`.
Evidence: no scanner reported it. The probe got HTTP 200 with 3 users and their email addresses.
Impact: a list of logins and emails for anyone.
Fix: the permission callback requires the `list_users` capability.
Retest: HTTP 401 without a login.

## F7 User names listed

Where: `/wp-json/wp/v2/users` and `/?author=1`.
Evidence: WPScan listed `admin`, `maria-editor` and `shop-manager` (the feed named `admin`, author id guessing found the others). The probe saw the REST list and the redirect to `/author/admin/`.
Impact: a list of valid user names halves the work of a password attack.
Fix: the user routes are removed for visitors and `?author=` redirects to the home page for visitors.
Retest: WPScan lists 1 user (`admin`, from the feed's author tag, which this fix does not touch); the probe gets HTTP 404 and no author address.

## F8 XML-RPC answers requests

Evidence: WPScan "XML-RPC seems to be enabled"; the probe's `system.listMethods` call returned the method list.
Impact: XML-RPC allows many password guesses in one request.
Fix: the plugin ends the request with HTTP 403 before WordPress answers it.
Retest: the probe gets HTTP 403.

## F9 The administrator password is in a common list

Evidence: the WPScan password attempt with 15 words found `admin` / `welcome123` (`docs/outputs/before_wpscan_passwords.txt`); the probe logged in with word 14 of 15.
Impact: anyone can log in as the administrator.
Fix: a new random password, kept only in the untracked `out/admin_password.txt`.
Retest: WPScan reports no valid password. The lockout (F10) is also on, so after five wrong guesses the address is blocked either way; the password change is what keeps the list from ever working.

## F10 Failed logins are never blocked

Evidence: the probe sent 7 failed logins in a row and none was blocked. No scanner tests this.
Fix: five failed logins from one address lock that address for fifteen minutes. The error for a wrong user name or a wrong password is the same sentence, so it does not say which half was wrong, and the lockout message is left alone so the person locked out can read it (the first version of the filter hid it, and the probe caught that).
Retest: a lockout message appears within 7 failed logins.

## F11 Outdated plugin

Evidence: WPScan found Contact Form 7 5.8 "out of date, the latest version is 6.2.6" from the stylesheet's `?ver=5.8` and the readme's stable tag. Without an API token WPScan listed no vulnerabilities for it, so this write-up makes no claim about known issues in 5.8.
Fix: updated with `wp plugin update`.
Retest: WPScan lists no outdated plugin.

## F12 Security headers and version disclosure

Evidence: nikto listed five missing headers (content-security-policy, strict-transport-security, x-content-type-options, permissions-policy, referrer-policy) and the PHP version in `X-Powered-By`; ZAP raised the same family, plus missing anti-clickjacking.
Fix: the plugin sends `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and `Permissions-Policy`, and removes `X-Powered-By` on page requests.
Retest: nikto went from 13 to 10 items. The two missing-header lines left are the CSP and HSTS ones named above; the PHP version line is still printed for `admin-ajax.php`, where the hook does not run.

## Reading the tools

- nikto's line "MPM Guestbook 1.2 and previous are vulnerable to XSS, CVE-2003-1182" is a false positive: it matched the URL `/guestbook/` of my own page. It stays in both runs.
- ZAP's baseline is passive and sent no attack, so it found headers and cookies. Pointing the active scan at the search page and at the item route is what found the XSS and the SQL injection.
- After the fix ZAP's active scan raised a low-confidence "Path Traversal" on `admin-post.php` that it did not raise before. The `_wp_http_referer` field only chooses where the page redirects to after a post: a `../` path stays on this site, an address on another host is sent to the home page, and no file is read. I treat it as a false positive.
- The ZAP counts before and after include header and cookie alerts this fix does not touch, so the totals do not fall to zero; [security-lab.md](security-lab.md) names the ones that matter.

## The compromise exercise

A separate set of findings, from planting nine signs of a compromise and detecting them from the site's own state: see "The compromise exercise" in [security-lab.md](security-lab.md) and `docs/outputs/incident_*`.
