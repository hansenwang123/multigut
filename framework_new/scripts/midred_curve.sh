#!/bin/bash
# After the main4 sequence has finished: MiDRED test scores of the intermediate instruction versions v1..v6
# (v0 and v7 are already there), then the same predictions scored on the paper's protocol.
#     setsid nohup bash scripts/midred_curve.sh <pid of run_all.sh> >> ../results_new/deepseek-v4.1-flash_low/midred_curve.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
while kill -0 "$1" 2>/dev/null; do sleep 60; done
echo "=== $(date '+%F %T') the sequence has ended; MiDRED versions 1 to 6 on the test texts"
for v in 1 2 3 4 5 6; do
  python3 -u -m evore eval --dataset midred --name main4 --split test --version "$v" --workers 12 || exit 2
done
python3 scripts/midred_paper_protocol.py ../results_new/deepseek-v4.1-flash_low/midred/main4
echo "=== $(date '+%F %T') done"
