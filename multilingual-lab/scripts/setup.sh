#!/usr/bin/env bash
# LIFESPAN: permanent
# Stands up the multilingual lab from nothing: WordPress and MariaDB in Docker, the free Polylang plugin, English and Portuguese, a home page and an
# about page in both languages linked as translations of each other.
#   bash multilingual-lab/scripts/setup.sh      then:   python multilingual-lab/scripts/hreflang_audit.py http://localhost:8093/
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1   # Git Bash on Windows rewrites /var/www/html into a Windows path otherwise
wp() { docker compose run --rm -T cli wp --path=/var/www/html "$@"; }

docker compose up -d db wordpress
for _ in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8093/ || true)
  [ "$code" != "000" ] && break
  sleep 3
done

wp core install --url=http://localhost:8093 --title="Multilingual Lab" --admin_user=admin --admin_password=admin-local-only --admin_email=lab@example.com --skip-email
wp rewrite structure '/%postname%/' --hard
wp plugin install polylang --activate
# Polylang's free plugin has no WP-CLI command, so the two languages are added through its own PHP API (the first one added becomes the default)
wp eval 'PLL()->model->languages->add(["name"=>"English","slug"=>"en","locale"=>"en_US","rtl"=>0,"term_group"=>1,"flag"=>"us"]); PLL()->model->languages->add(["name"=>"Portugues","slug"=>"pt","locale"=>"pt_PT","rtl"=>0,"term_group"=>2,"flag"=>"pt"]);' > /dev/null

EN_HOME=$(wp post create --post_type=page --post_title="Welcome" --post_name=welcome --post_status=publish --porcelain --post_content="A small shop that ships in English and Portuguese." | tail -1)
PT_HOME=$(wp post create --post_type=page --post_title="Bem-vindo" --post_name=bem-vindo --post_status=publish --porcelain --post_content="Uma pequena loja que envia em inglês e em português." | tail -1)
EN_ABOUT=$(wp post create --post_type=page --post_title="About us" --post_name=about --post_status=publish --porcelain --post_content="Two languages, one catalogue." | tail -1)
PT_ABOUT=$(wp post create --post_type=page --post_title="Sobre nós" --post_name=sobre --post_status=publish --porcelain --post_content="Duas línguas, um catálogo." | tail -1)
wp eval "pll_set_post_language($EN_HOME,'en'); pll_set_post_language($PT_HOME,'pt'); pll_save_post_translations(['en'=>$EN_HOME,'pt'=>$PT_HOME]);"
wp eval "pll_set_post_language($EN_ABOUT,'en'); pll_set_post_language($PT_ABOUT,'pt'); pll_save_post_translations(['en'=>$EN_ABOUT,'pt'=>$PT_ABOUT]);"
wp option update show_on_front page
wp option update page_on_front "$EN_HOME"
echo "home pages $EN_HOME (en) and $PT_HOME (pt), about pages $EN_ABOUT (en) and $PT_ABOUT (pt)"
