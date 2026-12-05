#!/usr/bin/env bash
# LIFESPAN: permanent
# Runs the scanners against the lab's own WordPress and keeps the real output: WPScan (enumeration and a password attempt with a 15 word list),
# sqlmap, nikto and wapiti from the Kali container, and OWASP ZAP (a passive baseline plus an active scan of two pages). Every tool is started
# inside this stack, so its only reachable target is the service named "wordpress" on the stack's own network.
#   bash security-lab/scripts/run_tools.sh before     (the vulnerable plugin)
#   bash security-lab/scripts/run_tools.sh after      (after the fix: LAB_PLUGIN=./plugin-fixed)
set -uo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
TAG="${1:?usage: run_tools.sh before|after}"
OUT="docs/outputs"
mkdir -p "$OUT" zap-out
T="http://wordpress"
run() { docker compose run --rm -T "$@"; }   # LOAD-OK: one tool container at a time

echo "== WPScan enumeration"
run wpscan --url "$T/" --update --enumerate p,t,u,cb,dbe --plugins-detection mixed --random-user-agent --format cli-no-colour --no-banner > "$OUT/${TAG}_wpscan.txt" 2>&1
run wpscan --url "$T/" --enumerate p,t,u,cb,dbe --plugins-detection mixed --random-user-agent --format json --no-banner 2>/dev/null | grep -v "^ Container" > "$OUT/${TAG}_wpscan.json"
echo "== WPScan password attempt (user admin, 15 words)"
run -v "$PWD/wordlists:/wl:ro" wpscan --url "$T/" --usernames admin --passwords /wl/passwords.txt --password-attack wp-login --random-user-agent --format cli-no-colour --no-banner > "$OUT/${TAG}_wpscan_passwords.txt" 2>&1

echo "== sqlmap"
run --entrypoint sqlmap kali -u "$T/wp-admin/admin-ajax.php?action=lab_item&id=1" -p id --batch --flush-session --dbms=mysql --technique=BU --level=2 --risk=1 \
  --current-user --current-db -D wp -T wp_lab_items --dump > "$OUT/${TAG}_sqlmap.txt" 2>&1
echo "== nikto"
run --entrypoint sh kali -c "nikto -h $T/ -maxtime 60s -nointeractive 2>&1 </dev/null" > "$OUT/${TAG}_nikto.txt" 2>&1
echo "== wapiti"
run --entrypoint sh kali -c "wapiti -u $T/ --scope domain -m xss,sql,file,exec --flush-session --max-scan-time 150 --max-links-per-page 60 -f txt -o /tmp/wap.txt >/dev/null 2>&1; cat /tmp/wap.txt" > "$OUT/${TAG}_wapiti.txt" 2>&1

echo "== ZAP baseline (passive)"
run zap zap-baseline.py -t "$T/" -m 1 -J "zap_baseline_${TAG}.json" -I > "$OUT/${TAG}_zap_baseline.txt" 2>&1
echo "== ZAP active scan, search page"
run zap zap-full-scan.py -t "$T/search/?q=test" -m 1 -T 5 -J "zap_search_${TAG}.json" -I > "$OUT/${TAG}_zap_search.txt" 2>&1
echo "== ZAP active scan, item route"
run zap zap-full-scan.py -t "$T/wp-admin/admin-ajax.php?action=lab_item&id=1" -m 1 -T 5 -J "zap_item_${TAG}.json" -I > "$OUT/${TAG}_zap_item.txt" 2>&1
for f in zap-out/zap_*_${TAG}.json; do cp "$f" "$OUT/$(basename "$f")"; done
sed -i "/^ Container /d" "$OUT/${TAG}"_*.txt
echo "outputs in $OUT/${TAG}_*"
