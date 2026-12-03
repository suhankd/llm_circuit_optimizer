import core
globals().update(vars(core))

from evaluation.specs_ro import ro_specs
from simulation.ro_transient_analysis import (
    ro_raw_transient,
    ro_extract_frequency,
)

import numpy as np
import matplotlib.pyplot as plt

T_END_PVT = 30e-9
T_STEP_PVT = 2e-12


def ro_pvt_analysis(
    Wn=1.0,
    Wp=2.0,
    L=0.4,
    Cload=1e-15,
    save_path=None
):

    # Same corner/VDD/temperature sweep structure as the equaliser's
    # pvt_analysis, with oscillation frequency as the figure of merit.

    corners = list(ro_specs.pvt_corners)
    vdd_values = list(ro_specs.pvt_vdd)
    temperatures = list(ro_specs.pvt_temps)

    heatmap = np.zeros(
        (len(corners) * len(vdd_values), len(temperatures))
    )

    row_labels = []
    results = []

    row = 0

    for corner in corners:
        for vdd in vdd_values:

            row_labels.append(f"{corner.upper()}  {vdd:.2f}V")

            for col, temperature in enumerate(temperatures):

                try:
                    raw = ro_raw_transient(
                        Wn=Wn,
                        Wp=Wp,
                        L=L,
                        Cload=Cload,
                        t_end=T_END_PVT,
                        t_step=T_STEP_PVT,
                        Vdd=vdd,
                        temperature=temperature,
                        corner=corner
                    )

                    extracted = ro_extract_frequency(raw)
                    frequency = extracted["frequency"]
                    power = extracted["power"]

                except RuntimeError as exc:
                    print(
                        f"[ro_pvt_analysis] {corner}/{vdd}/{temperature} "
                        f"failed, recorded as 0 Hz: {exc}"
                    )
                    frequency = 0.0
                    power = 0.0

                heatmap[row, col] = frequency / 1e6

                results.append({
                    "corner": corner,
                    "vdd": vdd,
                    "temperature": temperature,
                    "frequency": frequency,
                    "power": power,
                })

                print(
                    f"{corner} {vdd:.2f} V {temperature:4d} C  "
                    f"f = {frequency/1e6:8.3f} MHz  "
                    f"P = {power*1e6:7.2f} uW"
                )

            row += 1

    frequencies = np.array(
        [r["frequency"] for r in results if r["frequency"] > 0]
    )

    nominal = [
        r["frequency"] for r in results
        if r["corner"] == "tt"
        and abs(r["vdd"] - ro_specs.vdd_nominal) < 1e-9
        and r["temperature"] == 25
    ]

    f_nominal = (
        nominal[0] if nominal and nominal[0] > 0
        else (float(np.mean(frequencies)) if len(frequencies) else 0.0)
    )

    if len(frequencies) and f_nominal > 0:
        f_max = float(np.max(frequencies))
        f_min = float(np.min(frequencies))
        variation = (f_max - f_min) / f_nominal
    else:
        f_max = f_min = 0.0
        variation = float("inf")

    metrics = {
        "results": results,
        "heatmap": heatmap,
        "row_labels": row_labels,
        "temperatures": temperatures,
        "frequency_nominal": f_nominal,
        "frequency_max": f_max,
        "frequency_min": f_min,
        "pvt_variation": variation,
        "n_failed": sum(1 for r in results if r["frequency"] <= 0),
    }

    metrics["pvt_pass"] = variation <= ro_specs.pvt_variation_max

    print(f"Nominal frequency  = {f_nominal/1e6:.3f} MHz")
    print(f"Frequency spread   = {f_min/1e6:.3f} to {f_max/1e6:.3f} MHz")
    print(f"PVT variation      = {variation*100:.2f} %")

    fig, ax = plt.subplots(figsize=(10, 8))

    im = ax.imshow(
        heatmap,
        cmap="viridis",
        aspect="auto"
    )

    ax.set_xticks(range(len(temperatures)))
    ax.set_xticklabels(temperatures)
    ax.set_xlabel("Temperature (degC)")

    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.set_ylabel("Process Corner / VDD")

    ax.set_title(
        f"Ring oscillator PVT frequency (MHz) — "
        f"spread {variation*100:.1f} %"
    )

    cbar = plt.colorbar(im)
    cbar.set_label("Oscillation frequency (MHz)")

    for i in range(heatmap.shape[0]):
        for j in range(heatmap.shape[1]):
            ax.text(
                j,
                i,
                f"{heatmap[i, j]:.0f}",
                ha="center",
                va="center",
                fontsize=7,
                color="white"
            )

    plt.tight_layout()

    if save_path is not None:
        plt.savefig(save_path, dpi=200)
        print(f"[ro_pvt_analysis] plot saved -> {save_path}")

    plt.close()

    return metrics
