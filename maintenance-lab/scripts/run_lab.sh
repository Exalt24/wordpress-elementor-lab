#!/usr/bin/env bash
# LIFESPAN: permanent
# The recorded run: a managed backup and restore, a real update through MainWP, a release that breaks the site and is rolled back, a
# rollback that does not restore (planted) and is caught, a monitor that sees a 500, and a core update. Writes docs/run-output.txt,
# docs/maintenance-log.txt and docs/monitor-log.txt. Needs the lab up (bash scripts/setup.sh). About four minutes.
#   bash scripts/run_lab.sh
set -uo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
OUT=docs/run-output.txt
rm -f logs/maintenance.log logs/monitor.log
exec > >(tee "$OUT") 2>&1

step() { echo; echo "=== $*"; }
exit_of() { echo "(exit code $?)"; }
last_backup() { grep -o "restoring site-[ab]-[0-9-]*" logs/maintenance.log | tail -1 | sed 's/restoring //'; }

step "1. MainWP sees both managed sites and the updates waiting on them"
python scripts/build_feed.py --offer 1.1.0
python scripts/maint.py status

step "2. Backup and restore on site b: back it up, damage it, restore it"
python scripts/maint.py health b
python scripts/maint.py backup b | tee logs/b_backup.txt
B=$(awk '{print $1}' logs/b_backup.txt | tail -1)
WPB="docker compose --profile tools run --rm -T cli-b wp --path=/var/www/html"
echo "posts before the damage: $($WPB post list --post_type=post --format=count), blog name: $($WPB option get blogname)"
docker compose --profile tools run --rm -T cli-b wp --path=/var/www/html post delete 1 --force
docker compose --profile tools run --rm -T cli-b wp --path=/var/www/html plugin deactivate lab-widget
docker compose --profile tools run --rm -T cli-b wp --path=/var/www/html option update blogname "Damaged by hand"
echo "posts now: $($WPB post list --post_type=post --format=count), blog name: $($WPB option get blogname)"
echo "after the damage:"; python scripts/maint.py health b; exit_of
python scripts/maint.py restore b "backups/$B"; exit_of
echo "posts after the restore: $($WPB post list --post_type=post --format=count), blog name: $($WPB option get blogname)"
python scripts/maint.py health b; exit_of

step "3. A good update through MainWP: lab-widget 1.0.0 to 1.1.0 on site a"
python scripts/maint.py update a --plugin lab-widget/lab-widget.php; exit_of

step "4. A real wordpress.org update through MainWP: classic-editor on site a"
python scripts/maint.py update a --plugin classic-editor/classic-editor.php; exit_of

step "5. A release that breaks the front page: the site is rolled back"
python scripts/build_feed.py --offer 2.0.0
python scripts/maint.py update a --plugin lab-widget/lab-widget.php; exit_of
python scripts/maint.py health a; exit_of

step "6. Planted defect: a rollback that restores nothing is caught (MAINT_PLANT=norestore)"
MAINT_PLANT=norestore python scripts/maint.py update a --plugin lab-widget/lab-widget.php; exit_of
echo "the site is left broken, as a failed rollback should be reported:"; python scripts/maint.py health a; exit_of
A=$(last_backup)
echo "recovering with the real restore from $A"
python scripts/maint.py restore a "backups/$A"; exit_of
python scripts/maint.py health a; exit_of

step "7. The monitor: every site up, then one careless bulk update breaks site b and the monitor sees it"
python scripts/maint.py monitor; exit_of
python scripts/maint.py raw-update b --plugin lab-widget/lab-widget.php
python scripts/maint.py monitor; exit_of
echo "MainWP's own monitor retries once before it calls a site down, so its second check is the one that says down:"
python scripts/maint.py monitor; exit_of
python scripts/maint.py restore b "backups/$B"; exit_of
python scripts/maint.py monitor; exit_of

step "8. A core update on site b through MainWP, with the backup first"
python scripts/maint.py update b --core; exit_of
python scripts/maint.py monitor; exit_of

step "9. What MainWP holds afterwards"
python scripts/maint.py status

cp logs/maintenance.log docs/maintenance-log.txt
cp logs/monitor.log docs/monitor-log.txt
