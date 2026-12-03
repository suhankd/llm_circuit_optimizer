"""
main.py  –  driver for the whole LLM optimization study.

For each circuit it runs the same sequence:

  1. snapshot the starting params file
  2. nominal SPICE evaluation of the starting design  (tag "initial")
  3. the LLM optimization loop, unmodified             (llm_optimizer_*)
  4. nominal SPICE evaluation of the final design      (tag "final")
  5. dump the final sky130 netlist
  6. print and save the initial-versus-optimised metric report

The equaliser is the reference implementation and is run through its own
llm_optimizer.py as a subprocess, so that file stays untouched.

Usage
-----
    export DEEPSEEK_API_KEY=...

    python main.py --circuit all
    python main.py --circuit ldo bgr --iterations 3
    python main.py --circuit ro --pvt
    python main.py --circuit ota --nominal-only

Requires ngspice on PATH and the sky130A PDK at the path in core.py.
"""

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

import core

# vars(core) carries core's own __name__ and __file__, so splatting it into
# this module's globals would overwrite them -- which silently makes
# `__name__ == "__main__"` false and stops the script from running at all.
# (That is why the original llm_optimizer.py calls run() unguarded.)
# Save and restore them around the update.
_MODULE_NAME = __name__
_MODULE_FILE = __file__

globals().update(vars(core))

__name__ = _MODULE_NAME
__file__ = _MODULE_FILE

from evaluation.report import (
    metric_report,
    convergence_plot,
    ldo_report_rows,
    bgr_report_rows,
    ota_report_rows,
    comparator_report_rows,
    ro_report_rows,
)

CIRCUIT_CHOICES = (
    "all",
    "equalizer",
    "ldo",
    "bgr",
    "ota",
    "comparator",
    "ro",
)

NEW_CIRCUITS = ("ldo", "bgr", "ota", "comparator", "ro")


def banner(text):
    print(f"\n{'#'*78}")
    print(f"#  {text}")
    print(f"{'#'*78}\n")


def write_netlist(title, subckt_instance, path, corner="tt"):

    circuit = Circuit(title)

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(subckt_instance)

    Path(path).write_text(str(circuit))

    print(f"[main] netlist saved -> {path}")


def finish_loop(name, opt, history):
    """
    Close out an optimization loop: plot the trajectory and restore the
    best-scoring iteration's parameters.

    The optimization loop itself is untouched -- this only chooses which
    iteration's output to keep. It matters because the 5-iteration pilot
    showed the loop can walk downhill: the OTA went 0.914 -> 0.858 ->
    0.817 -> 0.719 -> 0.437 and its last iteration had -16.7 dB of DC
    gain, so keeping "whatever the final iteration produced" would throw
    away a working design. The final iteration's params are still saved
    as params_final.py for comparison.
    """

    summary = convergence_plot(
        name,
        history,
        save_path=opt.PLOTS_DIR / "convergence.png",
        json_path=opt.PLOTS_DIR / "history.json",
    )

    if not history:
        return summary

    best = max(history, key=lambda h: h["reward"])

    text = best.get("params_text")

    if text is None:
        return summary

    (opt.PLOTS_DIR / "params_best.py").write_text(text)

    if best["iteration"] != history[-1]["iteration"]:
        print(
            f"[main] {name}: iteration {best['iteration']} scored "
            f"{best['reward']:.4f} against {history[-1]['reward']:.4f} at the "
            f"end -- restoring iteration {best['iteration']} parameters."
        )
        opt.write_params(text)
    else:
        print(
            f"[main] {name}: the final iteration was also the best "
            f"(R = {best['reward']:.4f})."
        )

    return summary


def snapshot(params_file, plots_dir, label):

    plots_dir.mkdir(exist_ok=True)

    target = plots_dir / f"params_{label}.py"

    shutil.copyfile(params_file, target)

    print(f"[main] params snapshot -> {target}")

    return target


# ---------------------------------------------------------------------
# Circuit 1 — equaliser (reference implementation, unmodified)
# ---------------------------------------------------------------------

