import core
globals().update(vars(core))

from circuits.ring_oscillator import ring_oscillator
from evaluation.specs_ro import ro_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt

T_END = 60e-9
T_STEPSIZE = 2e-12
STEADY_FRACTION = 0.6


def _crossings(time, v, level):

    out = []

    for i in range(len(v) - 1):

        a, b = v[i], v[i + 1]

        if (a - level) * (b - level) < 0:

            frac = (level - a) / (b - a)

            out.append(float(time[i] + frac * (time[i + 1] - time[i])))

    return np.array(out)


def ro_raw_transient(
    Wn=1.0,
    Wp=2.0,
    L=0.4,
    Cload=1e-15,
    t_end=T_END,
    t_step=T_STEPSIZE,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    if Vdd is None:
        Vdd = ro_specs.vdd_nominal

    circuit = Circuit("Ring Oscillator")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        ring_oscillator(
            Wn=Wn,
            Wp=Wp,
            L=L,
            n_stages=ro_specs.n_stages,
            Cload=Cload
        )
    )

    circuit.X(
        'RO',
        'ring_oscillator',
        'vdd',
        'out1',
        'out2',
        'out3',
        'out4',
        'out5'
    )

    circuit.raw_spice += f"""
Vsup vdd 0 DC {Vdd}
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ro_tran_{tag}.sp"
    data_file = f"_ro_tran_{tag}.txt"

    netlist = str(circuit)

    # .ic breaks the metastable all-stages-equal operating point so the
    # ring actually starts; it is released once the transient begins,
    # which is what makes the startup time measurable.

    netlist += f"""
.temp {temperature}
.ic v(out1)=0
.control
set filetype=ascii
tran {t_step:.9e} {t_end:.9e}
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(out5) v(out1) i(Vsup)
.endc
"""

    validate_netlist(netlist)

    with open(sp_file, "w") as f:
        f.write(netlist)

    result = subprocess.run(
        ["ngspice", "-b", sp_file],
        capture_output=True,
        text=True
    )

    if result.returncode != 0 or not os.path.exists(data_file):

        for fn in (sp_file, data_file):
            if os.path.exists(fn):
                os.remove(fn)

        raise RuntimeError(
            f"ngspice failed (rc={result.returncode}):\n"
            f"{result.stderr}"
        )

    data = np.loadtxt(data_file, skiprows=1)

    for fn in (sp_file, data_file):
        if os.path.exists(fn):
            os.remove(fn)

    return {
        "time": data[:, 0],
        "out5": data[:, 1],
        "out1": data[:, 2],
        "isup": np.abs(data[:, 3]),
        "vdd": Vdd,
        "t_end": t_end,
    }


def ro_extract_frequency(raw):

    time = raw["time"]
    v = raw["out5"]
    isup = raw["isup"]

    vdd = raw["vdd"]
    t_end = raw["t_end"]

    level = vdd / 2.0

    crossings = _crossings(time, v, level)

    steady_start = (1.0 - STEADY_FRACTION) * t_end

    steady = crossings[crossings >= steady_start]

    if len(steady) < 3:
        return {
            "frequency": 0.0,
            "power": 0.0,
            "stage_delay": 0.0,
            "startup_time": float("inf"),
            "oscillating": False,
            "crossings": crossings,
        }

    frequency = (len(steady) - 1) / (2.0 * (steady[-1] - steady[0]))

    # Power over a whole number of half-periods.

    p_mask = (time >= steady[0]) & (time <= steady[-1])

    t_p = time[p_mask]
    i_p = isup[p_mask]

    if len(t_p) > 2 and t_p[-1] > t_p[0]:
        charge = float(np.trapz(i_p, t_p))
        power = vdd * charge / (t_p[-1] - t_p[0])
    else:
        power = 0.0

    stage_delay = (
        1.0 / (2.0 * ro_specs.n_stages * frequency)
        if frequency > 0 else 0.0
    )

    # Startup: per-half-period swing compared with the settled swing.

    amplitudes = []

    for i in range(len(crossings) - 1):

        seg = (time >= crossings[i]) & (time <= crossings[i + 1])

        if np.any(seg):
            amplitudes.append(float(np.ptp(v[seg])))
        else:
            amplitudes.append(0.0)

    amplitudes = np.array(amplitudes)

    startup_time = float("inf")

    if len(amplitudes) >= 4:

        tail = amplitudes[int(0.75 * len(amplitudes)):]

        settled = float(np.mean(tail)) if len(tail) else 0.0

        if settled > 0:

            target = ro_specs.startup_envelope * settled

            startup_time = float(crossings[-2])

            for i in range(len(amplitudes)):

                if np.all(amplitudes[i:] >= target):
                    startup_time = float(crossings[i])
                    break

    return {
        "frequency": float(frequency),
        "power": float(power),
        "stage_delay": float(stage_delay),
        "startup_time": startup_time,
        "oscillating": True,
        "crossings": crossings,
    }


def ro_transient_analysis(
    Wn=1.0,
    Wp=2.0,
    L=0.4,
    Cload=1e-15,
    save_path=None,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    raw = ro_raw_transient(
        Wn=Wn,
        Wp=Wp,
        L=L,
        Cload=Cload,
        Vdd=Vdd,
        temperature=temperature,
        corner=corner
    )

    extracted = ro_extract_frequency(raw)

    frequency = extracted["frequency"]

    frequency_error = (
        abs(frequency - ro_specs.frequency_target)
        / ro_specs.frequency_target
    )

    metrics = {
        "time": raw["time"],
        "out5": raw["out5"],
        "frequency": frequency,
        "frequency_error": frequency_error,
        "power": extracted["power"],
        "stage_delay": extracted["stage_delay"],
        "startup_time": extracted["startup_time"],
        "oscillating": extracted["oscillating"],
    }

    metrics["frequency_pass"] = (
        frequency_error <= ro_specs.frequency_error_max
    )

    metrics["power_pass"] = (
        extracted["power"] <= ro_specs.power_max
    )

    metrics["startup_pass"] = (
        extracted["startup_time"] <= ro_specs.startup_time_max
    )

    metrics["passed"] = all(
        metrics[k] for k in (
            "frequency_pass",
            "power_pass",
            "startup_pass",
        )
    ) and extracted["oscillating"]

    print(f"Oscillating        = {extracted['oscillating']}")
    print(f"Frequency          = {frequency/1e6:.3f} MHz")
    print(f"Frequency error    = {frequency_error*100:.2f} %")
    print(f"Average power      = {extracted['power']*1e6:.2f} uW")
    print(f"Stage delay        = {extracted['stage_delay']*1e12:.1f} ps")
    print(f"Startup time       = {extracted['startup_time']*1e9:.3f} ns")

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.plot(raw["time"] * 1e9, raw["out5"], linewidth=1.2, label="out5")
    ax.plot(raw["time"] * 1e9, raw["out1"], linewidth=0.9, label="out1")

    ax.axhline(
        raw["vdd"] / 2.0,
        linestyle="--",
        linewidth=1,
        color="gray"
    )

    if np.isfinite(extracted["startup_time"]):
        ax.axvline(
            extracted["startup_time"] * 1e9,
            linestyle=":",
            linewidth=1,
            color="gray",
            label="startup"
        )

    ax.set_xlabel("Time (ns)")
    ax.set_ylabel("Voltage (V)")

    ax.set_title(
        f"5-stage ring oscillator — {frequency/1e6:.1f} MHz "
        f"({frequency_error*100:.1f} % error), "
        f"{extracted['power']*1e6:.0f} uW, "
        f"stage delay {extracted['stage_delay']*1e12:.0f} ps"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ro_transient_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
