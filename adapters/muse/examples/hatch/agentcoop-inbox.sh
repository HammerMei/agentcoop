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
# re-wakes the turn; within one boot a fresh claim still wakes
# exactly one worker.
#
# The marker carries claim_id, claimed_at, boot_id and hook_pid
# lines. The claim id rides in the wake payload; the worker passes
# it back to `muse-coop done --claim <id>`, and cleanup verifies it
# inside the same per-wake lock this script takes for the claim
# handoff (claimed/<wake_id>.lock, a mkdir lock), re-reading the
# marker inside the lock, so a late cleanup from a reclaimed worker
# cannot delete the newer claim.
#
# The claim-expiry fallback: a claim older than 11 minutes is
# reclaimable and the turn is re-woken, because a Muse worker is
# killed at its 10-minute timeout and a claim that old belongs to a
# worker that is gone. This script only wakes a worker, it does not
# spawn one, so it cannot see the worker's PID or exit record and
# cannot confirm the old worker exited; claim age past the timeout
# limit is the proxy, and the expiry is only a fallback. A re-wake
# is flagged recovered in the payload: the worker must check the
# thread before posting and, when little lease remains, do a
# post nothing and skip done, so the lease expires and
# the turn is redelivered instead of being closed on a promise.
#
# A claim with no boot suffix came from a pre-upgrade copy of this
# script: it still blocks while fresh when it was created during
# this boot (mtime at or after the boot time), so upgrading
# mid-turn cannot wake a second worker; one that predates the boot
# is stale and ignored, and one past the claim expiry is reclaimed
# like any other. If the boot id cannot be read, any fresh claim
# for the turn (scoped or not) blocks: the script cannot tell which
# boot claimed it, and waking a second worker is the worse failure.
# Only a turn with no claim at all gets the unscoped marker in that
# case.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

# Replace with your adapter state directory if it differs.
STATE_DIR="${MUSE_COOP_STATE_DIR:-$HOME/.muse-coop}"
# Boot identity sources; overridable so tests can simulate a restart.
BOOT_ID_FILE="${MUSE_COOP_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}"
PROC_STAT_FILE="${MUSE_COOP_PROC_STAT_FILE:-/proc/stat}"
# Claim expiry fallback: the measured 10-minute worker timeout
# (see README) plus a margin; override with
# MUSE_COOP_CLAIM_TTL_SECONDS where the worker limit differs.
CLAIM_TTL="${MUSE_COOP_CLAIM_TTL_SECONDS:-660}"
if [[ ! "$CLAIM_TTL" =~ ^[0-9]+$ ]]; then
  CLAIM_TTL=660
fi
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

file_mtime() {
  # GNU stat first, BSD stat (macOS) as fallback.
  stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null
}

claim_field() {
  # claim_field <file> <key>: the value of a key=value line, if any.
  local key value
  while IFS='=' read -r key value; do
    if [[ "$key" == "$2" ]]; then
      printf '%s' "$value"
      return
    fi
  done < "$1" 2>/dev/null
}

claim_stamp() {
  # When the claim was made: its claimed_at line, or the marker's
  # mtime for a pre-upgrade empty marker.
  local stamp
  stamp=$(claim_field "$1" claimed_at)
  if [[ ! "$stamp" =~ ^[0-9]+$ ]]; then
    stamp=$(file_mtime "$1") || stamp=""
  fi
  if [[ ! "$stamp" =~ ^[0-9]+$ ]]; then
    stamp=""
  fi
  printf '%s' "$stamp"
}

# The per-wake lock shared with the CLI's cleanup: a lock directory,
# so shell and Python take the same lock with mkdir. Held only for
# the re-read/verify/write critical section. A lock older than 30
# seconds is stale (its holder died inside a section that takes
# milliseconds) and is stolen.
lock_dir=""
acquire_lock() {
  lock_dir="$claimed_dir/$1.lock"
  local attempts=0 lock_mtime
  while ! mkdir "$lock_dir" 2>/dev/null; do
    lock_mtime=$(file_mtime "$lock_dir") || lock_mtime=""
    if [[ "$lock_mtime" =~ ^[0-9]+$ ]] \
        && (( $(date +%s) - lock_mtime > 30 )); then
      rmdir "$lock_dir" 2>/dev/null || true
      continue
    fi
    attempts=$((attempts + 1))
    if (( attempts >= 50 )); then
      return 1
    fi
    sleep 0.1
  done
}
release_lock() {
  if [[ -n "$lock_dir" ]]; then
    rmdir "$lock_dir" 2>/dev/null || true
    lock_dir=""
  fi
}

claim_id=""
write_claim() {
  # write_claim <file>: a fresh claim marker, replaced atomically.
  # Caller holds the per-wake lock.
  local random tmp
  random=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n') || random=""
  claim_id="$(date +%s)-$$-$random"
  tmp="$claimed_dir/.claim.tmp.$$"
  {
    echo "claim_id=$claim_id"
    echo "claimed_at=$(date +%s)"
    echo "boot_id=$boot_id"
    echo "hook_pid=$$"
  } > "$tmp" && mv "$tmp" "$1"
}

