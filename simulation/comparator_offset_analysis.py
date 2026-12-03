import core
globals().update(vars(core))

from evaluation.specs_comparator import comparator_specs
from simulation.comparator_transient_analysis import comparator_raw_transient

import numpy as np
import matplotlib.pyplot as plt

N_BISECTION = 8
N_CYCLES = 3


def _decision(vin_diff, kwargs):

    raw = comparator_raw_transient(
        vin_diff=vin_diff,
        n_cycles=N_CYCLES,
        **kwargs
    )

    time = raw["time"]
    t_clk = raw["t_clk"]

    # Sample at the end of the second evaluate phase.
    t_sample = 1.5 * t_clk - 50e-12

    i = int(np.argmin(np.abs(time - t_sample)))

    return bool(raw["outp"][i] > raw["outn"][i])


def comparator_offset_analysis(
    W_clk=10.0,
    L_clk=0.15,
    W_in=8.0,
    L_in=0.15,
    W_nl=4.0,
    L_nl=0.15,
    W_pl=4.0,
    L_pl=0.15,
    W_pre=2.0,
    L_pre=0.15,
    W_prex=1.0,
    Cload=5e-15,
    save_path=None,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    # Systematic input-referred offset: bisect on the input
    # differential until the decision flips. This is deterministic.
    # Random (mismatch-driven) offset would need Monte Carlo with
    # mc_mm_switch enabled, which would not be reproducible, so it is
    # deliberately not part of this metric.

    kwargs = dict(
        W_clk=W_clk,
        L_clk=L_clk,
        W_in=W_in,
        L_in=L_in,
        W_nl=W_nl,
        L_nl=L_nl,
        W_pl=W_pl,
        L_pl=L_pl,
        W_pre=W_pre,
        L_pre=L_pre,
        W_prex=W_prex,
        Cload=Cload,
        Vdd=Vdd,
        temperature=temperature,
        corner=corner
    )

    search = comparator_specs.offset_search

    lo = -search
    hi = +search

    d_lo = _decision(lo, kwargs)
    d_hi = _decision(hi, kwargs)

    trace = [(lo, d_lo), (hi, d_hi)]

    if d_lo == d_hi:

        # No flip inside the search window: the offset is at least the
        # window edge, in the direction the comparator is stuck.
        offset = search if d_lo else -search
        bracketed = False

        print(
            f"[comparator_offset_analysis] no decision flip within "
            f"+/-{search*1e3:.1f} mV — offset exceeds the search window"
        )

    else:

        bracketed = True

        for _ in range(N_BISECTION):

            mid = 0.5 * (lo + hi)

            d_mid = _decision(mid, kwargs)

            trace.append((mid, d_mid))

            if d_mid == d_lo:
                lo = mid
            else:
                hi = mid

        offset = 0.5 * (lo + hi)

    metrics = {
        "offset": float(offset),
        "bracketed": bool(bracketed),
        "trace": trace,
    }

    metrics["offset_pass"] = bool(
        bracketed and abs(offset) <= comparator_specs.offset_max
    )

    print(f"Input-referred offset = {offset*1e3:.4f} mV")

    if save_path is not None:

        pts = sorted(trace)

        x = np.array([p[0] for p in pts]) * 1e3
        y = np.array([1 if p[1] else 0 for p in pts])

        fig, ax = plt.subplots(figsize=(8, 4))

        ax.step(x, y, where="post", linewidth=1.8)
        ax.scatter(x, y, s=25, zorder=5)

        ax.axvline(
            offset * 1e3,
            linestyle="--",
            linewidth=1,
            color="gray",
            label=f"offset = {offset*1e3:.3f} mV"
        )

        ax.set_xlabel("Input differential (mV)")
        ax.set_ylabel("Decision (1 = outp high)")
        ax.set_yticks([0, 1])
        ax.set_title("Comparator decision boundary (bisection search)")
        ax.grid(True)
        ax.legend()

        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[comparator_offset_analysis] plot saved -> {save_path}")

        plt.close(fig)

    return metrics
