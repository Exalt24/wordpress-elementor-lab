#!/usr/bin/env bash
# A separate WordPress on http://localhost:8087 (its own Compose project, so the Elementor lab's data is left alone) with the free Breakdance
# plugin from breakdance.com and one empty page for the builder. Run from the repository root:  bash breakdance-lab/scripts/setup.sh
# Stop and remove it:  docker compose -p breakdance-lab down -v
set -euo pipefail
cd "$(dirname "$0")/../.."
export MSYS_NO_PATHCONV=1
compose() { docker compose -p breakdance-lab "$@"; }
wp() { compose run --rm -T cli wp --path=/var/www/html "$@"; }

compose up -d db wordpress
for _ in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8087/ || true)
  [ "$code" != "000" ] && break
  sleep 3
done

wp core install --url=http://localhost:8087 --title="Breakdance Lab" --admin_user=admin --admin_password=admin-local-only --admin_email=lab@example.com --skip-email
wp plugin install https://breakdance.com/latest-stable.zip --activate
wp rewrite structure '/%postname%/' --hard
ID=$(wp post create --post_type=page --post_title="Website care plans" --post_name=care-plans --post_status=publish --porcelain | tail -1)
echo "$ID" > breakdance-lab/.page_id
echo "page id $ID written to breakdance-lab/.page_id"
wp plugin list --fields=name,status,version