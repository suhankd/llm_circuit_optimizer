"""
Regenerate the per-circuit comparison reports with the corrected spec
verdicts in evaluation/report.py.

Re-evaluates each circuit's saved initial and best parameter sets and
re-emits report.png / report.txt. No LLM calls. The simulations are
deterministic, so the metric values reproduce the originals exactly --
only the Spec column and the "Specs met" counts change.

Reads  <c>_plots/params_initial.py and <c>_plots/params_best.py.
Writes <c>_plots/report.png, <c>_plots/report.txt, and the nominal
initial_*/final_* plots that evaluate() regenerates along the way.

evaluation/params_*.py is never written, so a running study is unaffected.
A circuit with no params_best.py yet (still mid-loop) is skipped.

Usage:
    python regen_reports.py              # every finished circuit
    python regen_reports.py ro ldo       # named circuits only
"""

import importlib.util
import json
import sys
from pathlib import Path

import core

# vars(core) carries core's own __name__ and __file__; splatting it in would
# overwrite ours and stop the __main__ guard from firing.
_MODULE_NAME = __name__
_MODULE_FILE = __file__

globals().update(vars(core))

__name__ = _MODULE_NAME
__file__ = _MODULE_FILE

from evaluation.report import (
    metric_report,
    ro_report_rows,
    comparator_report_rows,
    ldo_report_rows,
    bgr_report_rows,
)

# n_metrics: how many leading items of evaluate()'s return the report rows
# consume. The optimizers return extra plot paths after them.
CIRCUITS = {
    "ro": dict(
        module="llm_optimizer_ro", cls="ROParams", n_metrics=1,
        title="Five-stage ring oscillator", rows=ro_report_rows,
    ),
    "comparator": dict(
        module="llm_optimizer_comparator", cls="ComparatorParams",
        n_metrics=3, title="StrongARM comparator",
        rows=comparator_report_rows,
    ),
    "ldo": dict(
        module="llm_optimizer_ldo", cls="LDOParams", n_metrics=3,
        title="LDO", rows=ldo_report_rows,
    ),
    "bgr": dict(
        module="llm_optimizer_bgr", cls="BGRParams", n_metrics=5,
        title="BGR", rows=bgr_report_rows,
    ),
}


def load_kwargs(path, cls_name, param_names):
    """Instantiate a params dataclass from an arbitrary file."""

    spec = importlib.util.spec_from_file_location(
        f"_regen_{path.stem}", path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    params = getattr(module, cls_name)()

    return {name: getattr(params, name) for name in param_names}


def ro_pvt_pair(plots_dir):
    """PVT variation for the extra ring-oscillator row, if the sweep ran."""

    path = plots_dir / "pvt_comparison.json"

    if not path.exists():
        return None, None

    data = json.loads(path.read_text())

    def pick(label):
        entry = data.get(label)
        if entry is None or "pvt_variation" not in entry:
            return None
        return {"pvt_variation": entry["pvt_variation"]}

    return pick("initial"), pick("final")


def regenerate(name):

    cfg = CIRCUITS[name]

    opt = importlib.import_module(cfg["module"])

    plots = opt.PLOTS_DIR
    initial_file = plots / "params_initial.py"
    best_file = plots / "params_best.py"

    for f in (initial_file, best_file):
        if not f.exists():
            print(f"[regen] {name}: {f} missing -- skipped "
                  f"(loop not finished?)")
            return None

    n = cfg["n_metrics"]

    print(f"\n{'='*70}\n  {name}: re-evaluating initial params\n{'='*70}")
    kw_i = load_kwargs(initial_file, cfg["cls"], opt.PARAM_NAMES)
    res_i = opt.evaluate(0, kw_i, tag="initial")

    print(f"\n{'='*70}\n  {name}: re-evaluating best params\n{'='*70}")
    kw_f = load_kwargs(best_file, cfg["cls"], opt.PARAM_NAMES)
    res_f = opt.evaluate(0, kw_f, tag="final")

    pack_i = tuple(res_i[:n])
    pack_f = tuple(res_f[:n])

    if name == "ro":
        i_pvt, f_pvt = ro_pvt_pair(plots)
        pack_i = (pack_i[0], i_pvt)
        pack_f = (pack_f[0], f_pvt)

    return metric_report(
        cfg["title"],
        cfg["rows"](pack_i, pack_f),
        save_path=plots / "report.png",
        text_path=plots / "report.txt",
    )


def main():

    selected = sys.argv[1:] or list(CIRCUITS)

    for name in selected:
        if name not in CIRCUITS:
            print(f"[regen] unknown circuit: {name}")
            continue
        try:
            regenerate(name)
        except Exception as exc:
            print(f"[regen] {name} failed: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
