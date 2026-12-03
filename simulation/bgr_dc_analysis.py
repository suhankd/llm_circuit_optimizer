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


def bgr_dc_sweep(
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
    vin_start=None,
    vin_stop=None,
    vin_step=0.01,
    temperature=27,
    corner='tt'
):

    if vin_start is None:
        vin_start = bgr_specs.line_vin_start

    if vin_stop is None:
        vin_stop = bgr_specs.line_vin_stop

    circuit = Circuit("BGR DC")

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
Vsup vin 0 DC {bgr_specs.vin_nominal}
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_bgr_dc_{tag}.sp"
    data_file = f"_bgr_dc_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
dc Vsup {vin_start} {vin_stop} {vin_step}
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(vref) i(Vsup) v(na) v(nb)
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

    data = np.atleast_2d(data)

    vin = data[:, 0]
    vref = data[:, 1]
    iin = np.abs(data[:, 2])
    na = data[:, 3]
    nb = data[:, 4]

    return vin, vref, iin, na, nb


def bgr_dc_analysis(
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
        temperature=temperature,
        corner=corner
    )

    vin, vref, iin, na, nb = bgr_dc_sweep(**kwargs)

    vn = bgr_specs.vin_nominal

    vref_nominal = float(np.interp(vn, vin, vref))
    iq = float(np.interp(vn, vin, iin))

    v_lo = float(np.interp(bgr_specs.line_vin_low, vin, vref))
    v_hi = float(np.interp(bgr_specs.line_vin_high, vin, vref))

    line_regulation = abs(v_hi - v_lo) / (
        bgr_specs.line_vin_high - bgr_specs.line_vin_low
    )

    power = vn * iq

    # Amplifier offset left at the operating point: a large residual
    # here means the PTAT loop is not actually balanced.
    amp_offset = float(
        np.interp(vn, vin, na) - np.interp(vn, vin, nb)
    )

    vref_error = abs(vref_nominal - bgr_specs.vref_target)

    metrics = {
        "vref": vref_nominal,
        "vref_error": vref_error,
        "line_regulation": line_regulation,
        "iq": iq,
        "power": power,
        "amp_offset": amp_offset,
        "vin_sweep": vin,
        "vref_sweep": vref,
    }

    metrics["line_regulation_pass"] = (
        line_regulation <= bgr_specs.line_regulation_max
    )

    metrics["iq_pass"] = iq <= bgr_specs.iq_max
    metrics["power_pass"] = power <= bgr_specs.power_max

    metrics["vref_pass"] = (
        vref_error <= 0.05 * bgr_specs.vref_target
    )

    metrics["passed"] = all(
        metrics[k] for k in (
            "line_regulation_pass",
            "iq_pass",
            "power_pass",
            "vref_pass",
        )
    )

    print(f"Vref @ 1.8 V       = {vref_nominal*1e3:.3f} mV")
    print(f"Line regulation    = {line_regulation*1e3:.4f} mV/V")
    print(f"Quiescent current  = {iq*1e6:.3f} uA")
    print(f"Power              = {power*1e6:.2f} uW")
    print(f"Amp residual offset= {amp_offset*1e3:.4f} mV")

    fig, ax = plt.subplots(figsize=(8, 5))

    ax.plot(vin, vref, linewidth=2, label="vref")

    ax.axhline(
        bgr_specs.vref_target,
        linestyle="--",
        linewidth=1,
        color="gray",
        label="target 1.2 V"
    )

    ax.axvline(vn, linestyle=":", linewidth=1, color="gray")

    ax.set_xlabel("Supply voltage (V)")
    ax.set_ylabel("Reference voltage (V)")

    ax.set_title(
        f"BGR line response — Vref {vref_nominal*1e3:.1f} mV, "
        f"line reg {line_regulation*1e3:.3f} mV/V, "
        f"Iq {iq*1e6:.1f} uA"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[bgr_dc_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
