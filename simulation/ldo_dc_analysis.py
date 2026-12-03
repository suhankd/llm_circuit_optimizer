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


def ldo_dc_sweep(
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
    iload=0.0,
    vin_start=0.8,
    vin_stop=2.0,
    vin_step=0.005,
    temperature=27,
    corner='tt'
):

    circuit = Circuit("LDO DC")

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

    # fb_amp and fb_div tied together -> closed loop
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

    circuit.raw_spice += f"""
Vsup vin 0 DC {ldo_specs.vin_nominal}
Vrf vref 0 DC {ldo_specs.vref}
Iload vout 0 DC {iload:.9e}
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ldo_dc_{tag}.sp"
    data_file = f"_ldo_dc_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
dc Vsup {vin_start} {vin_stop} {vin_step}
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

    return vin, vout, iin


def ldo_dc_analysis(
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

    kwargs = dict(
        W_pass=W_pass,
        L_pass=L_pass,
        nf_pass=nf_pass,
        M_pass=M_pass,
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
        Cout=Cout,
        temperature=temperature,
        corner=corner
    )

    vin_nl, vout_nl, iin_nl = ldo_dc_sweep(
        iload=ldo_specs.iload_min,
        **kwargs
    )

    vin_fl, vout_fl, iin_fl = ldo_dc_sweep(
        iload=ldo_specs.iload_max,
        **kwargs
    )

    vn = ldo_specs.vin_nominal

    vout_noload = float(np.interp(vn, vin_nl, vout_nl))
    vout_fullload = float(np.interp(vn, vin_fl, vout_fl))

    iq = float(np.interp(vn, vin_nl, iin_nl))
    iin_full = float(np.interp(vn, vin_fl, iin_fl))

    load_regulation = abs(vout_noload - vout_fullload)

    v_lo = float(np.interp(ldo_specs.line_vin_low, vin_nl, vout_nl))
    v_hi = float(np.interp(ldo_specs.line_vin_high, vin_nl, vout_nl))

    line_regulation = abs(v_hi - v_lo)

    line_regulation_per_volt = line_regulation / (
        ldo_specs.line_vin_high - ldo_specs.line_vin_low
    )

    # Dropout: lowest input at which the full-load output is still
    # within 2 % of the value it regulates to at nominal input.

    threshold = 0.98 * vout_fullload

    in_reg = np.where(vout_fl >= threshold)[0]

    if len(in_reg) > 0:
        i_drop = in_reg[0]
        dropout = float(vin_fl[i_drop] - vout_fl[i_drop])
    else:
        dropout = float(vn - vout_fullload)

    power = vn * iin_full

    vout_error = abs(vout_noload - ldo_specs.vout_target)

    metrics = {
        "vout_noload": vout_noload,
        "vout_fullload": vout_fullload,
        "vout_error": vout_error,
        "load_regulation": load_regulation,
        "line_regulation": line_regulation,
        "line_regulation_per_volt": line_regulation_per_volt,
        "dropout": dropout,
        "iq": iq,
        "iin_fullload": iin_full,
        "power": power,
        "vin": vin_fl,
        "vout_sweep_noload": vout_nl,
        "vout_sweep_fullload": vout_fl,
    }

    metrics["load_regulation_pass"] = (
        load_regulation <= ldo_specs.load_regulation_max
    )

    metrics["line_regulation_pass"] = (
        line_regulation <= ldo_specs.line_regulation_max
    )

    metrics["dropout_pass"] = dropout <= ldo_specs.dropout_max
    metrics["iq_pass"] = iq <= ldo_specs.iq_max
    metrics["power_pass"] = power <= ldo_specs.power_max
    metrics["vout_pass"] = vout_error <= 0.05 * ldo_specs.vout_target

    metrics["passed"] = all(
        metrics[k] for k in (
            "load_regulation_pass",
            "line_regulation_pass",
            "dropout_pass",
            "iq_pass",
            "power_pass",
            "vout_pass",
        )
    )

    print(f"Vout (no load)     = {vout_noload*1e3:.2f} mV")
    print(f"Vout (50 mA)       = {vout_fullload*1e3:.2f} mV")
    print(f"Load regulation    = {load_regulation*1e3:.3f} mV")
    print(f"Line regulation    = {line_regulation*1e3:.3f} mV")
    print(f"Dropout            = {dropout*1e3:.1f} mV")
    print(f"Quiescent current  = {iq*1e6:.2f} uA")
    print(f"Power (full load)  = {power*1e3:.2f} mW")

    fig, ax = plt.subplots(figsize=(8, 5))

    ax.plot(vin_nl, vout_nl, linewidth=2, label="I_load = 0 mA")
    ax.plot(vin_fl, vout_fl, linewidth=2, label="I_load = 50 mA")

    ax.axhline(
        ldo_specs.vout_target,
        linestyle="--",
        linewidth=1,
        color="gray",
        label="target 1.2 V"
    )

    ax.axvline(vn, linestyle=":", linewidth=1, color="gray")

    ax.set_xlabel("Input voltage (V)")
    ax.set_ylabel("Output voltage (V)")

    ax.set_title(
        f"LDO DC transfer — dropout {dropout*1e3:.0f} mV, "
        f"load reg {load_regulation*1e3:.2f} mV, "
        f"Iq {iq*1e6:.1f} uA"
    )

    ax.grid(True)
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ldo_dc_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
