#!/usr/bin/env bash
# LIFESPAN: permanent
# Stands up the hosting lab: two name servers for the invented domain example.test, WordPress behind Caddy on HTTPS under www.example.test and
# shop.example.test, and the root certificate of Caddy's local authority copied to hosting-lab/out/caddy-root.crt for the checks.
#   bash hosting-lab/scripts/setup.sh      then:
#   python hosting-lab/scripts/dns_check.py rules example.test 127.0.0.1:5300
#   python hosting-lab/scripts/dns_check.py compare example.test 127.0.0.1:5300 127.0.0.1:5301
#   python hosting-lab/scripts/tls_check.py hosting-lab/out/caddy-root.crt www.example.test shop.example.test
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1   # Git Bash on Windows rewrites /var/www/html into a Windows path otherwise
wp() { docker compose run --rm -T cli php -d memory_limit=512M /usr/local/bin/wp --path=/var/www/html "$@" 2> >(grep -v "wp-cli/cache" >&2); }

docker compose up -d dns_old dns_new db wordpress caddy # LOAD-OK: one small local stack, torn down with `docker compose down -v` right after the checks
for _ in $(seq 1 40); do
  docker compose exec -T wordpress sh -c 'test -f /var/www/html/wp-config.php' 2>/dev/null && break
  sleep 3
done

wp core install --url=https://www.example.test:8443 --title="Hosting Lab" --admin_user=admin --admin_password=admin-local-only --admin_email=lab@example.com --skip-email
wp rewrite structure '/%postname%/' --hard

# Caddy makes the certificate for each name the first time it is asked, so ask both names once before the root is copied
for _ in $(seq 1 30); do
  code=$(curl -sk --resolve www.example.test:8443:127.0.0.1 -o /dev/null -w "%{http_code}" https://www.example.test:8443/ || true)
  [ "$code" != "000" ] && break
  sleep 2
done
curl -sk --resolve shop.example.test:8443:127.0.0.1 -o /dev/null https://shop.example.test:8443/ || true
mkdir -p out
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt out/caddy-root.crt
echo "name servers on 5300 (old) and 5301 (new); https on 8443; root certificate in hosting-lab/out/caddy-root.crt"
