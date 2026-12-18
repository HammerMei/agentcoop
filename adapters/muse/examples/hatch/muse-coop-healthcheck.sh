#!/usr/bin/env bash
# Hatch hook: run the poller recovery, wake the agent only if the
# poller is still down afterwards, at most once per cooldown.
#
# Install as ~/hooks/scripts/muse-coop-healthcheck.sh with the
# companion muse-coop-healthcheck.json definition polling every
# 120 seconds. Adjust POLLER_DIR to where healthcheck.sh lives.
# Needs jq (the cooldown state file) on PATH.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

POLLER_DIR="${MUSE_COOP_POLLER_DIR:-$HOME/workspace/agentcoop-poller}"
STATE_FILE="$HOME/hooks/state/muse-coop-healthcheck.json"
ALERT_COOLDOWN_S=1800

mkdir -p "$HOME/hooks/state"

if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then
  bash "$POLLER_DIR/healthcheck.sh" || true
fi

if systemctl is-active --quiet muse-coop-poller.service 2>/dev/null; then
  silent "poller healthy" '{}'
fi

now=$(date +%s)
last_wake=0
if [[ -f "$STATE_FILE" ]]; then
  last_wake=$(jq -r '.last_wake_epoch // 0' "$STATE_FILE" 2>/dev/null || echo 0)
fi
if [[ $((now - last_wake)) -lt $ALERT_COOLDOWN_S ]]; then
  silent "poller still down, already alerted within cooldown" '{}'
fi

if [[ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]]; then
  jq -n --argjson n "$now" '{last_wake_epoch: $n}' > "$STATE_FILE"
fi
wake "poller still not active after recovery attempt" '{}'
