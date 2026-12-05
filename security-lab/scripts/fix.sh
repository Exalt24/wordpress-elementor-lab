#!/usr/bin/env bash
# LIFESPAN: permanent
# Applies the fixes to the running lab: mounts the repaired plugin in place of the vulnerable one, sets a long random administrator password, updates
# the outdated real plugin, and clears the data the attacks left behind (the guestbook lines, the probe option, the login lockout counters).
#   bash security-lab/scripts/fix.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
wp() { docker compose run --rm -T cli php -d memory_limit=512M /usr/local/bin/wp --path=/var/www/html "$@" 2> >(grep -v "wp-cli/cache" >&2); }

mkdir -p out
printf 'LAB_PLUGIN=./plugin-fixed\n' > .env     # every later docker compose command in this folder now mounts the repaired plugin
docker compose up -d wordpress # LOAD-OK: recreates the one web container with the repaired plugin mounted

for _ in $(seq 1 30); do
  curl -s -o /dev/null http://127.0.0.1:8097/ && break
  sleep 2
done

pw="$(python -c "import secrets; print(secrets.token_urlsafe(18))")"
wp user update admin --user_pass="$pw"
printf '%s' "$pw" > out/admin_password.txt

wp plugin update contact-form-7     # the outdated real plugin: 5.8 to the current release

wp db query "DELETE FROM wp_lab_guestbook"
wp option delete lab_probe_marker || true
wp transient delete --all
echo "fixed plugin mounted (version $(wp plugin get lab-demo --field=version)), administrator password rotated into security-lab/out/admin_password.txt"
