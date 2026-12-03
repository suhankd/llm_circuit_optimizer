import core
globals().update(vars(core))

from circuits.ldo import ldo
from evaluation.specs_ldo import ldo_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt

T_STEP_UP = 2e-6
T_STEP_DOWN = 12e-6
T_END = 25e-6
T_EDGE = 100e-9
I_LIGHT = 1e-3


def _settling_time(time, vout, t_start, t_stop, v_final, band):

    mask = (time >= t_start) & (time <= t_stop)

    t = time[mask]
    v = vout[mask]

    outside = np.where(np.abs(v - v_final) > band)[0]

    if len(outside) == 0:
        return 0.0

    last = outside[-1]

    if last + 1 >= len(t):
        return float(t[-1] - t_start)

    return float(t[last + 1] - t_start)


def ldo_load_transient(
    W_pass=100.0,
    L_pass=0.15,
    nf_pass=20,
    M_pass=40,
    W_in=20.0,
    L_in=0.5,
    W_mir=10.0,
    L_mir=0.5,
    W_tail=40.0,
    L_tail=0.5,
    W_bias=10.0,
    L_bias=0.5,
    Ibias=10e-6,
    Rfb_top=500e3,
    Rfb_bot=500e3,
    Rc=20e3,
    Cc=2e-12,
    Cout=100e-12,
    save_path=None,
    temperature=27,
    corner='tt'
):

    circuit = Circuit("LDO Load Transient")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        ldo(
            W_pass=W_pass,
            L_pass=L_pass,
            nf_pass=int(nf_pass),
            M_pass=int(M_pass),
            W_in=W_in,
            L_in=L_in,
            W_mir=W_mir,
            L_mir=L_mir,
            W_tail=W_tail,
            L_tail=L_tail,
            W_bias=W_bias,
            L_bias=L_bias,
            Ibias=Ibias,
            Rfb_top=Rfb_top,
            Rfb_bot=Rfb_bot,
            Rc=Rc,
            Cc=Cc,
            Cout=Cout
        )
    )

    circuit.X(
        'LDO',
        'ldo',
        'vin',
        'vout',
        'vref',
        'fb',
        'fb',
        'eao'
    )

    i_hi = ldo_specs.iload_max

    circuit.raw_spice += f"""
Vsup vin 0 DC {ldo_specs.vin_nominal}
Vrf vref 0 DC {ldo_specs.vref}
Iload vout 0 PWL(
+ 0                        {I_LIGHT:.9e}
+ {T_STEP_UP:.9e}          {I_LIGHT:.9e}
+ {T_STEP_UP + T_EDGE:.9e} {i_hi:.9e}
+ {T_STEP_DOWN:.9e}        {i_hi:.9e}
+ {T_STEP_DOWN + T_EDGE:.9e} {I_LIGHT:.9e}
+ {T_END:.9e}              {I_LIGHT:.9e})
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ldo_tran_{tag}.sp"
    data_file = f"_ldo_tran_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
tran 5n {T_END:.9e}
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(vout) i(Vsup)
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
    iin = np.abs(data[:, 2])

    # Steady-state levels either side of each load step.

    v_light = float(
        np.mean(vout[(time >= T_STEP_UP - 200e-9) & (time < T_STEP_UP)])
    )

    v_heavy = float(
        np.mean(vout[(time >= T_STEP_DOWN - 200e-9) & (time < T_STEP_DOWN)])
    )

    v_light_final = float(
        np.mean(vout[time >= T_END - 500e-9])
    )

    up_mask = (time >= T_STEP_UP) & (time <= T_STEP_DOWN)
    down_mask = time >= T_STEP_DOWN

    undershoot = float(v_light - np.min(vout[up_mask]))
    overshoot = float(np.max(vout[down_mask]) - v_light_final)

    settling_up = _settling_time(
        time,
        vout,
        T_STEP_UP,
        T_STEP_DOWN,
        v_heavy,
        ldo_specs.settling_band
    )

    settling_down = _settling_time(
        time,
        vout,
        T_STEP_DOWN,
        T_END,
        v_light_final,
        ldo_specs.settling_band
    )

    deviation = max(undershoot, overshoot)
    settling_time = max(settling_up, settling_down)

    power = ldo_specs.vin_nominal * float(
        np.mean(iin[(time >= T_STEP_DOWN - 1e-6) & (time < T_STEP_DOWN)])
    )

    metrics = {
        "undershoot": undershoot,
        "overshoot": overshoot,
        "deviation": deviation,
        "settling_time": settling_time,
        "settling_up": settling_up,
        "settling_down": settling_down,
        "v_light": v_light,
        "v_heavy": v_heavy,
        "power_fullload": power,
        "time": time,
        "vout": vout,
    }

    metrics["deviation_pass"] = (
        deviation <= ldo_specs.transient_deviation_max
    )

    metrics["settling_pass"] = (
        settling_time <= ldo_specs.settling_time_max
    )

    metrics["passed"] = (
        metrics["deviation_pass"] and metrics["settling_pass"]
    )

    print(f"Undershoot         = {undershoot*1e3:.2f} mV")
    print(f"Overshoot          = {overshoot*1e3:.2f} mV")
    print(f"Worst deviation    = {deviation*1e3:.2f} mV")
    print(f"Settling time      = {settling_time*1e6:.3f} us")

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.plot(time * 1e6, vout, linewidth=1.5)

    ax.axhline(
        v_light,
        linestyle="--",
        linewidth=1,
        color="gray"
    )

    ax.axvline(T_STEP_UP * 1e6, linestyle=":", linewidth=1, color="gray")
    ax.axvline(T_STEP_DOWN * 1e6, linestyle=":", linewidth=1, color="gray")

    ax.set_xlabel("Time (us)")
    ax.set_ylabel("Output voltage (V)")

    ax.set_title(
        f"LDO load transient 1 mA <-> {i_hi*1e3:.0f} mA — "
        f"undershoot {undershoot*1e3:.1f} mV, "
        f"overshoot {overshoot*1e3:.1f} mV, "
        f"ts {settling_time*1e6:.2f} us"
    )

    ax.grid(True)

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ldo_load_transient] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
