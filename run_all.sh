#!/bin/bash
# Single entry point for the sky130A LLM optimization study.
#
# Does what is still outstanding and nothing else:
#   1. refuses to start while another study is running. Two copies of
#      main.py write the same evaluation/params_*.py and the same
#      *_plots/ files, which is what destroyed the ring-oscillator
#      baseline plots on 2026-12-02.
#   2. snapshots the starting parameters into baselines/ once, so a reset
#      never depends on final_results/ -- collect_plots.sh rm -rf's that.
#   3. runs the LLM loop only for circuits that are not already finished.
#   4. runs the ring-oscillator PVT sweep if it is missing.
#   5. collects the deliverables into final_results/.
#
# Only ro, comparator, ldo and bgr are touched. The equalizer and the OTA
# are never run, and their params, netlists and plot directories are never
# read or written.
#
# Usage:
#   ./run_all.sh                  # finish what is outstanding, 50 iterations
#   ./run_all.sh --status         # report state, change nothing
#   ./run_all.sh --iterations 20  # different budget
#   ./run_all.sh --redo bgr ldo   # rerun named circuits (archives them first)
#   ./run_all.sh --collect-only   # skip the loop, just PVT + collection
#
# Detach a long run so a closing terminal cannot kill it:
#   setsid nohup ./run_all.sh > /dev/null 2>&1 < /dev/null &

set -u

cd "$(dirname "$0")"

CIRCUITS=(ro comparator ldo bgr)
PY=/home/royalewithcheese/anaconda3/envs/pyspice/bin/python
LOCK=.study.lock

ITERATIONS=50
MODE=run
REDO=()

while [ $# -gt 0 ]; do
    case "$1" in
        --status)       MODE=status; shift ;;
        --collect-only) MODE=collect; shift ;;
        --iterations)   ITERATIONS="$2"; shift 2 ;;
        --redo)
            shift
            while [ $# -gt 0 ] && [[ "$1" != --* ]]; do
                REDO+=("$1"); shift
            done ;;
        -h|--help)      sed -n '2,30p' "$0"; exit 0 ;;
        *)              echo "unknown argument: $1" >&2; exit 1 ;;
    esac
done

for c in ${REDO[@]+"${REDO[@]}"}; do
    case " ${CIRCUITS[*]} " in
        *" $c "*) ;;
        *) echo "error: --redo takes only: ${CIRCUITS[*]}" >&2; exit 1 ;;
    esac
done

# ---------------------------------------------------------------- state ----

# Number of completed iterations recorded for a circuit, or 0.
iterations_done() {
    local j="${1}_plots/history.json"
    [ -f "$j" ] || { echo 0; return; }
    "$PY" - "$j" << 'PYEOF' 2>/dev/null || echo 0
import json, sys
try:
    print(len(json.load(open(sys.argv[1]))["iterations"]))
except Exception:
    print(0)
PYEOF
}

best_reward() {
    local j="${1}_plots/history.json"
    [ -f "$j" ] || { echo "-"; return; }
    "$PY" - "$j" << 'PYEOF' 2>/dev/null || echo "-"
import json, sys
try:
    h = json.load(open(sys.argv[1]))
    print(f'{h["best_reward"]:.4f} @ iter {h["best_iteration"]}')
except Exception:
    print("-")
PYEOF
}

# Iteration a circuit is currently on, read from the newest study log.
# history.json is only written when a loop *ends*, so it reports 0 for a
# circuit that is halfway through -- which once hid a 16-minute API stall.
live_iteration() {
    local pat log n
    case "$1" in
        ro)         pat="RING OSCILLATOR ITERATION" ;;
        comparator) pat="COMPARATOR ITERATION" ;;
        ldo)        pat="LDO ITERATION" ;;
        bgr)        pat="BGR ITERATION" ;;
        *)          echo 0; return ;;
    esac
    log=$(ls -t study_*.log 2>/dev/null | head -1)
    [ -n "$log" ] || { echo 0; return; }
    n=$(grep -E "$pat [0-9]+ /" "$log" 2>/dev/null | tail -1 \
        | grep -oE "[0-9]+ /" | tr -d ' /')
    echo "${n:-0}"
}

