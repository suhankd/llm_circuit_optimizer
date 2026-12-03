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


def ota_dc_analysis(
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

    # Unity-gain buffer swept over the whole rail. The region where the
    # buffer still tracks its input to within swing_tolerance defines
    # the usable output swing; the supply current at vcm gives power.

    if Vdd is None:
        Vdd = ota_specs.vdd_nominal

    circuit = Circuit("OTA DC")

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

    # vinn tied to vout -> unity-gain buffer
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
Vinp vinp 0 DC {ota_specs.vcm}
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ota_dc_{tag}.sp"
    data_file = f"_ota_dc_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
dc Vinp 0 {Vdd} 0.01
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

    vin = data[:, 0]
    vout = data[:, 1]
    iin = np.abs(data[:, 2])

    # Tracking needs BOTH a small error and a unity incremental slope.
    # Near either rail the saturated output happens to sit close to the
    # input, so an error-only test would count the saturated region as
    # usable swing and report the full rail.

    slope = np.gradient(vout, vin)

    tracking = (
        (np.abs(vout - vin) <= ota_specs.swing_tolerance)
        & (slope >= 0.9)
        & (slope <= 1.1)
    )

    if np.any(tracking):
        vout_max = float(np.max(vout[tracking]))
        vout_min = float(np.min(vout[tracking]))
        output_swing = vout_max - vout_min
    else:
        vout_max = float(np.max(vout))
        vout_min = float(np.min(vout))
        output_swing = 0.0

    isupply = float(np.interp(ota_specs.vcm, vin, iin))
    power = Vdd * isupply

    buffer_error = float(
        abs(np.interp(ota_specs.vcm, vin, vout) - ota_specs.vcm)
    )

    metrics = {
        "vin": vin,
        "vout": vout,
        "output_swing": output_swing,
        "vout_max": vout_max,
        "vout_min": vout_min,
        "isupply": isupply,
        "power": power,
        "buffer_error": buffer_error,
    }

    metrics["swing_pass"] = (
        output_swing >= ota_specs.output_swing_min
    )

    metrics["power_pass"] = power <= ota_specs.power_max

    print(f"Output swing       = {output_swing:.4f} Vpp "
          f"({vout_min:.3f} V to {vout_max:.3f} V)")
    print(f"Supply current     = {isupply*1e6:.2f} uA")
    print(f"Power              = {power*1e6:.2f} uW")

    fig, ax = plt.subplots(figsize=(8, 5))

    ax.plot(vin, vout, linewidth=2, label="vout")
    ax.plot(vin, vin, linestyle="--", linewidth=1, color="gray", label="ideal")

    ax.axvspan(vout_min, vout_max, alpha=0.12, label="tracking region")

    ax.set_xlabel("Buffer input (V)")
    ax.set_ylabel("Buffer output (V)")

    ax.set_title(
        f"OTA unity-gain DC transfer — swing {output_swing:.3f} Vpp, "
        f"power {power*1e6:.0f} uW"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ota_dc_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
