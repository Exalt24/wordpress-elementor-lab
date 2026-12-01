# maintenance-lab

![The MainWP Dashboard's Sites page listing the two managed WordPress sites after the recorded run](docs/mainwp-sites.png)

*The hub's MainWP Sites page after the recorded run: both sites connected, with the updates still waiting (the planted 2.0.0 release among them) and the core update offered to site A. The warning about email is the dashboard's own, because the lab container has no mail server.*

Three WordPress sites in Docker, run the way an agency runs client sites: MainWP Dashboard on one, the MainWP Child plugin on the other two, updates pushed through MainWP with a verified backup first, a rollback when the site breaks, and a monitor that logs every site.

The hub (port 8093) runs the free MainWP Dashboard plugin. `site-a` (8094) and `site-b` (8095) run the free MainWP Child plugin and are connected to the hub through MainWP's REST API. It is a separate compose project from `genesis-lab/`, in the same pattern (one MariaDB, WordPress 6 on Apache, WP-CLI as a tools profile), because the genesis sync overwrites PROD's database with DEV's and would erase the MainWP link.

## What is in it

| Part | What it does |
|---|---|
| `docker-compose.yml`, `scripts/setup.sh` | The hub and two managed sites on one MariaDB, WordPress and WP-CLI installed, MainWP Dashboard and Child activated, a REST key made, both sites added to the dashboard. Safe to run again |
| `scripts/maint.py` | `status`, `health`, `backup`, `restore`, `update` (the safe run), `raw-update` (the careless run, for the monitor demo) and `monitor` |
| `scripts/maintlib.py` | The decisions, with no Docker in them: what a healthy page is, whether a backup can be trusted, whether a restore put the site back, and the whole update-then-rollback run |
| `mu-plugins/lab-update-feed.php`, `feed-src/` | A small update feed, the way a vendor's private update server works: a `lab-widget` plugin in three releases, 1.0.0, 1.1.0 and a planted bad 2.0.0, offered to the sites from `feed/feed.json` and installed through MainWP like any other update |
| `scripts/run_lab.sh` | The recorded run: `docs/run-output.txt`, `docs/maintenance-log.txt`, `docs/monitor-log.txt` |
| `tests/test_maint.py`, `tests/mutation_check.py` | Offline tests against a fake lab, and a script that breaks the decisions one at a time and needs a test to go red each time. CI runs both |

## What the run showed

`bash scripts/setup.sh` builds all three sites from nothing in about two minutes, and `bash scripts/run_lab.sh` then runs everything below in about three. The output is kept in [docs/run-output.txt](docs/run-output.txt).

- **A backup and a restore.** `maint.py backup` writes a database dump and an archive of the whole WordPress folder, records their hashes and a snapshot (core version, every plugin version, a hash of every plugin and core file, the options row count), and verifies all of it before anything relies on it. On `site-b` the run took a backup, deleted the sample post, deactivated `lab-widget` and renamed the site by hand (the health check went red on the missing marker), restored, and got the post, the name and the plugin back with the snapshot matching.
- **Updates through MainWP.** The safe run checks the site, takes and verifies the backup, then calls MainWP's REST route to update the plugin on the child site, and checks the site again. It applied `lab-widget` 1.0.0 to 1.1.0 and the real wordpress.org plugin Classic Editor 1.6.3 to 1.7.0 on `site-a`, and a WordPress core update 6.9.4 to 7.1.5 on `site-b`, each healthy afterwards.
- **A bad release, rolled back.** Release 2.0.0 of `lab-widget` calls a function that does not exist on the front end only, so the update itself succeeds and wp-admin keeps working while every public page returns a 500. The run saw `HTTP 500` after the update, restored the backup, re-synced the dashboard and checked that the plugin versions, the file hash and the options matched the pre-update snapshot before it called the rollback good (exit code 10).
- **A rollback that restores nothing, caught.** `MAINT_PLANT=norestore` makes the restore a no-op. The run reported `ROLLBACK-FAILED` with the three differences it found (the plugin version, the file hash and the options count) and exit code 20, and the site stayed broken, as a failed rollback should be reported. The real restore then put it right.
- **A monitor over every site.** `maint.py monitor` checks the front page (with its marker) and the login page of each site and asks MainWP's own uptime monitor, and writes one line per site to `logs/monitor.log`. After a careless MainWP bulk update with no backup and no check broke `site-b`, the monitor logged `CHECK-DOWN ... HTTP 500` for it at once. MainWP's own monitor said `up` for that first 500 and `down` on its second check, because it retries once before it calls a site down.

The log lines of the bad release and of the planted failure are in [docs/maintenance-log.txt](docs/maintenance-log.txt), and the monitor's in [docs/monitor-log.txt](docs/monitor-log.txt).

## What the tests catch

`python tests/test_maint.py` runs 81 offline checks and `python tests/mutation_check.py` breaks the decisions 43 ways, each of which turns a test red. A fake lab stands in for Docker, WP-CLI and MainWP, and each defect that matters is planted in it:

- **The health check.** A 500, a 502, a 404, no answer, an empty page, the critical error screen served with a 200, a fatal error printed into the page, a missing marker, a slow page and a login page without its form must each fail the site. The mutations include a check that ignores a 500 and one that ignores the critical error screen.
- **The backup.** An empty database dump, one cut off at 900 bytes, one changed after it was written, a wrong hash, a dump with no options table, an empty archive, an archive with no plugins folder and one with no core files are each refused, and the update does not start.
- **The restore.** A restore that does nothing, one that raises an error halfway, one that brings the site up on the wrong plugin version and one that brings the versions back and leaves the site down are each reported as a failed rollback and never as a good one.
- **The run.** A site that is already down is not touched, an update that moves no version is told apart from a good one, the dashboard is re-synced after a rollback, and the five outcomes have five different exit codes.
- **The monitor.** A site answering 500 is down even when the dashboard monitor still says up, and the other way round.

## Run it

Needs Docker, Python 3, `bash` and `curl`. Start the containers one at a time if the machine is busy: `setup.sh` already does.

```
bash scripts/setup.sh
python scripts/maint.py status
python scripts/maint.py update a --plugin lab-widget/lab-widget.php
python scripts/maint.py monitor
python tests/test_maint.py && python tests/mutation_check.py
```

To offer a different release, `python scripts/build_feed.py --offer 2.0.0` (or 1.1.0) and run the update again. The hub is at `http://localhost:8093/wp-admin` and the sites at `http://localhost:8094` and `http://localhost:8095`, with the login `admin` / `admin-local-only`. The sites use the address `host.docker.internal` so the hub, the sites and a browser on the host reach each other at the same name. `docker compose down -v` removes everything; `backups/` and `logs/` are not committed.

## Limits

- **Local Docker over plain HTTP.** MainWP's REST API only answers HTTPS or a local request, so the scripts call it from inside the hub container. A real dashboard would use HTTPS with a certificate.
- **The dashboard screens were not clicked through.** Everything above went through MainWP's REST API and WP-CLI; the Dashboard's Sites page was opened once for the screenshot at the top.
- **A dashboard sync failed once.** Right after `site-b` was restored from the older backup, the dashboard's re-sync returned no data (the script tried twice); the next calls to the same site through MainWP, including the core update, worked. I did not find the cause.
- **The bad release is mine.** `lab-widget` 2.0.0 models a vendor update that breaks the front end; no third-party release was broken on purpose. The Classic Editor and core updates were real wordpress.org updates and went through cleanly.
- **The backup is my own script**, a database dump plus an archive of the WordPress folder with hashes and a snapshot. It is not UpdraftPlus, WPvivid or All-in-One WP Migration, it keeps no copy off the machine, and it is not scheduled, incremental or encrypted. I have not used those three plugins.
- **The rollback was run live for a plugin, not for core.** The core update went through healthy, so its restore path was never needed. The restore replaces the whole WordPress folder, so the same code would restore core, but that is not shown.
- **Free MainWP only.** No paid MainWP extensions (their backup, reporting or premium plugin update features) and no Elementor Pro, Divi or WPBakery.
- **Two managed sites.** The monitor runs on demand; I have not run it as a scheduled job, and nothing here shows how MainWP behaves at fifty sites.
- **WordPress 7.1.5.** The core update moved site-b to the current release at the time of the run; its database upgrade screen was not opened.
