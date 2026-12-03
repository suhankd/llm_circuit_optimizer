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


def ldo_loop_gain(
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
    temperature=27,
    corner='tt'
):

    # Middlebrook-style loop break: the 1 GH inductor closes the loop at
    # DC so the operating point is the real one, and the 1 GF capacitor
    # injects the AC test signal at the amplifier input. The loop
    # transmission is then -v(fb_div)/v(fb_amp).
    #
    # Run through the ngspice CLI, not PySpice's shared library: the
    # closed regulation loop needs gmin stepping for its operating
    # point, and libngspice-41 (what PySpice binds to here) fails the
    # run right after gmin stepping completes.

    circuit = Circuit("LDO Loop Gain")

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
        'fb_amp',
        'fb_div',
        'eao'
    )

    circuit.raw_spice += f"""
Vsup vin 0 DC {ldo_specs.vin_nominal}
Vrf vref 0 DC {ldo_specs.vref}
Iload vout 0 DC {iload:.9e}
Lbrk fb_div fb_amp 1G
Cinj fb_amp ninj 1G
Vinj ninj 0 DC 0 AC 1
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ldo_ac_{tag}.sp"
    data_file = f"_ldo_ac_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
ac dec 50 1 100e6
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(fb_div) v(fb_amp)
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

    # wrdata writes a complex vector as a real and an imaginary column
    freq = data[:, 0]

    fb_div = data[:, 1] + 1j * data[:, 2]
    fb_amp = data[:, 3] + 1j * data[:, 4]

    loop = -(fb_div / fb_amp)

    gain_db = 20 * np.log10(np.abs(loop))

    phase = np.unwrap(np.angle(loop)) * 180.0 / np.pi

    dc_loop_gain = float(gain_db[0])

    # Unity-gain frequency: first downward 0 dB crossing.

    ugf = 0.0
    phase_margin = 0.0

    below = np.where(gain_db < 0.0)[0]

    if len(below) > 0 and below[0] > 0:

        i = below[0]

        g1, g2 = gain_db[i - 1], gain_db[i]
        f1, f2 = np.log10(freq[i - 1]), np.log10(freq[i])
        p1, p2 = phase[i - 1], phase[i]

        frac = g1 / (g1 - g2)

        ugf = float(10 ** (f1 + frac * (f2 - f1)))
        phase_at_ugf = float(p1 + frac * (p2 - p1))

        phase_margin = 180.0 + phase_at_ugf

    return {
        "freq": freq,
        "gain_db": gain_db,
        "phase": phase,
        "dc_loop_gain": dc_loop_gain,
        "ugf": ugf,
        "phase_margin": phase_margin,
        "iload": iload,
    }


def ldo_stability_analysis(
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

    per_load = []

    fig, (ax_mag, ax_ph) = plt.subplots(
        2,
        1,
        figsize=(8, 7),
        sharex=True
    )

    for iload in ldo_specs.stability_loads:

        result = ldo_loop_gain(iload=iload, **kwargs)

        per_load.append(result)

        label = f"{iload*1e3:.0f} mA  PM={result['phase_margin']:.1f} deg"

        ax_mag.semilogx(
            result["freq"],
            result["gain_db"],
            linewidth=1.8,
            label=label
        )

        ax_ph.semilogx(
            result["freq"],
            result["phase"],
            linewidth=1.8
        )

        print(
            f"I_load = {iload*1e3:5.1f} mA  "
            f"loop gain = {result['dc_loop_gain']:6.2f} dB  "
            f"UGF = {result['ugf']/1e3:9.2f} kHz  "
            f"PM = {result['phase_margin']:6.2f} deg"
        )

    phase_margins = [r["phase_margin"] for r in per_load]

    worst = min(phase_margins)
    worst_iload = per_load[int(np.argmin(phase_margins))]["iload"]

    ax_mag.axhline(0, linestyle="--", linewidth=1, color="gray")
    ax_mag.set_ylabel("Loop gain (dB)")
    ax_mag.grid(True, which="both")
    ax_mag.legend(fontsize=8)

    ax_mag.set_title(
        f"LDO loop gain — worst-case PM = {worst:.1f} deg "
        f"at {worst_iload*1e3:.0f} mA"
    )

    ax_ph.axhline(-120, linestyle="--", linewidth=1, color="gray")
    ax_ph.set_xlabel("Frequency (Hz)")
    ax_ph.set_ylabel("Phase (deg)")
    ax_ph.grid(True, which="both")

    plt.tight_layout()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ldo_stability_analysis] plot saved -> {save_path}")

    plt.close(fig)

    metrics = {
        "per_load": per_load,
        "phase_margin": worst,
        "phase_margin_worst_iload": worst_iload,
        "dc_loop_gain": per_load[0]["dc_loop_gain"],
        "ugf": per_load[0]["ugf"],
    }

    metrics["phase_margin_pass"] = (
        worst >= ldo_specs.phase_margin_min
    )

    return metrics
