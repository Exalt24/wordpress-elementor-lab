#!/usr/bin/env bash
# LIFESPAN: permanent
# The compromise exercise end to end on the lab's own WordPress: record a baseline of the clean site, check the clean site raises nothing, plant nine
# signs of a compromise, detect and score them, clean up from the findings, and check the site is clean again and verifies against the published checksums.
# Every step prints what it did; a step that does not give the expected result stops the run.
#   bash security-lab/scripts/run_incident.sh          (needs the lab from setup.sh; fix.sh has no bearing on it)
set -uo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
OUT=docs/outputs
mkdir -p out "$OUT"
PY=python
wp() { docker compose run --rm -T cli php -d memory_limit=512M /usr/local/bin/wp --path=/var/www/html "$@" 2> >(grep -v "wp-cli/cache" >&2); }
expect() {  # expect <wanted exit code> <got> <what>
  if [ "$1" != "$2" ]; then echo "STOP: $3 gave exit $2, expected $1"; exit 1; fi
}

echo "== 1. baseline of the clean site"
$PY scripts/incident.py snapshot --out out/baseline.json | tee "$OUT/incident_1_baseline.txt"
cp out/baseline.json "$OUT/incident_baseline.json"

echo "== 2. the clean site must raise nothing (false positive check)"
$PY scripts/incident.py detect --baseline out/baseline.json --out out/findings_clean.json | tee "$OUT/incident_2_detect_clean.txt"
expect 0 "${PIPESTATUS[0]}" "the check of the clean site"
{ echo "wp core verify-checksums:"; wp core verify-checksums 2>&1; echo; echo "wp plugin verify-checksums --all:"; wp plugin verify-checksums --all 2>&1; } | tee "$OUT/incident_2_checksums_clean.txt"

echo "== 3. plant nine signs of a compromise"
$PY scripts/plant_compromise.py --manifest out/planted.json | tee "$OUT/incident_3_planted.txt"
expect 0 "${PIPESTATUS[0]}" "planting"
cp out/planted.json "$OUT/incident_planted_manifest.json"
{ echo "wp core verify-checksums:"; wp core verify-checksums 2>&1; echo; echo "wp plugin verify-checksums --all:"; wp plugin verify-checksums --all 2>&1; } | tee "$OUT/incident_3_checksums_compromised.txt"

echo "== 4. detect"
$PY scripts/incident.py detect --baseline out/baseline.json --out out/findings_compromised.json | tee "$OUT/incident_4_detect_compromised.txt"
expect 1 "${PIPESTATUS[0]}" "detection on the compromised site"
cp out/findings_compromised.json "$OUT/incident_findings_compromised.json"

echo "== 5. score against what was planted"
$PY scripts/incident.py score --findings out/findings_compromised.json --manifest out/planted.json | tee "$OUT/incident_5_score.txt"
expect 0 "${PIPESTATUS[0]}" "scoring"

echo "== 6. clean up from the findings"
$PY scripts/incident.py plan --findings out/findings_compromised.json --run | tee "$OUT/incident_6_cleanup.txt"
expect 0 "${PIPESTATUS[0]}" "cleanup"

echo "== 7. detect again, then verify against the published checksums"
$PY scripts/incident.py detect --baseline out/baseline.json --out out/findings_after.json | tee "$OUT/incident_7_detect_after.txt"
expect 0 "${PIPESTATUS[0]}" "detection after the cleanup"
{ echo "wp core verify-checksums:"; wp core verify-checksums 2>&1; echo; echo "wp plugin verify-checksums --all:"; wp plugin verify-checksums --all 2>&1; echo; echo "administrators:"; wp user list --role=administrator --fields=user_login --format=csv; } | tee "$OUT/incident_7_checksums_after.txt"
sed -i '/^ Container /d' "$OUT"/incident_*.txt
echo "incident exercise passed: outputs in $OUT/incident_*"
