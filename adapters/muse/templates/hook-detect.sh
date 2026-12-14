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
# Replace the two paths below with where you installed the adapter.
STATE_DIR="${MUSE_COOP_STATE_DIR:-$HOME/.muse-coop}"
PROMPT_FILE="$HOME/.config/muse-coop/worker-prompt.md"

pending_dir="$STATE_DIR/pending"
claimed_dir="$STATE_DIR/claimed"
[ -d "$pending_dir" ] || exit 0

for turn in "$pending_dir"/*.json; do
    [ -e "$turn" ] || continue
    wake_id=$(basename "$turn" .json)
    mkdir -p "$claimed_dir"
    # Atomic claim: noclobber create fails if another poll claimed it.
    if (set -C; : > "$claimed_dir/$wake_id") 2>/dev/null; then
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
