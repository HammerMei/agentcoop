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
# This must run as root, or as a plain user with passwordless sudo
# for the cp and systemctl calls: copying into
# /etc/systemd/system/ and starting a system unit need it, and
# passwordless sudo only permits an explicit privileged invocation,
# so the recovery block elevates itself with sudo -n when it is not
# already root. With neither, it fails silently, with the failure
# only in the log.
set -uo pipefail

# Run a recovery command with the privilege it needs: directly as
# root, through sudo -n as a plain user (never prompt: a hook has
# nobody to answer).
priv() {
  if [[ "$EUID" -eq 0 ]]; then
    "$@"
  else
    sudo -n "$@"
  fi
}

POLLER_DIR="${MUSE_COOP_POLLER_DIR:-$HOME/workspace/agentcoop-poller}"
UNIT_SRC="$POLLER_DIR/muse-coop-poller.service"
UNIT_DST="/etc/systemd/system/muse-coop-poller.service"
LOG="$POLLER_DIR/healthcheck.log"

if systemctl is-active --quiet muse-coop-poller.service 2>/dev/null; then
  exit 0
fi

# A poller that exited 2 (broken config) or 78 (refused token or a
# certificate that is not the pin) is waiting for an operator fix:
# the unit's RestartPreventExitStatus stops systemd restarting it,
# but that does not stop this script's manual start, which would
# recreate the restart loop every poll. Log and leave it down; the
# healthcheck hook still sees it inactive and wakes the agent. Once
# the operator fixes the cause, a manual systemctl start (or
# reset-failed) clears the status and recovery resumes.
exec_status=$(systemctl show -p ExecMainStatus --value \
  muse-coop-poller.service 2>/dev/null) || exec_status=""
if [[ "$exec_status" == "2" || "$exec_status" == "78" ]]; then
  echo "$(date -Iseconds) poller exited $exec_status (config, token or pin); not restarting, waiting for an operator fix" >> "$LOG"
  exit 0
fi

{
  echo "$(date -Iseconds) poller not active, recovering"
  priv cp "$UNIT_SRC" "$UNIT_DST"
  priv systemctl daemon-reload
  priv systemctl enable muse-coop-poller.service >/dev/null 2>&1
  # The unit carries StartLimitBurst=5: if it failed that many
  # times in the start-limit window (for example at boot, before
  # the network was up), it sits in start-limit-hit and a plain
  # start is refused. Clear the failed state first.
  priv systemctl reset-failed muse-coop-poller.service 2>/dev/null || true
  priv systemctl start muse-coop-poller.service
  sleep 3
  systemctl is-active muse-coop-poller.service
} >> "$LOG" 2>&1
