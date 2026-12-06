#!/usr/bin/env bash
# Wait for the 16 fromage-hide-sN Crucible jobs, collect them into
# output/random_setup/seeds_hide/sN and print the seed summary.
# Usage (from anywhere): bash output/random_setup/watch_hide_seeds.sh
set -u
CRUCIBLE=/c/Users/tmog7/Desktop/Working/crucible_workspace/crucible
FROMAGE=/c/Users/tmog7/Desktop/Working/fromage_workspace/fromage
OUT=$FROMAGE/output/random_setup/seeds_hide

cd "$CRUCIBLE"
for _ in $(seq 1 360); do   # up to 6 hours
  left=$(py -3.14 -m crucible status 2>&1 | grep -E "^\s+fromage-hide-s[0-9]+ " | grep -v -E " (done|failed|cancelled) " | wc -l)
  [ "$left" -eq 0 ] && break
  sleep 60
done
py -3.14 -m crucible status 2>&1 | grep -E "^\s+fromage-hide-s[0-9]+ "

for s in $(seq 0 15); do
  py -3.14 -m crucible collect fromage-hide-s$s --to "$OUT/s$s" 2>&1 | tail -n 1
done

cd "$FROMAGE"
python output/random_setup/summarize_seeds.py output/random_setup/seeds_hide
