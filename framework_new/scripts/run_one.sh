#!/bin/bash
# One dataset on its own: train, then score the starting and the trained instruction on the test texts.
#     NAME=main4 setsid nohup bash scripts/run_one.sh gutbrainie --batch-size 16 --epochs 1 --valid-limit 80 > ../results_new/deepseek-v4.1-flash_low/gutbrainie_main4.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
NAME=${NAME:-run}; WORKERS=${WORKERS:-8}; d=$1; shift
echo "=== $(date '+%F %T') $d: training"
python3 -u -m evore train --dataset "$d" --name "$NAME" --workers "$WORKERS" "$@" || { echo "=== $d: training stopped"; exit 2; }
echo "=== $(date '+%F %T') $d: test with the starting instruction"
python3 -u -m evore eval --dataset "$d" --name "$NAME" --split test --version 0 --workers "$WORKERS" || exit 2
echo "=== $(date '+%F %T') $d: test with the trained instruction and memory"
python3 -u -m evore eval --dataset "$d" --name "$NAME" --split test --workers "$WORKERS" || exit 2
echo "=== $(date '+%F %T') $d: done"
