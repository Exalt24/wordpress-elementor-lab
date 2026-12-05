#!/usr/bin/env bash
# LIFESPAN: permanent
# Stands up the checkout lab from nothing: WordPress and MariaDB in Docker, WooCommerce, a Philippine shop with product categories, simple, variable and
# grouped products, a flat rate and a free shipping rule, a percentage coupon, and cash on delivery and bank transfer payments.
#   bash checkout-lab/scripts/setup.sh      then:   python checkout-lab/scripts/checkout_check.py http://localhost:8094
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1   # Git Bash on Windows rewrites /var/www/html into a Windows path otherwise
# WooCommerce loads more than the 128 MB PHP default allows once its CLI commands are registered, so WP-CLI runs with 512 MB
wp() { docker compose run --rm -T cli php -d memory_limit=512M /usr/local/bin/wp --path=/var/www/html "$@" 2> >(grep -v "wp-cli/cache" >&2); }

docker compose up -d db wordpress
for _ in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8094/ || true)
  [ "$code" != "000" ] && break
  sleep 3
done

wp core install --url=http://localhost:8094 --title="Checkout Lab" --admin_user=admin --admin_password=admin-local-only --admin_email=lab@example.com --skip-email
wp rewrite structure '/%postname%/' --hard
wp plugin install woocommerce --activate
wp wc tool run install_pages --user=admin > /dev/null
wp option update woocommerce_default_country PH
wp option update woocommerce_currency PHP
wp option update woocommerce_calc_taxes no
wp option update woocommerce_enable_guest_checkout yes
wp wc payment_gateway update cod --enabled=true --user=admin > /dev/null
wp wc payment_gateway update bacs --enabled=true --user=admin > /dev/null

TEA=$(wp wc product_cat create --name="Tea and coffee" --user=admin --porcelain)
BOX=$(wp wc product_cat create --name="Gift boxes" --user=admin --porcelain)
P1=$(wp wc product create --name="Barako coffee 250 g" --type=simple --regular_price=420 --categories="[{\"id\":$TEA}]" --user=admin --porcelain)
P2=$(wp wc product create --name="Calamansi honey" --type=simple --regular_price=380 --categories="[{\"id\":$TEA}]" --user=admin --porcelain)
PV=$(wp wc product create --name="Tea sampler" --type=variable --categories="[{\"id\":$TEA}]" --attributes='[{"name":"Size","options":["Small","Large"],"variation":true,"visible":true}]' --user=admin --porcelain)
wp wc product_variation create "$PV" --regular_price=500 --attributes='[{"name":"Size","option":"Small"}]' --user=admin --porcelain > /dev/null
wp wc product_variation create "$PV" --regular_price=900 --attributes='[{"name":"Size","option":"Large"}]' --user=admin --porcelain > /dev/null
PG=$(wp wc product create --name="Merienda gift box" --type=grouped --grouped_products="[$P1,$P2]" --categories="[{\"id\":$BOX}]" --user=admin --porcelain)

ZONE=$(wp wc shipping_zone create --name="Philippines" --user=admin --porcelain)
# the zone's country is set through WooCommerce's own PHP class, since the wc CLI has no command to change a zone's locations
wp eval '$z = new WC_Shipping_Zone('"$ZONE"'); $z->add_location("PH", "country"); $z->save();'
wp wc shipping_zone_method create "$ZONE" --method_id=flat_rate --settings='{"cost":"150","tax_status":"none"}' --user=admin --porcelain > /dev/null
wp wc shipping_zone_method create "$ZONE" --method_id=free_shipping --settings='{"requires":"min_amount","min_amount":"1500"}' --user=admin --porcelain > /dev/null
wp wc shop_coupon create --code=WELCOME10 --discount_type=percent --amount=10 --user=admin --porcelain > /dev/null

echo "products: simple $P1 $P2, variable $PV, grouped $PG; shipping zone $ZONE; coupon WELCOME10"
