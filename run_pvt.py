"""Ring-oscillator PVT sweep on the saved initial and final params.

Run after main.py so the optimization is not repeated. Reads
ro_plots/params_initial.py and ro_plots/params_final.py, runs
ro_pvt_analysis on each, and prints the comparison.
"""
import importlib.util
import json
from pathlib import Path

import core
_MODULE_NAME = __name__
_MODULE_FILE = __file__
globals().update(vars(core))
__name__ = _MODULE_NAME
__file__ = _MODULE_FILE

from simulation.ro_pvt_analysis import ro_pvt_analysis

PLOTS = Path("ro_plots")
NAMES = ("Wn", "Wp", "L", "Cload")


def load(path):
    spec = importlib.util.spec_from_file_location("p_" + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p = mod.ROParams()
    return {n: getattr(p, n) for n in NAMES}


out = {}

for label in ("initial", "final"):

    path = PLOTS / f"params_{label}.py"

    if not path.exists():
        print(f"[run_pvt] {path} missing, skipped")
        continue

    kw = load(path)
    print(f"\n==== PVT sweep: {label}  {kw} ====\n")

    m = ro_pvt_analysis(**kw, save_path=PLOTS / f"{label}_pvt_heatmap.png")

    out[label] = {
        "params": kw,
        "f_nominal": m["frequency_nominal"],
        "f_min": m["frequency_min"],
        "f_max": m["frequency_max"],
        "pvt_variation": m["pvt_variation"],
        "pvt_pass": bool(m["pvt_pass"]),
        "n_failed": m["n_failed"],
    }

print("\n==== PVT COMPARISON ====")
for label, v in out.items():
    print(f"{label:<8} f_nom={v['f_nominal']/1e6:8.2f} MHz  "
          f"spread {v['f_min']/1e6:8.2f}..{v['f_max']/1e6:8.2f} MHz  "
          f"variation {v['pvt_variation']*100:6.2f} %  "
          f"{'PASS' if v['pvt_pass'] else 'FAIL'}")

(PLOTS / "pvt_comparison.json").write_text(json.dumps(out, indent=2))
print(f"\nsaved -> {PLOTS / 'pvt_comparison.json'}")
