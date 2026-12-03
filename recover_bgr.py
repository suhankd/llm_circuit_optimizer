"""
Rebuild the bandgap loop's bookkeeping after the host crashed mid-run.

The loop itself writes history.json, convergence.png and params_best.py
only when it finishes, so a crash at iteration 40 left none of them --
but every completed iteration had already saved its parameters to
bgr_plots/params_iter_NN.py, and its reward is in the study log. That is
enough to reconstruct the record exactly, with no re-simulation and no
LLM calls.

Usage:
    python recover_bgr.py [study_log]
"""

import importlib.util
import re
import shutil
import sys
from pathlib import Path

import core

_MODULE_NAME = __name__
_MODULE_FILE = __file__

globals().update(vars(core))

__name__ = _MODULE_NAME
__file__ = _MODULE_FILE

from evaluation.report import convergence_plot

import llm_optimizer_bgr as opt

PLOTS = opt.PLOTS_DIR


def parse_rewards(log_path):
    """(iteration, reward) pairs from the bandgap section of the log."""

    text = log_path.read_text(errors="replace")

    start = text.find("BANDGAP REFERENCE")
    if start < 0:
        raise SystemExit(f"no bandgap section in {log_path}")

    pairs = []
    iteration = None

    for line in text[start:].splitlines():

        m = re.search(r"BGR ITERATION (\d+) /", line)
        if m:
            iteration = int(m.group(1))
            continue

        m = re.search(r"Composite Reward R = ([0-9.]+)", line)
        if m and iteration is not None:
            pairs.append((iteration, float(m.group(1))))
            iteration = None

    return pairs


def load_kwargs(path):

    spec = importlib.util.spec_from_file_location(f"_rec_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    params = module.BGRParams()

    return {name: getattr(params, name) for name in opt.PARAM_NAMES}


def main():

    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None

    if log_path is None:
        logs = sorted(Path(".").glob("study_*.log"),
                      key=lambda p: p.stat().st_mtime)
        if not logs:
            raise SystemExit("no study_*.log found")
        log_path = logs[-1]

    print(f"[recover_bgr] reading {log_path}")

    pairs = parse_rewards(log_path)

    history = []
    missing = []

    for iteration, reward in pairs:

        params_file = PLOTS / f"params_iter_{iteration:02d}.py"

        if not params_file.exists():
            missing.append(iteration)
            continue

        history.append({
            "iteration": iteration,
            "reward": reward,
            "params": load_kwargs(params_file),
            "params_text": params_file.read_text(),
        })

    if missing:
        print(f"[recover_bgr] no params snapshot for iterations {missing}"
              f" -- excluded")

    if not history:
        raise SystemExit("nothing to recover")

    print(f"[recover_bgr] recovered {len(history)} iterations "
          f"({history[0]['iteration']}..{history[-1]['iteration']})")

    summary = convergence_plot(
        "BGR",
        history,
        save_path=PLOTS / "convergence.png",
        json_path=PLOTS / "history.json",
    )

    best = max(history, key=lambda h: h["reward"])

    # The same two files finish_loop() would have written.
    (PLOTS / "params_best.py").write_text(best["params_text"])
    (PLOTS / "params_final.py").write_text(history[-1]["params_text"])

    print(f"[recover_bgr] params_best.py  <- iteration "
          f"{best['iteration']} (R = {best['reward']:.4f})")
    print(f"[recover_bgr] params_final.py <- iteration "
          f"{history[-1]['iteration']}")

    # finish_loop() also restores the best parameters as the live ones.
    shutil.copyfile(PLOTS / "params_best.py", opt.PARAMS_FILE)
    print(f"[recover_bgr] {opt.PARAMS_FILE} restored to the best iteration")

    return summary


if __name__ == "__main__":
    main()
