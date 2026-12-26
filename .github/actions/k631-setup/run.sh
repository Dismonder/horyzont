#!/usr/bin/env bash
# Usage: run.sh <language> [game arguments...]; runs the solo game windowed at 1600x900 and keeps the log in shots/.
set -u
language="$1"
shift
mkdir -p shots
log="shots/game.log"
timeout 5400 "$EDITOR_EXE" --path game --audio-driver Dummy --rendering-driver vulkan --position 0,0 --resolution 1600x900 \
  --language "$language" -- --solo --data-dir "$RUNNER_TEMP/k631-data" "$@" > "$log" 2>&1
echo "game exit code $?"
tail -n 150 "$log"
grep -E "Vulkan .*Forward\+|K631" "$log" || true
if ! grep -qE "Forward\+.*llvmpipe" "$log"; then
  echo "::error::the game did not render with Forward+ on lavapipe"
  exit 1
fi