print_status() {
    local running log age
    running=$(pgrep -f "[m]ain[.]py" | tr '\n' ' ')
    log=$(ls -t study_*.log 2>/dev/null | head -1)

    if [ -n "$running" ]; then
        echo "study process: RUNNING (pid ${running% })"
    else
        echo "study process: idle"
    fi

    if [ -n "$log" ]; then
        age=$(( $(date +%s) - $(stat -c %Y "$log") ))
        echo "log:           $log, last write $(date -r "$log" '+%H:%M:%S') (${age}s ago)"
        # A live run writing nothing for minutes is almost always blocked in
        # the DeepSeek call, not working.
        if [ -n "$running" ] && [ "$age" -gt 300 ]; then
            echo "  WARNING: no output for ${age}s -- likely stalled in an API call."
        fi
    fi

    echo
    printf "  %-11s %-9s %-11s %s\n" circuit state iterations "best reward"
    for c in "${CIRCUITS[@]}"; do
        local n live state r
        n=$(iterations_done "$c")
        live=$(live_iteration "$c")
        r=$(best_reward "$c")

        if [ "$n" -ge "$ITERATIONS" ]; then
            state=complete
        elif [ "$live" -gt 0 ] && [ -n "$running" ]; then
            state=running
            n="$live"
        elif [ "$n" -gt 0 ] && [ -f "${c}_plots/params_best.py" ]; then
            # Stopped short but closed out: history.json is authoritative,
            # not the last iteration header the log happens to contain.
            state=closed
        elif [ "$live" -gt 0 ]; then
            state=partial
            n="$live"
        else
            state=pending
            n=0
        fi

        printf "  %-11s %-9s %-11s %s\n" "$c" "$state" "$n/$ITERATIONS" "$r"
    done
    echo
    if [ -f ro_plots/pvt_comparison.json ]; then
        echo "  ro PVT sweep: done"
    else
        echo "  ro PVT sweep: outstanding"
    fi
}

if [ "$MODE" = status ]; then
    print_status
    exit 0
fi

# ----------------------------------------------------------------- guard ----

# Two guards. flock stops a second run_all.sh; the pgrep stops a main.py
# started any other way (a bare ./run_study.sh, for instance, whose default
# arguments are 20 iterations *including the OTA*).
exec 9> "$LOCK"
if ! flock -n 9; then
    echo "error: another run_all.sh holds $LOCK. Nothing started." >&2
    exit 1
fi

if pgrep -f "[m]ain[.]py" > /dev/null; then
    echo "error: a study is already running -- starting another would have" >&2
    echo "       both processes overwriting the same params and plot files." >&2
    echo >&2
    ps -o pid,etime,cmd -p "$(pgrep -f '[m]ain[.]py' | head -1)" --no-headers >&2
    echo >&2
    echo "Wait for it, or stop it with: kill <pid>" >&2
    exit 1
fi

# ------------------------------------------------------------- environment ----

if [ ! -x "$PY" ]; then
    echo "error: $PY not found. Expected the 'pyspice' conda env." >&2
    exit 1
fi

# DEEPSEEK_API_KEY sits in ~/.bashrc after its non-interactive early-return
# guard, so sourcing .bashrc from a script picks up nothing.
eval "$(grep -E '^export DEEPSEEK_API_KEY=' "$HOME/.bashrc")" || true

export MPLBACKEND=Agg

LOG="study_$(date +%Y%m%d_%H%M%S).log"

# ------------------------------------------------------------- baselines ----

# The canonical starting point for each circuit, captured once. A circuit
# that has already run has it in <c>_plots/params_initial.py; one that has
# not still has it live in evaluation/.
mkdir -p baselines
for c in "${CIRCUITS[@]}"; do
    dst="baselines/params_${c}.py"
    [ -f "$dst" ] && continue
    if [ -f "${c}_plots/params_initial.py" ]; then
        cp -p "${c}_plots/params_initial.py" "$dst"
        echo "baseline captured: $dst (from ${c}_plots/params_initial.py)"
    elif [ -f "evaluation/params_${c}.py" ]; then
        cp -p "evaluation/params_${c}.py" "$dst"
        echo "baseline captured: $dst (from evaluation/params_${c}.py)"
    fi
