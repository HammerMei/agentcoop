#!/usr/bin/env bash
# Hatch hook detector for the AgentCoop Muse adapter.
#
# Install as ~/hooks/scripts/agentcoop-inbox.sh with the companion
# agentcoop-inbox.json definition polling every 10 seconds. Unlike
# the generic templates/hook-detect.sh, which only prints text, this
# answers in the Hatch hook protocol: silent when there is nothing
# to do, wake (with the wake_id and inbox path) when a turn is
# pending and this poll claimed it. The claim is atomic, so one
# turn wakes one worker. No secrets, no network calls.
#
# The claim marker is scoped to the current boot,
# claimed/<wake_id>.<boot_id>, exactly as in the generic template:
# a worker does not survive a VM restart, so a claim left by a
# previous boot must not block the turn until the gateway lease
# expires. After a restart the boot id differs and the first poll
# re-wakes the turn; within one boot the atomic noclobber claim
# still wakes only one worker, however long the turn takes (there
# is deliberately no claim TTL). A claim with no boot suffix came
# from a pre-upgrade copy of this script: it still blocks when it
# was created during this boot (mtime at or after the boot time),
# so upgrading mid-turn cannot wake a second worker, and one that
# predates the boot is stale and ignored. If the boot id cannot be
# read, any claim for the turn (scoped or not) blocks: the script
# cannot tell which boot claimed it, and waking a second worker is
# the worse failure. Only a turn with no claim at all gets the
# unscoped marker in that case.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

# Replace with your adapter state directory if it differs.
STATE_DIR="${MUSE_COOP_STATE_DIR:-$HOME/.muse-coop}"
# Boot identity sources; overridable so tests can simulate a restart.
BOOT_ID_FILE="${MUSE_COOP_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}"
PROC_STAT_FILE="${MUSE_COOP_PROC_STAT_FILE:-/proc/stat}"
pending_dir="$STATE_DIR/pending"
claimed_dir="$STATE_DIR/claimed"

boot_id=""
if [[ -r "$BOOT_ID_FILE" ]]; then
  IFS= read -r boot_id < "$BOOT_ID_FILE" || true
fi
# Only a plain token may go into the claim filename.
if [[ ! "$boot_id" =~ ^[A-Za-z0-9-]+$ ]]; then
  boot_id=""
fi

boot_time=""
if [[ -n "$boot_id" && -r "$PROC_STAT_FILE" ]]; then
  while read -r key value _; do
    if [[ "$key" == "btime" ]]; then
      boot_time="$value"
      break
    fi
  done < "$PROC_STAT_FILE"
  if [[ ! "$boot_time" =~ ^[0-9]+$ ]]; then
    boot_time=""
  fi
fi

if [[ ! -d "$pending_dir" ]]; then
  silent "no inbox" '{}'
fi

for turn in "$pending_dir"/*.json; do
  [[ -e "$turn" ]] || continue
  wake_id=$(basename "$turn" .json)
  mkdir -p "$claimed_dir"
  if [[ "${HATCH_HOOK_DRY_RUN:-0}" == "1" ]]; then
    silent "dry run, pending turn present" "{\"wake_id\":\"$wake_id\"}"
  fi
  if [[ -n "$boot_id" ]]; then
    # Honour a pre-upgrade claim made during this boot. When the
    # boot time or the claim's mtime cannot be read, err on the
    # side of not waking a second worker.
    if [[ -e "$claimed_dir/$wake_id" ]]; then
      # GNU stat first, BSD stat (macOS) as fallback.
      legacy_mtime=$(stat -c %Y "$claimed_dir/$wake_id" 2>/dev/null \
        || stat -f %m "$claimed_dir/$wake_id" 2>/dev/null) \
        || legacy_mtime=""
      if [[ ! "$legacy_mtime" =~ ^[0-9]+$ ]]; then
        continue
      fi
      if [[ -z "$boot_time" || "$legacy_mtime" -ge "$boot_time" ]]; then
        continue
      fi
    fi
    claim="$claimed_dir/$wake_id.$boot_id"
  else
    # No boot id: a scoped claim from an earlier poll (when the
    # boot id was readable) must still block, or this poll would
    # create the unscoped marker and wake a second worker.
    for existing in "$claimed_dir/$wake_id" \
            "$claimed_dir/$wake_id".*; do
      [[ -e "$existing" ]] && continue 2
    done
    claim="$claimed_dir/$wake_id"
  fi
  # Atomic claim: noclobber create fails if another poll claimed it.
  if (set -C; : > "$claim") 2>/dev/null; then
    wake "AgentCoop turn pending" "{\"wake_id\":\"$wake_id\",\"inbox\":\"$turn\"}"
  fi
done

silent "no unclaimed pending turn" '{}'