def run_equalizer(args):

    banner("CIRCUIT 1 / 6  —  EQUALISER (CTLE + 1-tap DFE), reference")

    if args.nominal_only:
        print(
            "[main] --nominal-only: skipping the equaliser loop. "
            "Run `python evaluate.py` for a single nominal evaluation."
        )
        return None

    print(
        "[main] running the existing llm_optimizer.py as a subprocess "
        "so the reference implementation is used exactly as it is.\n"
    )

    result = subprocess.run(
        [sys.executable, "llm_optimizer.py"],
        cwd=str(Path(__file__).resolve().parent),
    )

    if result.returncode != 0:
        print(
            f"[main] WARNING: llm_optimizer.py exited with "
            f"{result.returncode}."
        )

    return None


# ---------------------------------------------------------------------
# Circuit 2 — LDO
# ---------------------------------------------------------------------

def run_ldo(args):

    banner("CIRCUIT 2 / 6  —  LOW-DROPOUT REGULATOR")

    import llm_optimizer_ldo as opt
    from circuits.ldo import ldo

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "initial")

    print("-- nominal evaluation of the starting design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    i_dc, i_ac, i_tr, *_ = opt.evaluate(0, kwargs, tag="initial")

    write_netlist(
        "LDO initial",
        ldo(
            **{
                **kwargs,
                "nf_pass": int(kwargs["nf_pass"]),
                "M_pass": int(kwargs["M_pass"]),
            }
        ),
        opt.PLOTS_DIR / "ldo_initial.sp",
    )

    if args.nominal_only:
        print("[main] --nominal-only: stopping after the nominal run.")
        return None

    history = opt.run(args.iterations)

    finish_loop("LDO", opt, history)

    print("\n-- nominal evaluation of the optimised design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    f_dc, f_ac, f_tr, *_ = opt.evaluate(0, kwargs, tag="final")

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "final")

    write_netlist(
        "LDO optimised",
        ldo(
            **{
                **kwargs,
                "nf_pass": int(kwargs["nf_pass"]),
                "M_pass": int(kwargs["M_pass"]),
            }
        ),
        opt.PLOTS_DIR / "ldo_optimized.sp",
    )

    return metric_report(
        "LDO",
        ldo_report_rows(
            (i_dc, i_ac, i_tr),
            (f_dc, f_ac, f_tr),
        ),
        save_path=opt.PLOTS_DIR / "report.png",
        text_path=opt.PLOTS_DIR / "report.txt",
    )


# ---------------------------------------------------------------------
# Circuit 3 — bandgap reference
# ---------------------------------------------------------------------

def run_bgr(args):

    banner("CIRCUIT 3 / 6  —  BANDGAP REFERENCE")

    import llm_optimizer_bgr as opt
    from circuits.bgr import bgr

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "initial")

    print("-- nominal evaluation of the starting design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    i_dc, i_tp, i_ps, i_no, i_su, *_ = opt.evaluate(0, kwargs, tag="initial")

    write_netlist(
        "BGR initial",
        bgr(**{**kwargs, "N_pnp": int(kwargs["N_pnp"])}),
        opt.PLOTS_DIR / "bgr_initial.sp",
    )

    if args.nominal_only:
        print("[main] --nominal-only: stopping after the nominal run.")
        return None

    history = opt.run(args.iterations)

    finish_loop("BGR", opt, history)

    print("\n-- nominal evaluation of the optimised design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    f_dc, f_tp, f_ps, f_no, f_su, *_ = opt.evaluate(0, kwargs, tag="final")

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "final")

    write_netlist(
        "BGR optimised",
        bgr(**{**kwargs, "N_pnp": int(kwargs["N_pnp"])}),
        opt.PLOTS_DIR / "bgr_optimized.sp",
    )

    return metric_report(
        "BGR",
        bgr_report_rows(
            (i_dc, i_tp, i_ps, i_no, i_su),
            (f_dc, f_tp, f_ps, f_no, f_su),
        ),
        save_path=opt.PLOTS_DIR / "report.png",
        text_path=opt.PLOTS_DIR / "report.txt",
    )


# ---------------------------------------------------------------------
# Circuit 4 — two-stage OTA
# ---------------------------------------------------------------------

def run_ota(args):

    banner("CIRCUIT 4 / 6  —  TWO-STAGE OTA")

    import llm_optimizer_ota as opt
    from circuits.ota import ota

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "initial")

    print("-- nominal evaluation of the starting design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    i_fr, i_tr, i_dc, i_no, *_ = opt.evaluate(0, kwargs, tag="initial")

    write_netlist(
        "OTA initial",
        ota(**kwargs),
        opt.PLOTS_DIR / "ota_initial.sp",
    )

    if args.nominal_only:
        print("[main] --nominal-only: stopping after the nominal run.")
        return None

    history = opt.run(args.iterations)

    finish_loop("OTA", opt, history)

    print("\n-- nominal evaluation of the optimised design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    f_fr, f_tr, f_dc, f_no, *_ = opt.evaluate(0, kwargs, tag="final")

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "final")

    write_netlist(
        "OTA optimised",
        ota(**kwargs),
        opt.PLOTS_DIR / "ota_optimized.sp",
    )

    return metric_report(
        "Two-stage OTA",
        ota_report_rows(
            (i_fr, i_tr, i_dc, i_no),
            (f_fr, f_tr, f_dc, f_no),
        ),
        save_path=opt.PLOTS_DIR / "report.png",
        text_path=opt.PLOTS_DIR / "report.txt",
    )


# ---------------------------------------------------------------------
# Circuit 5 — StrongARM comparator
# ---------------------------------------------------------------------

def run_comparator(args):

    banner("CIRCUIT 5 / 6  —  STRONGARM DYNAMIC COMPARATOR")

    import llm_optimizer_comparator as opt
    from circuits.comparator import comparator

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "initial")

    print("-- nominal evaluation of the starting design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    i_tr, i_of, i_no, *_ = opt.evaluate(0, kwargs, tag="initial")

    write_netlist(
        "Comparator initial",
        comparator(**kwargs),
        opt.PLOTS_DIR / "comparator_initial.sp",
    )

    if args.nominal_only:
        print("[main] --nominal-only: stopping after the nominal run.")
        return None

    history = opt.run(args.iterations)

    finish_loop("Comparator", opt, history)

    print("\n-- nominal evaluation of the optimised design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    f_tr, f_of, f_no, *_ = opt.evaluate(0, kwargs, tag="final")

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "final")

    write_netlist(
        "Comparator optimised",
        comparator(**kwargs),
        opt.PLOTS_DIR / "comparator_optimized.sp",
    )

    return metric_report(
        "StrongARM comparator",
        comparator_report_rows(
            (i_tr, i_of, i_no),
            (f_tr, f_of, f_no),
        ),
        save_path=opt.PLOTS_DIR / "report.png",
        text_path=opt.PLOTS_DIR / "report.txt",
    )


# ---------------------------------------------------------------------
# Circuit 6 — five-stage ring oscillator
# ---------------------------------------------------------------------

def run_ro(args):

    banner("CIRCUIT 6 / 6  —  FIVE-STAGE RING OSCILLATOR")

    import llm_optimizer_ro as opt
    from circuits.ring_oscillator import ring_oscillator
    from evaluation.specs_ro import ro_specs
    from simulation.ro_pvt_analysis import ro_pvt_analysis

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "initial")

    print("-- nominal evaluation of the starting design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    i_tr, _ = opt.evaluate(0, kwargs, tag="initial")

    i_pvt = None

    if args.pvt:
        print("\n-- PVT sweep of the starting design (45 runs) --\n")
        i_pvt = ro_pvt_analysis(
            **kwargs,
            save_path=opt.PLOTS_DIR / "initial_pvt_heatmap.png"
        )

    write_netlist(
        "Ring oscillator initial",
        ring_oscillator(**kwargs, n_stages=ro_specs.n_stages),
        opt.PLOTS_DIR / "ring_oscillator_initial.sp",
    )

    if args.nominal_only:
        print("[main] --nominal-only: stopping after the nominal run.")
        return None

    history = opt.run(args.iterations)

    finish_loop("Ring oscillator", opt, history)

    print("\n-- nominal evaluation of the optimised design --\n")

    params = opt.load_params()
    kwargs = opt.params_kwargs(params)

    f_tr, _ = opt.evaluate(0, kwargs, tag="final")

    f_pvt = None

    if args.pvt:
        print("\n-- PVT sweep of the optimised design (45 runs) --\n")
        f_pvt = ro_pvt_analysis(
            **kwargs,
            save_path=opt.PLOTS_DIR / "final_pvt_heatmap.png"
        )

    snapshot(opt.PARAMS_FILE, opt.PLOTS_DIR, "final")

    write_netlist(
        "Ring oscillator optimised",
        ring_oscillator(**kwargs, n_stages=ro_specs.n_stages),
        opt.PLOTS_DIR / "ring_oscillator_optimized.sp",
    )

    return metric_report(
        "Five-stage ring oscillator",
        ro_report_rows(
            (i_tr, i_pvt),
            (f_tr, f_pvt),
        ),
        save_path=opt.PLOTS_DIR / "report.png",
        text_path=opt.PLOTS_DIR / "report.txt",
    )


RUNNERS = {
    "equalizer": run_equalizer,
    "ldo": run_ldo,
    "bgr": run_bgr,
    "ota": run_ota,
    "comparator": run_comparator,
    "ro": run_ro,
}


def summary(reports):

    if not reports:
        return

    banner("STUDY SUMMARY")

    print(
        f"{'Circuit':<30}{'Specs met (init)':>18}"
        f"{'Specs met (opt)':>18}{'Mean score':>14}"
    )
    print("-" * 80)

    for name, report in reports.items():

        if report is None:
            print(f"{name:<30}{'—':>18}{'—':>18}{'—':>14}")
            continue

        print(
            f"{name:<30}"
            f"{report['n_pass_initial']}/{report['n_metrics']:<16}"
            f"{report['n_pass_final']}/{report['n_metrics']:<16}"
            f"{report['mean_initial']:.3f} -> {report['mean_final']:.3f}"
        )

    print("-" * 80)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Run the LLM optimization loop over the sky130A circuit suite."
        )
    )

    parser.add_argument(
        "--circuit",
        nargs="+",
        choices=CIRCUIT_CHOICES,
        default=["all"],
        help="which circuits to run (default: all)",
    )

    parser.add_argument(
        "--iterations",
        type=int,
        default=20,
        help="LLM iterations per circuit (default: 20)",
    )

    parser.add_argument(
        "--nominal-only",
        action="store_true",
        help=(
            "run only the nominal SPICE evaluation and skip the LLM loop "
            "(no API key needed)"
        ),
    )

    parser.add_argument(
        "--pvt",
        action="store_true",
        help=(
            "also run the ring-oscillator PVT sweep "
            "(45 ngspice runs before and after)"
        ),
    )

    parser.add_argument(
        "--skip-equalizer",
        action="store_true",
        help="with --circuit all, skip the reference equaliser loop",
    )

    args = parser.parse_args()

    if "all" in args.circuit:
        selected = list(NEW_CIRCUITS)
        if not args.skip_equalizer:
            selected = ["equalizer"] + selected
    else:
        selected = args.circuit

    reports = {}

    start_time = time.perf_counter()

    for name in selected:

        try:
            reports[name] = RUNNERS[name](args)

        except KeyboardInterrupt:
            print(f"\n[main] interrupted during {name}.")
            break

        except Exception as exc:
            print(
                f"\n[main] WARNING: {name} failed and was skipped: "
                f"{type(exc).__name__}: {exc}\n"
            )
            reports[name] = None

    total_time = time.perf_counter() - start_time

    summary(reports)

    print(f"\nTotal runtime: {total_time:.2f} s")


if __name__ == "__main__":
    main()
