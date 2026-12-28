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
# turn while its lease may still be live.
#
# The marker is not empty: it carries claim_id, claimed_at, boot_id
# and hook_pid lines. The claim id is handed to the worker, which
# passes it back to `muse-coop done --claim <id>`; cleanup verifies
# it inside the same per-wake lock this script takes for the claim
# handoff (claimed/<wake_id>.lock, a mkdir lock), re-reading the
# marker inside the lock. A late cleanup from a worker whose claim
# was reclaimed therefore cannot delete the newer claim.
#
# Within one boot a fresh claim still wakes exactly one worker. The
# one exception is the claim-expiry fallback: a claim older than
# 11 minutes is reclaimable and the turn is re-woken. A Muse worker
# is killed at its 10-minute timeout, so a claim that old belongs to
# a worker that is gone, and without the fallback the turn would sit
# claimed until the gateway lease expires. This script only wakes a
# worker, it does not spawn one, so it cannot see the worker's PID
# or exit record and cannot confirm the old worker exited; claim age
# past the timeout limit is the proxy, and the expiry is only a
# fallback, never the normal path. The re-woken worker is told to
# check the thread before posting (the old worker may have replied
# before it was killed) and, when little lease remains, to do a
# post nothing and skip done, so the lease expires and
# the turn is redelivered instead of being closed on a promise.
#
# A claim with no boot suffix (claimed/<wake_id>) came from a
# pre-upgrade copy of this script. It still blocks the turn when it
# was created during this boot (its mtime is at or after the boot
# time) and is still fresh, so upgrading the script mid-turn cannot
# wake a second worker; one that predates the boot is stale and
# ignored, and one past the claim expiry is reclaimed like any
# other. If the boot id cannot be read, any fresh claim for the turn
# (scoped or not) blocks: the script cannot tell which boot claimed
# it, and waking a second worker is the worse failure. Only a turn
# with no claim at all gets the unscoped marker in that case.
#
# Replace the two paths below with where you installed the adapter.
STATE_DIR="${MUSE_COOP_STATE_DIR:-$HOME/.muse-coop}"
PROMPT_FILE="$HOME/.config/muse-coop/worker-prompt.md"
# Boot identity sources; overridable so tests can simulate a restart.
BOOT_ID_FILE="${MUSE_COOP_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}"
PROC_STAT_FILE="${MUSE_COOP_PROC_STAT_FILE:-/proc/stat}"
# Claim expiry fallback: the measured 10-minute worker timeout
# (see README) plus a margin; override with
# MUSE_COOP_CLAIM_TTL_SECONDS where the worker limit differs.
CLAIM_TTL="${MUSE_COOP_CLAIM_TTL_SECONDS:-660}"
case "$CLAIM_TTL" in
    *[!0-9]*|"") CLAIM_TTL=660 ;;
esac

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

file_mtime() {
    # GNU stat first, BSD stat (macOS) as fallback.
    stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null
}

claim_field() {
    # claim_field <file> <key>: the value of a key=value line, if any.
    while IFS='=' read -r key value; do
        if [ "$key" = "$2" ]; then
            printf '%s' "$value"
            return
        fi
    done < "$1" 2>/dev/null
}

claim_stamp() {
    # When the claim was made: its claimed_at line, or the marker's
    # mtime for a pre-upgrade empty marker.
    stamp=$(claim_field "$1" claimed_at)
    case "$stamp" in
        *[!0-9]*|"") stamp=$(file_mtime "$1") ;;
    esac
    case "$stamp" in
        *[!0-9]*|"") stamp="" ;;
    esac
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
    attempts=0
    while ! mkdir "$lock_dir" 2>/dev/null; do
        lock_mtime=$(file_mtime "$lock_dir")
        case "$lock_mtime" in
            *[!0-9]*|"") ;;
            *)
                if [ $(( $(date +%s) - lock_mtime )) -gt 30 ]; then
                    rmdir "$lock_dir" 2>/dev/null
                    continue
                fi
                ;;
        esac
        attempts=$((attempts + 1))
        [ "$attempts" -ge 50 ] && return 1
        sleep 0.1
    done
}
release_lock() {
    [ -n "$lock_dir" ] && rmdir "$lock_dir" 2>/dev/null
    lock_dir=""
}

claim_id=""
write_claim() {
    # write_claim <file>: a fresh claim marker, replaced atomically.
    # Caller holds the per-wake lock.
    random=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')
    claim_id="$(date +%s)-$$-$random"
    tmp="$claimed_dir/.claim.tmp.$$"
    {
        echo "claim_id=$claim_id"
        echo "claimed_at=$(date +%s)"
        echo "boot_id=$boot_id"
        echo "hook_pid=$$"
    } > "$tmp" && mv "$tmp" "$1"
}

