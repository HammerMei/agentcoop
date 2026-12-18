#!/bin/sh
# Muse hook detector for the AgentCoop Muse adapter.
#
# Install as a Muse hook script (for example ~/hooks/scripts/agentcoop.sh)
# polling every 5-10 seconds. It carries no secrets and makes no network
# calls: it only looks at the adapter's inbox directory. When a turn is
# pending and unclaimed, it claims it (so the next poll does not wake a
# second worker for the same turn) and prints the wake instruction the
# hook hands to the worker agent. Otherwise it prints nothing.
#
# The claim marker is scoped to the current boot:
# claimed/<wake_id>.<boot_id>. A worker does not survive a VM restart,
# so a claim left by a previous boot must not block the turn until the
# gateway lease expires (the turn would sit pending, then fail with a
# SYSTEM ERROR timeout). After a restart the boot id differs, the
# boot-scoped claim does not exist yet, and the first poll re-wakes the
# turn while its lease may still be live. Within one boot the claim is
# the same atomic noclobber create as before, so no second worker is
# woken for a turn already being worked. There is deliberately no
# claim TTL: a TTL shorter than the lease could re-wake a live worker
# on a long turn, and a TTL at or beyond the lease adds nothing,
# because lease expiry already files the turn as failed and the
# gateway redelivers it.
#
# A claim with no boot suffix (claimed/<wake_id>) came from a
# pre-upgrade copy of this script. It still blocks the turn when it
# was created during this boot (its mtime is at or after the boot
# time), so upgrading the script mid-turn cannot wake a second
# worker; one that predates the boot is stale and ignored. If the
# boot id cannot be read, any claim for the turn (scoped or not)
# blocks: the script cannot tell which boot claimed it, and waking a
# second worker is the worse failure. Only a turn with no claim at
# all gets the unscoped marker in that case.
#
# Replace the two paths below with where you installed the adapter.
STATE_DIR="${MUSE_COOP_STATE_DIR:-$HOME/.muse-coop}"
PROMPT_FILE="$HOME/.config/muse-coop/worker-prompt.md"
# Boot identity sources; overridable so tests can simulate a restart.
BOOT_ID_FILE="${MUSE_COOP_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}"
PROC_STAT_FILE="${MUSE_COOP_PROC_STAT_FILE:-/proc/stat}"

boot_id=""
if [ -r "$BOOT_ID_FILE" ]; then
    IFS= read -r boot_id < "$BOOT_ID_FILE" || true
fi
# Only a plain token may go into the claim filename; anything else
# (an empty or unreadable file, unexpected content) means no boot
# scoping.
case "$boot_id" in
    *[!A-Za-z0-9-]*|"") boot_id="" ;;
esac

boot_time=""
if [ -n "$boot_id" ] && [ -r "$PROC_STAT_FILE" ]; then
    while read -r key value _; do
        if [ "$key" = "btime" ]; then
            boot_time=$value
            break
        fi
    done < "$PROC_STAT_FILE"
    case "$boot_time" in
        *[!0-9]*|"") boot_time="" ;;
    esac
fi

pending_dir="$STATE_DIR/pending"
claimed_dir="$STATE_DIR/claimed"
[ -d "$pending_dir" ] || exit 0

for turn in "$pending_dir"/*.json; do
    [ -e "$turn" ] || continue
    wake_id=$(basename "$turn" .json)
    mkdir -p "$claimed_dir"
    if [ -n "$boot_id" ]; then
        # Honour a pre-upgrade claim made during this boot. When the
        # boot time or the claim's mtime cannot be read, err on the
        # side of not waking a second worker.
        if [ -e "$claimed_dir/$wake_id" ]; then
            # GNU stat first, BSD stat (macOS) as fallback; without
            # either the mtime stays empty and the claim blocks below.
            legacy_mtime=$(stat -c %Y "$claimed_dir/$wake_id" 2>/dev/null \
                || stat -f %m "$claimed_dir/$wake_id" 2>/dev/null) \
                || legacy_mtime=""
            case "$legacy_mtime" in
                *[!0-9]*|"") continue ;;
            esac
            if [ -z "$boot_time" ] || [ "$legacy_mtime" -ge "$boot_time" ]; then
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
            [ -e "$existing" ] && continue 2
        done
        claim="$claimed_dir/$wake_id"
    fi
    # Atomic claim: noclobber create fails if another poll claimed it.
    if (set -C; : > "$claim") 2>/dev/null; then
        echo "AgentCoop turn pending: wake $wake_id."
        echo "Inbox file: $turn"
        echo "Follow the worker prompt at $PROMPT_FILE exactly: read the"
        echo "inbox turn and the rules file it names, reply through the"
        echo "muse-coop CLI, and finish with muse-coop done --wake $wake_id."
        echo "The lease is already running; start now."
        exit 0
    fi
done
exit 0
