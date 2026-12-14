#!/usr/bin/env bash
# Usage: ./scripts/agent-loop.sh [name]
# Optional `name` is this agent's identity (default: "agent"). It is passed to the worker prompt
# and used to tag/recognize lock comments. Use distinct names for concurrently running agents.
# Requires KAN_API_KEY in the environment.
AGENT_NAME="${1:-agent}"
if ! [[ "$AGENT_NAME" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "invalid agent name '$AGENT_NAME' (allowed: letters, digits, . _ -)" >&2
  exit 1
fi
BOARD_URL="https://kan.bn/api/v1/boards/sfdg3cn2qa85"
IDLE_SLEEP=60  # 1 minute

# Number of workable cards (not labeled `needs input`) in the "Dev items" + "refined" queues.
# Prints nothing on failure, so callers can tell "empty" from "unknown".
queue_size() {
  curl -sf -m 30 "$BOARD_URL" -H "x-api-key: $KAN_API_KEY" \
    | jq -e '[.lists[]
              | select((.name | ascii_downcase) == "dev items" or (.name | ascii_downcase) == "refined")
              | .cards[]?
              | select(([.labels[]?.name] | index("needs input")) == null)]
             | length'
}

while true; do
  count=$(queue_size)
  if [ "$count" = "0" ]; then
    echo "$(date -Is) [$AGENT_NAME] queues empty, sleeping ${IDLE_SLEEP}s"
    sleep "$IDLE_SLEEP"
    continue
  fi

  claude -p "$(printf 'Your agent name: %s\n\n' "$AGENT_NAME"; cat ./scripts/kan-worker.md)" --permission-mode acceptEdits \
      --allowedTools "Bash Read Edit Write Agent"
  sleep 5
done
