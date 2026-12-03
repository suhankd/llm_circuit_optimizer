import core
globals().update(vars(core))

from evaluation.specs_bgr import bgr_specs
from simulation.bgr_dc_analysis import bgr_dc_sweep

import numpy as np
import matplotlib.pyplot as plt


def bgr_temp_analysis(
    W_mir=20.0,
    L_mir=2.0,
    W_in=10.0,
    L_in=1.0,
    W_load=10.0,
    L_load=1.0,
    W_tail=10.0,
    L_tail=1.0,
    Ibias=5e-6,
    R1=5.4e3,
    R2=51e3,
    R3=49e3,
    N_pnp=8,
    Cc=2e-12,
    Cref=5e-12,
    save_path=None,
    corner='tt'
):

    # The temperature coefficient comes from a real sweep: one ngspice
    # run per temperature with .temp at netlist top level. Putting .temp
    # inside a .control block does not take effect, so it must not be
    # done here.

    kwargs = dict(
        W_mir=W_mir,
        L_mir=L_mir,
        W_in=W_in,
        L_in=L_in,
        W_load=W_load,
        L_load=L_load,
        W_tail=W_tail,
        L_tail=L_tail,
        Ibias=Ibias,
        R1=R1,
        R2=R2,
        R3=R3,
        N_pnp=N_pnp,
        Cc=Cc,
        Cref=Cref,
        corner=corner,
        vin_start=bgr_specs.line_vin_low,
        vin_stop=bgr_specs.line_vin_high,
        vin_step=0.1
    )

    temperatures = list(
        range(
            int(bgr_specs.temp_min),
            int(bgr_specs.temp_max) + 1,
            int(bgr_specs.temp_step)
        )
    )

    if temperatures[-1] != int(bgr_specs.temp_max):
        temperatures.append(int(bgr_specs.temp_max))

    vref_vs_temp = []
    ok_temperatures = []

    for temperature in temperatures:

        try:
            vin, vref, iin, na, nb = bgr_dc_sweep(
                temperature=temperature,
                **kwargs
            )
        except RuntimeError as exc:
            print(
                f"[bgr_temp_analysis] {temperature} C failed, skipped: {exc}"
            )
            continue

        value = float(
            np.interp(bgr_specs.vin_nominal, vin, vref)
        )

        ok_temperatures.append(temperature)
        vref_vs_temp.append(value)

        print(
            f"T = {temperature:4d} C   Vref = {value*1e3:.4f} mV"
        )

    if len(vref_vs_temp) < 2:
        raise RuntimeError(
            "bgr_temp_analysis: fewer than two temperature points converged"
        )

    temps = np.array(ok_temperatures, dtype=float)
    vrefs = np.array(vref_vs_temp)

    vref_max = float(np.max(vrefs))
    vref_min = float(np.min(vrefs))
    vref_mean = float(np.mean(vrefs))

    span = temps[-1] - temps[0]

    tc_ppm = (
        (vref_max - vref_min) / (vref_mean * span) * 1e6
        if vref_mean != 0 and span != 0 else float("inf")
    )

    metrics = {
        "temperatures": temps,
        "vref_vs_temp": vrefs,
        "vref_max": vref_max,
        "vref_min": vref_min,
        "vref_mean": vref_mean,
        "tc_ppm": tc_ppm,
    }

    metrics["tc_pass"] = tc_ppm <= bgr_specs.tc_max

    print(f"Vref max           = {vref_max*1e3:.4f} mV")
    print(f"Vref min           = {vref_min*1e3:.4f} mV")
    print(f"Vref mean          = {vref_mean*1e3:.4f} mV")
    print(f"Temp coefficient   = {tc_ppm:.2f} ppm/degC")

    fig, ax = plt.subplots(figsize=(8, 5))

    ax.plot(temps, vrefs * 1e3, marker="o", linewidth=2)

    ax.axhline(
        bgr_specs.vref_target * 1e3,
        linestyle="--",
        linewidth=1,
        color="gray",
        label="target 1200 mV"
    )

    ax.set_xlabel("Temperature (degC)")
    ax.set_ylabel("Reference voltage (mV)")

    ax.set_title(
        f"BGR temperature sweep — TC = {tc_ppm:.1f} ppm/degC "
        f"over {temps[0]:.0f} to {temps[-1]:.0f} C"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[bgr_temp_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
