#!/usr/bin/env bash
# Usage: ./scripts/agent-loop.sh [name]
# Optional `name` is this agent's identity (default: "agent"). It is passed to the worker prompt
# and used to tag/recognize lock comments. Use distinct names for concurrently running agents.
# Requires an authenticated `gh` CLI (gh auth login) with access to the repo.
AGENT_NAME="${1:-agent}"
if ! [[ "$AGENT_NAME" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "invalid agent name '$AGENT_NAME' (allowed: letters, digits, . _ -)" >&2
  exit 1
fi
IDLE_SLEEP=60  # 1 minute

# Number of workable open issues (`new`, `refined`, `in review`; not `needs input`).
# Prints nothing on failure, so callers can tell "empty" from "unknown".
queue_size() {
  gh issue list --state open --limit 200 --json labels 2>/dev/null \
    | jq -e '[.[]
              | [.labels[].name] as $l
              | select(($l | index("needs input")) == null)
              | select(($l | index("new")) or ($l | index("refined")) or ($l | index("in review")))]
             | length'
}

while true; do
  count=$(queue_size)
  if [ "$count" = "0" ]; then
    echo "$(date -Is) [$AGENT_NAME] queues empty, sleeping ${IDLE_SLEEP}s"
    sleep "$IDLE_SLEEP"
    continue
  fi

  claude -p "$(printf 'Your agent name: %s\n\n' "$AGENT_NAME"; cat ./scripts/gh-worker.md)" --permission-mode acceptEdits \
      --allowedTools "Bash Read Edit Write Agent"
  sleep 5
done
