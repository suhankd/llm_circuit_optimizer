#!/bin/bash
# Gather the final deliverables of a study run into final_results/.
# Safe to re-run; it overwrites.
cd "$(dirname "$0")"

OUT=final_results
rm -rf "$OUT"
mkdir -p "$OUT"

for c in ro comparator ldo bgr; do
    d="${c}_plots"
    [ -d "$d" ] || continue

    mkdir -p "$OUT/$c"

    # Headline artefacts: comparison report, convergence curve, history,
    # best/final/initial parameters, and the sky130 netlists.
    for f in report.png report.txt convergence.png history.json \
             params_initial.py params_best.py params_final.py \
             pvt_comparison.json; do
        [ -f "$d/$f" ] && cp "$d/$f" "$OUT/$c/"
    done

    cp "$d"/*.sp "$OUT/$c/" 2>/dev/null

    # Nominal before/after plots for each analysis.
    cp "$d"/initial_*.png "$OUT/$c/" 2>/dev/null
    cp "$d"/final_*.png "$OUT/$c/" 2>/dev/null

    # Per-iteration plots kept in a subfolder so the top level stays readable.
    mkdir -p "$OUT/$c/iterations"
    cp "$d"/iter_*.png "$OUT/$c/iterations/" 2>/dev/null
    cp "$d"/params_iter_*.py "$OUT/$c/iterations/" 2>/dev/null
done

cp study_*.log "$OUT/" 2>/dev/null
cp SKY130_CIRCUIT_SUITE.md "$OUT/" 2>/dev/null

echo "=== collected into $OUT/ ==="
for c in ro comparator ldo bgr; do
    [ -d "$OUT/$c" ] || continue
    n_it=$(ls "$OUT/$c/iterations" 2>/dev/null | wc -l)
    printf "  %-11s %2d top-level files, %3d iteration files\n" \
        "$c" "$(ls -p "$OUT/$c" | grep -v / | wc -l)" "$n_it"
done
du -sh "$OUT"
