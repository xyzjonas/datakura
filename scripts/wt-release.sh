SLOT=$1
ISSUE=$2
if [ -z $SLOT ]; then
  echo "specify slot and issue"
  echo "usage: wt-release <slot-number> <issue-ref>"
  echo "example: wt-release 1 gh-74"
  exit 1
fi

if [ -z $ISSUE ]; then
  echo "specify slot and issue"
  echo "usage: wt-release <slot-number> <issue-ref>"
  echo "example: wt-release 1 gh-74"
  exit 1
fi

POOL="$(git rev-parse --show-toplevel)/../datakura-wt"; MAX=4; RUN_ID="$$-$(date +%s)"
LOCKS="$(git rev-parse --git-common-dir)/agent-locks"; mkdir -p "$LOCKS"
WT="$POOL/slot-$SLOT"

echo "releasing $WT (issue=$ISSUE)"

L="$LOCKS/slot-$SLOT.lock"
grep -qw -- "$ISSUE" "$L/info" 2>/dev/null || exit 0   # not ours anymore
git -C "$WT" switch --detach origin/main && git -C "$WT" clean -fdx -e .venv
rm -rf "$L"
echo "worktree released, lock removed"