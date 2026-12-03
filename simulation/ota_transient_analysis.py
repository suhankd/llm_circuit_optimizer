import core
globals().update(vars(core))

from circuits.ota import ota
from evaluation.specs_ota import ota_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt

# The settling window is deliberately much longer than the 100 ns spec:
# a window only as long as the spec censors the metric at the window
# length, so the optimiser could not tell a 101 ns settling from a
# 500 ns one.
T_DELAY = 5e-9
T_EDGE = 100e-12
T_HIGH = 295e-9
T_PERIOD = 600e-9
T_END = 600e-9
T_STEPSIZE = 20e-12


def _edge_metrics(time, vout, t_start, t_stop, v_from, band):

    mask = (time >= t_start) & (time <= t_stop)

    t = time[mask]
    v = vout[mask]

    if len(t) < 4:
        return 0.0, 0.0, v_from

    v_final = float(np.mean(v[t >= t[-1] - 0.1 * (t[-1] - t[0])]))

    swing = v_final - v_from

    if swing == 0:
        return 0.0, 0.0, v_final

    v10 = v_from + 0.1 * swing
    v90 = v_from + 0.9 * swing

    def _cross(level):
        for i in range(len(v) - 1):
            if (v[i] - level) * (v[i + 1] - level) <= 0 and v[i] != v[i + 1]:
                frac = (level - v[i]) / (v[i + 1] - v[i])
                return float(t[i] + frac * (t[i + 1] - t[i]))
        return None

    t10 = _cross(v10)
    t90 = _cross(v90)

    if t10 is None or t90 is None or t90 == t10:
        slew_rate = 0.0
    else:
        slew_rate = abs(0.8 * swing / (t90 - t10))

    outside = np.where(np.abs(v - v_final) > band)[0]

    if len(outside) == 0:
        settling = 0.0
    elif outside[-1] + 1 >= len(t):
        settling = float(t[-1] - t_start)
    else:
        settling = float(t[outside[-1] + 1] - t_start)

    return slew_rate, settling, v_final


def ota_transient_analysis(
    W_in=20.0,
    L_in=1.0,
    W_mir=10.0,
    L_mir=1.0,
    W_tail=40.0,
    L_tail=1.0,
    W_bias=10.0,
    L_bias=1.0,
    W_2nd=40.0,
    L_2nd=0.5,
    W_cs=80.0,
    L_cs=1.0,
    Ibias=10e-6,
    Cc=1e-12,
    Rz=2e3,
    save_path=None,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    if Vdd is None:
        Vdd = ota_specs.vdd_nominal

    circuit = Circuit("OTA Transient")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        ota(
            W_in=W_in,
            L_in=L_in,
            W_mir=W_mir,
            L_mir=L_mir,
            W_tail=W_tail,
            L_tail=L_tail,
            W_bias=W_bias,
            L_bias=L_bias,
            W_2nd=W_2nd,
            L_2nd=L_2nd,
            W_cs=W_cs,
            L_cs=L_cs,
            Ibias=Ibias,
            Cc=Cc,
            Rz=Rz
        )
    )

    # vinn tied to vout -> unity-gain buffer, large-signal step
    circuit.X(
        'OTA',
        'ota',
        'vinp',
        'vout',
        'vout',
        'vdd',
        'n1'
    )

    circuit.C('L', 'vout', circuit.gnd, ota_specs.cload)

    circuit.raw_spice += f"""
Vsup vdd 0 DC {Vdd}
Vinp vinp 0 PULSE(
+ {ota_specs.step_low}
+ {ota_specs.step_high}
+ {T_DELAY:.9e}
+ {T_EDGE:.9e}
+ {T_EDGE:.9e}
+ {T_HIGH:.9e}
+ {T_PERIOD:.9e})
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ota_tran_{tag}.sp"
    data_file = f"_ota_tran_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
tran {T_STEPSIZE:.9e} {T_END:.9e}
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(vout) v(vinp)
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

    time = data[:, 0]
    vout = data[:, 1]
    vinp = data[:, 2]

    t_fall = T_DELAY + T_EDGE + T_HIGH

    v_start = float(
        np.mean(vout[(time >= T_DELAY - 2e-9) & (time < T_DELAY)])
    )

    sr_rise, ts_rise, v_high = _edge_metrics(
        time,
        vout,
        T_DELAY,
        t_fall,
        v_start,
        ota_specs.settling_band
    )

    sr_fall, ts_fall, v_low = _edge_metrics(
        time,
        vout,
        t_fall,
        T_END,
        v_high,
        ota_specs.settling_band
    )

    slew_rate = min(sr_rise, sr_fall)
    settling_time = max(ts_rise, ts_fall)

    metrics = {
        "time": time,
        "vout": vout,
        "vinp": vinp,
        "slew_rate": slew_rate,
        "slew_rate_rise": sr_rise,
        "slew_rate_fall": sr_fall,
        "settling_time": settling_time,
        "settling_rise": ts_rise,
        "settling_fall": ts_fall,
    }

    metrics["slew_rate_pass"] = (
        slew_rate >= ota_specs.slew_rate_min
    )

    metrics["settling_pass"] = (
        settling_time <= ota_specs.settling_time_max
    )

    print(f"Slew rate (rise)   = {sr_rise/1e6:.3f} V/us")
    print(f"Slew rate (fall)   = {sr_fall/1e6:.3f} V/us")
    print(f"Slew rate (worst)  = {slew_rate/1e6:.3f} V/us")
    print(f"Settling time      = {settling_time*1e9:.3f} ns")

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.plot(time * 1e9, vinp, linewidth=1.2, label="vinp")
    ax.plot(time * 1e9, vout, linewidth=1.8, label="vout")

    ax.set_xlabel("Time (ns)")
    ax.set_ylabel("Voltage (V)")

    ax.set_title(
        f"OTA unity-gain step — SR = {slew_rate/1e6:.1f} V/us, "
        f"ts = {settling_time*1e9:.1f} ns"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ota_transient_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