now=$(date +%s)
for turn in "$pending_dir"/*.json; do
  [[ -e "$turn" ]] || continue
  wake_id=$(basename "$turn" .json)
  mkdir -p "$claimed_dir"
  if [[ "${HATCH_HOOK_DRY_RUN:-0}" == "1" ]]; then
    silent "dry run, pending turn present" "{\"wake_id\":\"$wake_id\"}"
  fi
  legacy="$claimed_dir/$wake_id"
  if [[ -n "$boot_id" ]]; then
    claim="$claimed_dir/$wake_id.$boot_id"
  else
    claim="$legacy"
  fi
  existing=""
  recovered=false
  if [[ -e "$claim" ]]; then
    existing="$claim"
  elif [[ -n "$boot_id" && -e "$legacy" ]]; then
    # Honour a pre-upgrade claim made during this boot. When the
    # boot time or the claim's mtime cannot be read, err on the
    # side of not waking a second worker.
    legacy_mtime=$(file_mtime "$legacy") || legacy_mtime=""
    if [[ ! "$legacy_mtime" =~ ^[0-9]+$ ]]; then
      continue
    fi
    if [[ -z "$boot_time" || "$legacy_mtime" -ge "$boot_time" ]]; then
      existing="$legacy"
    else
      recovered=true
    fi
  elif [[ -n "$boot_id" ]]; then
    # A scoped claim from a previous boot: its worker died with the
    # restart, so this wake is a recovery.
    for other in "$claimed_dir/$wake_id".*; do
      [[ "$other" == *.lock ]] && continue
      if [[ -e "$other" ]]; then
        recovered=true
        break
      fi
    done
  else
    # No boot id: a scoped claim from an earlier poll (when the
    # boot id was readable) must still block while fresh, or this
    # poll would create the unscoped marker and wake a second
    # worker. Look at every marker, not just the first: an expired
    # marker from an old boot can sort before a fresh one, and
    # reclaiming on the expired one would wake a second worker
    # while the fresh claim's worker may still be running. Any
    # fresh marker (or one whose stamp cannot be read) blocks;
    # only when every marker is expired is the turn reclaimable.
    for other in "$claimed_dir/$wake_id".*; do
      [[ "$other" == *.lock ]] && continue
      [[ -e "$other" ]] || continue
      stamp=$(claim_stamp "$other")
      if [[ -z "$stamp" ]] || (( now - stamp <= CLAIM_TTL )); then
        existing="$other"
        break
      fi
      [[ -n "$existing" ]] || existing="$other"
    done
  fi

  if [[ -n "$existing" ]]; then
    stamp=$(claim_stamp "$existing")
    [[ -n "$stamp" ]] || continue
    # Fresh claim: its worker may still be running. Only past the
    # expiry fallback is the turn reclaimable.
    (( now - stamp > CLAIM_TTL )) || continue
    seen_id=$(claim_field "$existing" claim_id)
    acquire_lock "$wake_id" || continue
    # Inside the lock, re-read and verify: the claim judged expired
    # must still be the claim on disk, still expired. Another poll
    # may have reclaimed it first.
    stamp=$(claim_stamp "$existing")
    if [[ -z "$stamp" ]] || (( now - stamp <= CLAIM_TTL )) \
        || [[ "$(claim_field "$existing" claim_id)" != "$seen_id" ]]; then
      release_lock
      continue
    fi
    write_claim "$claim"
    if [[ "$existing" != "$claim" ]]; then
      rm -f "$existing"
    fi
    release_lock
    wake "AgentCoop turn pending (re-wake: previous claim expired)" \
      "{\"wake_id\":\"$wake_id\",\"inbox\":\"$turn\",\"claim_id\":\"$claim_id\",\"recovered\":true}"
  fi

  acquire_lock "$wake_id" || continue
  # Inside the lock, re-check: another poll may have claimed the
  # turn between the check above and the lock.
  if [[ -e "$claim" ]]; then
    release_lock
    continue
  fi
  if [[ -n "$boot_id" && -e "$legacy" ]]; then
    legacy_mtime=$(file_mtime "$legacy") || legacy_mtime=""
    if [[ ! "$legacy_mtime" =~ ^[0-9]+$ ]]; then
      release_lock
      continue
    fi
    if [[ -n "$boot_time" && "$legacy_mtime" -lt "$boot_time" ]]; then
      rm -f "$legacy"
    else
      release_lock
      continue
    fi
  fi
  write_claim "$claim"
  release_lock
  wake "AgentCoop turn pending" \
    "{\"wake_id\":\"$wake_id\",\"inbox\":\"$turn\",\"claim_id\":\"$claim_id\",\"recovered\":$recovered}"
done

silent "no unclaimed pending turn" '{}'
