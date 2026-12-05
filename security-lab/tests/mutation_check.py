# LIFESPAN: permanent
"""Deliberate breakage check for the security lab.   python security-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one rule at a time (a scope check, a probe's decision, a detection signature, a parse rule, a cleanup
decision, a line of the repaired plugin) and runs the matching tests. A break is caught only when a test goes red. The unbroken copy must pass first and
each break must match exactly one place in its file. The plugin breaks run the PHP tests, with the local php or, if there is none, the php:8.2-cli image.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
SG, AC, INC, SS, PC = "scripts/scope_guard.py", "scripts/attack_checks.py", "scripts/incident.py", "scripts/summarise_scan.py", "scripts/plant_compromise.py"
FIXED = "plugin-fixed/lab-demo/lab-demo.php"
PY, PHP = "py", "php"
MUTANTS = [
    # the scope rule
    ("a second host is added to the allowlist", SG, '("127.0.0.1", "localhost", "wordpress")', '("127.0.0.1", "localhost", "wordpress", "example.com")', PY),
    ("a user name in front of the host is accepted", SG, "parts.username is None and parts.password is None and ", "", PY),
    ("any scheme is accepted", SG, 'parts.scheme in ("http", "https") and ', "", PY),
    ("a host that only starts like an allowed one is accepted", SG, "host_of(url) in ALLOWED_HOSTS", "host_of(url).startswith(ALLOWED_HOSTS)", PY),
    ("a URL that cannot be parsed is accepted", SG, "    except ValueError:\n        return False", "    except ValueError:\n        return True", PY),
    # the probes
    ("the SQL injection probe ignores the boolean signal", AC, "boolean = bool(plain) and true_case == plain and false_case == []", "boolean = False", PY),
    ("the SQL injection probe accepts any row from a union", AC, 'startswith("lab:")', 'startswith("")', PY),
    ("the SQL injection probe ignores the union signal", AC, "if boolean or leaked:", "if boolean:", PY),
    ("the SQL injection probe accepts a false answer that equals the plain one", AC, "and false_case == []", "", PY),
    ("the reflected XSS probe always reports a finding", AC, "if XSS_REFLECTED in r.body:", "if True:", PY),
    ("the stored XSS probe always reports a finding", AC, "if XSS_STORED in shown.body:", "if True:", PY),
    ("the stored XSS probe does not send the nonce", AC, "    if nonce:\n        form", "    if False:\n        form", PY),
    ("the guestbook CSRF probe always reports a finding", AC, "if marker in http(", "if True or marker in http(", PY),
    ("the option write probe ignores the status", AC, "if r.status == 200 and isinstance(data, dict)", "if isinstance(data, dict)", PY),
    ("the option write probe ignores the saved key", AC, 'data.get("saved") == "lab_probe_marker"', "True", PY),
    ("the member list probe accepts rows without an email", AC, 'and "email" in data[0]', "", PY),
    ("the REST user probe accepts rows without a slug", AC, 'and "slug" in data[0]', "", PY),
    ("the author probe accepts any redirect", AC, 'and "/author/" in loc', "", PY),
    ("the XML-RPC probe accepts any 200", AC, 'and "wp.getUsersBlogs" in r.body', "", PY),
    ("the password probe accepts a redirect without the login cookie", AC, 'and "wordpress_logged_in" in r.headers.get("set-cookie", "")', "", PY),
    ("the password probe stops looking after the first word", AC, "    for i, pw in enumerate(passwords, 1):", "    for i, pw in enumerate(passwords[:1], 1):", PY),
    ("the lockout probe is case sensitive", AC, 'if "too many" in r.body.lower():', 'if "too many" in r.body:', PY),
    ("the lockout probe stops at the first try", AC, "for i in range(tries):", "for i in range(1):", PY),
    ("an expect-vulnerable run passes with one finding", AC, "return 0 if n == len(ORDER) else 1", "return 0 if n > 0 else 1", PY),
    ("an expect-fixed run passes with findings left", AC, "return 0 if n == 0 else 1", "return 0", PY),
    # the investigation
    ("the decode and run signature drops str_rot13", INC, "gzuncompress|str_rot13)", "gzuncompress)", PY),
    ("the request data signature drops cookies", INC, '(?:base64_decode|gzinflate|gzuncompress)\\s*\\(\\s*\\$_(?:GET|POST|REQUEST|COOKIE)"', '(?:base64_decode|gzinflate|gzuncompress)\\s*\\(\\s*\\$_(?:GET|POST|REQUEST)"', PY),
    ("the shell command signature drops passthru", INC, "shell_exec|passthru|popen", "shell_exec|popen", PY),
    ("the assert signature is gone", INC, '("assert-of-request-data", r"\\bassert', '("assert-of-request-data", r"\\bassertx', PY),
    ("the stored value signature drops get_transient", INC, "get_site_option|get_transient|get_post_meta", "get_site_option|get_post_meta", PY),
    ("the stored value signature is gone", INC, 'eval\\s*\\(\\s*(?:@\\s*)?(?:get_option|', 'evalx\\s*\\(\\s*(?:@\\s*)?(?:get_option|', PY),
    ("the preg_replace signature is gone", INC, '"preg_replace\\s*\\(', '"preg_replacex\\s*\\(', PY),
    ("the signature matches a harmless decode", INC, '("eval-of-decoded-text", r"eval\\s*\\(\\s*(?:@\\s*)?(?:', '("eval-of-decoded-text", r"(?:@\\s*)?(?:', PY),
    ("a modified core file is read as an extra one", INC, "finding(CORE_MODIFIED, m.group(1),", "finding(CORE_EXTRA, m.group(1),", PY),
    ("an extra core file is not read", INC, "File should not exist:", "File should exist:", PY),
    ("a missing core file is not read", INC, "File doesn't exist:", "File does exist:", PY),
    ("every plugin row counts as an added file", INC, 'elif "added" in msg:', "elif True:", PY),
    ("a changed plugin file is not read", INC, '"checksum does not match" in msg', '"checksum does match" in msg', PY),
    ("a repeated grep line is reported twice", INC, "        if key in seen:", "        if False:", PY),
    ("the grep path keeps its leading dot", INC, 'm.group(1).lstrip("./")', "m.group(1)", PY),
    ("PHP already in the uploads baseline is reported", INC, "if p and p not in baseline_php:", "if p:", PY),
    ("a known administrator is reported", INC, "if r.get(\"user_login\") not in known", "if True", PY),
    ("a known scheduled task is reported", INC, "if hook and hook not in known and hook not in seen:", "if hook and hook not in seen:", PY),
    ("a repeated scheduled task is reported twice", INC, "if hook and hook not in known and hook not in seen:", "if hook and hook not in known:", PY),
    ("the option header row is reported", INC, 'and not line.startswith(("option_name", "+"))', "", PY),
    ("a known must-use plugin is reported", INC, "if line.strip() and line.strip() not in known", "if line.strip()", PY),
    ("two categories for one item collapse into one", INC, 'k = (f["category"], f["item"])', 'k = f["item"]', PY),
    ("scoring ignores the category", INC, 'f["category"] == cat and needle in f["item"]', 'needle in f["item"]', PY),
    ("scoring counts a half found item as found", INC, "            if not matched:\n                ok = False", "            if False:\n                ok = False", PY),
    ("scoring forgets which findings it explained", INC, "            covered.update(matched)", "            pass", PY),
    ("a core check that says nothing reads as clean", INC, 'if rc not in (0, 1) or ("Success" not in out + err and not core):', "if False:", PY),
    ("a plugin check that errors out reads as clean", INC, 'if rc not in (0, 1) or (not rows and "Success" not in out + err):', "if False:", PY),
    ("a failed question reads as clean", INC, '    if rc != 0:\n        raise DetectError("%s failed', '    if False:\n        raise DetectError("%s failed', PY),
    ("a broken JSON line is not skipped", INC, "            except ValueError:\n                continue", "            except ValueError:\n                raise", PY),
    ("the baseline accepts an extra file in any category", INC, 'if not (f["category"] == CORE_EXTRA and f["item"] in accepted)', 'if not (f["item"] in accepted)', PY),
    ("the baseline accepts nothing", INC, 'f["item"] in accepted)]', 'f["item"] in set())]', PY),
    ("the baseline accepts any extra file", INC, 'if not (f["category"] == CORE_EXTRA and f["item"] in accepted)', 'if not (f["category"] == CORE_EXTRA)', PY),
    # the cleanup
    ("a path may contain any character", INC, "[A-Za-z0-9_./ -]+$", ".+$", PY),
    ("a dot dot segment is allowed in a path", INC, 'and ".." not in path.split("/")', "", PY),
    ("core is never restored", INC, "    if core_paths:", "    if False:", PY),
    ("the plugin reinstall drops the version", INC, '"plugin install %s --version=%s --force" % (slug, plugin_versions[slug])', '"plugin install %s --force" % slug', PY),
    ("a plugin of unknown version is not sent to a person", INC, "if slug not in plugin_versions or not re.match", "if False and not re.match", PY),
    ("the rogue administrator keeps the content", INC, '"user delete %s --yes --reassign=1" % f["item"]', '"user list"', PY),
    ("the salts are never rotated", INC, '"cmd": "config shuffle-salts"', '"cmd": "config list"', PY),
    ("the administrator password is not rotated", INC, '"kind": "password"', '"kind": "wp"', PY),
    ("a clean site still gets cleanup steps", INC, "    if findings:\n        steps.append", "    if True:\n        steps.append", PY),
    ("an extra core file is not deleted", INC, "if c in (CORE_EXTRA, PLUGIN_EXTRA, UPLOADS_PHP, NEW_MU_PLUGIN):", "if c in (PLUGIN_EXTRA, UPLOADS_PHP, NEW_MU_PLUGIN):", PY),
    ("a deletion is never planned for a new must-use plugin", INC, "if c in (CORE_EXTRA, PLUGIN_EXTRA, UPLOADS_PHP, NEW_MU_PLUGIN):", "if c in (CORE_EXTRA, PLUGIN_EXTRA, UPLOADS_PHP):", PY),
    ("an unknown file with a signature is deleted instead of read", INC, 'manual.append("read %s by hand', 'deletions.append(item); manual.append("read %s by hand', PY),
    # the planted items and the summaries
    ("the planted files lose their guard", PC, 'GUARD = "if (defined(\'LAB_PLANTED_ACTIVE\'))"', 'GUARD = "if (true)"', PY),
    ("the shell quote does not escape a quote", PC, "text.replace(\"'\", \"'\" + chr(92) + \"''\")", "text", PY),
    ("the WPScan summary ignores a missing token", SS, '"error" in (d.get("vuln_api") or {})', "False", PY),
    ("the WPScan summary counts the wildcard entry as a plugin", SS, 'if k != "*"}', "}", PY),
    ("the WPScan summary lists current plugins as outdated", SS, 'if v.get("outdated"))', 'if not v.get("outdated"))', PY),
    ("the password summary reads nothing", SS, 'line.startswith(" | Username: ")', 'line.startswith(" | Usernamex: ")', PY),
    ("the sqlmap summary counts no parameter", SS, 'l.startswith("Parameter: ")', 'l.startswith("Parameterx: ")', PY),
    ("the sqlmap summary counts no technique", SS, 'l.strip().startswith("Type: ")', 'l.strip().startswith("Typex: ")', PY),
    ("the wapiti summary lists zero counts", SS, "and int(n) and name.strip()", "and name.strip()", PY),
    ("the wapiti summary lists anomalies as vulnerabilities", SS, '("Internal Server Error", "Resource consumption", "Crawled pages")', '("Crawled pages",)', PY),
    ("the wapiti summary counts crawled pages as vulnerabilities", SS, '"Resource consumption", "Crawled pages")', '"Resource consumption")', PY),
    ("the ZAP summary reads the wrong risk word", SS, 'a.get("riskdesc", "").split(" ")[0]', 'a.get("riskdesc", "").split(" ")[-1]', PY),
    # the repaired plugin, run through the PHP tests
    ("the item query takes the id as text", FIXED, 'WHERE id = %d", $id)', 'WHERE id = " . $_GET[\'id\'], $id)', PHP),
    ("the search term is not escaped", FIXED, "esc_html($q)", "$q", PHP),
    ("a stored guestbook body is printed raw", FIXED, "esc_html($row->body)", "$row->body", PHP),
    ("a stored guestbook name is printed raw", FIXED, "esc_html($row->author)", "$row->author", PHP),
    ("the guestbook post needs no nonce", FIXED, "    check_admin_referer('lab_sign');\n", "", PHP),
    ("the guestbook body is stored with its tags", FIXED, "sanitize_textarea_field(wp_unslash($_POST['body']))", "wp_unslash($_POST['body'])", PHP),
    ("the guestbook name is stored with its tags", FIXED, "sanitize_text_field(wp_unslash($_POST['author']))", "wp_unslash($_POST['author'])", PHP),
    ("the guestbook form has no nonce field", FIXED, "wp_nonce_field('lab_sign', '_wpnonce', true, false)", "''", PHP),
    ("the setting route needs no capability", FIXED, "if (!current_user_can('manage_options')) {", "if (false) {", PHP),
    ("the setting route needs no nonce", FIXED, "if (!check_ajax_referer('lab_set', 'nonce', false)) {", "if (false) {", PHP),
    ("the setting route accepts another option", FIXED, "array('lab_notice'), true)", "array('lab_notice', 'default_role'), true)", PHP),
    ("the setting route answers visitors again", FIXED, "add_action('wp_ajax_lab_set', 'lab_demo_set');", "add_action('wp_ajax_lab_set', 'lab_demo_set');\nadd_action('wp_ajax_nopriv_lab_set', 'lab_demo_set');", PHP),
    ("a refused setting call answers 200", FIXED, "wp_send_json_error(array('message' => 'forbidden'), 403);", "wp_send_json_error(array('message' => 'forbidden'), 200);", PHP),
    ("the member list is open to everyone", FIXED, "return current_user_can('list_users');", "return true;", PHP),
    ("the user routes are not removed", FIXED, "unset($endpoints[$route]);", "", PHP),
    ("the user routes are removed for signed in users too", FIXED, "    if (!is_user_logged_in()) {\n        foreach", "    if (true) {\n        foreach", PHP),
    ("the lockout needs fifty failures", FIXED, ">= 5) {", ">= 50) {", PHP),
    ("a failed login is not counted", FIXED, "(int) get_transient(lab_demo_lock_key()) + 1,", "(int) get_transient(lab_demo_lock_key()) + 0,", PHP),
    ("the login error message names the wrong half again", FIXED, "'lab_login_failed', 'The username or password is not correct.'", "'lab_login_failed', 'The password is not correct.'", PHP),
    ("the wrong password error is not made generic", FIXED, "array('invalid_username', 'incorrect_password', 'invalid_email')", "array('invalid_username', 'invalid_email')", PHP),
    ("the lockout message is made generic too", FIXED, "if (is_wp_error($user) && in_array(", "if (is_wp_error($user) && !in_array(", PHP),
    ("the generic error filter is not registered", FIXED, "add_filter('authenticate', 'lab_demo_generic_login_error', 99);", "", PHP),
    ("the author scan hook is not registered", FIXED, "add_action('init', 'lab_demo_block_author_scan');", "", PHP),
    ("the nosniff header has the wrong value", FIXED, "'X-Content-Type-Options' => 'nosniff'", "'X-Content-Type-Options' => 'sniff'", PHP),
    ("the framing header is missing", FIXED, "'X-Frame-Options' => 'SAMEORIGIN',", "", PHP),
    ("the referrer policy is missing", FIXED, "'Referrer-Policy' => 'strict-origin-when-cross-origin',", "", PHP),
    ("the permissions policy leaves the camera on", FIXED, "geolocation=(), microphone=(), camera=()", "geolocation=(), microphone=()", PHP),
    ("the headers are never sent", FIXED, "add_action('send_headers', 'lab_demo_send_headers');", "", PHP),
    ("the lockout filter is not registered", FIXED, "add_filter('authenticate', 'lab_demo_login_gate', 30);", "", PHP),
]


def php_command(folder):
    """The command that runs a PHP file: the local php, else the php:8.2-cli image with the folder mounted."""
    if shutil.which("php"):
        return lambda *args: ["php"] + [a for a in args]
    return lambda *args: ["docker", "run", "--rm", "-v", folder + ":/w:ro", "php:8.2-cli", "php"] + [a.replace(folder, "/w").replace("\\", "/") for a in args]


def run_tests(folder, kind):
    if kind == PY:
        r = subprocess.run([sys.executable, os.path.join(folder, "tests", "test_security_lab.py")], capture_output=True, text=True, encoding="utf-8", timeout=120)
        return r.returncode == 0
    cmd = php_command(folder)
    plugin = os.path.join(folder, "plugin-fixed", "lab-demo", "lab-demo.php")
    r = subprocess.run(cmd(os.path.join(folder, "tests", "test_plugin.php"), plugin, "fixed"), capture_output=True, text=True, encoding="utf-8", timeout=180,
                       env=dict(os.environ, MSYS_NO_PATHCONV="1"))
    return r.returncode == 0


def main():
    base = tempfile.mkdtemp(prefix="seclabmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs", "out", "zap-out", ".env"))
        for kind in (PY, PHP):
            if not run_tests(clean, kind):
                print("FAIL  the unbroken copy does not pass its own %s tests" % kind)
                return 1
        caught = 0
        for i, (name, rel, old, new, kind) in enumerate(MUTANTS):
            folder = os.path.join(base, "m%d" % i)
            shutil.copytree(clean, folder)
            path = os.path.join(folder, rel)
            src = open(path, encoding="utf-8", newline="").read()
            if src.count(old) != 1:
                print("FAIL  %s: the text to break matches %d places, not 1" % (name, src.count(old)))
                return 1
            open(path, "w", encoding="utf-8", newline="").write(src.replace(old, new))
            red = not run_tests(folder, kind)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
