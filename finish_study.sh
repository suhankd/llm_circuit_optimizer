#!/bin/bash
# Runs after the study finishes: ring-oscillator PVT sweeps, then collection.
cd "$(dirname "$0")"
PY=/home/royalewithcheese/anaconda3/envs/pyspice/bin/python
export MPLBACKEND=Agg

echo "=== ring-oscillator PVT sweep (initial vs best, 90 ngspice runs) ==="
"$PY" -u run_pvt.py 2>&1 | grep -vE "^Trying gmin|^Note:|^Warning:"

echo
echo "=== collecting plots ==="
./collect_plots.sh
