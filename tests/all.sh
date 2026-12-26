#!/bin/bash
# All tests at the same time, about a minute. They use a pretend adb and folders of their own: no device is contacted.
cd "$(dirname "$0")" || exit 1
export WIFI_WALK_SETTINGS="$PWD/../settings.example.json"      # made-up networks and boxes
out=$(mktemp -d /tmp/wifi-walk-tests.XXXX); declare -A pid
./units.py > "$out/units" 2>&1 & pid[units]=$!
./edges.py > "$out/edges" 2>&1 & pid[edges]=$!
for w in phone glass both one; do ./walk.py $w > "$out/$w" 2>&1 & pid[$w]=$!; done
bad=0
for t in units edges phone glass both one; do
  if wait "${pid[$t]}"; then echo "ok    $t"; else echo "WRONG $t"; tail -5 "$out/$t"; bad=1; fi
done
echo "full output: $out"; exit $bad
