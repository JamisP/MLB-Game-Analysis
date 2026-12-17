#!/usr/bin/env bash
# Download Retrosheet game logs (2010-2026) and event/roster files (2014-2026)
# from the Chadwick Bureau mirror into ./raw
set -euo pipefail
OUT=${1:-raw}; mkdir -p "$OUT"; cd "$OUT"
B=https://raw.githubusercontent.com/chadwickbureau/retrosheet/master/seasons
for y in $(seq 2010 2026); do
  if [ "$y" = 2024 ]; then curl -sfO "$B/$y/gl$y.txt"; else curl -sfO "$B/$y/GL$y.TXT"; fi
  curl -sfO "$B/$y/TEAM$y"
done
for y in $(seq 2014 2026); do
  grep -E ',(A|N),' "TEAM$y" | cut -d, -f1,2 | grep -v -E '^(ALS|NLS),' | while IFS=, read -r t l; do
    curl -sfO "$B/$y/$y$t.EV$l"; curl -sfO "$B/$y/$t$y.ROS"
  done
done
