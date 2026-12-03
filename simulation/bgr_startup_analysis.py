import core
globals().update(vars(core))

from circuits.bgr import bgr
from evaluation.specs_bgr import bgr_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt

T_RAMP = 1e-6
T_END = 300e-6


def bgr_startup_analysis(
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
    temperature=27,
    corner='tt'
):

    circuit = Circuit("BGR Startup")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        bgr(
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
            N_pnp=int(N_pnp),
            Cc=Cc,
            Cref=Cref
        )
    )

    circuit.X(
        'BGR',
        'bgr',
        'vin',
        'vref',
        'na',
        'nb',
        'pg'
    )

    circuit.raw_spice += f"""
Vsup vin 0 PWL(
+ 0                 0
+ {T_RAMP:.9e}       {bgr_specs.vin_nominal}
+ {T_END:.9e}        {bgr_specs.vin_nominal})
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_bgr_start_{tag}.sp"
    data_file = f"_bgr_start_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
tran 50n {T_END:.9e} uic
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(vref) v(vin) v(na)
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
    vref = data[:, 1]
    vin = data[:, 2]

    vref_final = float(np.mean(vref[time >= T_END - 5e-6]))

    started = vref_final >= bgr_specs.startup_vref_min

    # Startup time: last excursion outside a 1 % band around the
    # settled value, measured from the point the supply is up.

    band = 0.01 * abs(vref_final)

    mask = time >= T_RAMP

    t_window = time[mask]
    v_window = vref[mask]

    outside = np.where(np.abs(v_window - vref_final) > band)[0]

    if len(outside) == 0:
        startup_time = 0.0
    elif outside[-1] + 1 >= len(t_window):
        startup_time = float(t_window[-1] - T_RAMP)
    else:
        startup_time = float(t_window[outside[-1] + 1] - T_RAMP)

    metrics = {
        "time": time,
        "vref_transient": vref,
        "vin_transient": vin,
        "vref_final": vref_final,
        "startup_time": startup_time,
        "started": bool(started),
    }

    metrics["startup_pass"] = bool(
        started and startup_time <= bgr_specs.startup_time_max
    )

    print(f"Vref after startup = {vref_final*1e3:.3f} mV")
    print(f"Startup time       = {startup_time*1e6:.3f} us")
    print(f"Startup            = {'OK' if started else 'FAILED TO START'}")

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.plot(time * 1e6, vin, linewidth=1.2, label="vin")
    ax.plot(time * 1e6, vref, linewidth=1.8, label="vref")

    ax.axhline(
        bgr_specs.vref_target,
        linestyle="--",
        linewidth=1,
        color="gray"
    )

    ax.set_xlabel("Time (us)")
    ax.set_ylabel("Voltage (V)")

    ax.set_title(
        f"BGR startup — settles to {vref_final*1e3:.1f} mV "
        f"in {startup_time*1e6:.2f} us "
        f"[{'OK' if started else 'FAILED'}]"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[bgr_startup_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
