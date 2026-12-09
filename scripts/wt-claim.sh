#!/usr/bin/env bash

CARD=$1
if [ -z $CARD ]; then
  echo "specify card you're working on"
  echo "usage: wt-claim <card-name>"
  echo "example: wt-claim TZ-74"
  exit 1
fi

LOCKS="$(git rev-parse --git-common-dir)/agent-locks"; mkdir -p "$LOCKS"
POOL="$(git rev-parse --show-toplevel)/../datakura-wt"; MAX=4; RUN_ID="$$-$(date +%s)"

git worktree prune
for n in $(seq 1 $MAX); do
  L="$LOCKS/slot-$n.lock"
  # stale takeover: mtime older than 120 min
  [ -d "$L" ] && [ -n "$(find "$L" -maxdepth 0 -mmin +120)" ] && rm -rf "$L" && STALE=1
  if mkdir "$L" 2>/dev/null; then
    echo "$RUN_ID $CARD $(date -Iseconds)" > "$L/info"
    SLOT="$n"; WT="$POOL/slot-$n"
    [ -d "$WT" ] || git worktree add --detach "$WT" origin/main
    # if STALE: git -C "$WT" stash push -u -m "stale-takeover $CARD"
    echo "Good, worktree '$WT' claimed, it's all yours"
    exit 0
  fi
done

echo "ERROR: pool full"
exit 1   # pool full