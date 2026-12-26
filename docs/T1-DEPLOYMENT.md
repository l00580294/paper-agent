# T1 deployment: single-host Docker Compose

This deployment keeps the upstream application architecture intact: one web container,
one Gunicorn worker with four threads (as defined by the existing Dockerfile), and a
separate one-shot crawl process launched by host cron. The live SQLite database and WAL
sidecars remain together on a local persistent Linux filesystem.

## Host prerequisites

- Linux with Docker Engine, the Docker Compose v2 plugin, Bash, GNU coreutils, util-linux
  `flock`, and `mountpoint`.
- `/opt/paper-agent/data` on a local persistent filesystem (not NFS/SMB).
- A physically separate backup disk mounted at `/mnt/paper-agent-backups`.
- A TLS reverse proxy or institutional VPN in front of the app. Compose binds the app
  to `127.0.0.1` by default; do not expose the shared-password app directly to the Internet.

## Initial setup

1. Clone this repository to `/opt/paper-agent` and check out the approved T1 branch/commit.
2. Create the data and backup directories after mounting the backup disk:
   `sudo install -d -o <service-user> -g <service-group> /opt/paper-agent/data`
   and `sudo install -d -o <service-user> -g <service-group> /mnt/paper-agent-backups/paper-agent`.
3. Confirm `findmnt -T /opt/paper-agent/data` reports a local filesystem and
   `mountpoint -q /mnt/paper-agent-backups` succeeds.
4. Copy `.env.example` to `.env` and add the existing required secrets and LLM settings.
   Apply `deploy/env.compose.example` by **replacing** the example `DATABASE_URL` and
   `LOGS_DIR` values (do not append duplicate keys), and adding `DATA_DIR`,
   `BACKUP_HOST_DIR`, `WEB_PORT`, and `BACKUP_RETENTION_DAYS`. Set `chmod 600 .env`.
   Never commit `.env` or paste its secrets into issues/PRs. The backup service does not
   load `.env` and receives only its explicit database/backup settings.
5. Check `DATA_DIR`, `BACKUP_HOST_DIR`, and `BACKUP_MOUNT` refer to the intended paths.
   The backup wrapper refuses to run if the backup disk is not mounted or if the destination
   resolves outside that mount.
6. Run `docker compose config --quiet`, then `docker compose build`, then
   `docker compose up -d web`. Verify the app through the VPN/reverse proxy.
7. Send a controlled test email with
   `TEST_NOTIFY_EMAIL=<controlled-recipient> docker compose run --rm --no-deps web python scripts/check_email.py`.
8. Run baseline tests in a Python 3.11 development environment:
   `python3.11 -m pytest tests/ -v -m "not slow"`.
9. Run one manual crawl and one backup. Restore the backup to a separate test directory/database
   and verify `PRAGMA integrity_check` and representative row counts.
10. Only after these checks pass, install `deploy/crontab.example` for the dedicated service
    account. Update both the crontab mount variables and `.env` if the backup mount changes.

## Scheduled operation

- `scripts/run_nightly.sh` blocks on a host lock and passes the original UTC schedule in
  `CRAWL_SCHEDULED_AT`. A delayed process therefore selects the intended scheduled hour,
  not the hour at which it finally acquires the lock.
- `scripts/run_backup.sh` checks the separate mount and destination path before launching
  the backup container. The backup container mounts `/data` read-only and writes only to
  the backup disk; the Python script uses SQLite's online backup API.
- Backup is scheduled independently at 00:20 UTC, ahead of the four possible crawl slots.
- Monitor `data/host-cron.log`, `data/logs/crawl.log`, backup logs, disk space, and the age
  of the most recent successful backup. Perform periodic restore drills; integrity-check
  success alone does not establish recoverability.

## T1 acceptance gates

- Schedule parsing: explicit UTC timestamp, explicit offset, malformed timestamp, and naive
  timestamp cases.
- Queue behavior: delayed invocations retain their intended hour; already-crawled projects
  are not repeated when a later slot acquired the lock first.
- Deployment scripts: valid Bash syntax; backup wrapper fails closed for an unmounted disk
  and for a destination outside the mounted backup filesystem.
- Backup behavior: online snapshot, read-only source, integrity check before publication,
  atomic replacement, stale/corrupt snapshot recovery, and failure cleanup.
- Operational gates: Compose validation/build, baseline pytest, test email, manual crawl,
  backup, and a real restore drill must be executed on the target host before cron is enabled.