done

# ----------------------------------------------------------------- redo ----

STAMP=$(date +%Y%m%d_%H%M%S)

for c in ${REDO[@]+"${REDO[@]}"}; do
    if [ -d "${c}_plots" ]; then
        mkdir -p "archive_$STAMP"
        cp -a "${c}_plots" "archive_$STAMP/"
        echo "archived ${c}_plots -> archive_$STAMP/${c}_plots"
    fi
    if [ -f "baselines/params_${c}.py" ]; then
        cp -p "baselines/params_${c}.py" "evaluation/params_${c}.py"
        echo "reset evaluation/params_${c}.py to baseline"
    fi
done

# ------------------------------------------------------------------ run ----

TODO=()
if [ "$MODE" != collect ]; then
    for c in "${CIRCUITS[@]}"; do
        n=$(iterations_done "$c")
        if [ "$n" -ge "$ITERATIONS" ]; then
            echo "skip $c: already $n/$ITERATIONS iterations"
        elif [ "$n" -gt 0 ] && [ -f "${c}_plots/params_best.py" ]; then
            # Finished short of the budget and closed out deliberately --
            # the bandgap stopped at 39/50 when the host crashed and its
            # record was recovered. Rerunning would overwrite it, so that
            # now takes an explicit --redo.
            echo "skip $c: closed out at $n/$ITERATIONS"
            echo "      (use --redo $c to start it over from baseline)"
        else
            TODO+=("$c")
        fi
    done
fi

# A circuit in TODO runs from iteration 1, so it must start from the
# documented baseline. An interrupted loop leaves evaluation/params_<c>.py
# holding some mid-trajectory point; starting there would make the
# initial-vs-final comparison meaningless. Archive whatever partial output
# exists, then reset.
for c in ${TODO[@]+"${TODO[@]}"}; do
    [ -f "baselines/params_${c}.py" ] || continue
    cmp -s "baselines/params_${c}.py" "evaluation/params_${c}.py" && continue

    if [ -d "${c}_plots" ]; then
        mkdir -p "archive_$STAMP"
        cp -a "${c}_plots" "archive_$STAMP/"
        echo "archived partial ${c}_plots -> archive_$STAMP/${c}_plots"
    fi
    cp -p "baselines/params_${c}.py" "evaluation/params_${c}.py"
    echo "reset evaluation/params_${c}.py to baseline before rerunning $c"
done

if [ "${#TODO[@]}" -gt 0 ]; then
    if [ -z "${DEEPSEEK_API_KEY:-}" ]; then
        echo "error: DEEPSEEK_API_KEY is not set; cannot run the LLM loop." >&2
        exit 1
    fi
    echo
    echo "=== LLM loop: ${TODO[*]} at $ITERATIONS iterations (log: $LOG) ==="
    "$PY" -u main.py --circuit "${TODO[@]}" --iterations "$ITERATIONS" 2>&1 \
        | tee -a "$LOG"
else
    echo
    echo "=== LLM loop: nothing outstanding ==="
fi

# --------------------------------------------------------- repair params ----

# main.py restores the best-scoring parameters when a loop ends. If the live
# file has since drifted from the recorded best, put the best back, so the
# params in evaluation/ match the study result.
for c in "${CIRCUITS[@]}"; do
    b="${c}_plots/params_best.py"
    l="evaluation/params_${c}.py"
    [ -f "$b" ] || continue
    if ! cmp -s "$b" "$l"; then
        cp -p "$b" "$l"
        echo "restored $l from $b"
    fi
done

# -------------------------------------------------------------- pvt + collect ----

if [ ! -f ro_plots/pvt_comparison.json ] && [ -f run_pvt.py ]; then
    echo
    echo "=== ring-oscillator PVT sweep (initial vs best, 90 ngspice runs) ==="
    "$PY" -u run_pvt.py 2>&1 \
        | grep -vE "^Trying gmin|^Note:|^Warning:" | tee -a "$LOG"
fi

echo
echo "=== collecting deliverables ==="
./collect_plots.sh 2>&1 | tee -a "$LOG"

echo
print_status
