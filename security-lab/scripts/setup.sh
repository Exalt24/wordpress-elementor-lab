#!/usr/bin/env bash
# LIFESPAN: permanent
# Builds the security lab's WordPress from nothing: the site, three users, two pages that carry the plugin's shortcodes, an old release of a real
# wordpress.org plugin and the deliberately vulnerable lab-demo plugin. LAB_PLUGIN=./plugin-fixed bash security-lab/scripts/setup.sh builds the
# repaired version instead. The site answers on http://127.0.0.1:8097 only.
#   bash security-lab/scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1   # Git Bash on Windows rewrites /var/www/html into a Windows path otherwise
wp() { docker compose run --rm -T cli php -d memory_limit=512M /usr/local/bin/wp --path=/var/www/html "$@" 2> >(grep -v "wp-cli/cache" >&2); }

docker compose up -d db wordpress # LOAD-OK: one small local stack, torn down with `docker compose down -v` after the run
for _ in $(seq 1 40); do
  docker compose exec -T wordpress sh -c 'test -f /var/www/html/wp-config.php' 2>/dev/null && break
  sleep 3
done

wp core install --url=http://localhost:8097 --title="Security Lab" --admin_user=admin --admin_password=welcome123 --admin_email=admin@example.test --skip-email
wp rewrite structure '/%postname%/' --hard
wp user create maria.editor maria@example.test --role=editor --user_pass='Zx9-lab-only-editor' || true
wp user create shop.manager shop@example.test --role=author --user_pass='Zx9-lab-only-author' || true

# An old release of a real plugin from wordpress.org, so the scanner has an outdated component to name. It is installed from the official download and never modified here.
wp plugin install contact-form-7 --version=5.8 --activate
wp plugin activate lab-demo
wp post create --post_type=page --post_status=publish --post_title="Search" --post_name=search --post_content='[lab_search]'
wp post create --post_type=page --post_status=publish --post_title="Guestbook" --post_name=guestbook --post_content='[lab_guestbook]'
wp post create --post_status=publish --post_title="Opening notice" --post_content="The shop opens on Monday."

curl -s -o /dev/null -w "front page: HTTP %{http_code}\n" http://127.0.0.1:8097/
echo "lab ready on http://127.0.0.1:8097 (admin / welcome123, a deliberately weak lab password)"
