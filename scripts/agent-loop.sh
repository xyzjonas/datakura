#!/usr/bin/env bash
# Requires KAN_API_KEY in the environment.
BOARD_URL="https://kan.bn/api/v1/boards/sfdg3cn2qa85"
IDLE_SLEEP=900  # 15 minutes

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
    echo "$(date -Is) queues empty, sleeping ${IDLE_SLEEP}s"
    sleep "$IDLE_SLEEP"
    continue
  fi

  claude -p "$(cat ./scripts/kan-worker.md)" --permission-mode acceptEdits \
      --allowedTools "Bash Read Edit Write Agent"
  sleep 5
done
