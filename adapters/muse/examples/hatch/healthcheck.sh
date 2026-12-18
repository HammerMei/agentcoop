#!/usr/bin/env bash
# Reinstalls and restarts the poller system unit if it is missing
# (a Hatch VM replacement wipes /etc) or not active. Idempotent
# and safe to run repeatedly: it exits at once, printing nothing,
# when the poller is healthy, and logs only when it recovers.
# Judge a recovery by the log's last timestamp, not by stdout.
#
# Keep this script, the unit source copy and the log in a
# directory that survives a VM replacement. Adjust POLLER_DIR.
#
# This must run as root (or with passwordless sudo for the cp and
# systemctl calls): copying into /etc/systemd/system/ and starting
# a system unit need it. Run as a plain user it fails silently,
# with the failure only in the log.
set -uo pipefail

POLLER_DIR="${MUSE_COOP_POLLER_DIR:-$HOME/workspace/agentcoop-poller}"
UNIT_SRC="$POLLER_DIR/muse-coop-poller.service"
UNIT_DST="/etc/systemd/system/muse-coop-poller.service"
LOG="$POLLER_DIR/healthcheck.log"

if systemctl is-active --quiet muse-coop-poller.service 2>/dev/null; then
  exit 0
fi

{
  echo "$(date -Iseconds) poller not active, recovering"
  cp "$UNIT_SRC" "$UNIT_DST"
  systemctl daemon-reload
  systemctl enable muse-coop-poller.service >/dev/null 2>&1
  # The unit carries StartLimitBurst=5: if it failed that many
  # times in the start-limit window (for example at boot, before
  # the network was up), it sits in start-limit-hit and a plain
  # start is refused. Clear the failed state first.
  systemctl reset-failed muse-coop-poller.service 2>/dev/null || true
  systemctl start muse-coop-poller.service
  sleep 3
  systemctl is-active muse-coop-poller.service
} >> "$LOG" 2>&1