wake_worker() {
    # wake_worker <wake_id> <turn file> <recovered 0|1>
    echo "AgentCoop turn pending: wake $1."
    echo "Inbox file: $2"
    echo "Claim id: $claim_id"
    if [ "$3" = "1" ]; then
        echo "This is a re-wake: the previous worker's claim expired"
        echo "or predates this boot, so it is presumed gone (killed"
        echo "by its timeout or a restart), but that cannot be"
        echo "confirmed from here. Before posting, check the thread"
        echo "for a reply it may already have sent, and do not send"
        echo "it again. If little lease remains and the thread is"
        echo "still uncovered, post nothing and do not run done:"
        echo "let the lease expire so the turn is redelivered."
    fi
    echo "Follow the worker prompt at $PROMPT_FILE exactly: read the"
    echo "inbox turn and the rules file it names, reply through the"
    echo "muse-coop CLI, and finish with muse-coop done --wake $1"
    echo "--claim $claim_id."
    echo "The lease is already running; start now."
}

now=$(date +%s)
for turn in "$pending_dir"/*.json; do
    [ -e "$turn" ] || continue
    wake_id=$(basename "$turn" .json)
    mkdir -p "$claimed_dir"
    legacy="$claimed_dir/$wake_id"
    if [ -n "$boot_id" ]; then
        claim="$claimed_dir/$wake_id.$boot_id"
    else
        claim="$legacy"
    fi
    existing=""
    recovered=0
    if [ -e "$claim" ]; then
        existing="$claim"
    elif [ -n "$boot_id" ] && [ -e "$legacy" ]; then
        # Honour a pre-upgrade claim made during this boot. When the
        # boot time or the claim's mtime cannot be read, err on the
        # side of not waking a second worker.
        legacy_mtime=$(file_mtime "$legacy")
        case "$legacy_mtime" in
            *[!0-9]*|"") continue ;;
        esac
        if [ -z "$boot_time" ] || [ "$legacy_mtime" -ge "$boot_time" ]; then
            existing="$legacy"
        else
            recovered=1
        fi
    elif [ -n "$boot_id" ]; then
        # A scoped claim from a previous boot: its worker died with
        # the restart, so this wake is a recovery.
        for other in "$claimed_dir/$wake_id".*; do
            case "$other" in
                *.lock) continue ;;
            esac
            if [ -e "$other" ]; then
                recovered=1
                break
            fi
        done
    else
        # No boot id: a scoped claim from an earlier poll (when the
        # boot id was readable) must still block while fresh, or
        # this poll would create the unscoped marker and wake a
        # second worker. Look at every marker, not just the first:
        # an expired marker from an old boot can sort before a
        # fresh one, and reclaiming on the expired one would wake
        # a second worker while the fresh claim's worker may still
        # be running. Any fresh marker (or one whose stamp cannot
        # be read) blocks; only when every marker is expired is
        # the turn reclaimable.
        for other in "$claimed_dir/$wake_id".*; do
            case "$other" in
                *.lock) continue ;;
            esac
            [ -e "$other" ] || continue
            stamp=$(claim_stamp "$other")
            if [ -z "$stamp" ] || [ $((now - stamp)) -le "$CLAIM_TTL" ]; then
                existing="$other"
                break
            fi
            [ -n "$existing" ] || existing="$other"
        done
    fi

    if [ -n "$existing" ]; then
        stamp=$(claim_stamp "$existing")
        [ -n "$stamp" ] || continue
        # Fresh claim: its worker may still be running. Only past
        # the expiry fallback is the turn reclaimable.
        [ $((now - stamp)) -gt "$CLAIM_TTL" ] || continue
        seen_id=$(claim_field "$existing" claim_id)
        acquire_lock "$wake_id" || continue
        # Inside the lock, re-read and verify: the claim we judged
        # expired must still be the claim on disk, still expired.
        # Another poll may have reclaimed it first.
        stamp=$(claim_stamp "$existing")
        if [ -z "$stamp" ] || [ $((now - stamp)) -le "$CLAIM_TTL" ] \
                || [ "$(claim_field "$existing" claim_id)" != "$seen_id" ]; then
            release_lock
            continue
        fi
        write_claim "$claim"
        [ "$existing" = "$claim" ] || rm -f "$existing"
        release_lock
        wake_worker "$wake_id" "$turn" 1
        exit 0
    fi

    acquire_lock "$wake_id" || continue
    # Inside the lock, re-check: another poll may have claimed the
    # turn between the check above and the lock.
    if [ -e "$claim" ]; then
        release_lock
        continue
    fi
    if [ -n "$boot_id" ] && [ -e "$legacy" ]; then
        legacy_mtime=$(file_mtime "$legacy")
        case "$legacy_mtime" in
            *[!0-9]*|"")
                release_lock
                continue
                ;;
        esac
        if [ -n "$boot_time" ] && [ "$legacy_mtime" -lt "$boot_time" ]; then
            rm -f "$legacy"
        else
            release_lock
            continue
        fi
    fi
    write_claim "$claim"
    release_lock
    wake_worker "$wake_id" "$turn" "$recovered"
    exit 0
done
exit 0
