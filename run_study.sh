#!/bin/bash
# LLM optimization study over the five new sky130A circuits. Wraps three
# environment details: the pyspice conda env (the default python3 has no
# PySpice), DEEPSEEK_API_KEY (which sits after ~/.bashrc's non-interactive
# early return, so sourcing it picks up nothing), and a headless matplotlib.
#
# Usage:
#   ./run_study.sh                      # all five circuits, 20 iterations each
#   ./run_study.sh --iterations 5       # shorter run
#   ./run_study.sh --circuit ota        # one circuit
#   ./run_study.sh --nominal-only       # no LLM calls, no API key needed

set -u

cd "$(dirname "$0")"

PY=/home/royalewithcheese/anaconda3/envs/pyspice/bin/python

if [ ! -x "$PY" ]; then
    echo "error: $PY not found. Expected the 'pyspice' conda env." >&2
    exit 1
fi

eval "$(grep -E '^export DEEPSEEK_API_KEY=' "$HOME/.bashrc")" || true

if [ -z "${DEEPSEEK_API_KEY:-}" ] && [[ " $* " != *" --nominal-only "* ]]; then
    echo "error: DEEPSEEK_API_KEY is not set and --nominal-only was not given." >&2
    exit 1
fi

export MPLBACKEND=Agg

LOG="study_$(date +%Y%m%d_%H%M%S).log"

echo "logging to $LOG"

if [ $# -eq 0 ]; then
    set -- --circuit ro ota comparator ldo bgr --iterations 20
fi

exec "$PY" -u main.py "$@" 2>&1 | tee "$LOG"
