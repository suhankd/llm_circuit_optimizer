#!/bin/bash
# Progress check for a detached run_study.sh. Safe to run any time.
cd "$(dirname "$0")"
L=$(ls -t study_*.log 2>/dev/null | head -1)
if [ -z "$L" ]; then echo "no study log found"; exit 0; fi
echo "log: $L   (last write $(date -r "$L" '+%H:%M:%S'))"
if pgrep -f "[m]ain[.]py" >/dev/null; then echo "status: RUNNING"; else echo "status: NOT running"; fi
echo
echo "circuits reached:"; grep -E "^#  CIRCUIT" "$L" | sed 's/^#  /  /'
echo
echo "last 12 iteration rewards:"
grep -E "ITERATION [0-9]+ /|Composite Reward R = " "$L" \
  | sed 's/\[llm_optimizer_[a-z]*\] //' | tail -24
echo
echo "reports written:"; ls -1 */report.txt 2>/dev/null | sed 's/^/  /' || echo "  none yet"
