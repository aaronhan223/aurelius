#!/usr/bin/env bash
# Guarded daily-briefing runner — idempotent per day, resilient to reboots/downtime.
#
# Why this exists: plain cron does NOT back-fill a job missed while the host was
# down (e.g. the machine rebooted past the scheduled time). So you can schedule
# SEVERAL attempts per weekday plus an @reboot attempt, and this guard makes them
# safe:
#   • runs on weekdays only (Mon-Fri),
#   • exits immediately if today's briefing was already produced (prevents
#     duplicate emails across retry slots and across hosts sharing this folder),
#   • uses flock so two overlapping attempts never run at once.
#
# Example crontab (server local time):
#   30 7  * * 1-5  /path/to/aurelius/run_briefing.sh
#   30 12 * * 1-5  /path/to/aurelius/run_briefing.sh   # catch-up if down at 7:30
#   @reboot        /path/to/aurelius/run_briefing.sh
set -u

# Project dir = where this script lives; works wherever you clone it.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${AURELIUS_PYTHON:-python3}"   # override with: export AURELIUS_PYTHON=/path/to/python
cd "$DIR" || exit 1

# Weekdays only. date +%u -> 1=Mon ... 7=Sun.
[ "$(date +%u)" -ge 6 ] && exit 0

TODAY=$(date +%F)
mkdir -p "$DIR/reports"

# Single-flight: bail if another attempt holds the lock.
exec 9>"$DIR/reports/.briefing.lock" || exit 1
flock -n 9 || exit 0

# Already produced today? Then stop (idempotent — no duplicate email).
if ls "$DIR/reports/$TODAY"-*-briefing.md >/dev/null 2>&1; then
    exit 0
fi

"$PY" main.py daily --email --no-stream >> "$DIR/reports/cron.log" 2>&1
