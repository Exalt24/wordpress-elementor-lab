#!/usr/bin/env bash
# Rebuilds a Lovable design (the Crumb and Co bakery page in lovable-lab/design) as an Elementor page on the lab WordPress, from nothing, and screenshots it.
#   bash lovable-lab/scripts/run_lab.sh
# Needs Docker, Python 3, Node with Playwright (npm install -g playwright). Stands the lab up with scripts/setup.sh when it is not running.
set -euo pipefail
cd "$(dirname "$0")/../.."
export MSYS_NO_PATHCONV=1
wp() { docker compose run --rm -T cli wp --path=/var/www/html "$@"; }
start=$(date +%s)

docker compose up -d db wordpress
if ! curl -fs -o /dev/null http://localhost:8087/wp-login.php; then
  bash scripts/setup.sh
fi
# Contact Form 7 6.1.4 is the newest release that runs on the WordPress 6.9 image the lab uses
wp plugin is-installed contact-form-7 || wp plugin install contact-form-7 --version=6.1.4 --activate
wp plugin activate contact-form-7 >/dev/null 2>&1 || true

# the images Lovable generated, into the media library
docker compose exec -T wordpress mkdir -p /var/www/html/wp-content/uploads/lovable
urls=()
for n in 1 2 3 4; do
  docker compose cp "lovable-lab/design/assets/img$n.jpg" "wordpress:/var/www/html/wp-content/uploads/lovable/img$n.jpg"
done
docker compose exec -T wordpress chmod -R a+rX /var/www/html/wp-content/uploads/lovable
for n in 1 2 3 4; do
  id=$(wp media import "/var/www/html/wp-content/uploads/lovable/img$n.jpg" --porcelain | tail -1 | tr -d '\r')
  urls+=("$(wp post get "$id" --field=guid | tail -1 | tr -d '\r')")
done

# the contact form: three fields and a button, styled by wp/mu-plugins/crumb-bakery-style.php
form_id=$(wp post list --post_type=wpcf7_contact_form --field=ID | tail -1 | tr -d '\r')
docker compose cp lovable-lab/design/contact-form.txt wordpress:/var/www/html/wp-content/uploads/lovable/contact-form.txt
docker compose exec -T wordpress chmod a+r /var/www/html/wp-content/uploads/lovable/contact-form.txt
wp eval "update_post_meta($form_id, '_form', file_get_contents('/var/www/html/wp-content/uploads/lovable/contact-form.txt'));"

tmp=lovable-lab/.tree.json      # a relative path: Git Bash's /tmp is not a path the Windows Python can open
python lovable-lab/scripts/build_bakery_tree.py "$tmp" "${urls[0]}" "${urls[1]}" "${urls[2]}" "${urls[3]}" "$form_id"
python scripts/elementor_draft.py push-tree "$tmp" --title "Crumb and Co bakery" --slug crumb-and-co --promote --shot lovable-lab/docs/editor_check.png
rm -f "$tmp"
node lovable-lab/scripts/shoot_scrolled.cjs lovable-lab/docs http://localhost:8087/crumb-and-co/ live
echo "lab rebuilt in $(( $(date +%s) - start )) seconds"
