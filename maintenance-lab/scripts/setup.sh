#!/usr/bin/env bash
# LIFESPAN: permanent
# Stands up the maintenance lab from nothing and can be run again: one MariaDB, the hub (8093) with MainWP Dashboard, and two managed sites
# (8094 and 8095) with the MainWP Child plugin, all three connected through MainWP's REST API. Containers start one at a time.
#   bash scripts/setup.sh          then   python scripts/maint.py status
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1   # Git Bash on Windows rewrites /var/www/html into a Windows path otherwise
mkdir -p backups logs feed
python scripts/build_feed.py --offer 1.0.0

wp() { local s=$1; shift; docker compose --profile tools run --rm -T "cli-$s" wp --path=/var/www/html "$@"; }
wait_for() {  # a site answers on its port (any HTTP status), up to two minutes
  for _ in $(seq 1 40); do
    code=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost:$1/" || true)
    [ "$code" != "000" ] && return 0
    sleep 3
  done
  echo "port $1 never answered"; return 1
}

docker compose up -d db
docker compose up -d hub;    wait_for 8093
docker compose up -d site-a; wait_for 8094
docker compose up -d site-b; wait_for 8095

# the sites use host.docker.internal so the hub, the sites and a browser on the host all reach each other at the same address
declare -A PORT=([hub]=8093 [a]=8094 [b]=8095)
declare -A TITLE=([hub]="Lab Hub" [a]="Lab Site A" [b]="Lab Site B")
for s in hub a b; do
  wp "$s" core is-installed 2>/dev/null || wp "$s" core install --url="http://host.docker.internal:${PORT[$s]}" --title="${TITLE[$s]}" --admin_user=admin --admin_password=admin-local-only --admin_email=lab@example.com --skip-email
done

wp hub plugin is-installed mainwp 2>/dev/null || wp hub plugin install mainwp
wp hub plugin activate mainwp
for s in a b; do
  wp "$s" plugin is-installed mainwp-child 2>/dev/null || wp "$s" plugin install mainwp-child
  wp "$s" plugin activate mainwp-child
  wp "$s" plugin is-installed lab-widget 2>/dev/null || wp "$s" plugin install http://host.docker.internal:8093/lab-feed/lab-widget-1.0.0.zip
  wp "$s" plugin activate lab-widget
done
# an older release of a real wordpress.org plugin, so there is a genuine update to apply
wp a plugin is-installed classic-editor 2>/dev/null || wp a plugin install classic-editor --version=1.6.3
wp a plugin activate classic-editor

# a REST key for the dashboard, made when there is none or the saved one no longer works (the key file is a local secret, never committed)
mw() { local m=$1 p=$2; shift 2; docker compose exec -T hub curl -s -u "$(cat .mainwp_key)" -X "$m" "http://127.0.0.1/index.php?rest_route=/mainwp/v2/$p" "$@"; }
if [ ! -s .mainwp_key ] || ! mw GET sites | grep -q '"success":1'; then
  wp hub --user=admin eval '$ck="ck_".bin2hex(random_bytes(16)); $cs="cs_".bin2hex(random_bytes(16)); MainWP\Dashboard\MainWP_DB::instance()->insert_rest_api_key($ck,$cs,"read_write","lab driver",1); echo "KEY:".$ck.":".$cs;' | grep -o 'KEY:.*' | sed 's/^KEY://' > .mainwp_key
fi

# connect each managed site to the dashboard (skipped when it is already there)
for s in a b; do
  url="http://host.docker.internal:${PORT[$s]}"
  if mw GET sites | grep -q "host.docker.internal:${PORT[$s]}"; then
    echo "site $s is already connected"
  else
    mw POST sites/add --data-urlencode "url=$url" --data-urlencode "admin=admin" --data-urlencode "adminpassword=admin-local-only" --data-urlencode "name=${TITLE[$s]}" --data-urlencode "ssl_verify=0" | head -c 300; echo
  fi
done
echo "lab is up: hub http://localhost:8093/wp-admin (MainWP Dashboard), sites http://localhost:8094 and http://localhost:8095, login admin / admin-local-only"
