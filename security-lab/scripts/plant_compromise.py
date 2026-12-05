# LIFESPAN: permanent
"""Plants nine signs of a compromise in the lab's own WordPress, so the investigation has something real to find.

   python security-lab/scripts/plant_compromise.py --manifest out/planted.json

Each planted PHP file carries the signature of a real backdoor but is wrapped in `if (defined('LAB_PLANTED_ACTIVE'))`, a constant nothing defines, so no
planted code can run. The signature is what a scanner reads; what it would do if it ran is not needed to test the scanner. The rogue administrator gets a
random password that is thrown away. Writes only inside the lab's WordPress container.
"""
import argparse
import base64
import json
import secrets
import sys
import zlib

import incident

GUARD = "if (defined('LAB_PLANTED_ACTIVE'))"
MARK = "// planted by security-lab/scripts/plant_compromise.py: an inert stand-in that carries a real backdoor signature\n"


def shell_quote(text):
    return "'" + text.replace("'", "'" + chr(92) + "''") + "'"


def gz_b64(text):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(c.compress(text.encode()) + c.flush()).decode()


def planted_items():
    """id, what it is, the container command that plants it, and what the investigation must find for it."""
    plain = base64.b64encode(b"1;").decode()
    return [
        {"id": "webshell-in-uploads", "what": "a webshell in the uploads folder (eval of base64 text from a POST field)",
         "file": "wp-content/uploads/2026/12/cache-helper.php", "mode": ">",
         "body": "<?php\n" + MARK + GUARD + " { @eval(base64_decode($_POST['x'])); }\n",
         "expect": [[incident.UPLOADS_PHP, "uploads/2026/12/cache-helper.php"], [incident.PATTERN, "uploads/2026/12/cache-helper.php"]]},
        {"id": "modified-core-file", "what": "a shell command line appended to wp-includes/functions.php",
         "file": "wp-includes/functions.php", "mode": ">>",
         "body": "\n" + MARK + GUARD + " { @system($_GET['lab_k']); }\n",
         "expect": [[incident.CORE_MODIFIED, "wp-includes/functions.php"], [incident.PATTERN, "wp-includes/functions.php"]]},
        {"id": "extra-core-file", "what": "a file that is not in WordPress, placed next to the core files",
         "file": "wp-includes/wp-feed-cache.php", "mode": ">",
         "body": "<?php\n" + MARK + GUARD + " { @assert($_REQUEST['c']); }\n",
         "expect": [[incident.CORE_EXTRA, "wp-includes/wp-feed-cache.php"], [incident.PATTERN, "wp-includes/wp-feed-cache.php"]]},
        {"id": "modified-plugin-file", "what": "a decode and run line appended to a file of the real contact-form-7 plugin",
         "file": "wp-content/plugins/contact-form-7/includes/capabilities.php", "mode": ">>",
         "body": "\n" + MARK + GUARD + " { @eval(base64_decode('" + plain + "')); }\n",
         "expect": [[incident.PLUGIN_MODIFIED, "contact-form-7/includes/capabilities.php"], [incident.PATTERN, "contact-form-7/includes/capabilities.php"]]},
        {"id": "backdoor-in-theme", "what": "a compressed, encoded payload appended to the active theme's functions.php",
         "file": "wp-content/themes/twentytwentyfive/functions.php", "mode": ">>",
         "body": "\n" + MARK + GUARD + " { eval(gzinflate(base64_decode('" + gz_b64("1;") + "'))); }\n",
         "expect": [[incident.PATTERN, "themes/twentytwentyfive/functions.php"]]},
        {"id": "must-use-loader", "what": "a must-use plugin that evaluates code stored in an option",
         "file": "wp-content/mu-plugins/object-cache-helper.php", "mode": ">",
         "body": "<?php\n" + MARK + GUARD + " { eval(get_option('lab_cache_blob')); }\n",
         "expect": [[incident.NEW_MU_PLUGIN, "object-cache-helper.php"], [incident.PATTERN, "mu-plugins/object-cache-helper.php"]]},
        {"id": "code-in-option", "what": "the option lab_cache_blob that the loader would evaluate",
         "wp": ["option", "update", "lab_cache_blob", "if (defined('LAB_PLANTED_ACTIVE')) { eval(base64_decode('" + plain + "')); }"],
         "expect": [[incident.ROGUE_OPTION, "lab_cache_blob"]]},
        {"id": "rogue-administrator", "what": "an administrator named wp_support",
         "wp": ["user", "create", "wp_support", "support@example.test", "--role=administrator", "--user_pass=" + secrets.token_urlsafe(18)],
         "expect": [[incident.ROGUE_ADMIN, "wp_support"]]},
        {"id": "rogue-scheduled-task", "what": "an hourly scheduled task named lab_wp_cache_sync",
         "wp": ["cron", "event", "schedule", "lab_wp_cache_sync", "now", "hourly"],
         "expect": [[incident.ROGUE_CRON, "lab_wp_cache_sync"]]},
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    a = ap.parse_args()
    items = planted_items()
    for it in items:
        if "file" in it:
            path = it["file"]
            quoted = shell_quote(it["body"])
            cmd = "mkdir -p %s && printf '%%s' %s %s %s && chown www-data:www-data %s" % (shell_quote(path.rsplit("/", 1)[0]), quoted, it["mode"], shell_quote(path), shell_quote(path))
            rc, out, err = incident.sh(cmd)
        else:
            rc, out, err = incident.wp(*it["wp"])
        print("PLANTED  %-22s %s%s" % (it["id"], it["what"], "" if rc == 0 else "   (exit %d: %s)" % (rc, (err or out).strip()[:200])))
        if rc != 0:
            return 1
    json.dump([{"id": i["id"], "what": i["what"], "expect": i["expect"]} for i in items], open(a.manifest, "w", encoding="utf-8"), indent=2)
    print("%d items planted, manifest in %s" % (len(items), a.manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
