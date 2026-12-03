export KAN_API_KEY=...   # rotated key
  while true; do
  claude -p "$(cat .scripts/kan-worker.md)" --permission-mode acceptEdits \
      --allowedTools "Bash Read Edit Write Agent" | tee -a .claude/kan-worker.log
  sleep 900
done