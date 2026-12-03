#!/bin/bash
# Full 20-iteration LLM optimization study over the five new sky130A circuits.
#
# Wraps the environment details that are easy to get wrong on this machine:
#   - the project needs the `pyspice` conda env (python 3.10 + PySpice 1.5);
#     the default `python3` is anaconda 3.14 and has no PySpice
#   - DEEPSEEK_API_KEY lives in ~/.bashrc *after* its non-interactive
#     early-return guard, so sourcing .bashrc in a script does not pick it up
#   - matplotlib needs a headless backend
#
# Usage:
#   ./run_study.sh                      # all five circuits, 20 iterations each
#   ./run_study.sh --iterations 5       # shorter run
#   ./run_study.sh --circuit ota        # one circuit
#   ./run_study.sh --nominal-only       # no LLM calls, no API key needed
#
# Expect roughly 3.5-4 hours for the full 20-iteration run over all five.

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
