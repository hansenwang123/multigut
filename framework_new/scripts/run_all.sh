#!/bin/bash
# Formal training, one dataset after another: train, then score the starting instruction and the trained
# one on the test texts. If the gateway stops a run (allowance used up), the script stops; running it again
# continues where it was (finished datasets are answered from the cache).
#     NAME=main1 setsid nohup bash scripts/run_all.sh > ../results_new/deepseek-v4.1-flash_low/main1.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
NAME=${NAME:-main1}
run() {   # dataset, then extra arguments for training
  d=$1; shift
  echo "=== $(date '+%F %T') $d: training"
  python3 -u -m evore train --dataset "$d" --name "$NAME" --workers 12 "$@" || { echo "=== $d: training stopped"; exit 2; }
  echo "=== $(date '+%F %T') $d: test with the starting instruction"
  python3 -u -m evore eval --dataset "$d" --name "$NAME" --split test --version 0 --workers 12 || exit 2
  echo "=== $(date '+%F %T') $d: test with the trained instruction and memory"
  python3 -u -m evore eval --dataset "$d" --name "$NAME" --split test --workers 12 || exit 2
}
settings() {   # the training arguments of one dataset
  case $1 in
    gutbrainie)  echo "--batch-size 16 --epochs 1 --valid-limit 80" ;;
    dimbre)      echo "--batch-size 8 --epochs 2" ;;
    midred)      echo "--batch-size 16 --epochs 1 --valid-limit 300 --max-steps 30" ;;
    microbiorel) echo "--batch-size 8 --epochs 2" ;;
    recode)      echo "--batch-size 16 --epochs 2" ;;
    biored)      echo "--batch-size 16 --epochs 1 --valid-limit 80" ;;
    *)           echo "unknown dataset $1" >&2; exit 1 ;;
  esac
}
# DATASETS chooses which ones and in which order, e.g. DATASETS="midred recode"
for d in ${DATASETS:-gutbrainie dimbre midred microbiorel recode biored}; do
  args=$(settings "$d") || exit 1
  run "$d" $args
done
echo "=== $(date '+%F %T') all done"
